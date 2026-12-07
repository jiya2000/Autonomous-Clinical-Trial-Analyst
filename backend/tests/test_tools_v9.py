"""SYNTHETIC TEST FIXTURES ONLY. No real reviewers, reviews or clinical labels."""
import copy
import csv
import hashlib
import json
from pathlib import Path
import pytest
from evaluation.compare_reviews_v9 import compare,write_outputs,FIELDS
from evaluation.reranker_harness_v9 import gate,rank,score


def review(path,identity,changes=None):
    rows=[dict(question_id=f'SYNTHETIC-q{i}',pack_sha256='synthetic-pack',query=f'Synthetic question {i}',reviewer_id=identity,
        expected_answerable='true',decision='accept',reference_answer='Synthetic test answer',reference_page='1') for i in range(5)]
    if changes:changes(rows)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    return path


def test_all_disagreements_and_blank_adjudication(tmp_path):
    a=review(tmp_path/'a.csv','SYNTHETIC-A')
    def changes(rows):
        for i,(field,value) in enumerate(zip(FIELDS,['false','revise','Different synthetic answer','2'])):rows[i][field]=value
    b=review(tmp_path/'b.csv','SYNTHETIC-B',changes);original=a.read_bytes(),b.read_bytes()
    report=compare(a,b);assert len(report['disagreements'])==4
    assert [list(d['differences']) for d in report['disagreements']]==[[f] for f in FIELDS]
    out,blank=tmp_path/'comparison.json',tmp_path/'blank.json';write_outputs(report,out,blank)
    assert json.loads(blank.read_text())=={f'SYNTHETIC-q{i}':{} for i in range(4)}
    assert (a.read_bytes(),b.read_bytes())==original
    with pytest.raises(ValueError,match='overwrite'):write_outputs(report,out,blank)


@pytest.mark.parametrize('change',[
    lambda rows:rows[0].update(reviewer_id=''),
    lambda rows:rows[0].update(expected_answerable=''),
    lambda rows:rows[0].update(decision=''),
    lambda rows:rows[0].update(reference_answer=''),
    lambda rows:rows[0].update(reference_page='0'),
    lambda rows:rows[0].update(question_id='SYNTHETIC-q1'),
    lambda rows:rows[0].update(pack_sha256='stale'),
    lambda rows:rows[0].update(query='stale'),
    lambda rows:rows.pop(),
])
def test_incomplete_or_stale_reviews_rejected(tmp_path,change):
    a=review(tmp_path/'a.csv','SYNTHETIC-A');b=review(tmp_path/'b.csv','SYNTHETIC-B',change)
    with pytest.raises(ValueError):compare(a,b)


def test_same_identity_rejected_and_raw_text_preserved(tmp_path):
    a=review(tmp_path/'a.csv','SYNTHETIC-A');b=review(tmp_path/'b.csv','SYNTHETIC-A')
    with pytest.raises(ValueError):compare(a,b)
    b=review(b,'SYNTHETIC-B',lambda rows:rows[0].update(reference_answer='Synthetic test answer ',reference_page='01'))
    assert set(compare(a,b)['disagreements'][0]['differences'])=={'reference_answer','reference_page'}


@pytest.fixture
def synthetic_experiment(tmp_path):
    config=json.loads((Path(__file__).resolve().parents[2]/'config/reranker-experiment-v9.json').read_text())
    config['development_pack']='synthetic.json';config['development_freeze_marker']='synthetic.sha256'
    # Test fixture provenance only; these are not real independent-human declarations.
    pack={'status':'FROZEN_DEVELOPMENT_ONLY','review_file_sha256':{'a':'synthetic-a','b':'synthetic-b'},'questions':[
        {'id':'SYNTHETIC-q','split':'development','query':'Synthetic query','nct_id':'SYNTHETIC-NCT','status':'independently_reviewed',
         'reviewer_type':'independent_human','independent_reviewer_ids':['SYNTHETIC-A','SYNTHETIC-B'],'expected_answerable':True}]}
    p=tmp_path/'synthetic.json';p.write_text(json.dumps(pack));digest=hashlib.sha256(p.read_bytes()).hexdigest()
    (tmp_path/'synthetic.sha256').write_text(digest)
    idx=tmp_path/'synthetic-index';idx.write_text('SYNTHETIC INDEX FIXTURE');config['fixed']['index_files_sha256']={'synthetic-index':hashlib.sha256(idx.read_bytes()).hexdigest()}
    pool={'development_freeze_sha256':digest,'fixed':copy.deepcopy(config['fixed']),'queries':[{'question_id':'SYNTHETIC-q','query':'Synthetic query','candidates':[
        {'point_id':str(i),'content':'SYNTHETIC DOCUMENT','content_sha256':hashlib.sha256(b'SYNTHETIC DOCUMENT').hexdigest(),'nct_id':'SYNTHETIC-NCT'} for i in range(2)]}]}
    return config,pack,pool,tmp_path


def test_missing_freeze_never_loads_model(synthetic_experiment):
    config,_,pool,root=synthetic_experiment;(root/'synthetic.sha256').unlink()
    def forbidden(*args):raise AssertionError('Model loader must never be called')
    with pytest.raises(ValueError,match='freeze'):rank(config,pool,root,forbidden)


@pytest.mark.parametrize('mutation',[
 lambda c,p:c['fixed'].update(score_threshold=.1),
 lambda c,p:c['fixed'].update(candidate_count=100),
 lambda c,p:c['fixed'].update(device='cuda'),
 lambda c,p:c.update(offline_only=False),
 lambda c,p:c['models'][0].update(revision='main'),
 lambda c,p:p['queries'][0].update(query='Rewritten'),
 lambda c,p:p['queries'][0]['candidates'][0].update(content='Altered'),
 lambda c,p:p.update(development_freeze_sha256='stale'),
 lambda c,p:p['queries'][0]['candidates'].append(p['queries'][0]['candidates'][0]),
])
def test_confounds_refused_before_model_loading(synthetic_experiment,mutation):
    config,_,pool,root=synthetic_experiment;mutation(config,pool)
    def forbidden(*args):raise AssertionError('No model loading permitted')
    with pytest.raises(ValueError):rank(config,pool,root,forbidden)


def test_synthetic_ranking_metrics_keep_denominators(synthetic_experiment):
    config,pack,pool,root=synthetic_experiment;calls=[]
    def factory(spec,fixed):
        calls.append(spec['id'])
        return lambda query,docs:[float(i) for i in range(len(docs))]
    rankings=rank(config,pool,root,factory)
    judgments={'reviewer_type':'independent_human','reviewer_ids':['SYNTHETIC-A','SYNTHETIC-B'],
        'development_freeze_sha256':pool['development_freeze_sha256'],'labels':{'SYNTHETIC-q':{'0':0,'1':2}}}
    result=score(rankings,pack,judgments)
    assert len(calls)==3
    for model in result['models']:
        m=model['metrics_at_k'];assert m[1]['fixed_precision']==1
        assert m[3]['fixed_precision']==pytest.approx(1/3)
        assert m[5]['fixed_precision']==.2 and m[5]['returned_precision']==.5 and m[5]['fill_rate']==.4
        assert model['coverage']['fraction_answerable_queries_with_any_return']==1
        assert model['rerank_latency_ms']['samples']==3
    del judgments['labels']['SYNTHETIC-q']['0']
    with pytest.raises(ValueError,match='Unjudged'):score(rankings,pack,judgments)


def test_test_questions_and_bad_marker_refused(synthetic_experiment):
    config,pack,_,root=synthetic_experiment;p=root/'synthetic.json'
    pack['questions'][0]['split']='test';p.write_text(json.dumps(pack))
    with pytest.raises(ValueError,match='hash mismatch'):gate(config,root)
    (root/'synthetic.sha256').write_text(hashlib.sha256(p.read_bytes()).hexdigest())
    with pytest.raises(ValueError,match='Test questions'):gate(config,root)
