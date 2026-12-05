"""Compare predefined development grid and freeze settings before heldout."""
import hashlib
import json
from app.config import settings
from evaluation.benchmark import benchmark_retrieval
from evaluation.upgrade_retrieval import guard, ROOT
from evaluation.validate_clinical_dataset import validate_indexed_dataset


def main():
    guard()
    if (ROOT / 'docs/retrieval-setting-freeze-v2.json').exists():
        raise ValueError('Settings already frozen; use evaluation.evaluate_frozen, without retuning')
    path = ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v2.json'
    dataset = json.loads(path.read_text())
    validation = validate_indexed_dataset(dataset, ROOT)
    (ROOT / 'docs/clinical-dataset-validation-v2.json').write_text(json.dumps(validation, indent=2))
    dev = {**dataset, 'examples': [e for e in dataset['examples'] if e['split'] == 'development']}
    reports = []
    for candidates in [20, 60]:
        for strip in [False, True]:
            settings.retrieval_candidates = candidates
            settings.retrieval_strip_nct = strip
            report = benchmark_retrieval(dev, 3)
            report['retrieval_settings'] = {'candidates': candidates, 'strip_nct': strip}
            reports.append(report)
            (ROOT / f'docs/development-{candidates}-strip-{str(strip).lower()}-v2.json').write_text(json.dumps(report, indent=2))
    def order(r):
        m = r['metrics']
        return (-m['mean_precision_at_k'], -m['hit_rate_at_1'], -m['mean_strict_precision_at_k'],
                -m['mean_reciprocal_rank_at_k'], r['latency_ms']['uncached_p50'])
    selected = min(reports, key=order)
    freeze = {'status': 'frozen-before-heldout', 'dataset_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'selection_rule': 'docs/development-selection-rule-v2.json', 'settings': selected['retrieval_settings'],
        'development_metrics': selected['metrics'], 'production_defaults_changed': False,
        'comparisons': [{'settings': r['retrieval_settings'], 'metrics': r['metrics'], 'latency_ms': r['latency_ms']} for r in reports]}
    (ROOT / 'docs/retrieval-setting-freeze-v2.json').write_text(json.dumps(freeze, indent=2))
    print(json.dumps(freeze, indent=2), flush=True)
    print('Use evaluation.evaluate_frozen --pool-only before heldout scoring')
    print('VERDICT: PASS')


if __name__ == '__main__':
    main()
