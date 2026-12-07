"""Independent reviewer gates and a draft, trial-disjoint 150-question work pack."""
import csv
import hashlib
import json
from pathlib import Path
import random

ROOT=Path(__file__).resolve().parents[2]


def agreement(left,right):
    if not left or set(left)!=set(right):raise ValueError('Both reviewers must label exactly the same nonempty pair IDs')
    if any(type(v) is not int or v not in [0,1,2] for v in list(left.values())+list(right.values())):
        raise ValueError('Every label must be integer 0, 1 or 2')
    n=len(left);a=[sum(v==g for v in left.values())/n for g in range(3)];b=[sum(v==g for v in right.values())/n for g in range(3)]
    observed=sum(1-((left[k]-right[k])/2)**2 for k in left)/n
    expected=sum(a[i]*b[j]*(1-((i-j)/2)**2) for i in range(3) for j in range(3))
    return {'pairs':n,'exact_agreement':sum(left[k]==right[k] for k in left)/n,
        'quadratic_weighted_kappa':(observed-expected)/(1-expected) if expected<1 else None,
        'disagreement_pair_ids':[k for k in left if left[k]!=right[k]],
        'limitations':'Constant identical labels make kappa undefined; exact agreement is still reported.'}


def read_labels(path):
    labels={}
    with Path(path).open(newline='') as stream:
        for row in csv.DictReader(stream):
            key=row['pair_id']
            if key in labels:raise ValueError('Duplicate pair ID')
            if row['grade'] not in ['0','1','2'] or not row.get('rationale','').strip():
                raise ValueError('Incomplete independent labels/rationales')
            labels[key]=int(row['grade'])
    return labels


def validate_freeze(pack):
    if len(pack.get('questions',[]))<150:raise ValueError('Need at least 50 development and 100 test questions')
    trials={};ids=set();queries=set();counts={'development':0,'test':0};negatives={'development':0,'test':0}
    for q in pack['questions']:
        if q['id'] in ids or q['query'] in queries:raise ValueError('Duplicate question or ID')
        ids.add(q['id']);queries.add(q['query'])
        split=q['split']
        if split not in counts:raise ValueError('Unknown split')
        if q['nct_id'] in trials and trials[q['nct_id']]!=split:raise ValueError('Trial leakage')
        trials[q['nct_id']]=split;counts[split]+=1
        if q.get('status')!='independently_reviewed' or type(q.get('expected_answerable')) is not bool:
            raise ValueError('Draft/unreviewed questions cannot be frozen')
        if q.get('reviewer_type')!='independent_human':raise ValueError('Independent human review metadata required')
        if not q['expected_answerable']:negatives[split]+=1
        reviewers=q.get('independent_reviewer_ids',[])
        if len(set(reviewers))<2:raise ValueError('Two distinct independent reviewers are required')
        if not q.get('reference_answer') or not q.get('review_rationale'):
            raise ValueError('Reference answer/abstention and review rationale required')
        if q['expected_answerable'] and not q.get('reference_evidence'):
            raise ValueError('Answerable questions require original-PDF evidence')
    if counts['development']<50 or counts['test']<100:raise ValueError('Insufficient development/test size')
    if negatives['development']<5 or negatives['test']<10:raise ValueError('Need reviewed hard negatives/unanswerables in both splits')
    return counts


def draft_pack():
    manifest=json.loads((ROOT/'docs/source-corpus.json').read_text())
    seen=set()
    for file in (ROOT/'backend/evaluation/datasets').glob('clinical-trial-passages-*.json'):
        data=json.loads(file.read_text())
        seen.update(e['nct_id'] for e in data.get('examples',[]))
    sources={s['nct_id']:s for s in manifest['sources'] if s['nct_id'] not in seen}
    ids=sorted(sources);random.Random(20261207).shuffle(ids)
    if len(ids)<30:raise ValueError('Need 30 trials outside prior labeled evaluations')
    templates=[('eligibility','What participant age criteria are specified in {nct}?'),
        ('dosing','What intervention dosing or administration schedule is specified in {nct}?'),
        ('endpoint','What primary endpoint and assessment time are specified in {nct}?'),
        ('safety','What safety discontinuation criteria are specified in {nct}?'),
        ('hard_negative_candidate','What observed final participant-level adverse-event counts are reported in the protocol for {nct}?')]
    questions=[]
    for i,nct in enumerate(ids[:30]):
        source=sources[nct]
        for category,template in templates:
            questions.append({'id':f'v7-{len(questions)+1:03d}','nct_id':nct,'split':'development' if i<10 else 'test',
                'category':category,'query':template.format(nct=nct),'status':'draft_needs_source_review',
                'expected_answerable':None,'reference_answer':None,'reference_evidence':[],
                'independent_reviewer_ids':[],'reviewer_type':'pending','review_rationale':None,'source_url':source['url'],'source_id':source['sha256']})
    return {'status':'DRAFT_NOT_FROZEN_NOT_SCORED','questions':questions,'seed':20261207,
        'split_counts':{'development':50,'test':100},'trial_counts':{'development':10,'test':20},
        'prior_labeled_trials_excluded':sorted(seen),
        'instructions':'Templates are proposals, not source-authored facts or proven unanswerables. Review originals, edit questions/references before freezing, confirm hard negatives and do not retrieve test questions while tuning.'}


def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['draft','agreement','freeze'])
    parser.add_argument('--left');parser.add_argument('--right');args=parser.parse_args()
    directory=ROOT/'data/benchmark-v7';directory.mkdir(parents=True,exist_ok=True)
    if args.action=='draft':
        target=directory/'questions-draft.json'
        if target.exists():raise ValueError('Refusing to overwrite reviewer work')
        target.write_text(json.dumps(draft_pack(),indent=2)+'\n');print('Created 150 draft questions; independent source review required, no test retrieval')
    elif args.action=='agreement':print(json.dumps(agreement(read_labels(args.left),read_labels(args.right)),indent=2))
    else:
        source=directory/'questions-draft.json';pack=json.loads(source.read_text());validate_freeze(pack)
        from app.evidence import OriginalPDFs,normal
        originals=OriginalPDFs()
        for q in pack['questions']:
            for e in q['reference_evidence']:
                if originals.sources.get(e['source_id'],{}).get('nct_id')!=q['nct_id']:
                    raise ValueError('Reference evidence belongs to a different trial')
                if not e.get('quote') or normal(e['quote']) not in normal(originals.page_text(e['source_id'],e['physical_page'])):
                    raise ValueError('Reference quote does not occur on pinned original page')
        target=directory/'questions-frozen.json'
        if target.exists():raise ValueError('Frozen benchmark cannot be overwritten')
        raw=json.dumps(pack,sort_keys=True,indent=2).encode();target.write_bytes(raw)
        (directory/'freeze.sha256').write_text(hashlib.sha256(raw).hexdigest()+'\n');print('Independent source-reviewed benchmark frozen')
    print('VERDICT: PASS')

if __name__=='__main__':main()
