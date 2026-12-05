"""Real local workflow timing and HTTP/WebSocket validation with frozen retrieval."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
from app.config import settings
from evaluation.development_v3 import configure, ROOT
from evaluation.benchmark import benchmark_workflows

QUERIES=[
'What age range is specified for patients and healthy controls in NCT01729156?',
'How often is TWB-103 applied and what is the maximum number of applications in NCT03624023?',
'What adrenal-neoplasm size limit is stated in the eligibility criteria of NCT02001051?',
'What ABI interval is classified as mild to moderate disease in the analysis plan of NCT03161327?']


def setup():
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Require isolated v3 index and zero upload budget')
    if settings.llm_model!='llama3:latest' or settings.vllm_url!='http://localhost:11435/v1':
        raise ValueError('Use only the isolated local Llama3 endpoint')
    freeze=json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text());configure(freeze['settings'])


async def live():
    import httpx
    import uvicorn
    import websockets
    from app.main import app
    config=uvicorn.Config(app,host='127.0.0.1',port=8001,log_level='warning')
    server=uvicorn.Server(config)
    task=asyncio.create_task(server.serve())
    try:
        while not server.started:
            if task.done():await task;raise RuntimeError('Server did not start')
            await asyncio.sleep(.05)
        async with httpx.AsyncClient(timeout=180) as client:
            health=(await client.get('http://127.0.0.1:8001/health')).json()
            assert health['agents']==3
            events=[];started=time.perf_counter()
            async with websockets.connect('ws://127.0.0.1:8001/ws/chat/real-v3',origin='http://localhost:3000') as ws:
                for i,q in enumerate(QUERIES[:2]):
                    await ws.send(json.dumps({'query':q,'request_id':f'live-v3-{i}'}))
                done=set()
                while len(done)<2:
                    event=json.loads(await asyncio.wait_for(ws.recv(),timeout=180));events.append(event)
                    assert event['type']!='error',event
                    if event['type']=='done':done.add(event['request_id'])
            for i in range(2):
                rows=[e for e in events if e.get('request_id')==f'live-v3-{i}']
                assert [e['status'] for e in rows if e['type']=='status']==['queued','running']
                for agent in ['RetrievalAgent','AnalysisAgent','VerificationAgent']:
                    assert [e['status'] for e in rows if e.get('agent')==agent]==['started','completed']
                answer=next(e for e in rows if e['type']=='answer')
                assert answer['verification']['response_valid']
                assert answer['sources'] and all(s['physical_page'] and '#page=' in s['url'] and s['excerpt'] for s in answer['sources'])
            invalid=await client.post('http://127.0.0.1:8001/analyze/batch',json={'queries':['']});assert invalid.status_code==422
            response=await client.post('http://127.0.0.1:8001/analyze/batch',json={'queries':[QUERIES[2]]})
            response.raise_for_status();batch=response.json();assert batch['results'][0]['verification']['response_valid']
            return {'status':'PASS','health':health,'websocket_queries':2,'real_llm':settings.llm_model,
                'events':events,'batch_response':batch,'invalid_request_status':invalid.status_code,
                'seconds':time.perf_counter()-started,'cloud_uploads':0,'transport':'Real TCP HTTP and WebSocket through uvicorn on 127.0.0.1:8001'}
    finally:
        server.should_exit=True
        await task


async def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['benchmark','benchmark-concise','benchmark-structured','live','live-structured','diagnostic','diagnostic-structured']);a=p.parse_args();setup()
    if a.action.startswith('diagnostic'):
        from app import agents
        responses=[]
        model=agents.get_llm()
        class Capture:
            async def ainvoke(self,*args,**kwargs):
                response=await model.ainvoke(*args,**kwargs);responses.append(str(response.content));return response
        agents.get_llm=lambda:Capture()
        from app.agents import build_workflow
        graph=build_workflow().compile();results=[]
        for query in QUERIES:
            state=await graph.ainvoke({'query':query})
            results.append(state)
            print(json.dumps({'query':query,'draft':state['draft'],'verification':state['verification']}),flush=True)
        (ROOT/f'data/workflow-{a.action}-v3.json').write_text(json.dumps({'results':results,'raw_responses':responses},indent=2))
        print(json.dumps({'raw_responses':responses}),flush=True)
        return
    filename={'benchmark':'workflow-benchmark-v3.json','benchmark-concise':'workflow-benchmark-v3-concise.json','benchmark-structured':'workflow-benchmark-v3-structured.json','live':'live-integration-v3.json','live-structured':'live-integration-v3-structured.json'}[a.action]
    target=ROOT/'docs'/filename
    if target.exists():raise ValueError('Refusing to overwrite runtime evidence')
    result=await benchmark_workflows(QUERIES,3) if a.action.startswith('benchmark') else await live()
    result['retrieval_settings']=json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text())['settings']
    result['agent_implementation_sha256']=hashlib.sha256((ROOT/'backend/app/agents.py').read_bytes()).hexdigest()
    result['structured_analysis']=settings.llm_structured_analysis
    result['llm_max_tokens']=settings.llm_max_tokens
    result['settings_freeze_sha256']=hashlib.sha256((ROOT/'docs/retrieval-freeze-v3.json').read_bytes()).hexdigest()
    target.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ['samples','events','batch_response']},indent=2));print('VERDICT: PASS')


if __name__=='__main__':asyncio.run(main())
