"""Development-only v3 grid, blind candidate pooling and frozen selection."""
import argparse
import json
import hashlib
from pathlib import Path
import random
import statistics
import time
from app.config import settings
from app.retrieval import retrieve
from evaluation.benchmark import benchmark_retrieval

ROOT=Path(__file__).resolve().parents[2]
CONFIGS=[{'candidates':20,'hybrid':False,'noise':False},
         {'candidates':60,'hybrid':False,'noise':False},
         {'candidates':20,'hybrid':True,'noise':True},
         {'candidates':60,'hybrid':True,'noise':True}]


def configure(config):
    settings.retrieval_candidates=config['candidates']
    settings.retrieval_hybrid=config['hybrid']
    settings.retrieval_filter_noise=config['noise']
    settings.retrieval_strip_nct=True
    settings.retrieval_local_exact=True


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['pool','score'])
    args=parser.parse_args()
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Requires isolated v3 corpus and zero upload budget')
    if (ROOT/'docs/retrieval-freeze-v3.json').exists():
        raise ValueError('Already frozen; do not retune')
    dataset_path=ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-development.json'
    if args.action=='pool':
        dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v2.json').read_text())
    else:dataset=json.loads(dataset_path.read_text())
    examples=[e for e in dataset['examples'] if e['split']=='development']
    runs,pool=[],{}
    for config in CONFIGS:
        configure(config)
        if args.action=='pool':
            rows=[]
            for e in examples:
                start=time.perf_counter();docs=retrieve(e['query'],optimized=False,top_k=5)
                rows.append({'id':e['id'],'returned_ids':[d['id'] for d in docs],'ms':(time.perf_counter()-start)*1000})
                for d in docs:
                    pool[e['id'],d['id']]={'question_id':e['id'],'query':e['query'],'point_id':d['id'],
                        'payload':d['payload'],'content_sha256':hashlib.sha256(d['payload']['content'].encode()).hexdigest()}
            runs.append({'config':config,'rows':rows})
        else:
            report=benchmark_retrieval({**dataset,'examples':examples},3)
            report['retrieval_settings']={**config,'local_exact':True,'strip_nct':True}
            runs.append(report)
        print('Completed '+str(config),flush=True)
    if args.action=='pool':
        shuffled=list(pool.values());random.Random(20281205).shuffle(shuffled)
        (ROOT/'data/development-review-pool-v3.json').write_text(json.dumps(shuffled,indent=2))
        (ROOT/'data/development-rankings-v3.json').write_text(json.dumps(runs,indent=2))
        print(f'{len(shuffled)} pooled pairs; heldout untouched')
    else:
        (ROOT/'docs/development-comparison-v3.json').write_text(json.dumps(runs,indent=2))
        selected=min(runs,key=lambda r:(-r['metrics']['mean_precision_at_k'],-r['metrics']['hit_rate_at_1'],
            -r['metrics']['mean_strict_precision_at_k'],-r['metrics']['mean_reciprocal_rank_at_k'],r['latency_ms']['uncached_p50']))
        freeze={'settings':selected['retrieval_settings'],'selection_rule':'P@5, hit@1, strict P@5, MRR@5, lower uncached median latency',
            'dataset_sha256':hashlib.sha256(dataset_path.read_bytes()).hexdigest(),'metrics':selected['metrics'],
            'latency_ms':selected['latency_ms'],'heldout_used_for_selection':False}
        (ROOT/'docs/retrieval-freeze-v3.json').write_text(json.dumps(freeze,indent=2))
        print(json.dumps(freeze,indent=2))
        print('VERDICT: PASS')


if __name__=='__main__':main()
