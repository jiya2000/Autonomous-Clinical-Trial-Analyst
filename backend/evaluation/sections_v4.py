"""Isolated section-chunking experiment; only development questions are retrieved."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import random
import shutil
import portalocker
from pypdf import PdfReader
from qdrant_client import QdrantClient, models
from app.config import settings
from app.ingestion.clinical_ingest import index_protocol_markdown, parse_pdf
from app.retrieval import get_client, retrieve
from evaluation.benchmark import benchmark_retrieval
from evaluation.build_clinical_dataset import normalize
from evaluation.development_v3 import configure
from evaluation.validate_clinical_dataset import validate_indexed_dataset

ROOT=Path(__file__).resolve().parents[2]
REVISION='v4'
TARGET=ROOT/'data/qdrant-v4-sections'
BASELINE=ROOT/'data/qdrant-v3'


def save(path, data):
    path=ROOT/path
    if path.exists():raise ValueError(f'Refusing to overwrite {path.name}')
    path.write_text(json.dumps(data,indent=2))


def guard(expected=None):
    expected=expected or TARGET
    if Path(settings.qdrant_path or '').resolve()!=expected or settings.llama_cloud_page_budget:
        raise ValueError('Requires the declared isolated index and disabled cloud uploads')


def development():
    dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-development.json').read_text())
    assert all(e['split']=='development' for e in dataset['examples'])
    return dataset


def prepare():
    guard()
    if TARGET.exists():raise ValueError('v4 index already exists')
    with portalocker.Lock(str(BASELINE/'.lock'),mode='a+b',timeout=0):
        shutil.copytree(BASELINE,TARGET,ignore=shutil.ignore_patterns('.lock'))
    dataset=development();trials={e['nct_id'] for e in dataset['examples'] if e['expected_answerable']}
    manifest=json.loads((ROOT/'docs/source-corpus.json').read_text())['sources']
    sources=[]
    for meta in manifest:
        if meta['nct_id'] not in trials:continue
        path=ROOT/'data/protocols'/meta['relative_path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['sha256']
        old,_=get_client().scroll(settings.clinical_collection,scroll_filter=models.Filter(must=[
            models.FieldCondition(key='source_id',match=models.MatchValue(value=meta['sha256']))]),limit=10000)
        text,pages=asyncio.run(parse_pdf(path,'pypdf'))
        result=index_protocol_markdown(text,meta['nct_id'],source_id=meta['sha256'],chunking_strategy='sections-'+REVISION,
            metadata={'parser':'pypdf','source_url':meta['url'],'source_file':str(path),'page_count':pages,
                      'original_pdf_sha256':meta['sha256'],'evidence_type':'local_pdf_text','corpus_version':REVISION+'-development-sections'})
        sources.append({**result,'original_chunks':len(old),'physical_pages':pages,'path':str(path.relative_to(ROOT))})
        print(f"Reindexed {meta['nct_id']}: {len(old)} -> {result['chunks']} chunks",flush=True)
    assert len(sources)==4
    save(f'docs/section-ingestion-{REVISION}.json',{'sources':sources,'points':get_client().count(settings.clinical_collection).count,
        'scope':'Copied v3 index; only the four development PDFs re-chunked. Remaining documents unchanged.',
        'cloud_uploads':0,'policy':'docs/upgrade-policy-v4.json'})


def pool():
    guard();dataset=development();pool={};rankings=[]
    for example in dataset['examples']:
        docs=retrieve(example['query'],optimized=False,top_k=5)
        rankings.append({'id':example['id'],'returned_ids':[d['id'] for d in docs]})
        for doc in docs:
            pool[example['id'],doc['id']]={'question_id':example['id'],'query':example['query'],
                'point_id':doc['id'],'payload':doc['payload'],'content_sha256':hashlib.sha256(doc['payload']['content'].encode()).hexdigest()}
        if not example['expected_answerable']:continue
        points,_=get_client().scroll(settings.clinical_collection,scroll_filter=models.Filter(must=[
            models.FieldCondition(key='nct_id',match=models.MatchValue(value=example['nct_id']))]),limit=10000)
        for point in points:
            if any(normalize(e['quote']).casefold() in normalize(point.payload['content']).casefold() for e in example['reference_evidence']):
                pool[example['id'],str(point.id)]={'question_id':example['id'],'query':example['query'],
                    'point_id':str(point.id),'payload':point.payload,'content_sha256':hashlib.sha256(point.payload['content'].encode()).hexdigest()}
    shuffled=list(pool.values());random.Random(20291205).shuffle(shuffled)
    save(f'data/section-review-pool-{REVISION}.json',shuffled);save(f'data/section-rankings-{REVISION}.json',rankings)
    print(f'Prepared {len(shuffled)} shuffled question/passage pairs, ranks and scores hidden; heldout not retrieved')


def score(baseline=False):
    guard(BASELINE if baseline else TARGET)
    path=ROOT/'backend/evaluation/datasets'/('clinical-trial-passages-v3-development.json' if baseline else f'clinical-trial-passages-{REVISION}-development.json')
    dataset=json.loads(path.read_text());assert all(e['split']=='development' for e in dataset['examples'])
    validation=validate_indexed_dataset(dataset,ROOT)
    report=benchmark_retrieval(dataset,3)
    answerable=[e for e in report['per_query'] if e['expected_answerable']]
    report['metrics']['strict_hit_rate_at_1']=sum(bool(e['returned']) and e['returned'][0]['relevance_grade']==2 for e in answerable)/len(answerable)
    report['experiment']={'index_path':settings.qdrant_path,'chunking':'fixed-v3' if baseline else 'sections-'+REVISION,
        'settings':json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text())['settings'],
        'device':settings.inference_device,'dataset_validation':validation,'heldout_retrieved':False}
    save('docs/development-baseline-v4.json' if baseline else f'docs/development-sections-{REVISION}.json',report)
    print(json.dumps(report['metrics'],indent=2));print('VERDICT: PASS')


def validate():
    guard()
    ingestion=json.loads((ROOT/f'docs/section-ingestion-{REVISION}.json').read_text());client=get_client();spans=0
    for source in ingestion['sources']:
        path=ROOT/source['path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==source['source_id']
        pages=[normalize(p.extract_text() or '') for p in PdfReader(path).pages]
        points=client.retrieve(settings.clinical_collection,source['point_ids'])
        assert len(points)==source['chunks']
        for point in points:
            assert point.payload['source_id']==source['source_id'] and point.payload['chunking_strategy']=='sections-'+REVISION
            for span in point.payload['source_spans']:
                assert normalize(span['text']) in pages[span['physical_page']-1],point.id
                spans+=1
    # Read-only fidelity checks for the 146 documents outside this experiment.
    development_sources={source['source_id'] for source in ingestion['sources']}
    def unaffected(db):
        rows={};offset=None
        while True:
            batch,offset=db.scroll(settings.clinical_collection,limit=512,offset=offset,with_payload=True,with_vectors=False)
            for point in batch:
                if point.payload['source_id'] not in development_sources:
                    rows[str(point.id)]=hashlib.sha256(json.dumps(point.payload,sort_keys=True).encode()).hexdigest()
            if offset is None:break
        return rows
    baseline_client=QdrantClient(path=str(BASELINE))
    try:before=unaffected(baseline_client)
    finally:baseline_client.close()
    after=unaffected(client);assert before==after, 'Untouched document payloads changed'
    references_retained=0
    for example in development()['examples']:
        for evidence in example['reference_evidence']:
            points,_=client.scroll(settings.clinical_collection,scroll_filter=models.Filter(must=[
                models.FieldCondition(key='source_id',match=models.MatchValue(value=evidence['source_id']))]),limit=10000)
            assert any(normalize(evidence['quote']).casefold() in normalize(point.payload['content']).casefold()
                for point in points if point.payload['physical_page']==evidence['physical_page']), example['id']
            references_retained+=1
    original=json.loads((ROOT/'data/pre-v4-preservation.json').read_text())
    if REVISION=='v4b':original.update(json.loads((ROOT/'data/pre-v4b-preservation.json').read_text()))
    immutable=[name for name in original if name.startswith('data/') or name.startswith('docs/') and not name.endswith('upgrade-policy-v4.json')
               or name.startswith('backend/evaluation/datasets/')]
    for name in immutable:
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==original[name],f'Previous artifact changed: {name}'
    baseline=json.loads((ROOT/'docs/development-baseline-v4.json').read_text())
    candidate=json.loads((ROOT/f'docs/development-sections-{REVISION}.json').read_text())
    dataset=json.loads((ROOT/f'backend/evaluation/datasets/clinical-trial-passages-{REVISION}-development.json').read_text())
    assert candidate['dataset_sha256']==hashlib.sha256(json.dumps(dataset,sort_keys=True).encode()).hexdigest()
    assert candidate['experiment']['settings']==baseline['experiment']['settings']
    assert candidate['experiment']['device']==baseline['experiment']['device']=='cpu'
    assert candidate['rounds']==baseline['rounds']==3 and candidate['k']==baseline['k']==5
    assert [(r['id'],r['query']) for r in candidate['per_query']]==[(r['id'],r['query']) for r in baseline['per_query']]
    result={'status':'PASS','baseline_artifacts_unchanged':len(immutable),'original_pdf_spans_verified':spans,
        'development_documents_rechunked':4,'untouched_points_verified':len(after),'reference_spans_retained':references_retained,'cloud_uploads':0,'cloud_upload_budget':0,
        'baseline_metrics':baseline['metrics'],'section_metrics':candidate['metrics'],
        'baseline_latency_ms':baseline['latency_ms'],'section_latency_ms':candidate['latency_ms'],
        'production_profile_changed':False,'heldout_retrieved':False,
        'limitations':['AI relevance judgments are not independent human/clinician validation.',
            'Different chunk granularity changes the supply of relevant passages; P@5 denominator remains five.',
            'Page boundaries remain hard boundaries; continuation headings retain their original-page provenance.',
            'v3 speed measurements do not automatically apply to section chunks.']}
    save(f'docs/verification-{REVISION}.json',result);print(json.dumps(result,indent=2));print('VERDICT: PASS')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--revision',choices=['v4','v4b'],default='v4');p.add_argument('action',choices=['prepare','pool','baseline','score','validate']);a=p.parse_args()
    REVISION=a.revision;TARGET=ROOT/('data/qdrant-'+REVISION+'-sections')
    configure(json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text())['settings'])
    {'prepare':prepare,'pool':pool,'baseline':lambda:score(True),'score':score,'validate':validate}[a.action]()
