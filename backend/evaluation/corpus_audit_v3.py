"""Fingerprint indexed evidence and verify corpus size and preservation constraints."""
import hashlib
import json
from pathlib import Path
import sqlite3
from pypdf import PdfReader
from app.config import settings
from app.retrieval import get_client

ROOT=Path(__file__).resolve().parents[2]


def indexed_snapshot():
    client=get_client();rows=[];sources={};offset=None
    while True:
        batch,offset=client.scroll(settings.clinical_collection,limit=512,offset=offset,with_payload=True)
        for p in batch:
            payload=p.payload
            row={'id':str(p.id),'source_id':payload['source_id'],'content_sha256':hashlib.sha256(payload['content'].encode()).hexdigest()}
            rows.append(row)
            source=sources.setdefault(payload['source_id'],{'point_ids':[],'parsers':set()})
            source['point_ids'].append(str(p.id));source['parsers'].add(payload.get('parser','unknown'))
        if offset is None:break
    signature=hashlib.sha256(json.dumps(sorted(rows,key=lambda p:p['id']),sort_keys=True).encode()).hexdigest()
    return rows,sources,signature


def main():
    if Path(settings.qdrant_path or '').resolve()!=ROOT/'data/qdrant-v3' or settings.llama_cloud_page_budget:
        raise ValueError('Requires isolated v3 and disabled uploads')
    rows,indexed,signature=indexed_snapshot()
    manifest=json.loads((ROOT/'docs/source-corpus.json').read_text())['sources'];sources=[]
    for meta in manifest:
        pdf=ROOT/'data/protocols'/meta['relative_path'];assert hashlib.sha256(pdf.read_bytes()).hexdigest()==meta['sha256']
        assert len(PdfReader(pdf).pages)==meta['pages']
        live=indexed[meta['sha256']]
        sources.append({'sha256':meta['sha256'],'nct_id':meta['nct_id'],'pages':meta['pages'],'point_ids':live['point_ids'],
            'chunks':len(live['point_ids']),'parser':'pypdf','observed_parsers':sorted(live['parsers']),'status':'indexed'})
    assert len(sources)==150 and sum(s['pages'] for s in sources)==10775
    old=json.loads((ROOT/'data/pre-v3-preservation.json').read_text())
    immutable=[name for name in old if name.startswith('data/') or name.startswith('docs/') and not name.endswith('upgrade-policy-v3.json') or name.startswith('backend/evaluation/datasets/') and name.endswith('.json')]
    for name in immutable:
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==old[name],f'Baseline modified: {name}'
    with sqlite3.connect(f'file:{ROOT / "data/llamaparse-usage.sqlite3"}?mode=ro',uri=True) as db:
        pages,documents=db.execute('SELECT SUM(pages),COUNT(*) FROM parses').fetchone()
    assert pages==20 and documents==4
    report={'status':'PASS','collection':settings.clinical_collection,'index_path':settings.qdrant_path,
        'corpus_fingerprint':signature,'distinct_documents_indexed':len(sources),'physical_pdf_pages':sum(s['pages'] for s in sources),
        'chunks':len(rows),'sources':sources,'baseline_artifacts_checked':len(immutable),
        'cloud_upload_budget':0,'ledger_reserved_pages':pages,'cloud_documents':documents,'llamaparse_integration':'Original four cached parses and capped ingestion path preserved; v3 evidence uses original-PDF local extraction.'}
    (ROOT/'docs/pdf-ingestion-report-v3.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='sources'},indent=2));print('VERDICT: PASS')


if __name__=='__main__':main()
