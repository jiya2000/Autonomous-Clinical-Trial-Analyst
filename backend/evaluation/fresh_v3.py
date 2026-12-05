"""Pool or score fresh questions with the frozen v3 retriever; never tune here."""
import argparse
import hashlib
import json
from pathlib import Path
import random
from app.config import settings
from app.retrieval import retrieve
from evaluation.development_v3 import configure, ROOT
from evaluation.benchmark import benchmark_retrieval


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['pool','score']);a=p.parse_args()
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Require isolated v3 index and disabled cloud uploads')
    frozen_path=ROOT/'backend/evaluation/datasets/clinical-questions-fresh-v3.json'
    design=json.loads((ROOT/'docs/fresh-evaluation-design-v3.json').read_text())
    assert hashlib.sha256(frozen_path.read_bytes()).hexdigest()==design['frozen_questions_sha256']
    freeze=json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text());configure(freeze['settings'])
    questions=json.loads(frozen_path.read_text())
    if a.action=='pool':
        pool=[]
        for e in questions:
            for d in retrieve(e['query'],optimized=False,top_k=5):
                pool.append({'question_id':e['id'],'query':e['query'],'point_id':d['id'],
                    'payload':d['payload'],'content_sha256':hashlib.sha256(d['payload']['content'].encode()).hexdigest()})
        random.Random(20281206).shuffle(pool)
        path=ROOT/'data/fresh-review-pool-v3.json'
        if path.exists():raise ValueError('Fresh review pool exists; refusing overwrite')
        path.write_text(json.dumps(pool,indent=2));print(f'{len(pool)} shuffled passages, no scores emitted')
    else:
        path=ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-fresh.json'
        dataset=json.loads(path.read_text());by_id={e['id']:e for e in dataset['examples']}
        for e in questions:assert {k:by_id[e['id']][k] for k in e}==e
        report=benchmark_retrieval(dataset,3);report['retrieval_settings']=freeze['settings']
        report['settings_freeze_sha256']=hashlib.sha256((ROOT/'docs/retrieval-freeze-v3.json').read_bytes()).hexdigest()
        target=ROOT/'docs/fresh-retrieval-v3.json'
        if target.exists():raise ValueError('Refusing to overwrite fresh evaluation')
        target.write_text(json.dumps(report,indent=2));print(json.dumps(report['metrics']));print('VERDICT: PASS')


if __name__=='__main__':main()
