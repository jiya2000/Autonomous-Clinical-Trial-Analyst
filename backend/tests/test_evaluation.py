from evaluation.benchmark import precision_at_k


def test_precision_counts_missing_slots_as_misses():
    docs = [{'payload': {'source_id': 'relevant'}}]
    assert precision_at_k(docs, {'relevant'}, 5) == .2
    assert precision_at_k([], {'relevant'}, 5) == 0
    assert precision_at_k(docs, {'other'}, 1) == 0


import pytest
from types import SimpleNamespace
from evaluation import benchmark


@pytest.mark.asyncio
@pytest.mark.parametrize('verdict, error', [
    ({'supported': False, 'response_valid': False}, 'Malformed verifier'),
    ({'supported': False, 'response_valid': True}, 'No verified answers')])
async def test_benchmark_rejects_broken_or_unproductive_runs(monkeypatch, verdict, error):
    class Runner:
        def __init__(self, *args):
            pass
        async def run(self, query):
            return {'type': 'answer'}
        async def batch(self, queries, **kwargs):
            return [{'type': 'answer', 'verification': verdict}]
    monkeypatch.setattr(benchmark, 'WorkflowRunner', Runner)
    monkeypatch.setattr(benchmark, 'build_workflow', lambda: SimpleNamespace(compile=lambda: None))
    monkeypatch.setattr(benchmark, 'retrieve', lambda query: [])
    with pytest.raises(RuntimeError, match=error):
        await benchmark.benchmark_workflows(['query'], 1)


def test_clinical_chunk_labels_do_not_mark_all_chunks_of_a_source_relevant():
    results = [{'id': 'eligibility', 'payload': {'source_id': 'trial'}},
               {'id': 'unrelated-budget', 'payload': {'source_id': 'trial'}}]
    assert precision_at_k(results, {'eligibility'}, 2, unit='chunk') == .5
    assert precision_at_k(results, {'trial'}, 2, unit='source') == 1


import copy
import hashlib
from evaluation.judgments import validate_clinical_dataset, check_returned_judgments, summarize_rankings


@pytest.fixture
def clinical_dataset():
    text = 'Adults aged 50 to 70 are eligible.'
    return {'relevance_unit': 'chunk', 'examples': [{
        'id': 'one', 'nct_id': 'NCT00000001', 'query': 'What age range?', 'split': 'development',
        'expected_answerable': True, 'relevant_point_ids': ['p1'], 'judged_point_ids': ['p1'],
        'reference_evidence': [{'quote': '50 to 70', 'physical_page': 1, 'source_id': 'pdf1'}],
        'judgments': [{'point_id': 'p1', 'grade': 2, 'rationale': 'Explicit age range',
                      'content_sha256': hashlib.sha256(text.encode()).hexdigest()}]}]}


def test_evaluation_rejects_unjudged_or_changed_results(clinical_dataset):
    example = clinical_dataset['examples'][0]
    doc = {'id': 'p1', 'payload': {'nct_id': 'NCT00000001', 'content': 'Adults aged 50 to 70 are eligible.'}}
    check_returned_judgments(example, [doc])
    with pytest.raises(ValueError, match='Unjudged'):
        check_returned_judgments(example, [{**doc, 'id': 'unseen'}])
    with pytest.raises(ValueError, match='Passage changed'):
        check_returned_judgments(example, [{**doc, 'payload': {**doc['payload'], 'content': 'Changed eligibility'}}])


def test_trial_splits_cannot_leak(clinical_dataset):
    validate_clinical_dataset(clinical_dataset)
    other = copy.deepcopy(clinical_dataset['examples'][0])
    other.update(id='two', query='Another question', split='heldout')
    clinical_dataset['examples'].append(other)
    with pytest.raises(ValueError, match='both development and heldout'):
        validate_clinical_dataset(clinical_dataset)


def test_reference_evidence_and_grades_are_required(clinical_dataset):
    clinical_dataset['examples'][0]['reference_evidence'] = []
    with pytest.raises(ValueError, match='original-PDF evidence'):
        validate_clinical_dataset(clinical_dataset)


def test_negative_controls_do_not_inflate_answerable_precision():
    answerable = {'expected_answerable': True, 'precision_at_k': .2, 'hit_at_1': False,
        'hit_at_k': True, 'reciprocal_rank_at_k': .5, 'strict_precision_at_k': .2, 'no_evidence_returned': False}
    negative = {'expected_answerable': False, 'precision_at_k': None, 'no_evidence_returned': True}
    summary = summarize_rankings([answerable, negative])
    assert summary['mean_precision_at_k'] == .2
    assert summary['mean_reciprocal_rank_at_k'] == .5
    assert summary['missing_trial_no_evidence_rate'] == 1


@pytest.mark.parametrize('version', ['v1', 'v2', 'v2-heldout-pooled'])
def test_shipped_clinical_dataset_is_consistent_and_frozen(version):
    import json
    from pathlib import Path
    directory = Path(__file__).resolve().parents[1] / 'evaluation/datasets'
    dataset = json.loads((directory / f'clinical-trial-passages-{version}.json').read_text())
    validate_clinical_dataset(dataset)
    frozen_path = directory / 'clinical-questions-frozen.json'
    assert hashlib.sha256(frozen_path.read_bytes()).hexdigest() == dataset['frozen_questions_sha256']
    by_id = {e['id']: e for e in dataset['examples']}
    for question in json.loads(frozen_path.read_text()):
        assert {k: by_id[question['id']][k] for k in question} == question
    assert dataset['annotation']['reviewer_type'] == 'AI'
    assert dataset['annotation']['clinician_validated'] is False


def test_repair_guard_refuses_baseline_and_enabled_cloud(monkeypatch, tmp_path):
    from evaluation import upgrade_retrieval as upgrade
    monkeypatch.setattr(upgrade.settings, 'qdrant_path', str(tmp_path / 'baseline'))
    with pytest.raises(ValueError, match='isolated v2'):
        upgrade.guard()
    monkeypatch.setattr(upgrade.settings, 'qdrant_path', str(upgrade.TARGET))
    monkeypatch.setattr(upgrade.settings, 'llama_cloud_page_budget', 1)
    with pytest.raises(ValueError, match='zero'):
        upgrade.guard()


def test_frozen_settings_cannot_be_retuned(monkeypatch, tmp_path):
    from evaluation import compare_retrieval as compare
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs/retrieval-setting-freeze-v2.json').write_text('{}')
    monkeypatch.setattr(compare, 'ROOT', tmp_path)
    monkeypatch.setattr(compare, 'guard', lambda: None)
    monkeypatch.setattr(compare, 'benchmark_retrieval', lambda *args: pytest.fail('Must not retune'))
    with pytest.raises(ValueError, match='already frozen'):
        compare.main()


def test_fresh_v3_labels_preserve_questions_and_distinct_trials():
    import json
    from pathlib import Path
    directory=Path(__file__).resolve().parents[1]/'evaluation/datasets'
    fresh=json.loads((directory/'clinical-trial-passages-v3-fresh.json').read_text())
    validate_clinical_dataset(fresh)
    frozen=directory/'clinical-questions-fresh-v3.json'
    assert hashlib.sha256(frozen.read_bytes()).hexdigest()==fresh['frozen_questions_sha256']
    by_id={e['id']:e for e in fresh['examples']}
    for question in json.loads(frozen.read_text()):
        assert {k:by_id[question['id']][k] for k in question}==question
    previous=json.loads((directory/'clinical-trial-passages-v2.json').read_text())
    assert {e['nct_id'] for e in fresh['examples']}.isdisjoint({e['nct_id'] for e in previous['examples']})
