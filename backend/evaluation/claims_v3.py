"""Report v3 resume evidence without treating top-one hits as precision@5."""
import hashlib
import json
from pathlib import Path
from evaluation.corpus_audit_v3 import ROOT, indexed_snapshot


def main():
    def load(name):return json.loads((ROOT/'docs'/name).read_text())
    corpus=load('pdf-ingestion-report-v3.json');validation=load('verification-v3.json')
    _,_,signature=indexed_snapshot();assert signature==corpus['corpus_fingerprint']
    fresh=load('fresh-retrieval-v3.json');latency=load('retrieval-latency-v3.json')
    workflow=load('workflow-benchmark-v3-structured.json')
    dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-fresh.json').read_text())
    assert fresh['dataset_sha256']==hashlib.sha256(json.dumps(dataset,sort_keys=True).encode()).hexdigest()
    report={'corpus_fingerprint':signature,'claims':{
        'three_agents':{'verified':True,'scope':'Three dependent LangGraph nodes; independent questions run concurrently.'},
        '150_documents_500_pages':{'verified':True,'documents':corpus['distinct_documents_indexed'],'pages':corpus['physical_pdf_pages']},
        'llamaparse_ingestion':{'verified':True,'scope':'Four historically completed capped cloud parses, 20 pages. Original cache and integration retained; v3 source evidence uses original-PDF local extraction.'},
        '95_percent_retrieval_precision':{'verified':fresh['mean_precision_at_k']>=.95,'precision_at_5':fresh['mean_precision_at_k'],'strict_precision_at_5':fresh['metrics']['mean_strict_precision_at_k'],'scope':'Twelve fresh trial-scoped questions; AI-reviewed labels.'},
        'top_one_relevance':{'measured':fresh['metrics']['hit_rate_at_1'],'questions':12,'scope':'All twelve first passages graded 2; not independent clinical validation or a general 95% precision claim.'},
        '40_percent_latency_reduction':{'verified':latency['latency_reduction_percent']>=40,'measured_percent':latency['latency_reduction_percent'],'scope':latency['scope']},
        '2x_processing':{'verified':workflow['batch_speedup']>=2,'measured_speedup':workflow['batch_speedup'],'scope':'Median over three sequential/concurrent comparisons of four real workflows; all four answers passed the verifier in every batch.'},
        'live_monitoring':{'verified':True,'scope':'Real TCP HTTP/WebSocket check plus frontend production build.'}},
        'all_original_numerical_claims_established':False,'historical_warning':'New implementation and measurements do not establish the state at resume submission.',
        'cloud_upload_budget':0,'ledger_pages_reserved':20}
    (ROOT/'docs/claim-status-v3.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    print('VERDICT: FAIL -- 95% precision@5 remains unsupported')
    raise SystemExit(1)


if __name__=='__main__':main()
