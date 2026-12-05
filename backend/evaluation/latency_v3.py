"""Paired real retrieval: CPU baseline vs local GPU hybrid, result cache disabled."""
import hashlib
import json
from pathlib import Path
import statistics
import time
from app import retrieval
from app.config import settings
from evaluation.development_v3 import ROOT, configure
from evaluation.judgments import check_returned_judgments, summarize_rankings
from evaluation.benchmark import precision_at_k


def main():
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Requires isolated v3 index and zero upload budget')
    import torch
    if not torch.backends.mps.is_available():raise RuntimeError('Local Apple GPU is unavailable')
    from sentence_transformers import SentenceTransformer, CrossEncoder
    torch.set_num_threads(4)
    models={device:(SentenceTransformer(settings.embedding_model,device=device),CrossEncoder(settings.reranker_model,device=device)) for device in ['cpu','mps']}
    dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-development.json').read_text())
    examples=[e for e in dataset['examples'] if e['expected_answerable']]
    freeze=json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text())
    samples={'baseline':[],'optimized':[]};cold={'baseline':[],'optimized':[]};quality={'baseline':[],'optimized':[]};rankings={}
    def select(mode):
        if mode=='baseline':
            settings.retrieval_candidates=20;settings.retrieval_strip_nct=False
            settings.retrieval_hybrid=False;settings.retrieval_local_exact=False;settings.retrieval_filter_noise=False
            device='cpu'
        else:configure(freeze['settings']);device='mps'
        retrieval.get_embedder=lambda:models[device][0]
        retrieval.get_reranker=lambda:models[device][1]
    # Prime model kernels before cold-index measurements; never prime question results.
    for device,(embedder,ranker) in models.items():
        embedder.encode(['model warmup'],normalize_embeddings=True)
        ranker.predict([['model warmup','Protocol evidence.']])
    for e in examples:
        for mode in ['baseline','optimized']:
            select(mode);start=time.perf_counter();docs=retrieval.retrieve(e['query'],optimized=False,top_k=5)
            cold[mode].append((time.perf_counter()-start)*1000)
            check_returned_judgments(e,docs);rankings[e['id'],mode]=[d['id'] for d in docs]
            relevant=set(e['relevant_point_ids']);ranks=[i for i,d in enumerate(docs,1) if d['id'] in relevant]
            strict={j['point_id'] for j in e['judgments'] if j['grade']==2}
            quality[mode].append({'expected_answerable':True,'precision_at_k':precision_at_k(docs,relevant,5,unit='chunk'),
                'strict_precision_at_k':precision_at_k(docs,strict,5,unit='chunk'),'hit_at_1':1 in ranks,'hit_at_k':bool(ranks),
                'reciprocal_rank_at_k':1/ranks[0] if ranks else 0,'no_evidence_returned':not docs})
        for repeat in range(3):
            for mode in (['baseline','optimized'] if repeat%2==0 else ['optimized','baseline']):
                select(mode);start=time.perf_counter();docs=retrieval.retrieve(e['query'],optimized=False,top_k=5)
                samples[mode].append((time.perf_counter()-start)*1000)
                assert [d['id'] for d in docs]==rankings[e['id'],mode], 'Nondeterministic rankings'
        print('Measured '+e['id'],flush=True)
    before=statistics.median(samples['baseline']);after=statistics.median(samples['optimized'])
    report={'scope':'Same 12 development questions, same original-PDF corpus and local machine; warmed models; result cache disabled. Baseline uses CPU dense20/original query; optimized uses MPS hybrid60/NCT-stripped and cached trial vectors.',
        'baseline_uncached_p50_ms':before,'optimized_uncached_p50_ms':after,'latency_reduction_percent':(1-after/before)*100,
        'baseline_quality':summarize_rankings(quality['baseline']),'optimized_quality':summarize_rankings(quality['optimized']),
        'samples_ms':samples,'cold_index_samples_ms':cold,'rounds':3,'queries':len(examples),'result_cache_used':False,
        'selected_retrieval_settings':freeze['settings'],'hardware':{'gpu':'Apple M5 (MPS)','cpu_threads':4},
        'limitations':['Not a corpus-wide or network/server benchmark.','Cold index loading is reported separately.','Different CPU/GPU model kernels can change scores; each ranking was checked against PDF-backed judgments.']}
    target=ROOT/'docs/retrieval-latency-v3.json'
    if target.exists():raise ValueError('Refusing overwrite')
    target.write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ['samples_ms','cold_index_samples_ms']},indent=2));print('VERDICT: PASS')


if __name__=='__main__':main()
