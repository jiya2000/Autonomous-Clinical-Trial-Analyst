"""Local source repair and development-only pooling. Never scores unjudged results."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import random
import shutil
import time
import portalocker
from qdrant_client import models
from app.config import settings
from app.ingestion.clinical_ingest import index_protocol_markdown, parse_pdf
from app.retrieval import get_client, retrieve

ROOT = Path(__file__).resolve().parents[2]
SOURCE = '636966e7c83067863d208f7fe4fa1c677c85e5726fa375a2fbbf849235a0319f'
VERSION = 'local-source-repair-v2'
TARGET = ROOT / 'data/qdrant-repaired-v2'


def prepare():
    if TARGET.exists():
        raise ValueError('Experimental index exists; refusing overwrite')
    baseline = ROOT / 'data/qdrant'
    with portalocker.Lock(str(baseline / '.lock'), mode='a+b', timeout=0):
        shutil.copytree(baseline, TARGET, ignore=shutil.ignore_patterns('.lock'))


def guard():
    if Path(settings.qdrant_path or '').resolve() != TARGET:
        raise ValueError('Requires isolated v2 index')
    if settings.llama_cloud_page_budget != 0:
        raise ValueError('Cloud budget must remain zero')


def repair():
    guard()
    pdf = ROOT / 'data/protocols/NCT01729156/Prot_000.pdf'
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == SOURCE
    client = get_client()
    filt = models.Filter(must=[models.FieldCondition(key='source_id', match=models.MatchValue(value=SOURCE))])
    old, _ = client.scroll(settings.clinical_collection, scroll_filter=filt, limit=1000, with_payload=True)
    audit = ROOT / 'data/source-quarantine-v2.json'
    if audit.exists():
        raise ValueError('Quarantine exists; refusing overwrite')
    audit.write_text(json.dumps([{'id': str(p.id), 'payload': p.payload} for p in old], indent=2))
    text, pages = asyncio.run(parse_pdf(pdf, 'pypdf'))
    (ROOT / 'data/local-source-v2.md').write_text(text)
    result = index_protocol_markdown(text, 'NCT01729156', source_id=SOURCE + ':' + VERSION,
        metadata={'source_file': str(pdf), 'parser': 'pypdf', 'page_count': pages,
                  'original_pdf_sha256': SOURCE, 'corpus_version': VERSION, 'evidence_type': 'local_pdf_text'})
    client.set_payload(settings.clinical_collection, payload={'source_id': SOURCE}, points=result['point_ids'])
    client.delete(settings.clinical_collection, points_selector=models.PointIdsList(points=[p.id for p in old]), wait=True)
    report = {'corpus_version': VERSION, 'index_path': settings.qdrant_path,
        'baseline_preserved': True, 'original_pdf_sha256': SOURCE, 'physical_pages': pages,
        'removed_cloud_chunks': len(old), 'local_chunks': result['chunks'],
        'quarantine_path': str(audit.relative_to(ROOT)),
        'quarantine_sha256': hashlib.sha256(audit.read_bytes()).hexdigest(),
        'raw_cloud_cache_preserved': True, 'cloud_requests': 0,
        'annotation_status': 'v1 labels for replaced source invalid; blind review required',
        'limitations': ['Local extraction lacks OCR and may retain layout noise.', 'Other cloud sources not yet audited.']}
    (ROOT / 'docs/source-repair-v2.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


def collect():
    guard()
    dataset = json.loads((ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v1.json').read_text())
    examples = [e for e in dataset['examples'] if e['split'] == 'development']
    runs, pool = [], {}
    for candidates in [20, 60]:
        for strip in [False, True]:
            settings.retrieval_candidates = candidates
            settings.retrieval_strip_nct = strip
            rows = []
            for e in examples:
                start = time.perf_counter()
                docs = retrieve(e['query'], optimized=False, top_k=5)
                rows.append({'id': e['id'], 'returned_ids': [d['id'] for d in docs],
                             'elapsed_ms': (time.perf_counter()-start)*1000})
                for d in docs:
                    pool[e['id'], d['id']] = {'question_id': e['id'], 'query': e['query'],
                        'point_id': d['id'], 'payload': d['payload'],
                        'content_sha256': hashlib.sha256(d['payload']['content'].encode()).hexdigest()}
            runs.append({'candidates': candidates, 'strip_nct': strip, 'rows': rows})
            print(f'Collected candidates={candidates}, strip_nct={strip}', flush=True)
    shuffled = list(pool.values())
    random.Random(20271205).shuffle(shuffled)
    (ROOT / 'data/development-review-pool-v2.json').write_text(json.dumps(shuffled, indent=2))
    (ROOT / 'data/development-rankings-v2.json').write_text(json.dumps(runs, indent=2))
    print(json.dumps({'development_questions': len(examples), 'unique_question_passages': len(shuffled),
        'configurations': len(runs), 'heldout_evaluated': False, 'scored': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'repair', 'collect'])
    args = parser.parse_args()
    {'prepare': prepare, 'repair': repair, 'collect': collect}[args.action]()
