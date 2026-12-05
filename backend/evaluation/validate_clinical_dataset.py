"""Verify frozen questions, PDF citations and live indexed passage fingerprints."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from pypdf import PdfReader
from qdrant_client import models
from app.config import settings
from app.retrieval import get_client
from evaluation.build_clinical_dataset import normalize
from evaluation.judgments import validate_clinical_dataset


def validate_indexed_dataset(dataset: dict, root: Path, *, frozen_questions_file: str = 'clinical-questions-frozen.json') -> dict:
    validate_clinical_dataset(dataset)
    frozen_name = frozen_questions_file
    if Path(frozen_name).name != frozen_name:
        raise ValueError('Frozen questions must be a dataset filename')
    frozen_path = root / 'backend/evaluation/datasets' / frozen_name
    if hashlib.sha256(frozen_path.read_bytes()).hexdigest() != dataset['frozen_questions_sha256']:
        raise ValueError('Frozen question fingerprint mismatch')
    frozen = {e['id']: e for e in json.loads(frozen_path.read_text())}
    manifest = {s['sha256']: s for s in json.loads((root / 'docs/source-corpus.json').read_text())['sources']}
    readers, texts, labels = {}, {}, {}
    references = 0
    for example in dataset['examples']:
        if example['expected_answerable']:
            if {k: example[k] for k in frozen[example['id']]} != frozen[example['id']]:
                raise ValueError('Question changed after freezing')
        else:
            count = get_client().count(settings.clinical_collection, count_filter=models.Filter(must=[
                models.FieldCondition(key='nct_id', match=models.MatchValue(value=example['nct_id']))]), exact=True).count
            if count:
                raise ValueError('Missing-trial control is now in the corpus')
        for evidence in example['reference_evidence']:
            digest = evidence['source_id']
            meta = manifest[digest]
            if meta['nct_id'] != example['nct_id']:
                raise ValueError('Reference PDF belongs to another trial')
            if digest not in readers:
                path = root / 'data/protocols' / meta['relative_path']
                if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError('Original PDF checksum mismatch')
                readers[digest] = PdfReader(path)
            key = (digest, evidence['physical_page'])
            if key not in texts:
                texts[key] = normalize(readers[digest].pages[key[1] - 1].extract_text() or '')
            if normalize(evidence['quote']) not in texts[key]:
                raise ValueError('Quote not found on cited PDF page')
            references += 1
        for judgment in example['judgments']:
            pid = judgment['point_id']
            if pid in labels and labels[pid]['content_sha256'] != judgment['content_sha256']:
                raise ValueError('Inconsistent passage fingerprints')
            labels[pid] = judgment
    points = get_client().retrieve(settings.clinical_collection, list(labels), with_payload=True)
    if len(points) != len(labels):
        raise ValueError('Judged point IDs are missing')
    for point in points:
        label = labels[str(point.id)]
        if hashlib.sha256(point.payload['content'].encode()).hexdigest() != label['content_sha256']:
            raise ValueError('Indexed passage changed since annotation')
        if point.payload['source_id'] != label['source_id']:
            raise ValueError('Indexed source identity changed')
    return {'status': 'PASS', 'questions': len(dataset['examples']),
        'answerable_questions': sum(e['expected_answerable'] for e in dataset['examples']),
        'missing_trial_controls': sum(not e['expected_answerable'] for e in dataset['examples']),
        'original_pdfs_verified': len(readers), 'pdf_reference_spans_verified': references,
        'unique_judged_passages_verified': len(points),
        'question_passage_judgments': sum(len(e['judgments']) for e in dataset['examples']),
        'reviewer_type': dataset['annotation']['reviewer_type'],
        'clinician_validated': dataset['annotation']['clinician_validated'], 'cloud_requests_made': 0}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', type=Path, default=Path('evaluation/datasets/clinical-trial-passages-v1.json'))
    p.add_argument('--output', type=Path, default=Path('../docs/clinical-dataset-validation.json'))
    a = p.parse_args()
    result = validate_indexed_dataset(json.loads(a.dataset.read_text()), Path(__file__).resolve().parents[2])
    a.output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    print('VERDICT: PASS')
