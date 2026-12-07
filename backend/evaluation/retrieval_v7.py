"""One-factor development candidate experiment and frozen-ranking P@1/3/5."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time

ROOT=Path(__file__).resolve().parents[2]


def metrics_at_k(grades,k):
    if k not in [1,3,5]:raise ValueError('Supported cutoffs are 1, 3 and 5')
    if any(type(g) is not int or g not in [0,1,2] for g in grades):raise ValueError('Invalid grade')
    selected=grades[:k]
    return {'precision':sum(g>0 for g in selected)/k,'strict_precision':sum(g==2 for g in selected)/k,
        'returned_precision':sum(g>0 for g in selected)/len(selected) if selected else None,
        'fill_rate':len(selected)/k,'hit':any(g>0 for g in selected)}


def recorded():
    file=ROOT/'docs/fresh-retrieval-v3.json';report=json.loads(file.read_text())
    results={}
    for k in [1,3,5]:
        rows=[metrics_at_k([d['relevance_grade'] for d in q['returned']],k) for q in report['per_query']]
        results[str(k)]={key:statistics.mean(r[key] for r in rows) for key in rows[0]}
    assert math.isclose(results['5']['precision'],report['metrics']['mean_precision_at_k'])
    return {'scope':'Derived from the unchanged historical frozen v3 fresh rankings; no new retrieval or tuning on this set.',
        'questions':len(report['per_query']),'annotation':'AI-reviewed; not independent clinical validation','metrics_by_k':results,
        'source':'docs/fresh-retrieval-v3.json','source_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
        'threshold_warning':'Dropping weak passages cannot increase fixed-denominator P@k by itself; missing slots remain misses. Returned precision and coverage are separate.'}


def spreadsheet_text(value):
    text=str(value or '')
    return "'"+text if text.lstrip().startswith(('=','+','-','@')) else text


def pool():
    from app.config import settings
    from app.retrieval import retrieve
    from evaluation.development_v3 import configure
    if settings.llama_cloud_page_budget or Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3':
        raise ValueError('Require preserved v3 index and zero cloud budget')
    directory=ROOT/'data/retrieval-v7';directory.mkdir(parents=True,exist_ok=True)
    if (directory/'rankings.json').exists():raise ValueError('Refusing overwrite: use a new experiment version')
    dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-development.json').read_text())
    if any(e['split']!='development' for e in dataset['examples']):raise ValueError('Development-only input required')
    frozen=json.loads((ROOT/'docs/retrieval-freeze-v3.json').read_text())['settings']
    configure(frozen)
    rows={};pairs={}
    # Warm shared models and first scoped index without warming the result cache.
    retrieve(dataset['examples'][0]['query'],optimized=False,top_k=5)
    for e in dataset['examples']:
        for repeat in range(3):
            for count in ([60,100] if repeat%2==0 else [100,60]):
                settings.retrieval_candidates=count
                start=time.perf_counter();docs=retrieve(e['query'],optimized=False,top_k=5);elapsed=(time.perf_counter()-start)*1000
                key=(e['id'],count)
                ids=[d['id'] for d in docs]
                if key in rows:
                    if rows[key]['point_ids']!=ids:raise ValueError('Nondeterministic development ranking')
                    rows[key]['latency_ms'].append(elapsed)
                else:rows[key]={'question_id':e['id'],'query':e['query'],'candidates':count,'expected_answerable':e['expected_answerable'],'point_ids':ids,'latency_ms':[elapsed]}
                for doc in docs:
                    payload=doc['payload'];digest=hashlib.sha256(payload['content'].encode()).hexdigest()
                    pair_id=hashlib.sha256(f"{e['id']}:{doc['id']}:{digest}".encode()).hexdigest()[:24]
                    pairs[pair_id]={'pair_id':pair_id,'question_id':e['id'],'query':e['query'],'point_id':doc['id'],
                        'content_sha256':digest,'payload':payload}
    data={'scope':'DEVELOPMENT ONLY: no frozen test retrieval or production promotion','single_changed_factor':'retrieval_candidates: 60 versus 100',
        'models':{'embedding':settings.embedding_model,'reranker':settings.reranker_model},'rounds':3,'result_cache':False,
        'baseline_settings':frozen,'dataset_sha256':hashlib.sha256(json.dumps(dataset,sort_keys=True).encode()).hexdigest(),'rows':list(rows.values()),'pairs':list(pairs.values())}
    (directory/'rankings.json').write_text(json.dumps(data,indent=2)+'\n')
    # No config/rank/score/prior grade in either independent reviewer sheet.
    fields=['pair_id','query','source_id','nct_id','section','original_pdf_url','passage','grade','rationale']
    from app.citations import source_for
    for reviewer,seed in [('a',719),('b',720)]:
        ordered=list(pairs.values());random.Random(seed).shuffle(ordered)
        with (directory/f'reviewer-{reviewer}.csv').open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            for pair in ordered:
                p=pair['payload'];source=source_for({'id':pair['point_id'],'payload':p},1)
                writer.writerow({key:spreadsheet_text(value) for key,value in {'pair_id':pair['pair_id'],'query':pair['query'],'source_id':p.get('source_id'),
                    'nct_id':p.get('nct_id'),'section':p.get('section_header'),'original_pdf_url':source['url'],'passage':p['content'],'grade':'','rationale':''}.items()})
    print('Development-only candidate comparison saved; blind independent review required before scored comparison.')


def score(left,right,adjudicated=None):
    from evaluation.review_v7 import read_labels,agreement
    if not left or not right:raise ValueError('Two independent review files are required; do not infer grades')
    a,b=read_labels(left),read_labels(right);review=agreement(a,b)
    data=json.loads((ROOT/'data/retrieval-v7/rankings.json').read_text())
    if set(a)!={p['pair_id'] for p in data['pairs']}:raise ValueError('Review IDs do not match the complete blinded pool')
    resolutions=read_labels(adjudicated) if adjudicated else {}
    if set(resolutions)!=set(review['disagreement_pair_ids']):
        raise ValueError('A separate adjudication file must resolve exactly the original disagreements; preserve raw independent reviews')
    labels={(p['question_id'],p['point_id']):resolutions.get(p['pair_id'],a[p['pair_id']]) for p in data['pairs']}
    dataset=json.loads((ROOT/'backend/evaluation/datasets/clinical-trial-passages-v3-development.json').read_text())
    answerable={e['id']:e['expected_answerable'] for e in dataset['examples']}
    scored={}
    for count in [60,100]:
        rows=[r for r in data['rows'] if r['candidates']==count and answerable[r['question_id']]]
        scored[count]={}
        for k in [1,3,5]:
            per=[metrics_at_k([labels[(r['question_id'],pid)] for pid in r['point_ids']],k) for r in rows]
            scored[count][k]={name:statistics.mean(v[name] for v in per if v[name] is not None) if any(v[name] is not None for v in per) else None for name in per[0]}
    target=ROOT/'data/retrieval-v7/development-scores.json'
    if target.exists():raise ValueError('Refusing to overwrite an experiment decision record')
    target.write_text(json.dumps({'scope':'Internal development scores, not final evaluation','agreement':review,'metrics':scored},indent=2)+'\n')
    print('Reviewed development comparison saved; freeze a decision before a separate test evaluation.')


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['recorded','pool','score']);p.add_argument('--left');p.add_argument('--right');p.add_argument('--adjudicated');a=p.parse_args()
    if a.action=='recorded':
        result=recorded();(ROOT/'docs/precision-cutoffs-v7.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    elif a.action=='pool':pool()
    else:score(a.left,a.right,a.adjudicated)
    print('VERDICT: PASS')

if __name__=='__main__':main()
