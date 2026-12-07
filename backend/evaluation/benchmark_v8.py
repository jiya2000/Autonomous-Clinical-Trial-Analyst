"""Source-backed benchmark packets; freezing requires two actual review files."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random

from evaluation.review_v7 import agreement,validate_freeze
from evaluation.retrieval_v7 import spreadsheet_text

ROOT=Path(__file__).resolve().parents[2]
REVIEW_FIELDS=['pack_sha256','question_id','query','split','nct_id','original_pdf_url','source_id','source_page_hint',
    'reviewer_id','reviewer_type','decision','expected_answerable','reference_answer','reference_page','reference_quote','full_protocol_reviewed','rationale']


def fingerprint(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_audit(pack,originals=None):
    if originals is None:
        from app.evidence import OriginalPDFs
        originals=OriginalPDFs()
    from app.evidence import normal
    seen=set();trials={};counts={'questions':0,'quote_verified':0,'answerable_reference_candidates':0,'negative_candidates_pending_confirmation':0}
    for q in pack['questions']:
        if q['id'] in seen:raise ValueError('Duplicate question ID')
        seen.add(q['id']);split=q['split']
        if q['nct_id'] in trials and trials[q['nct_id']]!=split:raise ValueError('Trial leakage')
        trials[q['nct_id']]=split;counts['questions']+=1
        references=q.get('reference_evidence',[])
        if not references:raise ValueError('Question lacks original-source evidence: '+q['id'])
        for e in references:
            if originals.sources.get(e['source_id'],{}).get('nct_id')!=q['nct_id']:
                raise ValueError('Reference belongs to another trial')
            if not normal(e.get('quote','')) or normal(e['quote']) not in normal(originals.page_text(e['source_id'],e['physical_page'])):
                raise ValueError('Quote does not occur on the pinned original page')
        counts['quote_verified']+=1
        if q.get('expected_answerable') is True:counts['answerable_reference_candidates']+=1
        else:counts['negative_candidates_pending_confirmation']+=1
    counts['trial_counts']={split:sum(s==split for s in trials.values()) for split in set(trials.values())}
    counts['scope']='PDF checksum, same-trial, page and literal quote validation. It does not prove semantic correctness or absence of an answer.'
    return counts


def export_reviews(pack,path,directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    if any((directory/f'reviewer-{name}.csv').exists() for name in ['a','b']):raise ValueError('Refusing to overwrite reviewer work')
    source_audit(pack)
    for name,seed in [('a',20260801),('b',20260802)]:
        ordered=list(pack['questions']);random.Random(seed).shuffle(ordered)
        with (directory/f'reviewer-{name}.csv').open('x',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=REVIEW_FIELDS);writer.writeheader()
            for q in ordered:
                row={'pack_sha256':fingerprint(path),'question_id':q['id'],'query':q['query'],'split':q['split'],'nct_id':q['nct_id'],
                    'original_pdf_url':q['source_url'],'source_id':q['source_id'],
                    'source_page_hint':','.join(str(e['physical_page']) for e in q['reference_evidence'])}
                writer.writerow({k:spreadsheet_text(v) for k,v in row.items()})


def read_reviews(path,pack,pack_hash,originals):
    from app.evidence import normal
    expected={q['id']:q for q in pack['questions']};rows={};reviewers=set()
    with Path(path).open(newline='') as stream:
        reader=csv.DictReader(stream)
        if not set(REVIEW_FIELDS)<=set(reader.fieldnames or []):raise ValueError('Missing independent review columns')
        for row in reader:
            qid=row['question_id']
            if qid not in expected or qid in rows:raise ValueError('Unknown/duplicate review question')
            q=expected[qid]
            if row['pack_sha256']!=pack_hash or row['query']!=q['query'] or row['nct_id']!=q['nct_id']:
                raise ValueError('Review is stale or does not match the authored question pack')
            if not row['reviewer_id'].strip() or row['reviewer_type']!='independent_human':raise ValueError('Independent human reviewer declaration required')
            reviewers.add(row['reviewer_id'].strip())
            if row['decision']!='accept':raise ValueError('Every question must be accepted after any requested revisions')
            if row['expected_answerable'] not in ['true','false'] or not row['reference_answer'].strip() or not row['rationale'].strip():
                raise ValueError('Incomplete answerability, reference answer or rationale')
            row['answerable']=row['expected_answerable']=='true'
            if not row['answerable'] and row['full_protocol_reviewed']!='true':
                raise ValueError('Unanswerable labels require declared full-protocol review')
            row['evidence']=[]
            if row['reference_quote'].strip():
                try:page=int(row['reference_page'])
                except ValueError:raise ValueError('Reference page must be an integer')
                source=row['source_id']
                if originals.sources.get(source,{}).get('nct_id')!=q['nct_id']:raise ValueError('Reviewer reference belongs to another trial')
                if normal(row['reference_quote']) not in normal(originals.page_text(source,page)):raise ValueError('Reviewer quote does not match original PDF')
                row['evidence']=[{'source_id':source,'physical_page':page,'quote':row['reference_quote']}]
            if row['answerable'] and not row['evidence']:raise ValueError('Answerable review requires original-page evidence')
            rows[qid]=row
    if set(rows)!=set(expected) or len(reviewers)!=1:raise ValueError('One identified reviewer must independently complete the entire packet')
    return next(iter(reviewers)),rows


def freeze(pack,path,left,right,development_only=False,adjudication=None,originals=None):
    if not left or not right:raise ValueError('Two completed independent human review files are required; blank forms are not reviews')
    from app.evidence import OriginalPDFs,normal
    originals=originals or OriginalPDFs()
    source_audit(pack,originals);pack_hash=fingerprint(path)
    reviewer_a,a=read_reviews(left,pack,pack_hash,originals);reviewer_b,b=read_reviews(right,pack,pack_hash,originals)
    if reviewer_a==reviewer_b:raise ValueError('Two distinct reviewers are required')
    raw_agreement=agreement({k:2*int(v['answerable']) for k,v in a.items()},{k:2*int(v['answerable']) for k,v in b.items()})
    disputed={k for k in a if a[k]['answerable']!=b[k]['answerable'] or normal(a[k]['reference_answer'])!=normal(b[k]['reference_answer'])}
    resolutions=json.loads(Path(adjudication).read_text()) if adjudication else {}
    if set(resolutions)!=disputed:raise ValueError('Separate adjudication must resolve exactly the original disagreements; preserve raw reviews')
    final=[]
    for q in pack['questions']:
        key=q['id'];selected=a[key]
        if key in disputed:
            resolution=resolutions[key]
            if not resolution.get('adjudicator_id') or not resolution.get('rationale') or resolution.get('chosen_reviewer_id') not in [reviewer_a,reviewer_b]:
                raise ValueError('Adjudication needs an identified decision, rationale and selected reviewed reference')
            selected=a[key] if resolution['chosen_reviewer_id']==reviewer_a else b[key]
        final.append({**q,'status':'independently_reviewed','expected_answerable':selected['answerable'],
            'reference_answer':selected['reference_answer'],'reference_evidence':selected['evidence'],
            'independent_reviewer_ids':[reviewer_a,reviewer_b],'reviewer_type':'independent_human',
            'review_rationale':selected['rationale']})
    result={'status':'FROZEN_DEVELOPMENT_ONLY' if development_only else 'FROZEN_FULL_BENCHMARK','questions':final,
        'authored_pack_sha256':pack_hash,'review_file_sha256':{'a':fingerprint(left),'b':fingerprint(right)},
        'raw_answerability_agreement':raw_agreement,'reference_disagreement_ids':sorted(disputed),'adjudication':resolutions,
        'scope':'Human review is attested in supplied files, not identity-authenticated by this script. Question/reference freeze does not supply exhaustive passage relevance labels.'}
    if development_only:
        if not 30<=len(final)<=50 or any(q['split']!='development' for q in final):raise ValueError('Development pilot needs 30–50 development-only questions')
        if sum(not q['expected_answerable'] for q in final)<5:raise ValueError('Development pilot needs at least five reviewed hard negatives/unanswerables')
    else:validate_freeze(result)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['audit','export','freeze'])
    p.add_argument('--pack',type=Path,default=ROOT/'data/benchmark-v8/development-source-pack.json')
    p.add_argument('--review-a');p.add_argument('--review-b');p.add_argument('--adjudication');p.add_argument('--development-only',action='store_true');a=p.parse_args()
    pack=json.loads(a.pack.read_text());directory=ROOT/'data/benchmark-v8'
    if a.action=='audit':
        report=source_audit(pack);report['pack_sha256']=fingerprint(a.pack);report['independent_reviews_received']=0
        (ROOT/'docs/benchmark-source-audit-v8.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
    elif a.action=='export':export_reviews(pack,a.pack,directory/'independent-review');print('Two independently ordered reviewer forms prepared; no grades or references prefilled')
    else:
        result=freeze(pack,a.pack,a.review_a,a.review_b,a.development_only,a.adjudication)
        target=directory/('development-frozen.json' if a.development_only else 'benchmark-frozen.json')
        raw=json.dumps(result,sort_keys=True,indent=2).encode()
        with target.open('xb') as stream:stream.write(raw)
        with target.with_suffix('.sha256').open('x') as stream:stream.write(hashlib.sha256(raw).hexdigest()+'\n')
        print('Benchmark frozen; immutable output hash written')
    print('VERDICT: PASS')

if __name__=='__main__':main()
