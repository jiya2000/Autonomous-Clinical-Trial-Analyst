"""Real frontend assets and dev proxy -> FastAPI -> local Llama3 smoke test."""
import asyncio
import json
import os
import re
import signal
import time
import httpx
import uvicorn
import websockets
from app.config import settings
from evaluation.runtime_v3 import setup
from evaluation.development_v3 import ROOT


async def main():
    setup();settings.llm_structured_analysis=True
    settings.cors_origins.append('http://localhost:3001')
    from app.main import app
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8001,log_level='warning'))
    task=asyncio.create_task(server.serve());frontend=None
    log=(ROOT/'data/frontend-dev-v3.log').open('w')
    try:
        while not server.started:
            if task.done():await task;raise RuntimeError('API failed to start')
            await asyncio.sleep(.05)
        env={**os.environ,'BACKEND_URL':'http://127.0.0.1:8001'}
        frontend=await asyncio.create_subprocess_exec('node','node_modules/webpack-cli/bin/cli.js','serve',
            '--mode','development','--port','3001','--no-open',cwd=ROOT/'frontend',env=env,
            stdout=log,stderr=asyncio.subprocess.STDOUT,start_new_session=True)
        async with httpx.AsyncClient(timeout=5) as client:
            deadline=time.monotonic()+30
            while True:
                try:
                    response=await client.get('http://localhost:3001/health')
                    if response.status_code==200 and response.json().get('agents')==3:break
                except (httpx.HTTPError,ValueError):pass
                if frontend.returncode is not None or time.monotonic()>deadline:
                    raise RuntimeError('Frontend failed to become ready; see data/frontend-dev-v3.log')
                await asyncio.sleep(.2)
            html=(await client.get('http://localhost:3001/')).text;assert 'id="root"' in html
            src=re.search(r'<script[^>]+src="([^"]+)"',html).group(1)
            asset=await client.get('http://localhost:3001/'+src.lstrip('/'));asset.raise_for_status();assert len(asset.content)>100000
            invalid=await client.post('http://localhost:3001/analyze/batch',json={'queries':['']});assert invalid.status_code==422
        events=[]
        async with websockets.connect('ws://localhost:3001/ws/chat/frontend-v3',origin='http://localhost:3001') as ws:
            await ws.send(json.dumps({'request_id':'frontend-v3','query':'How often is TWB-103 applied and what is the maximum number of applications in NCT03624023?'}))
            while True:
                event=json.loads(await asyncio.wait_for(ws.recv(),timeout=180));events.append(event)
                assert event['type']!='error',event
                if event['type']=='done':break
        answer=next(e for e in events if e['type']=='answer');assert answer['verification']['supported']
        assert all(s['physical_page'] and '#page=' in s['url'] for s in answer['sources'])
        for agent in ['RetrievalAgent','AnalysisAgent','VerificationAgent']:
            assert [e['status'] for e in events if e.get('agent')==agent]==['started','completed']
        report={'status':'PASS','transport':'HTTP assets, proxied health/batch API and WebSocket through real webpack dev server to uvicorn and local Llama3',
            'bundle_bytes':len(asset.content),'events':events,'invalid_batch_status':422,
            'limitations':['Browser interaction and visual rendering were not automated.']}
        (ROOT/'docs/frontend-integration-v3.json').write_text(json.dumps(report,indent=2));print('Frontend proxy, assets, three-agent events and verified answer passed');print('VERDICT: PASS')
    finally:
        if frontend and frontend.returncode is None:
            os.killpg(frontend.pid,signal.SIGTERM)
            await frontend.wait()
        log.close();server.should_exit=True;await task


if __name__=='__main__':asyncio.run(main())
