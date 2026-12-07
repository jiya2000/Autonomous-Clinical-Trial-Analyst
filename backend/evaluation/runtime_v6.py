import asyncio,sys,json,os,signal,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
import httpx,uvicorn,websockets
from app.config import settings
from evaluation.runtime_v3 import setup,QUERIES
setup();settings.llm_structured_analysis=True
settings.workflow_db_path=ROOT/'data/workflow-runtime-v6.sqlite3'
settings.cors_origins.append('http://localhost:3001')
from app.main import app

async def begin():
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8001,log_level='warning'))
    task=asyncio.create_task(server.serve())
    while not server.started:
        if task.done():await task;raise RuntimeError('API startup failed')
        await asyncio.sleep(.05)
    return server,task

async def cases(evidence):
    settings.evidence_verification=evidence
    server,task=await begin();base='http://localhost:3001';rows=[]
    try:
        async with httpx.AsyncClient(timeout=240) as client:
            deadline=time.monotonic()+30
            while True:
                try:
                    if (await client.get(base+'/health')).status_code==200:break
                except httpx.HTTPError:pass
                if time.monotonic()>deadline:raise RuntimeError('proxy startup failed')
                await asyncio.sleep(.2)
            created=await client.post(base+'/runs',json={'query':QUERIES[0]});created.raise_for_status();handle=created.json()
            rid,token=handle['request_id'],handle['run_token'];auth={'Authorization':'Bearer '+token};events=[]
            async with websockets.connect('ws://localhost:3001/ws/chat/interview',origin=base) as ws:
                await ws.send(json.dumps({'run_id':rid,'run_token':token}))
                while True:
                    e=json.loads(await asyncio.wait_for(ws.recv(),240));events.append(e)
                    if e.get('agent')=='AnalysisAgent' and e.get('status')=='started':break
            # Disconnect while model works; wait for background completion then replay.
            deadline=time.monotonic()+240
            while True:
                snapshot=(await client.get(base+'/runs/'+rid,headers=auth)).json()
                if snapshot['status'] in ['completed','review_required','failed']:break
                if time.monotonic()>deadline:raise RuntimeError('background workflow timed out')
                await asyncio.sleep(.2)
            assert snapshot['status']!='failed',snapshot
            async with websockets.connect('ws://localhost:3001/ws/chat/replay',origin=base) as ws:
                await ws.send(json.dumps({'run_id':rid,'run_token':token,'after_event_id':events[-1]['event_id']}))
                while events[-1]['type']!='done':events.append(json.loads(await asyncio.wait_for(ws.recv(),240)))
            result=next(e for e in events if e['type']=='answer');result['query']=QUERIES[0]
            result['disconnect_reconnect_pass']=True
            state=await app.state.runner.graph.aget_state({'configurable':{'thread_id':rid}})
            result['analysis_draft']=state.values.get('draft')
            result['claims']=state.values.get('evidence_claims',[])
            rows.append(result)
            assert (await client.get(base+'/runs/'+rid,headers={'Authorization':'Bearer wrong'})).status_code==404
            assert (await client.delete(base+'/runs/'+rid,headers=auth)).status_code==200
            batch=await client.post(base+'/analyze/batch',json={'queries':QUERIES[1:]});batch.raise_for_status()
            for query,result in zip(QUERIES[1:],batch.json()['results']):
                token=result.pop('run_token',None);assert token and result['type']=='answer',result
                result['query']=query
                state=await app.state.runner.graph.aget_state({'configurable':{'thread_id':result['request_id']}})
                result['analysis_draft']=state.values.get('draft');result['claims']=state.values.get('evidence_claims',[])
                rows.append(result)
                auth={'Authorization':'Bearer '+token}
                assert (await client.delete(base+'/runs/'+result['request_id'],headers=auth)).status_code==200
        print(json.dumps({'profile':'v6' if evidence else 'baseline','supported':sum(bool(r['verification'].get('supported')) for r in rows),'total':len(rows)}),flush=True)
        return rows
    finally:server.should_exit=True;await task

async def main():
    log=(ROOT/'data/frontend-runtime-v6.log').open('w')
    front=await asyncio.create_subprocess_exec('node','node_modules/webpack-cli/bin/cli.js','serve','--mode','development','--port','3001','--no-open',cwd=ROOT/'frontend',env={**os.environ,'BACKEND_URL':'http://127.0.0.1:8001'},stdout=log,stderr=asyncio.subprocess.STDOUT,start_new_session=True)
    try:
        result={'timestamp_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'base_commit':'7f15644','working_tree_upgrades':True,'cloud_uploads':0,'questions_scope':'Existing four development questions, no new accuracy estimate'}
        result['v6']=await cases(True)
        (ROOT/'data/runtime-diagnostic-v6.json').write_text(json.dumps(result,indent=2))
        print('Runtime checks complete; evidence saved to data/runtime-diagnostic-v6.json',flush=True)
    finally:
        if front.returncode is None:os.killpg(front.pid,signal.SIGTERM);await front.wait()
        log.close()

if __name__=='__main__':asyncio.run(main())
