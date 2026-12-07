"""Real nginx container -> FastAPI routes and WebSocket; graph fixture, no LLM."""
import asyncio
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
from typing import TypedDict
from uuid import uuid4

import httpx
from langgraph.graph import StateGraph,START,END
from pydantic import SecretStr
import uvicorn
import websockets
from app import main
from app.config import settings

ROOT=Path(__file__).resolve().parents[2]
IMAGE='nginx:stable-alpine@sha256:8eb04fe3b385090e9aa02961f77398ad09b6bf33ab07f6669a5bb7acce22c0d3'

class State(TypedDict,total=False):
    query:str
    draft:str
    final_answer:str
    verification:dict


def fixture_graph():
    graph=StateGraph(State)
    async def retrieval(state):return {}
    async def analysis(state):return {'draft':'Insufficient verified evidence.'}
    async def verification(state):return {'final_answer':state['draft'],'verification':{'supported':False,'review_required':True}}
    for name,node in [('RetrievalAgent',retrieval),('AnalysisAgent',analysis),('VerificationAgent',verification)]:graph.add_node(name,node)
    graph.add_edge(START,'RetrievalAgent');graph.add_edge('RetrievalAgent','AnalysisAgent');graph.add_edge('AnalysisAgent','VerificationAgent');graph.add_edge('VerificationAgent',END)
    return graph


async def run():
    container='clinical-routes-v6-'+uuid4().hex[:10]
    key=secrets.token_urlsafe(32)
    settings.api_access_key=SecretStr(key)
    main.build_workflow=fixture_graph
    with tempfile.TemporaryDirectory() as temp:
        settings.workflow_db_path=Path(temp)/'runs.db'
        server=uvicorn.Server(uvicorn.Config(main.app,host='0.0.0.0',port=8000,log_level='warning'))
        task=asyncio.create_task(server.serve());started=False
        try:
            while not server.started:
                if task.done():await task;raise RuntimeError('API startup failed')
                await asyncio.sleep(.05)
            result=await asyncio.to_thread(subprocess.run,['docker','run','--rm','-d','--name',container,
                '-p','127.0.0.1:3002:80','--add-host','backend:host-gateway',
                '-v',f'{ROOT}/frontend/nginx.conf:/etc/nginx/conf.d/default.conf:ro',
                '-v',f'{ROOT}/frontend/dist:/usr/share/nginx/html:ro',IMAGE],capture_output=True,text=True)
            if result.returncode:raise RuntimeError(result.stderr)
            started=True
            async with httpx.AsyncClient(base_url='http://127.0.0.1:3002',timeout=15) as client:
                for _ in range(100):
                    try:
                        response=await client.get('/health')
                        if response.status_code==200:break
                    except httpx.HTTPError:pass
                    await asyncio.sleep(.1)
                assert response.status_code==200,response.text
                assert (await client.get('/')).status_code==200
                assert (await client.post('/runs',json={'query':'fixture'})).status_code==401
                created=await client.post('/runs',headers={'X-Analyst-Key':key},json={'query':'fixture'})
                assert created.status_code==201,created.text
                rid,token=created.json()['request_id'],created.json()['run_token']
                owned={'Authorization':'Bearer '+token}
                assert (await client.get('/runs/'+rid,headers=owned)).status_code==200
                assert (await client.get('/runs/'+rid)).status_code==401
                assert (await client.post('/runs/'+rid+'/resume',headers=owned)).status_code==202
                events=[]
                async with websockets.connect('ws://127.0.0.1:3002/ws/chat/nginx-v6',origin='http://localhost:3000') as ws:
                    await ws.send(json.dumps({'run_id':rid,'run_token':token}))
                    while not events or events[-1]['type']!='done':events.append(json.loads(await asyncio.wait_for(ws.recv(),15)))
                review=await client.post('/runs/'+rid+'/review',headers=owned,json={'decision':'acknowledge','note':'Routing fixture, not clinical approval.'})
                assert review.status_code==200 and review.json()['overrides_answer'] is False
                assert (await client.delete('/runs/'+rid,headers=owned)).status_code==200
                assert (await client.get('/runs/'+rid,headers=owned)).status_code==404
                report={'status':'PASS','image':IMAGE,'transport':'Actual nginx container with repository config/assets -> host FastAPI/native SQLite LangGraph fixture',
                    'checks':['assets','health','anonymous creation rejected','key-protected POST /runs','owned GET','resume','WebSocket upgrade/replay','non-overriding review','DELETE','post-deletion 404'],
                    'cloud_uploads':0,'llm_calls':0,'limitations':['Backend ran on host; not a full Compose image build/Qdrant/LLM container deployment.','Graph fixture tests routing; real model evidence is in runtime-evidence-v6.json.']}
                (ROOT/'docs/deployment-verification-v6.json').write_text(json.dumps(report,indent=2)+'\n')
                print('Nginx routes, admission and WebSocket integration passed');print('VERDICT: PASS')
        finally:
            if started:await asyncio.to_thread(subprocess.run,['docker','rm','-f',container],capture_output=True)
            server.should_exit=True;await task

if __name__=='__main__':asyncio.run(run())
