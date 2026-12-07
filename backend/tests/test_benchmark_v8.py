import copy
import csv
import hashlib
import json
from pathlib import Path
import pytest
from evaluation.benchmark_v8 import REVIEW_FIELDS,source_audit,freeze,export_reviews


class Original:
    sources={'source':{'nct_id':'NCT00000001'}}
    def page_text(self,source,page):
        assert source=='source' and page==1
        return 'Adults aged at least 18 years are eligible.'


@pytest.fixture
def packet(tmp_path):
    quote=Original().page_text('source',1)
    questions=[{'id':f'q{i}','query':f'Question {i}?','nct_id':'NCT00000001','split':'development','source_id':'source',
        'source_url':'https://clinicaltrials.gov/study/NCT00000001','status':'pending',
        'expected_answerable':None if i%5==0 else True,
        'reference_evidence':[{'source_id':'source','physical_page':1,'quote':quote}]} for i in range(30)]
    pack={'questions':questions};path=tmp_path/'pack.json';path.write_text(json.dumps(pack))
    return pack,path


def reviewed(path,pack,pack_path,reviewer='fixture-human-a',change=None):
    rows=[]
    for q in pack['questions']:
        row={'pack_sha256':hashlib.sha256(pack_path.read_bytes()).hexdigest(),'question_id':q['id'],'query':q['query'],
            'split':q['split'],'nct_id':q['nct_id'],'source_id':'source','reviewer_id':reviewer,'reviewer_type':'independent_human',
            'decision':'accept','expected_answerable':'false' if q['expected_answerable'] is None else 'true',
            'reference_answer':'Source-backed fixture answer.','reference_page':'1','reference_quote':Original().page_text('source',1),
            'full_protocol_reviewed':'true','rationale':'Synthetic unit-test review, not a real independent reviewer.'}
        if change:change(row)
        rows.append(row)
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=REVIEW_FIELDS);writer.writeheader();writer.writerows(rows)
    return path


def test_source_audit_requires_actual_matching_page_and_trial(packet):
    pack,_=packet;assert source_audit(pack,Original())['quote_verified']==30
    bad=copy.deepcopy(pack);bad['questions'][0]['reference_evidence'][0]['quote']='Invented'
    with pytest.raises(ValueError,match='Quote'):source_audit(bad,Original())
    bad=copy.deepcopy(pack);bad['questions'][0]['nct_id']='NCT00000002'
    with pytest.raises(ValueError,match='another trial'):source_audit(bad,Original())


def test_reviewer_ids_on_pack_are_not_reviews(packet):
    pack,path=packet
    for q in pack['questions']:q.update(status='independently_reviewed',reviewer_type='independent_human',independent_reviewer_ids=['a','b'])
    with pytest.raises(ValueError,match='review files'):freeze(pack,path,None,None,True,originals=Original())


def test_same_reviewer_cannot_satisfy_two_reviews(packet,tmp_path):
    pack,path=packet
    a=reviewed(tmp_path/'a.csv',pack,path);b=reviewed(tmp_path/'b.csv',pack,path)
    with pytest.raises(ValueError,match='distinct'):freeze(pack,path,a,b,True,originals=Original())


def test_stale_review_hash_rejected(packet,tmp_path):
    pack,path=packet
    a=reviewed(tmp_path/'a.csv',pack,path,change=lambda r:r.update(pack_sha256='old'))
    b=reviewed(tmp_path/'b.csv',pack,path,'fixture-human-b')
    with pytest.raises(ValueError,match='stale'):freeze(pack,path,a,b,True,originals=Original())


def test_negatives_need_full_protocol_review(packet,tmp_path):
    pack,path=packet
    a=reviewed(tmp_path/'a.csv',pack,path,change=lambda r:r.update(full_protocol_reviewed='false'))
    b=reviewed(tmp_path/'b.csv',pack,path,'fixture-human-b')
    with pytest.raises(ValueError,match='full-protocol'):freeze(pack,path,a,b,True,originals=Original())


def test_reference_disagreements_need_separate_adjudication(packet,tmp_path):
    pack,path=packet;a=reviewed(tmp_path/'a.csv',pack,path)
    b=reviewed(tmp_path/'b.csv',pack,path,'fixture-human-b',lambda r:r.update(reference_answer='Different reference') if r['question_id']=='q0' else None)
    with pytest.raises(ValueError,match='adjudication'):freeze(pack,path,a,b,True,originals=Original())
    adjudication=tmp_path/'adjudication.json'
    adjudication.write_text(json.dumps({'q0':{'adjudicator_id':'fixture-adjudicator','rationale':'Fixture decision','chosen_reviewer_id':'fixture-human-b'}}))
    result=freeze(pack,path,a,b,True,adjudication,Original())
    assert result['status']=='FROZEN_DEVELOPMENT_ONLY'
    assert result['reference_disagreement_ids']==['q0']
    assert result['raw_answerability_agreement']['exact_agreement']==1


def test_valid_development_freeze_does_not_claim_full_benchmark(packet,tmp_path):
    pack,path=packet;a=reviewed(tmp_path/'a.csv',pack,path);b=reviewed(tmp_path/'b.csv',pack,path,'fixture-human-b')
    result=freeze(pack,path,a,b,True,originals=Original())
    assert len(result['questions'])==30 and result['status']=='FROZEN_DEVELOPMENT_ONLY'
    with pytest.raises(ValueError,match='150|100'):freeze(pack,path,a,b,False,originals=Original())


def test_forms_are_blind_and_blank_and_not_overwritten(packet,tmp_path,monkeypatch):
    from evaluation import benchmark_v8
    pack,path=packet;monkeypatch.setattr(benchmark_v8,'source_audit',lambda p:source_audit(p,Original()))
    directory=tmp_path/'forms';export_reviews(pack,path,directory)
    with (directory/'reviewer-a.csv').open() as stream:
        rows=list(csv.DictReader(stream));assert len(rows)==30
        assert all(not r['reviewer_id'] and not r['reference_answer'] and not r['expected_answerable'] for r in rows)
        assert not {'model_score','rank','author_answer','author_expected_answerable'}&set(rows[0])
    with pytest.raises(ValueError,match='overwrite'):export_reviews(pack,path,directory)
