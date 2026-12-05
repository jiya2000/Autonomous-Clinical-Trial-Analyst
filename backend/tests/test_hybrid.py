import numpy as np
import pytest
from qdrant_client import QdrantClient, models
from app import hybrid, retrieval
from app.config import settings


def test_fusion_deduplicates_and_rewards_agreement():
    a={'id':'a','score':.8,'payload':{'content':'x'}}
    b={'id':'b','score':.9,'payload':{'content':'y'}}
    rows=hybrid.fuse([a,b],[b],5)
    assert [d['id'] for d in rows]==['b','a']
    assert rows[0]['dense_score']==.9 and rows[0]['lexical_score']==.9
    rows[0]['payload']['content']='changed'
    assert b['payload']['content']=='y'


def test_local_dense_matches_qdrant_and_filters_trials(monkeypatch):
    client=QdrantClient(':memory:')
    client.create_collection('c',vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE))
    for i,trial in enumerate(['NCT00000001','NCT00000001','NCT00000002']):
        vector=[0.]*384;vector[i]=1.
        client.upsert('c',[models.PointStruct(id=i,vector=vector,payload={'nct_id':trial,'content':['adults age 18','study stopped adverse events','adults age 18'][i]})])
    query=[.8,.6]+[0.]*382
    index=hybrid.get_index(client,'c',('NCT00000001',),identity='test')
    expected=client.query_points('c',query=query,query_filter=hybrid.trial_filter(('NCT00000001',)),limit=5).points
    actual=index.dense(query,5)
    assert [str(p.id) for p in expected]==[p['id'] for p in actual]
    assert np.allclose([p.score for p in expected],[p['score'] for p in actual],atol=1e-6)
    assert index.lexical('adverse event stopping',5)[0]['id']=='1'
    empty=hybrid.get_index(client,'c',('NCT99999999',),identity='test')
    assert empty.dense(query,5)==[] and empty.lexical('age',5)==[]
    hybrid.clear();client.close()


def test_noise_filter_preserves_numeric_clinical_text():
    assert hybrid.is_noise('Eligibility ........ 4\nSafety ......... 9')
    assert not hybrid.is_noise('Study stops when ≥3 subjects have grade 3 or above AEs.')
    assert not hybrid.is_noise('HbA1c >8.5%; dose 0.05 ml/cm2; age 50–70.')


def test_hybrid_cache_invalidated_on_ingestion():
    hybrid._cache['sentinel']=(0,None)
    retrieval.invalidate_cache()
    assert not hybrid._cache
