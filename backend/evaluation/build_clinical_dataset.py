"""Build a review pool from frozen questions and independently read PDF evidence.

This preparatory tool does not assign final clinical relevance labels. Rank and
score are hidden from the review pool. Final labels are saved separately.
"""
from __future__ import annotations
import hashlib
import html
import json
from pathlib import Path
import random
import re
import unicodedata
from app.retrieval import retrieve
from app.retrieval import get_client
from app.config import settings
from qdrant_client import models
from evaluation.clinical_questions import QUESTIONS


def normalize(text: str) -> str:
    text = html.unescape(unicodedata.normalize('NFKC', text))
    text = re.sub(r'[\u00ad\u2010-\u2015\u2212]', '-', text)
    return re.sub(r'\s+', ' ', text).strip()


def evidence_for(nct, patterns, originals):
    evidence = []
    for pattern in patterns:
        matches = []
        for source in originals[nct]:
            for page, text in enumerate(source['pages'], 1):
                match = re.search(pattern, normalize(text), re.I)
                if match:
                    matches.append({'source_id': source['source_id'], 'pdf_url': source['url'],
                        'physical_page': page, 'quote': match.group()})
        if not matches:
            raise ValueError(f'Question has no original-PDF evidence: {nct} {pattern}')
        evidence.extend(matches[:2])
    return evidence


def build_pool(trials, originals):
    by_trial = {t['nct_id']: t for t in trials}
    examples = []
    for i, (nct, category, query, answer, patterns) in enumerate(QUESTIONS, 1):
        trial = by_trial[nct]
        candidates = {p['id']: p for p in trial['points'] if any(
            re.search(pattern, normalize(p['payload']['content']), re.I) for pattern in patterns)}
        anchor_ids = sorted(candidates)
        results = retrieve(query, optimized=False, top_k=5)
        for result in results:
            candidates[result['id']] = {'id': result['id'], 'payload': result['payload']}
        # Deliberately include the known contradictory cloud-generated age passage.
        if i == 1:
            bad = next((p for p in trial['points'] if p['id'] == '5c361fae-1ba6-5da8-aaf6-f7fa5526b7de'), None)
            if bad is not None:
                candidates[bad['id']] = bad
        pool = list(candidates.values())
        random.Random(2027 + i).shuffle(pool)
        examples.append({'id': f'clinical-{i:03}', 'nct_id': nct, 'split': trial['split'],
            'category': category, 'query': query, 'reference_answer': answer,
            'reference_evidence': evidence_for(nct, patterns, originals),
            'candidate_anchor_ids': anchor_ids, 'candidates': pool})
        print(f'Prepared {i}/{len(QUESTIONS)}: {nct} ({len(pool)} passages)', flush=True)
    return examples


def collect_sources(root):
    from pypdf import PdfReader
    manifest = {s['sha256']: s for s in json.loads((root / 'docs/source-corpus.json').read_text())['sources']}
    trial_ids = list(dict.fromkeys(q[0] for q in QUESTIONS))
    trials, originals = [], {}
    for i, nct in enumerate(trial_ids):
        points, offset = [], None
        while True:
            batch, offset = get_client().scroll(settings.clinical_collection, scroll_filter=models.Filter(must=[
                models.FieldCondition(key='nct_id', match=models.MatchValue(value=nct))]),
                limit=256, offset=offset, with_vectors=False)
            points.extend(batch)
            if offset is None:
                break
        if not points:
            raise ValueError(f'Missing indexed trial {nct}')
        ids = sorted({p.payload['source_id'] for p in points})
        originals[nct] = []
        for digest in ids:
            meta = manifest[digest]
            path = root / 'data/protocols' / meta['relative_path']
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f'Original PDF checksum changed: {path}')
            originals[nct].append({'source_id': digest, 'url': meta['url'], 'path': str(path),
                'pages': [page.extract_text() or '' for page in PdfReader(path).pages]})
        points.sort(key=lambda p: (p.payload['source_id'], p.payload.get('chunk_index', 0)))
        trials.append({'nct_id': nct, 'title': manifest[ids[0]]['title'],
            'split': 'development' if i % 2 == 0 else 'heldout',
            'points': [{'id': str(p.id), 'payload': p.payload} for p in points]})
    return trials, originals


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', required=True, choices=['v1', 'v2'])
    version = parser.parse_args().version
    root = Path(__file__).resolve().parents[2]
    trials, originals = collect_sources(root)
    (root / f'data/eval-source-snapshot-{version}.json').write_text(json.dumps(trials, indent=2))
    (root / f'data/eval-original-pages-{version}.json').write_text(json.dumps(originals, indent=2))
    pool = build_pool(trials, originals)
    (root / f'data/eval-review-pool-{version}.json').write_text(json.dumps(pool, indent=2))
    frozen = [{'id': e['id'], 'query': e['query'], 'reference_answer': e['reference_answer'],
               'reference_evidence': e['reference_evidence'], 'split': e['split']} for e in pool]
    target = Path(__file__).parent / 'datasets/clinical-questions-frozen.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and json.loads(target.read_text()) != frozen:
        raise ValueError('Frozen questions changed: create a new dataset version instead of silently overwriting')
    if not target.exists():
        raise ValueError('Frozen questions must already exist; this tool only prepares versioned pools')
    print('Prepared review pool; labels are not final.')
