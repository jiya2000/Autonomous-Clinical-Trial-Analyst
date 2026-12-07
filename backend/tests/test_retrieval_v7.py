import pytest
from evaluation.retrieval_v7 import metrics_at_k,recorded
from evaluation.review_v7 import agreement,validate_freeze,draft_pack


def test_cutoff_metrics_preserve_missing_slot_denominator():
    assert metrics_at_k([2],3)=={'precision':1/3,'strict_precision':1/3,'returned_precision':1,'fill_rate':1/3,'hit':True}
    assert metrics_at_k([2,0,0,0,0],5)['precision']==metrics_at_k([2],5)['precision']
    assert metrics_at_k([],1)['precision']==0
    assert metrics_at_k([],1)['returned_precision'] is None


def test_partial_relevance_is_not_strict_precision():
    assert metrics_at_k([1,2,0],3)['precision']==2/3
    assert metrics_at_k([1,2,0],3)['strict_precision']==1/3


def test_recorded_metrics_reconcile_with_frozen_report():
    r=recorded();assert r['questions']==12
    assert r['metrics_by_k']['1']['precision']==1
    assert r['metrics_by_k']['5']['precision']==pytest.approx(.5666666666666667)


def test_independent_agreement_and_undefined_case():
    labels={'a':0,'b':1,'c':2}
    assert agreement(labels,labels)['quadratic_weighted_kappa']==pytest.approx(1)
    assert agreement(labels,{'a':2,'b':1,'c':0})['quadratic_weighted_kappa']==pytest.approx(-1)
    assert agreement({'a':1},{'a':1})['quadratic_weighted_kappa'] is None
    with pytest.raises(ValueError):agreement(labels,{'a':0})
    with pytest.raises(ValueError):agreement({'a':True},{'a':1})


def test_draft_has_trial_disjoint_50_dev_100_test_and_cannot_be_scored():
    pack=draft_pack();assert len(pack['questions'])==150
    dev={q['nct_id'] for q in pack['questions'] if q['split']=='development'}
    test={q['nct_id'] for q in pack['questions'] if q['split']=='test'}
    assert len(dev)==10 and len(test)==20 and not dev&test
    assert not (dev|test)&set(pack['prior_labeled_trials_excluded'])
    with pytest.raises(ValueError,match='unreviewed'):validate_freeze(pack)


def test_freeze_rejects_ai_metadata_and_missing_negative_controls():
    pack=draft_pack()
    for q in pack['questions']:
        q.update(status='independently_reviewed',expected_answerable=True,reference_answer='fixture',
                 review_rationale='fixture',reference_evidence=[{'fixture':True}],independent_reviewer_ids=['peer-a','peer-b'],reviewer_type='AI')
    with pytest.raises(ValueError,match='human'):validate_freeze(pack)
    for q in pack['questions']:q['reviewer_type']='independent_human'
    with pytest.raises(ValueError,match='negatives'):validate_freeze(pack)


def test_blind_label_import_requires_complete_grades_and_rationales(tmp_path):
    from evaluation.review_v7 import read_labels
    path=tmp_path/'review.csv';path.write_text('pair_id,grade,rationale\na,,\n')
    with pytest.raises(ValueError,match='Incomplete'):read_labels(path)
    path.write_text('pair_id,grade,rationale\na,2,Direct evidence\na,0,Duplicate\n')
    with pytest.raises(ValueError,match='Duplicate'):read_labels(path)


def test_blind_csv_text_does_not_execute_spreadsheet_formulas():
    from evaluation.retrieval_v7 import spreadsheet_text
    assert spreadsheet_text('=HYPERLINK("example")').startswith("'")
    assert spreadsheet_text(' -5 mg').startswith("'")
    assert spreadsheet_text('Protocol evidence')=='Protocol evidence'


def test_development_score_preserves_raw_agreement_and_excludes_negatives(tmp_path,monkeypatch):
    import json
    from evaluation import retrieval_v7
    monkeypatch.setattr(retrieval_v7,'ROOT',tmp_path)
    directory=tmp_path/'data/retrieval-v7';directory.mkdir(parents=True)
    dataset=tmp_path/'backend/evaluation/datasets';dataset.mkdir(parents=True)
    (dataset/'clinical-trial-passages-v3-development.json').write_text(json.dumps({'examples':[
        {'id':'positive','expected_answerable':True},{'id':'negative','expected_answerable':False}]}))
    (directory/'rankings.json').write_text(json.dumps({'pairs':[{'pair_id':'pair','question_id':'positive','point_id':'p'}],
        'rows':[{'question_id':qid,'candidates':count,'point_ids':['p'] if qid=='positive' else []}
                for count in [60,100] for qid in ['positive','negative']]}))
    paths=[]
    for name,grade in [('left',0),('right',2),('adjudicated',2)]:
        path=tmp_path/(name+'.csv');path.write_text(f'pair_id,grade,rationale\npair,{grade},Fixture review\n');paths.append(str(path))
    with pytest.raises(ValueError,match='adjudication'):retrieval_v7.score(paths[0],paths[1])
    retrieval_v7.score(*paths)
    result=json.loads((directory/'development-scores.json').read_text())
    assert result['agreement']['exact_agreement']==0
    assert result['metrics']['60']['1']['precision']==1
    assert 'pair,0' in (tmp_path/'left.csv').read_text()
