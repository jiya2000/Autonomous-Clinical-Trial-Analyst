"""Compare supplied completed reviews; never choose or prefill an adjudication."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

FIELDS=('expected_answerable','decision','reference_answer','reference_page')


def load_review(path):
    with Path(path).open(newline='') as stream:
        reader=csv.DictReader(stream)
        required={'question_id','pack_sha256','query','reviewer_id',*FIELDS}
        if not required<=set(reader.fieldnames or []):raise ValueError('Missing review columns')
        rows={};identities=set()
        for row in reader:
            key=row['question_id']
            if not key or key in rows:raise ValueError('Missing or duplicate question ID')
            if not row['reviewer_id'].strip():raise ValueError('Reviewer identity must be supplied, never inferred')
            identities.add(row['reviewer_id'].strip())
            if row['expected_answerable'] not in ['true','false'] or row['decision'] not in ['accept','revise','reject']:
                raise ValueError('Incomplete answerability or decision')
            if not row['reference_answer'].strip():raise ValueError('Missing reference answer text')
            if row['expected_answerable']=='true':
                try:page=int(row['reference_page'])
                except ValueError:raise ValueError('Answerable review needs an integer page')
                if page<1:raise ValueError('Reference page must be positive')
            rows[key]=row
    if not rows or len(identities)!=1:raise ValueError('Each nonempty file must identify one reviewer')
    return rows,next(iter(identities))


def compare(left_path,right_path):
    left,a=load_review(left_path);right,b=load_review(right_path)
    if a==b:raise ValueError('Two distinct supplied reviewer identities required')
    if set(left)!=set(right):raise ValueError('Question ID sets differ')
    disagreements=[]
    for qid in sorted(left):
        l,r=left[qid],right[qid]
        if l['pack_sha256']!=r['pack_sha256'] or l['query']!=r['query']:
            raise ValueError('Stale/different question packs cannot be adjudicated together')
        # Raw text/page differences are retained, including case/whitespace/01 vs 1.
        differences={field:{'left':l[field],'right':r[field]} for field in FIELDS if l[field]!=r[field]}
        if differences:disagreements.append({'question_id':qid,'differences':differences})
    return {'questions_compared':len(left),'disagreements':disagreements,
        'input_sha256':{side:hashlib.sha256(Path(path).read_bytes()).hexdigest() for side,path in [('left',left_path),('right',right_path)]},
        'comparison':'Exact field comparison; no clinical equivalence or reviewer judgment inferred.'}


def write_outputs(report,report_path,adjudication_path):
    report_path,adjudication_path=Path(report_path),Path(adjudication_path)
    if report_path.resolve()==adjudication_path.resolve() or report_path.exists() or adjudication_path.exists():
        raise ValueError('Use distinct new versioned output files; refusing overwrite')
    blank={row['question_id']:{} for row in report['disagreements']}
    with report_path.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    with adjudication_path.open('x') as stream:json.dump(blank,stream,indent=2);stream.write('\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--left',required=True);p.add_argument('--right',required=True)
    p.add_argument('--report',required=True);p.add_argument('--blank-adjudication',required=True);a=p.parse_args()
    report=compare(a.left,a.right);write_outputs(report,a.report,a.blank_adjudication)
    print(f"Compared {report['questions_compared']} questions; {len(report['disagreements'])} disputed IDs. No adjudications supplied.")

if __name__=='__main__':main()
