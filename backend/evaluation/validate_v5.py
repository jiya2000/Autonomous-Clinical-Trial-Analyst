"""Offline acceptance checks, with an optional real local-model/proxy smoke test."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def preservation():
    old=json.loads((ROOT/'data/pre-v5-preservation.json').read_text())
    protected=[p for p in old if 'v5' not in Path(p).name and (p.startswith(('docs/','data/','backend/evaluation/')) or p.startswith('backend/app/ingestion/'))]
    changed=[p for p in protected if not (ROOT/p).is_file() or digest(ROOT/p)!=old[p]]
    if changed:raise AssertionError('Baseline preservation failed: '+str(changed))
    with sqlite3.connect(f'file:{ROOT}/data/llamaparse-usage.sqlite3?mode=ro',uri=True) as db:
        pages,documents=db.execute('SELECT SUM(pages),COUNT(*) FROM parses').fetchone()
    assert pages==20 and documents==4
    from app.config import settings
    assert settings.llama_cloud_page_budget==0
    return {'files_checked':len(protected),'unchanged':True,'reserved_cloud_pages':pages,'historical_cloud_documents':documents,'cloud_upload_budget':0}


async def live():
    import httpx
    import uvicorn
    import websockets
    from app.config import settings
    from evaluation.runtime_v3 import setup
    setup();settings.evidence_verification=True;settings.llm_structured_analysis=True
    settings.workflow_db_path=ROOT/'data/workflow-smoke-v5.sqlite3'
    settings.cors_origins.append('http://localhost:3001')
    from app.main import app
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8001,log_level='warning'))
    task=asyncio.create_task(server.serve());frontend=None
    log=(ROOT/'data/frontend-dev-v5.log').open('w')
    try:
        while not server.started:
            if task.done():await task;raise RuntimeError('API startup failed')
            await asyncio.sleep(.05)
        frontend=await asyncio.create_subprocess_exec('node','node_modules/webpack-cli/bin/cli.js','serve','--mode','development','--port','3001','--no-open',
            cwd=ROOT/'frontend',env={**os.environ,'BACKEND_URL':'http://127.0.0.1:8001'},stdout=log,stderr=asyncio.subprocess.STDOUT,start_new_session=True)
        async with httpx.AsyncClient(timeout=180) as client:
            base='http://localhost:3001';deadline=time.monotonic()+30
            while True:
                try:
                    response=await client.get(base+'/health')
                    if response.status_code==200 and response.json().get('agents')==3:break
                except (httpx.HTTPError,ValueError):pass
                if frontend.returncode is not None or time.monotonic()>deadline:raise RuntimeError('Frontend proxy not ready')
                await asyncio.sleep(.2)
            html=(await client.get(base+'/')).text
            script=re.search(r'<script[^>]+src="([^"]+)"',html).group(1)
            bundle=await client.get(base+'/'+script.lstrip('/'));bundle.raise_for_status()
            query='What age range is specified for patients and healthy controls in NCT01729156?'
            created=await client.post(base+'/runs',json={'query':query});created.raise_for_status()
            run_id,token=created.json()['request_id'],created.json()['run_token']
            headers={'Authorization':'Bearer '+token}
            events=[]
            async with websockets.connect('ws://localhost:3001/ws/chat/v5-smoke',origin=base) as ws:
                await ws.send(json.dumps({'run_id':run_id,'run_token':token}))
                while not events or events[-1]['type']!='done':
                    event=json.loads(await asyncio.wait_for(ws.recv(),180));assert event['type']!='error',event
                    events.append(event)
            answer=next(e for e in events if e['type']=='answer')
            assert answer['verification']['response_valid']
            check=answer['verification'].get('evidence_check');assert check is not None
            assert not answer['verification']['supported'] or check['valid']
            before=await client.get(base+'/runs/'+run_id,headers=headers);before.raise_for_status()
            # Completed replay attaches to saved checkpoints; no new agent events appear after the cursor.
            cursor=events[-1]['event_id']
            resumed=await client.post(base+'/runs/'+run_id+'/resume',headers=headers);resumed.raise_for_status()
            after=app.state.run_store.events(run_id,token,cursor)[0];assert after==[]
            if answer['verification'].get('review_required'):
                reviewed=await client.post(base+'/runs/'+run_id+'/review',headers=headers,json={'decision':'acknowledge','note':'Local smoke: disposition only, no clinical approval.'})
                reviewed.raise_for_status();assert not reviewed.json()['overrides_answer']
            assert (await client.get(base+'/runs/'+run_id,headers={'Authorization':'Bearer wrong'})).status_code==404
            assert token not in json.dumps(events)
            report={'transport':'Real webpack proxy → FastAPI → native SQLite LangGraph → local Llama3/MPS and v3 Qdrant',
                'model':settings.llm_model,'query':query,'events':events,'completed_replay_new_events':0,
                'bundle_bytes':len(bundle.content),'cloud_uploads':0,'model_outcome':'supported' if answer['verification']['supported'] else 'abstained',
                'limitations':['One development question; no new retrieval accuracy or speed benchmark.','Browser interaction/visual rendering not automated.']}
            # Delete sensitive local run state using its owned capability after recording non-secret proof.
            deleted=await client.delete(base+'/runs/'+run_id,headers=headers);deleted.raise_for_status()
            return report
    finally:
        if frontend and frontend.returncode is None:
            os.killpg(frontend.pid,signal.SIGTERM);await frontend.wait()
        log.close();server.should_exit=True;await task


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true');args=parser.parse_args()
    if args.live:
        result=asyncio.run(live());(ROOT/'docs/runtime-evidence-v5.json').write_text(json.dumps(result,indent=2)+'\n')
        print('Local model outcome:',result['model_outcome']);print('VERDICT: PASS');return
    result={'preservation':preservation(),'checks':{}}
    commands={
        'backend_tests':[sys.executable,'-m','pytest','tests','-q'],
        'dependencies':[sys.executable,'-m','pip','check'],
        'compile':[sys.executable,'-m','compileall','-q','app','evaluation/validate_v5.py'],
        'frontend_build':['npm','run','build'],
        'diff_whitespace':['git','diff','--check'],
    }
    for name,command in commands.items():
        cwd=ROOT/'frontend' if name=='frontend_build' else ROOT if name=='diff_whitespace' else ROOT/'backend'
        run=subprocess.run(command,cwd=cwd,text=True,capture_output=True,timeout=120)
        result['checks'][name]={'passed':run.returncode==0,'output':(run.stdout+run.stderr)[-6000:]}
        assert run.returncode==0, f'{name}: {run.stdout}{run.stderr}'
    result['preservation']=preservation()
    files=[p for base in ['backend/app','backend/tests','frontend/src'] for p in (ROOT/base).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    files += [ROOT/p for p in ['backend/evaluation/validate_v5.py','backend/requirements.txt','backend/requirements.lock.txt','backend/scripts/run_v5.sh','frontend/webpack.config.js']]
    result['verified_sources']={str(p.relative_to(ROOT)):digest(p) for p in files}
    result['status']='PASS';result['timestamp_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    result['limitations']=['Clinical semantic correctness remains LLM-assessed; literal checks are bounded.','Historical v3 accuracy/speed measurements are unchanged and are not v5 benchmarks.']
    (ROOT/'docs/verification-v5.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['checks']['backend_tests']['output'].strip());print('Baseline files preserved:',result['preservation']['files_checked']);print('VERDICT: PASS')


if __name__=='__main__':main()
