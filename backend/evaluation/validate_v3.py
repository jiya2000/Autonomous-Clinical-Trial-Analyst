"""Acceptance validator for v3 corpus, labels, numerical reports and live events."""
import hashlib
import json
from pathlib import Path
import statistics
import tarfile
from pypdf import PdfReader
from app.config import settings
from app.retrieval import get_client
from evaluation.validate_clinical_dataset import validate_indexed_dataset
from evaluation.corpus_audit_v3 import ROOT


def main():
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Require isolated v3 index and zero cloud budget')
    def load(name):return json.loads((ROOT/'docs'/name).read_text())
    preserved_v1=[]
    with tarfile.open(ROOT/'.handoff/project-checkpoint-2026-12-05.tar.gz') as archive:
        for member in archive:
            name=member.name
            if member.isfile() and (name.startswith('data/qdrant/') and not name.endswith('.lock') or name=='data/llamaparse-usage.sqlite3' or name.startswith('backend/evaluation/datasets/') and name.endswith('.json') or name.startswith('docs/clinical-')):
                assert hashlib.sha256(archive.extractfile(member).read()).hexdigest()==hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),name
                preserved_v1.append(name)
    datasets={}
    for name in ['clinical-trial-passages-v3-development.json','clinical-trial-passages-v3-fresh.json']:
        dataset=json.loads((ROOT/'backend/evaluation/datasets'/name).read_text())
        datasets[name]=validate_indexed_dataset(dataset,ROOT, frozen_questions_file='clinical-questions-fresh-v3.json' if 'fresh' in name else 'clinical-questions-frozen.json')
    manifest={s['sha256']:s for s in load('source-corpus.json')['sources']};client=get_client();count=0;readers={}
    for name,field in [('annotation-review-v3.json','new_reviews'),('fresh-annotation-review-v3.json','reviews')]:
        for j in load(name)[field]:
            point=client.retrieve(settings.clinical_collection,[j['point_id']])[0]
            content=point.payload['content'];assert hashlib.sha256(content.encode()).hexdigest()==j['content_sha256']
            sid=j['source_id']
            if sid not in readers:
                path=ROOT/'data/protocols'/manifest[sid]['relative_path'];assert hashlib.sha256(path.read_bytes()).hexdigest()==sid;readers[sid]=PdfReader(path)
            assert ' '.join(content.split('\n',1)[1].split()) in ' '.join(readers[sid].pages[j['reviewed_physical_page']-1].extract_text().split())
            count+=1
    fresh=load('fresh-retrieval-v3.json');assert fresh['queries']==12 and fresh['rounds']==3
    latency=load('retrieval-latency-v3.json');assert latency['result_cache_used'] is False
    before=statistics.median(latency['samples_ms']['baseline']);after=statistics.median(latency['samples_ms']['optimized'])
    assert abs((1-after/before)*100-latency['latency_reduction_percent'])<1e-9
    workflow=load('workflow-benchmark-v3-structured.json');assert workflow['valid_for_resume'] and workflow['rounds']==3
    speed=statistics.median(workflow['sequential_seconds'])/statistics.median(workflow['concurrent_seconds'])
    assert abs(speed-workflow['batch_speedup'])<1e-9
    for sample in workflow['samples']:
        assert len(sample['results'])==4 and sample['verified_answers']>0
        assert all(result['verification']['response_valid'] for result in sample['results'])
    live=load('live-integration-v3-structured.json');assert live['status']=='PASS' and live['websocket_queries']==2
    assert sum(e['type']=='done' for e in live['events'])==2
    frontend=load('frontend-integration-v3.json');assert frontend['status']=='PASS' and frontend['bundle_bytes']>100000
    corpus=load('pdf-ingestion-report-v3.json');assert corpus['status']=='PASS' and corpus['distinct_documents_indexed']==150
    report={'status':'PASS','datasets':datasets,'new_reviews_verified_against_original':count,
        'physical_pdf_pages':corpus['physical_pdf_pages'],'documents':corpus['distinct_documents_indexed'],
        'preserved_baseline_artifacts':corpus['baseline_artifacts_checked'],'v1_archive_files_verified':preserved_v1,'frontend_proxy_verified':True,'cloud_upload_budget':0,
        'latency_reduction_percent':latency['latency_reduction_percent'],'workflow_speedup':speed,
        'fresh_precision_at_5':fresh['mean_precision_at_k'],'fresh_hit_at_1':fresh['metrics']['hit_rate_at_1'],
        'claims':{'95_percent_precision_at_5':fresh['mean_precision_at_k']>=.95,
            '40_percent_uncached_latency_reduction':latency['latency_reduction_percent']>=40,
            '2x_workflow_speedup':speed>=2},'limitations':['AI labels are not independent human/clinician validation.','Top-one relevance on twelve questions is not general clinical accuracy.','Docker daemon unavailable; native runtime verified.']}
    (ROOT/'docs/verification-v3.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));print('VERDICT: PASS')


if __name__=='__main__':main()
