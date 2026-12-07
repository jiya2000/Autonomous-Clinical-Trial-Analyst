import asyncio
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from app import agents
from app.main import app
from app.workflows import WorkflowRunner


@pytest.fixture
def evidence(monkeypatch):
    docs = [{"id": "one", "payload": {"content": "Eligible participants are aged 18–75.", "source_id": "trial-1"}}]
    monkeypatch.setattr(agents, "retrieve", lambda query: docs)
    return docs


@pytest.mark.asyncio
async def test_events_arrive_while_analysis_is_blocked(monkeypatch, evidence):
    entered = asyncio.Event()
    release = asyncio.Event()
    prompts = []

    class LLM:
        async def ainvoke(self, messages, **kwargs):
            prompts.append(messages)
            if len(prompts) > 1:
                assert kwargs["response_format"] == {"type": "json_object"}
            if len(prompts) == 1:
                entered.set()
                await release.wait()
                return SimpleNamespace(content="Participants are 18–75 [1].")
            return SimpleNamespace(content='{"supported":true,"reason":"Evidence supports the age range."}')

    monkeypatch.setattr(agents, "get_llm", lambda: LLM())
    runner = WorkflowRunner(agents.build_workflow().compile(), 2)
    stream = runner.stream("Who is eligible?")
    received = []
    async for event in stream:
        received.append(event)
        if event.get("agent") == "AnalysisAgent" and event.get("status") == "started":
            break
    assert not any(e['type'] == 'answer' for e in received)
    # The consumer has already received analysis-start before the blocked call finishes.
    release.set()
    async for event in stream:
        received.append(event)
    assert next(e for e in received if e['type'] == 'answer')['content'] == "Participants are 18–75 [1]."
    assert "Eligible participants" in prompts[1][1].content
    assert [e['agent'] for e in received if e.get('status') == 'completed'] == [
        'RetrievalAgent', 'AnalysisAgent', 'VerificationAgent']


@pytest.mark.asyncio
@pytest.mark.parametrize('response', ['YES', '{"supported":"true","reason":"wrong type"}', '{"supported":false,"reason":"Unsupported"}'])
async def test_verifier_fails_closed(monkeypatch, evidence, response):
    class LLM:
        calls = 0
        async def ainvoke(self, messages, **kwargs):
            self.calls += 1
            return SimpleNamespace(content="Unverified clinical claim [1]." if self.calls == 1 else response)
    model = LLM()
    monkeypatch.setattr(agents, 'get_llm', lambda: model)
    result = await WorkflowRunner(agents.build_workflow().compile(), 1).run('question')
    assert result['verification']['supported'] is False
    assert 'Unverified clinical claim' not in result['content']


@pytest.mark.asyncio
async def test_empty_retrieval_does_not_call_llm(monkeypatch):
    monkeypatch.setattr(agents, 'retrieve', lambda q: [])
    monkeypatch.setattr(agents, 'get_llm', lambda: pytest.fail('Must abstain without context'))
    result = await WorkflowRunner(agents.build_workflow().compile(), 1).run('missing evidence')
    assert result['verification']['supported'] is False


@pytest.mark.asyncio
async def test_batch_overlaps_workflows_and_enforces_bound():
    release = asyncio.Event()
    reached_limit = asyncio.Event()
    active = 0
    maximum = 0

    class Graph:
        async def astream(self, state, **kwargs):
            nonlocal active, maximum
            active += 1
            maximum = max(maximum, active)
            if active == 2:
                reached_limit.set()
            await release.wait()
            active -= 1
            yield 'updates', {'VerificationAgent': {'final_answer': state['query'], 'verification': {}, 'timings_ms': {}}}

    runner = WorkflowRunner(Graph(), 2)
    task = asyncio.create_task(runner.batch(['a', 'b', 'c', 'd']))
    await asyncio.wait_for(reached_limit.wait(), timeout=5)
    assert active == maximum == 2
    release.set()
    results = await task
    assert [r['content'] for r in results] == ['a', 'b', 'c', 'd']
    assert maximum == 2


def test_websocket_streams_before_model_completion(monkeypatch, evidence):
    release = threading.Event()

    class LLM:
        async def ainvoke(self, messages, **kwargs):
            await asyncio.to_thread(release.wait, 5)
            return SimpleNamespace(content='{"supported":false,"reason":"Test abstention"}')

    monkeypatch.setattr(agents, 'get_llm', lambda: LLM())
    with TestClient(app, client=("127.0.0.1",50000)) as client:
        assert client.get('/health').json()['agents'] == 3
        assert client.post('/analyze/batch', json={'queries': ['']}).status_code == 422
        with client.websocket_connect('/ws/chat/test') as socket:
            socket.send_json({'query': 'eligibility', 'request_id': 'r1'})
            events = []
            while True:
                event = socket.receive_json()
                events.append(event)
                if event.get('agent') == 'AnalysisAgent' and event.get('status') == 'started':
                    break
            assert not release.is_set()
            assert all(e['request_id'] == 'r1' for e in events)
            release.set()
            while socket.receive_json()['type'] != 'done':
                pass
            socket.send_json([])
            assert socket.receive_json()['type'] == 'error'


@pytest.mark.asyncio
async def test_failed_query_does_not_cancel_other_batch_items():
    class Graph:
        async def astream(self, state, **kwargs):
            if state['query'] == 'bad':
                raise RuntimeError('failed')
            yield 'updates', {'VerificationAgent': {'final_answer': 'ok', 'verification': {}, 'timings_ms': {}}}
    results = await WorkflowRunner(Graph(), 2).batch(['bad', 'good'])
    assert [r['type'] for r in results] == ['error', 'answer']


@pytest.mark.asyncio
@pytest.mark.parametrize('draft', ['No source reference.', 'Invalid source [9].'])
async def test_positive_verifier_cannot_approve_invalid_citations(monkeypatch, evidence, draft):
    class LLM:
        calls = 0
        async def ainvoke(self, messages, **kwargs):
            self.calls += 1
            return SimpleNamespace(content=draft if self.calls == 1 else '{"supported":true,"reason":"Approved"}')
    model = LLM()
    monkeypatch.setattr(agents, 'get_llm', lambda: model)
    result = await WorkflowRunner(agents.build_workflow().compile(), 1).run('question')
    assert result['verification']['supported'] is False
    assert 'citations' in result['content']


@pytest.mark.asyncio
async def test_cancelling_stream_releases_capacity():
    entered = asyncio.Event()
    release = asyncio.Event()
    class Graph:
        async def astream(self, state, **kwargs):
            entered.set()
            await release.wait()
            yield 'updates', {'VerificationAgent': {'final_answer': 'ok', 'verification': {}, 'timings_ms': {}}}
    runner = WorkflowRunner(Graph(), 1)
    task = asyncio.create_task(runner.run('cancel me'))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    release.set()
    result = await asyncio.wait_for(runner.run('next question'), timeout=2)
    assert result['content'] == 'ok'


def test_pdf_citation_keeps_exact_excerpt_and_physical_page():
    from app.citations import source_for
    content='Study stops when ≥3 subjects have grade 3 or above AEs.'
    result=source_for({'id':'point','payload':{'content':content,'source_id':'hash',
        'nct_id':'NCT03624023','source_file':'../data/protocols/NCT03624023/Prot_SAP_000.pdf',
        'section_header':'Page 7'}},1)
    assert result['url']=='https://cdn.clinicaltrials.gov/large-docs/23/NCT03624023/Prot_SAP_000.pdf#page=7'
    assert result['excerpt']==content and result['physical_page']==7
    assert result['point_id']=='point'


@pytest.mark.asyncio
@pytest.mark.parametrize('draft, expected', [
    ('Eligible age 18–75 [1, 1].',True),
    ('Eligible age 18–75 [1, 9].',False),
    ('Eligible age 18–75 [1,].',False),
    ('Eligible age 18–75 [1-9] [1].',False)])
async def test_grouped_citations_check_every_source(monkeypatch,evidence,draft,expected):
    class LLM:
        calls=0
        async def ainvoke(self,messages,**kwargs):
            self.calls+=1
            return SimpleNamespace(content=draft if self.calls==1 else '{"supported":true,"reason":"Evidence supports the fact."}')
    monkeypatch.setattr(agents,'get_llm',lambda: model)
    model=LLM()
    result=await WorkflowRunner(agents.build_workflow().compile(),1).run('What ages?')
    assert result['verification']['supported'] is expected


@pytest.mark.asyncio
@pytest.mark.parametrize('analysis, expected', [
    ('{"answer":"Eligible age is 18–75.","citations":[1]}',True),
    ('{"answer":"Eligible age is 18–75.","citations":[9]}',False),
    ('{"answer":"Eligible age is 18–75.","citations":[true]}',False),
    ('{"answer":"Eligible age is 18–75.","citations":"1"}',False),
    ('malformed',False)])
async def test_structured_analysis_requires_typed_source_ids(monkeypatch,evidence,analysis,expected):
    from app.config import settings
    monkeypatch.setattr(settings,'llm_structured_analysis',True)
    class LLM:
        calls=0
        async def ainvoke(self,messages,**kwargs):
            self.calls+=1
            if self.calls==1:
                assert kwargs['response_format']['type']=='json_schema'
                assert kwargs['response_format']['json_schema']['schema']['properties']['citations']['items']['type']=='integer'
            else:
                assert kwargs['response_format']=={'type':'json_object'}
            return SimpleNamespace(content=analysis if self.calls==1 else '{"supported":true,"reason":"Supported by evidence."}')
    model=LLM();monkeypatch.setattr(agents,'get_llm',lambda:model)
    result=await WorkflowRunner(agents.build_workflow().compile(),1).run('What ages?')
    assert result['verification']['supported'] is expected
    if expected:assert '[1]' in result['content']
    else:assert model.calls==1
