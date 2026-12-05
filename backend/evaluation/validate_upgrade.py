"""Verify isolated repair, annotation fingerprints and preserved baseline archive."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tarfile
from pypdf import PdfReader
from qdrant_client import models
from app.config import settings
from app.retrieval import get_client
from evaluation.upgrade_retrieval import ROOT, SOURCE, guard
from evaluation.validate_clinical_dataset import validate_indexed_dataset


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    guard()
    archive_dir = ROOT / '.handoff'
    metadata = json.loads((archive_dir / 'archive-verification.json').read_text())
    archive = archive_dir / metadata['archive']
    assert digest(archive.read_bytes()) == metadata['sha256']
    preserved = []
    with tarfile.open(archive) as bundle:
        for member in bundle:
            name = member.name
            if member.isfile() and (name.startswith('data/qdrant/') and not name.endswith('.lock')
                    or name == 'data/llamaparse-usage.sqlite3'
                    or name.startswith('backend/evaluation/datasets/') and name.endswith('.json')
                    or name.startswith('docs/clinical-')):
                assert digest(bundle.extractfile(member).read()) == digest((ROOT / name).read_bytes()), name
                preserved.append(name)
    with sqlite3.connect(f'file:{ROOT / "data/llamaparse-usage.sqlite3"}?mode=ro', uri=True) as db:
        reserved, documents = db.execute('SELECT SUM(pages), COUNT(*) FROM parses').fetchone()
    assert reserved == 20 and documents == 4
    dataset = json.loads((ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v2.json').read_text())
    indexed = validate_indexed_dataset(dataset, ROOT)
    pooled_path = ROOT / 'backend/evaluation/datasets/clinical-trial-passages-v2-heldout-pooled.json'
    pooled_validation = validate_indexed_dataset(json.loads(pooled_path.read_text()), ROOT) if pooled_path.exists() else None
    audit_path = ROOT / 'data/source-quarantine-v2.json'
    audit = json.loads(audit_path.read_text())
    client = get_client()
    assert not client.retrieve(settings.clinical_collection, [p['id'] for p in audit])
    points, _ = client.scroll(settings.clinical_collection, scroll_filter=models.Filter(must=[
        models.FieldCondition(key='source_id', match=models.MatchValue(value=SOURCE))]), limit=1000)
    pdf = ROOT / 'data/protocols/NCT01729156/Prot_000.pdf'
    assert digest(pdf.read_bytes()) == SOURCE
    reader = PdfReader(pdf)
    assert len(points) == 29
    assert 'Age 50-70 year' in reader.pages[4].extract_text()
    for point in points:
        payload = point.payload
        assert payload['parser'] == 'pypdf' and payload['evidence_type'] == 'local_pdf_text'
        page = int(payload['section_header'].split()[-1])
        content = payload['content'].split('\n', 1)[1]
        assert ' '.join(content.split()) in ' '.join(reader.pages[page-1].extract_text().split())
    manifest = {s['sha256']: s for s in json.loads((ROOT / 'docs/source-corpus.json').read_text())['sources']}
    review_count = 0
    for filename, field in [('annotation-review-v2.json', 'new_reviews'), ('heldout-annotation-review-v2.json', 'reviews')]:
        for review in json.loads((ROOT / 'docs' / filename).read_text())[field]:
            point = client.retrieve(settings.clinical_collection, [review['point_id']])[0]
            content = point.payload['content']
            assert digest(content.encode()) == review['content_sha256']
            path = ROOT / 'data/protocols' / manifest[review['source_id']]['relative_path']
            assert digest(path.read_bytes()) == review['source_id']
            page_text = PdfReader(path).pages[review['reviewed_physical_page']-1].extract_text()
            assert ' '.join(content.split('\n', 1)[1].split()) in ' '.join(page_text.split())
            review_count += 1
    report = {'status': 'PASS', 'preserved_files': preserved, 'reserved_cloud_pages': reserved,
              'cloud_documents': documents, 'cloud_upload_budget': settings.llama_cloud_page_budget,
              'repaired_chunks_verified_against_original': len(points), 'quarantined_chunks_removed': len(audit),
              'v2_indexed_dataset': indexed, 'heldout_pooled_dataset': pooled_validation,
              'new_review_passages_checked_against_pdf': review_count}
    (ROOT / 'docs/upgrade-validation-v2.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print('VERDICT: PASS')


if __name__ == '__main__':
    main()
