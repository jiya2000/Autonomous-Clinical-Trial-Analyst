"""Offline-only, freeze-gated reranker comparison. No retrieval implementation."""
import argparse
import gc
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import time

ROOT=Path(__file__).resolve().parents[2]


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gate(config,root=ROOT):
    pack_path=root/config['development_pack'];marker=root/config['development_freeze_marker']
    if not pack_path.is_file() or not marker.is_file():raise ValueError('Development freeze packet and marker are required before any model loading')
    if marker.read_text().strip()!=sha(pack_path):raise ValueError('Development freeze marker hash mismatch')
    pack=json.loads(pack_path.read_text())
    if pack.get('status')!='FROZEN_DEVELOPMENT_ONLY' or not pack.get('questions'):raise ValueError('Require an explicitly frozen development packet')
    questions=pack['questions']
    if any(q.get('split')!='development' for q in questions):raise ValueError('Test questions are forbidden in this harness')
    for q in questions:
        if q.get('status')!='independently_reviewed' or q.get('reviewer_type')!='independent_human' or len(set(q.get('independent_reviewer_ids',[])))<2:
            raise ValueError('Frozen questions must carry completed independent-review provenance')
    if any(type(q.get('expected_answerable')) is not bool for q in questions) or not any(q['expected_answerable'] for q in questions):raise ValueError('Reviewed boolean answerability and positive questions required')
    if len(pack.get('review_file_sha256',{}))!=2:raise ValueError('Two independent review-file hashes required')
    if len({q['id'] for q in questions})!=len(questions):raise ValueError('Duplicate frozen question IDs')
    if not config.get('offline_only') or config.get('allow_remote_code'):raise ValueError('Offline-only trusted-code loading required')
    for model in config['models']:
        if not re.fullmatch('[0-9a-f]{40}',model['revision']):raise ValueError('Models must use immutable full commit revisions')
    if [m['id'] for m in config['models']]!=['cross-encoder/ms-marco-MiniLM-L-6-v2','BAAI/bge-reranker-v2-m3','ncbi/MedCPT-Cross-Encoder']:raise ValueError('Exactly the three specified rerankers required')
    fixed=config['fixed']
    if fixed['device']!='cpu' or fixed['dtype']!='float32' or fixed['rounds']<1 or fixed['batch_size']<1:raise ValueError('Fixed CPU FP32 execution required')
    if fixed['embedding']!={'id':'sentence-transformers/all-MiniLM-L6-v2','revision':'1110a243fdf4706b3f48f1d95db1a4f5529b4d41','dimensions':384}:raise ValueError('Embedding identity/revision may not change')
    if fixed['score_threshold'] is not None:raise ValueError('Threshold tuning is a separate experiment')
    if fixed['output_top_k']!=5 or fixed['pair_max_length']!=512:raise ValueError('Fixed cutoffs and common 512-token cap required')
    if fixed['embedding']['dimensions']!=384 or fixed['candidate_count']!=60 or fixed['fusion']!={'method':'rrf','constant':60,'dense_weight':1,'lexical_weight':1}:
        raise ValueError('Embeddings/candidates/fusion may not change in a reranker-only experiment')
    for path,digest in fixed['index_files_sha256'].items():
        if not (root/path).is_file() or sha(root/path)!=digest:raise ValueError('Fixed index fingerprint changed')
    return pack,sha(pack_path)


def validate_pool(pool,pack,freeze_hash,fixed):
    if pool.get('development_freeze_sha256')!=freeze_hash or pool.get('fixed')!=fixed:
        raise ValueError('Candidate pool must bind the exact development freeze and fixed retrieval settings')
    expected={q['id']:q for q in pack['questions']};rows=pool.get('queries',[])
    if len(rows)!=len(expected) or {r['question_id'] for r in rows}!=set(expected):raise ValueError('Candidate pool question set mismatch')
    for row in rows:
        q=expected[row['question_id']]
        if row['query']!=q['query']:raise ValueError('Query rewriting is forbidden')
        docs=row['candidates']
        if len(docs)>fixed['candidate_count'] or len({d['point_id'] for d in docs})!=len(docs):raise ValueError('Wrong candidate count or duplicate IDs')
        for d in docs:
            if d['nct_id']!=q['nct_id'] or hashlib.sha256(d['content'].encode()).hexdigest()!=d['content_sha256']:
                raise ValueError('Candidate provenance/hash mismatch')


def local_scorer(model_spec,fixed):
    # Called only after gate/pool validation. No remote fetch is permitted even then.
    import torch
    from transformers import AutoTokenizer,AutoModelForSequenceClassification
    tokenizer=AutoTokenizer.from_pretrained(model_spec['id'],revision=model_spec['revision'],local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(model_spec['id'],revision=model_spec['revision'],
        local_files_only=True,trust_remote_code=False,use_safetensors=model_spec['weights_format']=='safetensors',weights_only=True)
    model=model.to(device=fixed['device'],dtype=torch.float32);model.eval()
    def predict(query,docs):
        values=[]
        for start in range(0,len(docs),fixed['batch_size']):
            texts=[d['content'] for d in docs[start:start+fixed['batch_size']]]
            encoded=tokenizer([query]*len(texts),texts,padding=True,truncation=fixed['truncation'],max_length=fixed['pair_max_length'],return_tensors='pt')
            encoded={k:v.to(fixed['device']) for k,v in encoded.items()}
            with torch.inference_mode():scores=model(**encoded).logits.reshape(-1).cpu().tolist()
            values.extend(scores)
        return values
    return predict


def rank(config,pool,root=ROOT,scorer_factory=local_scorer):
    pack,freeze_hash=gate(config,root);fixed=config['fixed'];validate_pool(pool,pack,freeze_hash,fixed)
    report={'development_freeze_sha256':freeze_hash,'fixed':fixed,'candidate_pool_sha256':hashlib.sha256(json.dumps(pool,sort_keys=True).encode()).hexdigest(),'models':[]}
    for spec in config['models']:
        model=scorer_factory(spec,fixed);rows=[]
        nonempty=next((r for r in pool['queries'] if r['candidates']),None)
        if nonempty:model(nonempty['query'],nonempty['candidates'][:1])  # unmeasured model-only warmup
        for row in pool['queries']:
            samples=[];ranking=None
            for _ in range(fixed['rounds']):
                start=time.perf_counter();scores=model(row['query'],row['candidates']) if row['candidates'] else [];samples.append((time.perf_counter()-start)*1000)
                if len(scores)!=len(row['candidates']) or any(not math.isfinite(s) for s in scores):raise ValueError('Invalid model scores')
                ordered=[d['point_id'] for d,_ in sorted(zip(row['candidates'],scores),key=lambda ds:(-ds[1],ds[0]['point_id']))][:5]
                if ranking is not None and ranking!=ordered:raise ValueError('Unstable repeated ranking')
                ranking=ordered
            rows.append({'question_id':row['question_id'],'returned_ids':ranking,'rerank_latency_ms':samples})
        report['models'].append({'model':spec,'rows':rows})
        del model;gc.collect()
    report['latency_scope']='Reranking only, CPU FP32, warmed model, serial query batches; excludes retrieval, model load, queueing and transport.'
    return report


def score(rankings,pack,judgments):
    if judgments.get('reviewer_type')!='independent_human' or len(set(judgments.get('reviewer_ids',[])))<2:
        raise ValueError('Two independent passage reviewers required before quality scoring')
    if judgments.get('development_freeze_sha256')!=rankings['development_freeze_sha256']:raise ValueError('Stale passage judgments')
    expected={q['id']:q for q in pack['questions']};result=[]
    for model in rankings['models']:
        rows=model['rows']
        if len(rows)!=len(expected) or {r['question_id'] for r in rows}!=set(expected):raise ValueError('Ranking question mismatch')
        for row in rows:
            ids=row['returned_ids']
            if len(ids)>5 or len(set(ids))!=len(ids):raise ValueError('Invalid returned passage list')
            if not row['rerank_latency_ms'] or any(not math.isfinite(t) or t<0 for t in row['rerank_latency_ms']):raise ValueError('Invalid latency sample')
        labels=judgments['labels'];metrics={}
        for k in [1,3,5]:
            values=[]
            for row in rows:
                if not expected[row['question_id']]['expected_answerable']:continue
                returned=row['returned_ids'][:k]
                try:grades=[labels[row['question_id']][pid] for pid in returned]
                except KeyError:raise ValueError('Unjudged passage cannot be silently counted negative')
                if any(type(g) is not int or g not in [0,1,2] for g in grades):raise ValueError('Invalid passage grade')
                values.append({'fixed_precision':sum(g>0 for g in grades)/k,'strict_fixed_precision':sum(g==2 for g in grades)/k,
                    'returned_precision':sum(g>0 for g in grades)/len(grades) if grades else None,'fill_rate':len(grades)/k})
            metrics[k]={name:statistics.mean(v[name] for v in values if v[name] is not None) if any(v[name] is not None for v in values) else None for name in ['fixed_precision','strict_fixed_precision','returned_precision','fill_rate']}
        samples=[t for r in rows for t in r['rerank_latency_ms']]
        result.append({'model':model['model'],'metrics_at_k':metrics,
            'answerable_questions':sum(q['expected_answerable'] for q in expected.values()),
            'total_questions':len(expected),
            'coverage':{'fraction_answerable_queries_with_any_return':sum(bool(r['returned_ids']) for r in rows if expected[r['question_id']]['expected_answerable'])/sum(q['expected_answerable'] for q in expected.values()),
                'scope':'Coverage is return availability, not answer accuracy or recall.'},
            'negative_queries':sum(not q['expected_answerable'] for q in expected.values()),
            'rerank_latency_ms':{'p50':statistics.median(samples),'p95':sorted(samples)[max(0,math.ceil(.95*len(samples))-1)],'samples':len(samples)},'latency_scope':rankings['latency_scope']})
    return {'scope':'Development-only, reranker-only comparison. Not final test quality; no threshold tuning.','models':result}


def main():
    p=argparse.ArgumentParser();p.add_argument('--action',choices=['rank','score'],default='rank');p.add_argument('--rankings',type=Path);p.add_argument('--judgments',type=Path);p.add_argument('--config',type=Path,default=ROOT/'config/reranker-experiment-v9.json');p.add_argument('--candidate-pool',type=Path)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
    config=json.loads(a.config.read_text());gate(config)
    if not a.execute:raise ValueError('Execution disabled; requires separate authorization and --execute after freeze')
    if a.output.exists():raise ValueError('Use a new versioned output; refusing overwrite')
    if a.action=='rank':
        if not a.candidate_pool:raise ValueError('Candidate pool required')
        pool=json.loads(a.candidate_pool.read_text());result=rank(config,pool)
    else:
        if not a.rankings or not a.judgments:raise ValueError('Rankings and independent passage judgments required')
        rankings=json.loads(a.rankings.read_text());pack,digest=gate(config)
        if rankings['development_freeze_sha256']!=digest or rankings['fixed']!=config['fixed']:raise ValueError('Stale rankings')
        result=score(rankings,pack,json.loads(a.judgments.read_text()))
    with a.output.open('x') as stream:json.dump(result,stream,indent=2)

if __name__=='__main__':main()
