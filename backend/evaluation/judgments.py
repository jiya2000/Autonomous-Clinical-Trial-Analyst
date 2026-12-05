"""Validate reviewed clinical labels and reject unjudged or changed passages."""
from __future__ import annotations
import hashlib
import statistics


def validate_clinical_dataset(dataset: dict) -> None:
    if dataset.get('relevance_unit') != 'chunk':
        raise ValueError('Clinical evaluation needs chunk-level judgments')
    examples = dataset.get('examples', [])
    if not examples or not any(e.get('expected_answerable', True) for e in examples):
        raise ValueError('Need at least one answerable question')
    if len({e['query'] for e in examples}) != len(examples) or len({e['id'] for e in examples}) != len(examples):
        raise ValueError('Duplicate question IDs or queries')
    splits = {}
    for example in examples:
        answerable = example.get('expected_answerable', True)
        if type(answerable) is not bool:
            raise ValueError('expected_answerable must be boolean')
        nct = example['nct_id']
        split = example.get('split', 'unspecified')
        if nct in splits and splits[nct] != split:
            raise ValueError('A trial cannot appear in both development and heldout splits')
        splits[nct] = split
        judgments = example.get('judgments', [])
        ids = [j['point_id'] for j in judgments]
        if len(set(ids)) != len(ids) or set(ids) != set(example.get('judged_point_ids', [])):
            raise ValueError('Duplicate or inconsistent judgment IDs')
        if any(type(j['grade']) is not int or j['grade'] not in [0, 1, 2] for j in judgments):
            raise ValueError('Relevance grades must be 0, 1 or 2')
        positive = {j['point_id'] for j in judgments if j['grade'] > 0}
        if positive != set(example.get('relevant_point_ids', [])):
            raise ValueError('Positive labels do not match relevance grades')
        if answerable and (not positive or not example.get('reference_evidence')):
            raise ValueError('Answerable questions need positive labels and original-PDF evidence')
        if not answerable and positive:
            raise ValueError('Negative controls cannot have positive labels')
        for evidence in example.get('reference_evidence', []):
            if not evidence.get('quote') or evidence.get('physical_page', 0) < 1 or not evidence.get('source_id'):
                raise ValueError('Invalid original-PDF reference')
        for judgment in judgments:
            digest = judgment.get('content_sha256', '')
            if len(digest) != 64 or not judgment.get('rationale'):
                raise ValueError('Each judgment needs a passage fingerprint and rationale')


def check_returned_judgments(example: dict, docs: list[dict]) -> None:
    labels = {j['point_id']: j for j in example['judgments']}
    for doc in docs:
        pid = str(doc['id'])
        if pid not in labels:
            raise ValueError(f'Unjudged result {pid} for {example["id"]}; review it before scoring')
        fingerprint = hashlib.sha256(doc['payload']['content'].encode()).hexdigest()
        if fingerprint != labels[pid]['content_sha256']:
            raise ValueError(f'Passage changed for {pid}; labels must be revalidated')
        if doc['payload'].get('nct_id') != example['nct_id']:
            raise ValueError('Trial-scoped evaluation returned another trial')


def summarize_rankings(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r['expected_answerable']]
    negative = [r for r in rows if not r['expected_answerable']]
    result = {'questions': len(rows), 'answerable_questions': len(answerable), 'negative_controls': len(negative),
        'mean_precision_at_k': statistics.mean(r['precision_at_k'] for r in answerable) if answerable else None,
        'hit_rate_at_1': statistics.mean(r['hit_at_1'] for r in answerable) if answerable else None,
        'hit_rate_at_k': statistics.mean(r['hit_at_k'] for r in answerable) if answerable else None,
        'mean_reciprocal_rank_at_k': statistics.mean(r['reciprocal_rank_at_k'] for r in answerable) if answerable else None,
        'missing_trial_no_evidence_rate': statistics.mean(r['no_evidence_returned'] for r in negative) if negative else None}
    strict = [r['strict_precision_at_k'] for r in answerable if r.get('strict_precision_at_k') is not None]
    result['mean_strict_precision_at_k'] = statistics.mean(strict) if strict else None
    return result
