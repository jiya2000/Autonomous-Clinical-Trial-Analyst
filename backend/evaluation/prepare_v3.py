"""Copy v2 and quarantine remaining unverified cloud text; use original PDFs locally."""
import asyncio
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import portalocker
from qdrant_client import QdrantClient, models
from app.config import settings
from app.ingestion.clinical_ingest import index_protocol_markdown, parse_pdf

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / 'data/qdrant-v3'


def main():
    if settings.llama_cloud_page_budget != 0 or TARGET.exists():
        raise ValueError('Requires cloud disabled and a new v3 target')
    source = ROOT / 'data/qdrant-repaired-v2'
    with portalocker.Lock(str(source / '.lock'), mode='a+b', timeout=0):
        shutil.copytree(source,TARGET,ignore=shutil.ignore_patterns('.lock'))
    client = QdrantClient(path=str(TARGET))
    with sqlite3.connect(f'file:{ROOT / "data/llamaparse-usage.sqlite3"}?mode=ro', uri=True) as db:
        cached = {row[0]:row[1] for row in db.execute('SELECT digest, content FROM parses')}
    manifest = json.loads((ROOT/'docs/source-corpus.json').read_text())['sources']
    report, raw = [], []
    try:
        for src in manifest:
            digest = src['sha256']
            if digest not in cached:
                continue
            pdf = ROOT/'data/protocols'/src['relative_path']
            assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
            points,_=client.scroll(settings.clinical_collection,scroll_filter=models.Filter(must=[
                models.FieldCondition(key='source_id',match=models.MatchValue(value=digest))]),limit=1000)
            if not any(p.payload.get('parser')=='llamaparse' for p in points):
                continue
            raw.append({'source_id':digest,'cached_cloud_markdown':cached[digest],
                        'indexed_points':[{'id':str(p.id),'payload':p.payload} for p in points]})
            text,pages=asyncio.run(parse_pdf(pdf,'pypdf'))
            (ROOT/'data'/f"original-local-v3-{src['nct_id']}.md").write_text(text)
            result=index_protocol_markdown(text,src['nct_id'],client=client,source_id=digest+':source-v3',
                metadata={'parser':'pypdf','source_file':str(pdf),'source_url':src['url'],
                    'original_pdf_sha256':digest,'page_count':pages,'evidence_type':'local_pdf_text','corpus_version':'v3'})
            client.set_payload(settings.clinical_collection,{'source_id':digest},points=result['point_ids'])
            client.delete(settings.clinical_collection,models.PointIdsList(points=[p.id for p in points]),wait=True)
            report.append({'nct_id':src['nct_id'],'source_id':digest,'pages':pages,'removed_cloud_chunks':len(points),
                'local_chunks':result['chunks'],'reason':'Cloud text not established as verbatim evidence; locally replace whole source rather than patch clinical facts.'})
        (ROOT/'data/cloud-quarantine-v3.json').write_text(json.dumps(raw,indent=2))
        (ROOT/'docs/source-audit-v3.json').write_text(json.dumps({'sources':report,
            'policy':'All four original cloud outputs preserved; only original-PDF text used as evidence in v3.',
            'cloud_uploads':0,'ledger_unchanged':True,'points':client.count(settings.clinical_collection).count},indent=2))
    finally:
        client.close()


if __name__=='__main__':main()
