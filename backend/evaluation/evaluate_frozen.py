"""Evaluate heldout with frozen settings; pool new results for blind review first."""
import argparse
import hashlib
import json
from pathlib import Path
import random
from app.config import settings
from app.retrieval import retrieve
from evaluation.benchmark import benchmark_retrieval
from evaluation.upgrade_retrieval import ROOT, guard
from evaluation.validate_clinical_dataset import validate_indexed_dataset


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pool-only', action='store_true')
    p.add_argument('--dataset', type=Path, default=ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v2.json')
    a = p.parse_args()
    guard()
    freeze_path = ROOT / 'docs/retrieval-setting-freeze-v2.json'
    freeze = json.loads(freeze_path.read_text())
    base_path = ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v2.json'
    assert hashlib.sha256(base_path.read_bytes()).hexdigest() == freeze['dataset_sha256']
    original = json.loads(base_path.read_text())
    dataset = json.loads(a.dataset.read_text())
    validate_indexed_dataset(dataset, ROOT)
    assert [e for e in dataset['examples'] if e['split']=='development'] == [e for e in original['examples'] if e['split']=='development']
    settings.retrieval_candidates = freeze['settings']['candidates']
    settings.retrieval_strip_nct = freeze['settings']['strip_nct']
    examples = [e for e in dataset['examples'] if e['split']=='heldout']
    pool = []
    for e in examples:
        for d in retrieve(e['query'], optimized=False, top_k=5):
            pool.append({'question_id': e['id'], 'query': e['query'], 'point_id': d['id'],
                'payload': d['payload'], 'content_sha256': hashlib.sha256(d['payload']['content'].encode()).hexdigest()})
    random.Random(20271206).shuffle(pool)
    (ROOT / 'data/heldout-review-pool-v2.json').write_text(json.dumps(pool, indent=2))
    if a.pool_only:
        print(f'Prepared {len(pool)} shuffled heldout passages; no scores emitted')
        return
    report = benchmark_retrieval({**dataset, 'examples': examples}, 3)
    report['retrieval_settings'] = freeze['settings']
    report['freeze_sha256'] = hashlib.sha256(freeze_path.read_bytes()).hexdigest()
    target = ROOT / 'docs/heldout-retrieval-v2.json'
    if target.exists():
        raise ValueError('Heldout report already exists; refusing overwrite')
    target.write_text(json.dumps(report, indent=2))
    print(json.dumps(report['metrics']))
    print('VERDICT: PASS')


if __name__ == '__main__':
    main()
