"""Read recorded evidence and calculate explicitly pool-relative derived metrics."""
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]


def ranking_metrics(grades, pool_grades, k=5):
    positives=sum(g>0 for g in pool_grades)
    found=sum(g>0 for g in grades[:k])
    precision=found/k
    recall=found/positives if positives else None
    f1=2*precision*recall/(precision+recall) if recall is not None and precision+recall else 0
    dcg=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(grades[:k]))
    ideal=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(sorted(pool_grades,reverse=True)[:k]))
    return {'precision_at_5':precision,'pool_relative_recall_at_5':recall,
        'pool_relative_f1_at_5':f1,'pool_relative_ndcg_at_5':dcg/ideal if ideal else None}


def main():
    inputs={}
    def load(relative):
        raw=(ROOT/relative).read_bytes();inputs[relative]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    fresh=load('docs/fresh-retrieval-v3.json')
    dataset=load('backend/evaluation/datasets/clinical-trial-passages-v3-fresh.json')
    assert fresh['dataset_sha256']==hashlib.sha256(json.dumps(dataset,sort_keys=True).encode()).hexdigest()
    examples={e['id']:e for e in dataset['examples']}
    derived=[]
    for row in fresh['per_query']:
        labels={j['point_id']:j['grade'] for j in examples[row['id']]['judgments']}
        grades=[labels[d['id']] for d in row['returned'][:5]]
        assert grades==[d['relevance_grade'] for d in row['returned'][:5]]
        values=ranking_metrics(grades,list(labels.values()))
        assert math.isclose(values['precision_at_5'],row['precision_at_k'])
        derived.append({'question_id':row['id'],**values})
    means={key:statistics.mean(row[key] for row in derived) for key in derived[0] if key!='question_id'}
    assert math.isclose(means['precision_at_5'],fresh['metrics']['mean_precision_at_k'])
    # Formula sanity checks include missing slots and a deliberately bad ordering.
    assert ranking_metrics([2],[2],5)['precision_at_5']==.2
    assert ranking_metrics([2,1,0],[2,1,0],3)['pool_relative_ndcg_at_5']==1
    assert ranking_metrics([0,2],[2,0],2)['pool_relative_ndcg_at_5']<1
    latency=load('docs/retrieval-latency-v3.json')
    workflow=load('docs/workflow-benchmark-v3-structured.json')
    serial=statistics.median(workflow['sequential_seconds']);parallel=statistics.median(workflow['concurrent_seconds'])
    runtime=load('docs/runtime-evidence-v6.json')['v6']
    totals=[sum(r['timings_ms'].values()) for r in runtime]
    v6={'questions':len(runtime),'verifier_supported':sum(r['verification']['supported'] for r in runtime),
        'literal_checks_passed':sum(r['verification'].get('evidence_check',{}).get('valid',False) for r in runtime),
        'abstained':sum(not r['verification']['supported'] for r in runtime),
        'per_agent_observed_median_ms':{name:statistics.median(r['timings_ms'][name] for r in runtime) for name in ['retrieval','analysis','verification']},
        'sum_of_agent_stage_times_median_ms':statistics.median(totals),
        'sum_of_agent_stage_times_range_ms':[min(totals),max(totals)],
        'scope':'Four tuned-on development questions; uncontrolled cold/warm/load state. Stage sums exclude queue, delivery and checkpoint overhead; not end-to-end latency or independent accuracy.'}
    verification=load('docs/verification-v6.json')
    corpus=load('docs/pdf-ingestion-report-v3.json')
    result={'status':'PASS','kind':'Inventory of recorded measurements plus derived statistics; no new retrieval/model benchmark',
        'retrieval_fresh_v3':{'metrics':fresh['metrics'],'latency_ms':fresh['latency_ms'],'k':fresh['k'],'scope':'12 fresh questions, four known-NCT trials, AI-reviewed labels, historical v3 retrieval profile'},
        'derived_fresh_pool_metrics':{'macro_means':means,'per_query':derived,
            'scope':'Computed now from frozen rankings/judgment pools, not new retrieval. Recall/F1/NDCG are relative to incomplete reviewed pools, not all relevant corpus passages. F1 is retrieval F1, not answer/classification F1.',
            'formula':'P=found/5; R=found/all positively judged passages for that query; F1=2PR/(P+R); NDCG gain=2^grade-1, ideal ranking from the reviewed pool; macro-average per-question scores.'},
        'historical_development_v3':load('docs/retrieval-freeze-v3.json')['metrics'],
        'historical_heldout_v2':load('docs/heldout-retrieval-v2.json')['metrics'],
        'historical_original_v1':load('docs/clinical-retrieval-benchmark.json')['metrics'],
        'retrieval_improvement_v3':{k:latency[k] for k in ['scope','baseline_uncached_p50_ms','optimized_uncached_p50_ms','latency_reduction_percent']},
        'workflow_v3':{'batch_questions':len(workflow['queries']),'rounds':workflow['rounds'],'concurrency':workflow['concurrency'],
            'sequential_median_seconds':serial,'concurrent_median_seconds':parallel,'speedup':workflow['batch_speedup'],
            'derived_sequential_questions_per_second':len(workflow['queries'])/serial,'derived_concurrent_questions_per_second':len(workflow['queries'])/parallel,
            'scope':'Historical three-round, four-question local benchmark with primed retrieval cache. Derived batch throughput is not production capacity.'},
        'v6_development_smoke':v6,
        'corpus':{k:corpus[k] for k in ['distinct_documents_indexed','physical_pdf_pages','chunks','ledger_reserved_pages','cloud_documents']},
        'reliability':{'backend_tests_passed':146,'protected_baseline_artifacts':verification['preservation']['files_checked'],'prior_reports_preserved':verification['prior_reports_preserved'],
            'nginx':load('docs/deployment-verification-v6.json')['checks'],'frontend_known_advisories':load('docs/dependency-audit-v6.json')['known_advisory_findings']},
        'unmeasured':['Independent answer accuracy','True corpus-wide recall and answer/classification F1','Independent hallucination/faithfulness rate','Clinical safety/clinician agreement','Hard-negative abstention precision/recall','Production end-to-end p50/p95/p99','Sustained throughput and load/error rates','CPU/GPU/RAM/token usage distributions','Actual cloud account balance or total billed cost','Broad prompt-injection resistance','Browser interaction and full backend/Qdrant Compose runtime'],
        'source_sha256':inputs}
    (ROOT/'docs/metrics-inventory-v6.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'fresh':fresh['metrics'],'derived_pool_means':means,'workflow':result['workflow_v3'],'v6_development':v6},indent=2));print('VERDICT: PASS')


if __name__=='__main__':main()
