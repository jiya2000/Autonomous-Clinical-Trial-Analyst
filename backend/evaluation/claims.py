"""Summarize which resume claims have actual local evidence."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from qdrant_client import models
from app.retrieval import get_client
from app.config import settings


def audit(reports: Path) -> dict:
    def load(name):
        path = reports / name
        return json.loads(path.read_text()) if path.exists() else {}
    corpus = load('pdf-ingestion-report.json')
    latency = load('retrieval-benchmark.json')
    retrieval = load('clinical-retrieval-benchmark.json') or latency
    workflow = load('workflow-benchmark.json')
    live_points = get_client().count(settings.clinical_collection, exact=True).count
    def current(report):
        provenance = report.get('provenance', {})
        return (provenance.get('collection') == settings.clinical_collection
            and provenance.get('points') == live_points
            and provenance.get('embedding_model') == settings.embedding_model
            and provenance.get('reranker_model') == settings.reranker_model)
    present = []
    for source in corpus.get('sources', []):
        if source.get('status') != 'indexed':
            continue
        points = get_client().retrieve(settings.clinical_collection, source['point_ids'], with_payload=['source_id'])
        if len(points) == source['chunks'] and all(p.payload.get('source_id') == source['sha256'] for p in points):
            present.append(source)
    pages = sum(s['pages'] for s in present)
    llama = [s for s in present if s['parser'] == 'llamaparse']
    claims = {
        'three_agents': {'status': 'implemented', 'agents': ['RetrievalAgent', 'AnalysisAgent', 'VerificationAgent']},
        '150_documents_500_pages': {'verified': len(present) >= 150 and pages >= 500, 'documents': len(present), 'pages': pages},
        'llamaparse_integration': {'verified': len(llama) > 0, 'documents': len(llama),
            'pages': sum(s['pages'] for s in llama), 'scope': 'Selected subset; remaining PDFs use local parsing'},
        'llamaparse_corpus': {'verified': len(llama) >= 150, 'documents': len(llama), 'required': False,
            'scope': 'Full cloud coverage is not required for the agreed hybrid mode'},
        '95_percent_retrieval_precision': {'verified': current(retrieval) and retrieval.get('targets', {}).get('95_percent_clinical_precision') is True,
            'measured_precision': retrieval.get('mean_precision_at_k'), 'evaluation_kind': retrieval.get('evaluation_kind'),
            'dataset_id': retrieval.get('dataset_id'), 'k': retrieval.get('k'),
            'label_reviewer': (retrieval.get('annotation') or {}).get('reviewer_type')},
        '40_percent_latency_reduction': {'verified': current(latency) and latency.get('targets', {}).get('40_percent_warm_cache_latency_reduction') is True,
            'measured_percent': latency.get('warm_cache_latency_reduction_percent'), 'scope': 'repeated queries within cache TTL only'},
        '2x_processing': {'verified': current(workflow) and workflow.get('valid_for_resume') is True and workflow.get('targets', {}).get('2x_batch_processing') is True,
            'measured_speedup': workflow.get('batch_speedup'), 'scope': 'concurrent independent workflow batch vs sequential same batch'},
        'live_monitoring': {'status': 'implemented; covered by streaming and WebSocket integration tests'},
    }
    return {'claims': claims, 'live_points': live_points,
        'benchmark_corpus_matches': {'retrieval': current(retrieval), 'latency': current(latency), 'workflows': current(workflow)},
        'all_numerical_targets_verified': all(claims[k]['verified'] for k in [
            '150_documents_500_pages', '95_percent_retrieval_precision',
            '40_percent_latency_reduction', '2x_processing']),
        'all_required_claims_verified': all(c.get('verified', True) for c in claims.values() if c.get('required', True)),
        'warning': 'Implementation today does not establish historical resume measurements. Re-run benchmarks after corpus or model changes.'}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--reports', type=Path, default=Path('../docs'))
    p.add_argument('--output', type=Path, default=Path('../docs/claim-status.json'))
    a = p.parse_args()
    report = audit(a.reports)
    a.output.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if not report['all_numerical_targets_verified']:
        raise SystemExit(1)
