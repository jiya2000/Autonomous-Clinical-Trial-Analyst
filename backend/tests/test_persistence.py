import asyncio
from contextlib import asynccontextmanager
from typing import TypedDict

import aiosqlite
import pytest
from fastapi.testclient import TestClient
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from app.runs import RunStore, RunAccessError, RunConflict, RunCapacity
from app.workflows import WorkflowRunner


class State(TypedDict,total=False):
    query:str
    retrieved_docs:list
    draft:str
    final_answer:str
    verification:dict


def workflow(counts,block=None,entered=None,review=False):
    graph=StateGraph(State)
    async def retrieve(state):
        counts[0]+=1
        return {'retrieved_docs':[{'id':'source'}]}
    async def analyze(state):
        if block=='analysis':
            entered.set();await asyncio.Event().wait()
        counts[1]+=1
        return {'draft':state['query']+' answer'}
    async def verify(state):
        if block=='verification':
            entered.set();await asyncio.Event().wait()
        counts[2]+=1
        return {'final_answer':state['draft'],'verification':{'supported':not review,'review_required':review}}
    for name,node in [('RetrievalAgent',retrieve),('AnalysisAgent',analyze),('VerificationAgent',verify)]:graph.add_node(name,node)
    graph.add_edge(START,'RetrievalAgent');graph.add_edge('RetrievalAgent','AnalysisAgent')
    graph.add_edge('AnalysisAgent','VerificationAgent');graph.add_edge('VerificationAgent',END)
    return graph


@asynccontextmanager
async def runner(path,graph):
    store=RunStore(path,lease_seconds=1)
    async with aiosqlite.connect(path) as connection:
        saver=AsyncSqliteSaver(connection,serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
        result=WorkflowRunner(graph.compile(checkpointer=saver),2,store)
        try:yield result
        finally:await result.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('stage,expected',[('analysis',[1,0,0]),('verification',[1,1,0])])
async def test_native_restart_resumes_only_unfinished_stages(tmp_path,stage,expected):
    path=tmp_path/'runs.db';counts=[0,0,0];entered=asyncio.Event()
    async with runner(path,workflow(counts,stage,entered)) as first:
        run_id,token=await first.persistent.create('question')
        await first.persistent.start(run_id,token)
        await asyncio.wait_for(entered.wait(),5)
    assert counts==expected
    async with runner(path,workflow(counts)) as second:
        events=[e async for e in second.stream(None,run_id,run_token=token)]
        assert counts==[1,1,1]
        assert [e for e in events if e['type']=='answer'][0]['content']=='question answer'
        last=events[-1]['event_id']
        assert [e async for e in second.stream(None,run_id,run_token=token,after_event_id=last)]==[]
        assert counts==[1,1,1]
        # Remove both registry and native checkpoints, then safely reuse the request ID.
        await second.persistent.delete(run_id,token)
        with pytest.raises(RunAccessError):second.persistent.store.authorize(run_id,token)
        _,new_token=await second.persistent.create('new question',run_id)
        replay=[e async for e in second.stream(None,run_id,run_token=new_token)]
        assert next(e for e in replay if e['type']=='answer')['content']=='new question answer'
        assert counts==[2,2,2]


@pytest.mark.asyncio
async def test_cross_runner_duplicate_resume_executes_once(tmp_path):
    path=tmp_path/'runs.db';counts=[0,0,0]
    async with runner(path,workflow(counts)) as a, runner(path,workflow(counts)) as b:
        run_id,token=await a.persistent.create('same')
        await asyncio.gather(a.persistent.start(run_id,token),b.persistent.start(run_id,token))
        streams=await asyncio.gather(*[collect(r,run_id,token) for r in [a,b]])
        assert counts==[1,1,1]
        assert all(any(e['type']=='answer' for e in s) for s in streams)


async def collect(r,run_id,token):return [e async for e in r.stream(None,run_id,run_token=token)]


def test_run_access_quota_profile_and_review(tmp_path):
    store=RunStore(tmp_path/'runs.db',max_runs=1)
    run_id,token=store.create('question','profile','fixed')
    with pytest.raises(RunConflict):store.create('changed','profile','fixed')
    with pytest.raises(RunCapacity):store.create('next','profile')
    for bad in ['wrong',None,[],True]:
        with pytest.raises(RunAccessError):store.authorize(run_id,bad)
    with pytest.raises(RunAccessError):store.authorize([],token)
    with pytest.raises(RunConflict):store.claim(run_id,token,'changed','owner')
    assert store.claim(run_id,token,'profile','owner')
    assert not store.claim(run_id,token,'profile','duplicate')
    result={'content':'Abstained','verification':{'supported':False}}
    store.finish(run_id,'owner','review_required',result)
    review=store.review(run_id,token,'acknowledge','Reviewed quotation manually')
    assert review['overrides_answer'] is False
    assert store.snapshot(run_id,token)['result']==result
    assert 'token_hash' not in store.snapshot(run_id,token)
    assert token not in (tmp_path/'runs.db').read_bytes().decode(errors='ignore')


def test_api_websocket_disconnect_restart_and_token_replay(monkeypatch):
    from app import main
    counts=[0,0,0]
    monkeypatch.setattr(main,'build_workflow',lambda:workflow(counts))
    with TestClient(main.app, client=("127.0.0.1",50000)) as client:
        created=client.post('/runs',json={'query':'question'}).json()
        run_id,token=created['request_id'],created['run_token'];auth={'Authorization':'Bearer '+token}
        assert client.get('/runs/'+run_id).status_code==401
        assert client.get('/runs/'+run_id,headers={'Authorization':'Bearer bad'}).status_code==404
        with client.websocket_connect('/ws/chat/first') as ws:
            ws.send_json({'run_id':run_id,'run_token':token})
            assert ws.receive_json()['type']=='status'
        # Socket closure detaches only delivery; the background graph remains active.
        import time
        for _ in range(100):
            if client.get('/runs/'+run_id,headers=auth).json()['status']=='completed':break
            time.sleep(.02)
        assert client.get('/runs/'+run_id,headers=auth).json()['status']=='completed'
    with TestClient(main.app, client=("127.0.0.1",50000)) as client:
        with client.websocket_connect('/ws/chat/reconnected') as ws:
            ws.send_json({'run_id':run_id,'run_token':token,'after_event_id':0})
            events=[]
            while not events or events[-1]['type']!='done':events.append(ws.receive_json())
            assert next(e for e in events if e['type']=='answer')['content']=='question answer'
        assert counts==[1,1,1]
        assert client.delete('/runs/'+run_id,headers=auth).json()=={'deleted':True}

@pytest.mark.asyncio
async def test_expired_lease_cannot_duplicate_live_worker(tmp_path):
    path=tmp_path/'runs.db';counts=[0,0,0];entered=asyncio.Event()
    async with runner(path,workflow(counts,'analysis',entered)) as a, runner(path,workflow(counts)) as b:
        run_id,token=await a.persistent.create('question')
        await a.persistent.start(run_id,token);await asyncio.wait_for(entered.wait(),5)
        with a.persistent.store.connection() as db:db.execute('UPDATE analyst_runs SET lease_until=0 WHERE id=?',(run_id,))
        await b.persistent.start(run_id,token)
        assert counts==[1,0,0] and not b.persistent.jobs
        with pytest.raises(RunConflict):await b.persistent.delete(run_id,token)
        await a.close()
        result=await asyncio.wait_for(collect(b,run_id,token),5)
        assert next(e for e in result if e['type']=='answer')['content']=='question answer'
        assert counts==[1,1,1]


def test_batch_returns_ownership_capability(monkeypatch):
    from app import main
    counts=[0,0,0];monkeypatch.setattr(main,'build_workflow',lambda:workflow(counts))
    with TestClient(main.app, client=("127.0.0.1",50000)) as client:
        result=client.post('/analyze/batch',json={'queries':['question']}).json()['results'][0]
        assert result['type']=='answer' and result['run_token']
        auth={'Authorization':'Bearer '+result['run_token']}
        assert client.get('/runs/'+result['request_id'],headers=auth).status_code==200
        assert client.delete('/runs/'+result['request_id'],headers=auth).status_code==200

@pytest.mark.asyncio
async def test_deleted_id_reuse_rejects_old_token_for_all_mutations(tmp_path):
    path=tmp_path/'runs.db'
    async with runner(path,workflow([0,0,0])) as r:
        run_id,old_token=await r.persistent.create('old','reuse')
        await r.persistent.delete(run_id,old_token)
        _,token=await r.persistent.create('new','reuse')
        store=r.persistent.store
        for call in [lambda:store.events(run_id,old_token),lambda:store.review(run_id,old_token,'reject',''),
                     lambda:store.claim(run_id,old_token,'other','owner'),lambda:store.begin_delete(run_id,old_token)]:
            with pytest.raises(RunAccessError):call()
        assert store.authorize(run_id,token)['query']=='new'
