from unittest.mock import AsyncMock
import pytest
from qdrant_client import QdrantClient
from app import retrieval
from app.ingestion import clinical_ingest as ingest
from app.config import settings


@pytest.fixture
def db(monkeypatch):
    client = QdrantClient(':memory:')
    def vectors(texts):
        return [[1.0] + [0.0] * 383 for text in texts]
    monkeypatch.setattr(ingest, 'embed_texts', vectors)
    monkeypatch.setattr(retrieval, 'get_client', lambda: client)
    monkeypatch.setattr(retrieval, 'embed_text', lambda text: vectors([text])[0])
    yield client
    client.close()


def test_pdf_schema_is_searchable_and_ids_do_not_collide(db):
    first = ingest.index_protocol_markdown('# Eligibility\nAdults aged 18–75', source_id='pdf-A', client=db)
    second = ingest.index_protocol_markdown('# Outcomes\nHbA1c at 12 weeks', source_id='pdf-B', client=db)
    assert set(first['point_ids']).isdisjoint(second['point_ids'])
    docs = retrieval.qdrant_search('trial', limit=5)
    assert {d['payload']['source_id'] for d in docs} == {'pdf-A', 'pdf-B'}
    assert all(d['payload']['content'] for d in docs)
    assert db.count(settings.clinical_collection).count == 2


def test_reingestion_replaces_obsolete_chunks(db):
    old = ingest.index_protocol_markdown(' '.join(['word'] * 500), source_id='same', client=db)
    assert old['chunks'] > 1
    new = ingest.index_protocol_markdown('short replacement', source_id='same', client=db)
    assert db.count(settings.clinical_collection).count == new['chunks'] == 1
    again = ingest.index_protocol_markdown('short replacement', source_id='same', client=db)
    assert again['point_ids'] == new['point_ids']
    assert db.count(settings.clinical_collection).count == 1


def test_empty_document_is_not_counted(db):
    with pytest.raises(ValueError, match='no extractable text'):
        ingest.index_protocol_markdown('', source_id='empty', client=db)
    assert db.count(settings.clinical_collection).count == 0


def test_chunks_are_bounded_and_keep_section_headers():
    chunks = ingest.chunk_markdown('# Eligibility\n' + ' '.join(f'w{i}' for i in range(500)))
    assert all(len(c['text'].split()) <= 160 for c in chunks)
    assert all(c['header'] == 'Eligibility' for c in chunks)
    assert set(' '.join(c['text'] for c in chunks).split()) == {f'w{i}' for i in range(500)}


@pytest.mark.asyncio
async def test_llamaparse_requires_explicit_key(monkeypatch, tmp_path):
    monkeypatch.delenv('LLAMA_CLOUD_API_KEY', raising=False)
    monkeypatch.setattr(settings, 'llama_cloud_api_key', None)
    import pypdf
    monkeypatch.setattr(pypdf, 'PdfReader', lambda path: type('Reader', (), {'pages': [object()]})())
    with pytest.raises(RuntimeError, match='LLAMA_CLOUD_API_KEY'):
        await ingest.parse_pdf(tmp_path / 'protocol.pdf')


def test_cached_results_are_isolated_and_invalidated(monkeypatch):
    calls = []
    def search(query, limit):
        calls.append(query)
        return [{'id': '1', 'score': .9, 'payload': {'content': 'evidence'}}]
    monkeypatch.setattr(retrieval, 'qdrant_search', search)
    monkeypatch.setattr(retrieval, 'get_reranker', lambda: type('Rank', (), {'predict': lambda self, pairs: [1.]})())
    retrieval.invalidate_cache()
    result = retrieval.retrieve('q')
    result[0]['payload']['content'] = 'modified'
    assert retrieval.retrieve('q')[0]['payload']['content'] == 'evidence'
    assert len(calls) == 1
    retrieval.invalidate_cache()
    retrieval.retrieve('q')
    assert len(calls) == 2
    retrieval.retrieve('q', optimized=False)
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_corpus_counts_only_distinct_successful_files(monkeypatch, db, tmp_path):
    from app.ingestion import corpus
    directory = tmp_path / 'pdfs'
    directory.mkdir()
    (directory / 'a.pdf').write_bytes(b'first unique PDF')
    (directory / 'duplicate.pdf').write_bytes(b'first unique PDF')
    (directory / 'bad.pdf').write_bytes(b'broken PDF')
    monkeypatch.setattr(corpus, 'get_client', lambda: db)
    monkeypatch.setattr(corpus, 'ensure_collection', lambda: retrieval.ensure_collection(db))
    async def parse(path, parser):
        if path.name == 'bad.pdf':
            raise ValueError('Cannot parse PDF')
        return '# Eligibility\nAdults over 18.', 7
    monkeypatch.setattr(corpus, 'parse_pdf', parse)
    real_index = ingest.index_protocol_markdown
    monkeypatch.setattr(corpus, 'index_protocol_markdown', lambda *a, **kw: real_index(*a, client=db, **kw))
    manifest = tmp_path / 'report.json'
    report = await corpus.ingest_corpus(directory, manifest, 'pypdf', 2)
    assert report['distinct_documents_indexed'] == 1
    assert report['physical_pdf_pages'] == 7
    assert report['failed'] == 1
    assert report['targets']['150_documents'] is False
    # A second run resumes existing vectors without double-counting pages.
    again = await corpus.ingest_corpus(directory, manifest, 'pypdf', 2)
    assert again['distinct_documents_indexed'] == 1
    assert db.count(settings.clinical_collection).count == 1


@pytest.mark.asyncio
async def test_llamaparse_output_uses_shared_index_schema(monkeypatch, db, tmp_path):
    import sys
    import pypdf
    from types import SimpleNamespace
    monkeypatch.setenv('LLAMA_CLOUD_API_KEY', 'test-key-not-real')
    monkeypatch.setattr(settings, 'llama_cloud_page_budget', 20)
    monkeypatch.setattr(settings, 'llama_cloud_budget_ledger', tmp_path / 'budget.sqlite3')
    monkeypatch.setattr(pypdf, 'PdfReader', lambda path: SimpleNamespace(pages=[object(), object()]))
    calls = []
    class Parser:
        def __init__(self, **kwargs):
            assert kwargs['result_type'] == 'markdown'
            assert kwargs['api_key'] == 'test-key-not-real'
        async def aload_data(self, path):
            calls.append(path)
            return [SimpleNamespace(text='# Eligibility\nAdults aged 18–75.')]
    monkeypatch.setitem(sys.modules, 'llama_parse', SimpleNamespace(LlamaParse=Parser))
    path = tmp_path / 'protocol.pdf'
    path.write_bytes(b'test fixture, PdfReader is stubbed')
    text, pages = await ingest.parse_pdf(path, 'llamaparse')
    result = ingest.index_protocol_markdown(text, source_id='llama-test', client=db, metadata={'parser': 'llamaparse'})
    assert pages == 2 and calls == [str(path)]
    docs = retrieval.qdrant_search('eligibility')
    assert docs[0]['payload']['parser'] == 'llamaparse'
    assert 'Adults aged' in docs[0]['payload']['content']


def test_explicit_trial_query_cannot_retrieve_other_trials(db):
    ingest.index_protocol_markdown('Eligibility: adults', 'NCT00000001', source_id='one', client=db)
    ingest.index_protocol_markdown('Eligibility: adolescents', 'NCT00000002', source_id='two', client=db)
    docs = retrieval.qdrant_search('Who is eligible in nct00000001?', limit=5)
    assert len(docs) == 1
    assert docs[0]['payload']['nct_id'] == 'NCT00000001'
    assert retrieval.qdrant_search('NCT99999999 eligibility') == []


def test_cold_client_initialization_is_singleton_across_threads(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace
    import threading
    entered, release = threading.Event(), threading.Event()
    clients = []
    def factory(**kwargs):
        client = SimpleNamespace(close=lambda: None)
        clients.append(client)
        entered.set()
        assert release.wait(5)
        return client
    retrieval._get_client.cache_clear()
    monkeypatch.setattr(retrieval, 'QdrantClient', factory)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(retrieval.get_client)
        assert entered.wait(5)
        second = pool.submit(retrieval.get_client)
        release.set()
        assert first.result() is second.result()
    assert len(clients) == 1
    retrieval._get_client.cache_clear()


@pytest.mark.asyncio
async def test_hybrid_caps_cloud_and_reuses_local_vectors(monkeypatch, db, tmp_path):
    import sys
    import pypdf
    from types import SimpleNamespace
    from app.ingestion import corpus
    directory = tmp_path / 'pdfs'
    directory.mkdir()
    for name in ['a.pdf', 'b.pdf']:
        (directory / name).write_bytes(name.encode())
    monkeypatch.setenv('LLAMA_CLOUD_API_KEY', 'not-a-real-key')
    monkeypatch.setattr(settings, 'llama_cloud_page_budget', 3)
    monkeypatch.setattr(settings, 'llama_cloud_budget_ledger', tmp_path / 'budget.sqlite3')
    monkeypatch.setattr(pypdf, 'PdfReader', lambda path: SimpleNamespace(pages=[
        SimpleNamespace(extract_text=lambda: 'Local protocol eligibility') for _ in range(2)]))
    calls = []
    class Parser:
        def __init__(self, **kwargs):
            assert kwargs['max_pages'] == 2
            assert kwargs['parse_mode'] == 'parse_page_with_llm'
        async def aload_data(self, path):
            calls.append(path)
            return [SimpleNamespace(text='# Eligibility\nCloud parsed protocol')]
    monkeypatch.setitem(sys.modules, 'llama_parse', SimpleNamespace(LlamaParse=Parser))
    monkeypatch.setattr(corpus, 'get_client', lambda: db)
    monkeypatch.setattr(corpus, 'ensure_collection', lambda: retrieval.ensure_collection(db))
    real_index = ingest.index_protocol_markdown
    monkeypatch.setattr(corpus, 'index_protocol_markdown', lambda *a, **kw: real_index(*a, client=db, **kw))
    manifest = tmp_path / 'manifest.json'
    first = await corpus.ingest_corpus(directory, manifest, 'hybrid', 2)
    assert first['parser_documents'] == {'llamaparse': 1, 'pypdf': 1}
    assert first['cloud_budget']['reserved_pages'] == 2
    assert first['distinct_documents_indexed'] == 2
    assert len(calls) == 1
    again = await corpus.ingest_corpus(directory, manifest, 'hybrid', 2)
    assert len(calls) == 1
    assert again['chunks'] == first['chunks']
    assert again['cloud_budget']['reserved_pages'] == 2


@pytest.mark.asyncio
async def test_zero_budget_blocks_before_cloud_client_is_created(monkeypatch, tmp_path):
    import sys
    import pypdf
    from types import SimpleNamespace
    from app.ingestion.cloud_budget import CloudBudgetExceeded
    monkeypatch.setenv('LLAMA_CLOUD_API_KEY', 'test-key-not-real')
    monkeypatch.setattr(settings, 'llama_cloud_page_budget', 0)
    monkeypatch.setattr(settings, 'llama_cloud_budget_ledger', tmp_path / 'budget.sqlite3')
    monkeypatch.setattr(pypdf, 'PdfReader', lambda path: SimpleNamespace(pages=[object()]))
    monkeypatch.setitem(sys.modules, 'llama_parse', SimpleNamespace(
        LlamaParse=lambda **kwargs: pytest.fail('Cloud client must not be created')))
    path = tmp_path / 'sample.pdf'
    path.write_bytes(b'fixture with stubbed reader')
    with pytest.raises(CloudBudgetExceeded):
        await ingest.parse_pdf(path, 'llamaparse')


def test_nct_removal_preserves_filter_and_reranker_query(monkeypatch, db):
    ingest.index_protocol_markdown('Adults', 'NCT00000001', source_id='one', client=db)
    ingest.index_protocol_markdown('Adolescents', 'NCT00000002', source_id='two', client=db)
    embedded, ranked = [], []
    monkeypatch.setattr(settings, 'retrieval_strip_nct', True)
    monkeypatch.setattr(retrieval, 'embed_text', lambda q: embedded.append(q) or [1.] + [0.] * 383)
    class Rank:
        def predict(self, pairs):
            ranked.extend(pairs)
            return [1.] * len(pairs)
    monkeypatch.setattr(retrieval, 'get_reranker', lambda: Rank())
    docs = retrieval.retrieve('Eligibility in nct00000001?', optimized=False)
    assert len(docs) == 1 and docs[0]['payload']['nct_id'] == 'NCT00000001'
    assert embedded == ['Eligibility in ?']
    assert ranked[0][0] == embedded[0]
    assert retrieval.semantic_query('NCT00000001') == 'NCT00000001'


def test_query_mode_is_in_cache_key(monkeypatch):
    calls = []
    monkeypatch.setattr(retrieval, 'qdrant_search', lambda q, limit: calls.append(q) or [])
    retrieval.invalidate_cache()
    monkeypatch.setattr(settings, 'retrieval_strip_nct', False)
    retrieval.retrieve('NCT00000001 age')
    monkeypatch.setattr(settings, 'retrieval_strip_nct', True)
    retrieval.retrieve('NCT00000001 age')
    assert len(calls) == 2


def test_reingestion_removes_old_version_ids_for_canonical_source(db):
    old=ingest.index_protocol_markdown('Old locally repaired source','NCT00000001',source_id='pdf:v2',client=db)
    db.set_payload(settings.clinical_collection,{'source_id':'pdf'},points=old['point_ids'])
    replacement=ingest.index_protocol_markdown('New complete source','NCT00000001',source_id='pdf',client=db)
    assert db.count(settings.clinical_collection).count==1
    assert db.retrieve(settings.clinical_collection,old['point_ids'])==[]
    assert len(db.retrieve(settings.clinical_collection,replacement['point_ids']))==1
