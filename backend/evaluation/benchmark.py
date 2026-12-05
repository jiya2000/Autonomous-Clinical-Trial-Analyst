"""Reproducible measurements; targets are computed, never substituted for results."""
from __future__ import annotations
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import statistics
import time
from app.agents import build_workflow
from app.config import settings
from app.retrieval import get_client, invalidate_cache, retrieve
from app.workflows import WorkflowRunner
from evaluation.judgments import validate_clinical_dataset, check_returned_judgments, summarize_rankings


def precision_at_k(results: list[dict], relevant: set[str], k: int, *, unit: str = 'source') -> float:
    # Missing results count as misses.
    return sum((str(d['id']) if unit == 'chunk' else d['payload'].get('source_id')) in relevant
               for d in results[:k]) / k


def percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int((len(values) - 1) * p))]


def provenance():
    return {'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'python': platform.python_version(), 'platform': platform.platform(),
        'collection': settings.clinical_collection,
        'points': get_client().count(settings.clinical_collection, exact=True).count,
        'embedding_model': settings.embedding_model, 'reranker_model': settings.reranker_model,
        'retrieval_candidates': settings.retrieval_candidates,
        'retrieval_strip_nct': settings.retrieval_strip_nct,
        'retrieval_hybrid': settings.retrieval_hybrid,
        'retrieval_local_exact': settings.retrieval_local_exact,
        'retrieval_filter_noise': settings.retrieval_filter_noise,
        'inference_device': settings.inference_device,
        'structured_analysis': settings.llm_structured_analysis,
        'llm_model': settings.llm_model,
        'llm_endpoint': settings.vllm_url,
        'versions': {p: importlib.metadata.version(p) for p in ['langgraph', 'qdrant-client', 'sentence-transformers']}}


def benchmark_retrieval(dataset: dict, rounds: int) -> dict:
    examples = dataset['examples']
    if not examples or rounds < 1:
        raise ValueError('Need nonempty evaluation set and positive rounds')
    if len({e['query'] for e in examples}) != len(examples):
        raise ValueError('Evaluation queries must be unique')
    k = dataset.get('k', 5)
    unit = dataset.get('relevance_unit', 'source')
    if unit not in ['chunk', 'source']:
        raise ValueError('relevance_unit must be chunk or source')
    if dataset.get('kind') == 'clinical-question-relevance' and unit != 'chunk':
        raise ValueError('Clinical relevance evaluation requires independently labeled chunk IDs, not source identity alone')
    label_field = 'relevant_point_ids' if unit == 'chunk' else 'relevant_source_ids'
    is_clinical = dataset.get('kind') == 'clinical-question-relevance'
    if is_clinical:
        validate_clinical_dataset(dataset)
    if not 1 <= k <= settings.retrieval_candidates:
        raise ValueError('k must be within candidate count')
    retrieve(examples[0]['query'], optimized=False, top_k=k)
    cold, warm, baseline, per_query = [], [], [], []
    for example in examples:
        answerable = example.get('expected_answerable', True)
        if not example.get(label_field) and answerable:
            raise ValueError('Every query requires nonempty relevance labels')
        invalidate_cache()
        start = time.perf_counter()
        docs = retrieve(example['query'], top_k=k)
        if is_clinical:
            check_returned_judgments(example, docs)
        cold.append((time.perf_counter() - start) * 1000)
        for repeat in range(rounds):
            for optimized in ([False, True] if repeat % 2 == 0 else [True, False]):
                start = time.perf_counter()
                result = retrieve(example['query'], optimized=optimized, top_k=k)
                elapsed = (time.perf_counter() - start) * 1000
                (warm if optimized else baseline).append(elapsed)
                if [d['id'] for d in result] != [d['id'] for d in docs]:
                    raise ValueError('Cached and uncached rankings differ; benchmark invalid')
        relevant = set(example[label_field])
        score = precision_at_k(docs, relevant, k, unit=unit) if answerable else None
        ranks = [rank for rank, d in enumerate(docs[:k], 1)
                 if (str(d['id']) if unit == 'chunk' else d['payload'].get('source_id')) in relevant]
        strict = {j['point_id'] for j in example.get('judgments', []) if j['grade'] == 2}
        per_query.append({'id': example.get('id'), 'query': example['query'], 'precision_at_k': score,
            'split': example.get('split', 'unspecified'), 'category': example.get('category'),
            'expected_answerable': answerable,
            'hit_at_1': 1 in ranks, 'hit_at_k': bool(ranks),
            'reciprocal_rank_at_k': 1 / ranks[0] if ranks else 0,
            'strict_precision_at_k': precision_at_k(docs, strict, k, unit='chunk') if is_clinical and answerable else None,
            'no_evidence_returned': not docs,
            label_field: example[label_field],
            'returned': [{'id': d['id'], 'source_id': d['payload'].get('source_id'), 'score': d['score'],
                'section': d['payload'].get('section_header'),
                'relevance_grade': next((j['grade'] for j in example.get('judgments', []) if j['point_id'] == str(d['id'])), None)} for d in docs]})
        display = f'P@{k}={score:.2f}' if score is not None else f'Negative control: empty={not docs}'
        print(f"{display}: {example['query'][:75]}", flush=True)
    summary = summarize_rankings(per_query)
    precision = summary['mean_precision_at_k']
    improvement = (1 - statistics.median(warm) / statistics.median(baseline)) * 100
    clinical = dataset.get('kind') == 'clinical-question-relevance' and dataset.get('labels_reviewed') is True
    return {'provenance': provenance(), 'evaluation_kind': dataset.get('kind'),
        'dataset_id': dataset.get('dataset_id'), 'annotation': dataset.get('annotation'),
        'metrics': summary,
        'by_split': {split: summarize_rankings([r for r in per_query if r['split'] == split])
                     for split in sorted({r['split'] for r in per_query})},
        'labels_reviewed': dataset.get('labels_reviewed', False),
        'dataset_sha256': hashlib.sha256(json.dumps(dataset, sort_keys=True).encode()).hexdigest(),
        'queries': len(examples), 'rounds': rounds, 'k': k, 'relevance_unit': unit, 'mean_precision_at_k': precision,
        'latency_ms': {'uncached_p50': statistics.median(baseline), 'uncached_p95': percentile(baseline, .95),
            'cold_cache_p50': statistics.median(cold), 'warm_cache_p50': statistics.median(warm),
            'warm_cache_p95': percentile(warm, .95)},
        'warm_cache_latency_reduction_percent': improvement,
        'targets': {'95_percent_clinical_precision': precision >= .95 if clinical else None,
                    '40_percent_warm_cache_latency_reduction': improvement >= 40},
        'limitations': ['Warm-cache gains apply only to repeated queries within TTL.',
            'Known-document title lookup is a smoke evaluation, not a clinical relevance benchmark.'] if not clinical else [
            'Precision applies only to this labeled set and k; no clinical safety claim.',
            'AI-reviewed labels are not independently human- or clinician-validated.',
            'Trial-scoped queries do not measure corpus-wide discovery; missing-trial controls are easy explicit-filter tests.',
            'Pooled judgments are incomplete outside reviewed candidates. New unjudged or changed results are rejected.',
            'Warm-cache gains apply only to repeated queries within TTL.'],
        'samples': {'uncached_ms': baseline, 'warm_cache_ms': warm, 'cold_cache_ms': cold}, 'per_query': per_query}


async def benchmark_workflows(queries: list[str], rounds: int) -> dict:
    runner = WorkflowRunner(build_workflow().compile(), settings.workflow_concurrency)
    for query in queries:
        await asyncio.to_thread(retrieve, query)
    warmup = await runner.run(queries[0])
    if warmup['type'] != 'answer':
        raise RuntimeError('Model warmup failed')
    serial, concurrent, samples = [], [], []
    for repeat in range(rounds):
        for parallel in ([False, True] if repeat % 2 == 0 else [True, False]):
            started = time.perf_counter()
            results = await runner.batch(queries, concurrent=parallel)
            seconds = time.perf_counter() - started
            if any(r['type'] != 'answer' for r in results):
                raise RuntimeError('Workflow errors invalidate the timing comparison: ' + json.dumps(results))
            if any(not r['verification'].get('response_valid') for r in results):
                raise RuntimeError('Malformed verifier responses invalidate the timing comparison')
            if not any(r['verification']['supported'] for r in results):
                raise RuntimeError('No verified answers in the batch; do not use this run to substantiate a speed claim')
            (concurrent if parallel else serial).append(seconds)
            samples.append({'mode': 'concurrent' if parallel else 'sequential', 'seconds': seconds,
                'verified_answers': sum(r['verification']['supported'] for r in results), 'results': results})
            print(f"{'concurrent' if parallel else 'sequential'}: {seconds:.2f}s", flush=True)
    speedup = statistics.median(serial) / statistics.median(concurrent)
    return {'provenance': provenance(), 'valid_for_resume': True, 'queries': queries, 'rounds': rounds,
        'concurrency': settings.workflow_concurrency, 'sequential_seconds': serial,
        'concurrent_seconds': concurrent, 'batch_speedup': speedup,
        'targets': {'2x_batch_processing': speedup >= 2},
        'limitations': ['Same graph, queries, models and primed retrieval cache in both modes.',
            'Concurrency overlaps independent questions, not dependent steps of a single question.',
            'Local LLM server capacity can limit or reverse speedup.',
            'Completed runs include explicit evidence-based abstentions.'], 'samples': samples}


def lookup_dataset(download_manifest: Path, count: int = 20) -> dict:
    sources = json.loads(download_manifest.read_text())['sources']
    random.Random(42).shuffle(sources)
    # Generated lookup labels must never replace reviewed clinical judgments.
    selected, titles = [], set()
    for source in sources:
        if source['title'] not in titles:
            titles.add(source['title'])
            selected.append(source)
        if len(selected) == count:
            break
    return {'kind': 'known-document-title-lookup', 'labels_reviewed': False, 'k': 5,
        'examples': [{'query': s['title'], 'relevant_source_ids': [x['sha256'] for x in sources if x['title'] == s['title']]} for s in selected]}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['lookup-set', 'retrieval', 'workflows'])
    p.add_argument('--dataset', type=Path)
    p.add_argument('--downloads', type=Path, default=Path('../data/protocols/downloads.json'))
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--rounds', type=int, default=3)
    a = p.parse_args()
    if a.rounds < 1:
        p.error('rounds must be positive')
    if a.mode == 'lookup-set':
        report = lookup_dataset(a.downloads)
    elif a.mode == 'retrieval':
        if not a.dataset:
            p.error('--dataset is required')
        report = benchmark_retrieval(json.loads(a.dataset.read_text()), a.rounds)
    else:
        queries = json.loads(a.dataset.read_text())['queries'] if a.dataset else [
            'What eligibility criteria are described for adults with type 2 diabetes?',
            'What HbA1c outcomes are measured in diabetes trials?',
            'How are adverse events monitored in diabetes trials?',
            'Which interventions are compared in diabetes protocols?']
        report = asyncio.run(benchmark_workflows(queries, a.rounds))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2))
    print(f'Wrote {a.output}')
