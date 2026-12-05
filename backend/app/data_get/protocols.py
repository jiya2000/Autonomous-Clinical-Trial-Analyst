"""Download a bounded, reproducible public protocol corpus from ClinicalTrials.gov."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import quote
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def session():
    s = requests.Session()
    s.headers['User-Agent'] = 'ClinicalTrialAnalystResearch/1.0'
    s.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])))
    return s


def replay_corpus(directory: Path, source_manifest: Path) -> dict:
    """Reproduce the pinned corpus instead of relying on changing API order."""
    expected = json.loads(source_manifest.read_text())
    directory.mkdir(parents=True, exist_ok=True)
    def one(entry):
        path = (directory / entry['relative_path']).resolve()
        if not path.is_relative_to(directory.resolve()):
            raise ValueError('Manifest path escapes corpus directory')
        if not entry['url'].startswith('https://cdn.clinicaltrials.gov/large-docs/'):
            raise ValueError('Manifest URL must reference the clinical-trial document CDN')
        if not path.exists():
            with session() as client:
                with client.get(entry['url'], timeout=(15, 90), stream=True) as response:
                    response.raise_for_status()
                    data = bytearray()
                    for block in response.iter_content(65536):
                        data.extend(block)
                        if len(data) > 30 * 1024 * 1024:
                            raise ValueError('PDF exceeds 30 MB download limit')
            if hashlib.sha256(data).hexdigest() != entry['sha256']:
                raise ValueError('Source document changed; checksum does not match pinned corpus')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError(f'Checksum mismatch: {path}')
        return entry
    with ThreadPoolExecutor(max_workers=3) as pool:
        sources = list(pool.map(one, expected['sources']))
    report = {**expected, 'sources': sources}
    (directory / 'downloads.json').write_text(json.dumps(report, indent=2))
    return report


def download_corpus(directory: Path, target: int = 150, condition: str = "diabetes") -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / 'downloads.json'
    entries = json.loads(manifest.read_text()).get('sources', []) if manifest.exists() else []
    valid = []
    seen = set()
    for entry in entries:
        path = directory / entry['relative_path']
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256']:
            if entry['sha256'] not in seen:
                valid.append(entry)
                seen.add(entry['sha256'])
    entries = valid
    api = session()
    page_token = None
    attempted = set()
    failures = []

    def fetch(item):
        nct_id, doc, title = item
        filename = doc.get('filename', '')
        if not re.fullmatch(r'NCT\d{8}', nct_id) or not re.fullmatch(r'[\w.-]+\.pdf', filename):
            return None
        url = f'https://cdn.clinicaltrials.gov/large-docs/{nct_id[-2:]}/{nct_id}/{quote(filename)}'
        path = directory / nct_id / filename
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                with session() as client:
                    with client.get(url, timeout=(15, 90), stream=True) as response:
                        response.raise_for_status()
                        data = bytearray()
                        for block in response.iter_content(65536):
                            data.extend(block)
                            if len(data) > 30 * 1024 * 1024:
                                raise ValueError('PDF exceeds 30 MB download limit')
                if not data.startswith(b'%PDF'):
                    raise ValueError('Response is not a PDF')
                path.write_bytes(data)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            from pypdf import PdfReader
            pages = len(PdfReader(path).pages)
            return {'nct_id': nct_id, 'title': title, 'url': url, 'relative_path': str(path.relative_to(directory)),
                    'sha256': digest, 'bytes': path.stat().st_size, 'pages': pages}
        except Exception as exc:
            return {'error': str(exc), 'url': url}

    while len(entries) < target:
        params = {'query.term': 'AREA[LargeDocHasProtocol]true', 'query.cond': condition,
                  'pageSize': 100, 'format': 'json'}
        if page_token:
            params['pageToken'] = page_token
        response = api.get('https://clinicaltrials.gov/api/v2/studies', params=params, timeout=60)
        response.raise_for_status()
        data = response.json()
        candidates = []
        for study in data.get('studies', []):
            ident = study['protocolSection']['identificationModule']
            for doc in study.get('documentSection', {}).get('largeDocumentModule', {}).get('largeDocs', []):
                key = (ident['nctId'], doc.get('filename'))
                if doc.get('hasProtocol') and key not in attempted:
                    candidates.append((ident['nctId'], doc, ident.get('officialTitle') or ident.get('briefTitle')))
                    attempted.add(key)
        # Avoid downloading beyond the requested bound. Duplicate PDFs may require later pages.
        with ThreadPoolExecutor(max_workers=3) as pool:
            for entry in pool.map(fetch, candidates[:target - len(entries)]):
                if not entry:
                    continue
                if 'error' in entry:
                    failures.append(entry)
                elif entry['sha256'] not in seen:
                    seen.add(entry['sha256'])
                    entries.append(entry)
                    print(f"Downloaded {len(entries)}/{target}: {entry['nct_id']} ({entry['pages']} pages)", flush=True)
                manifest.write_text(json.dumps({'sources': entries, 'failures': failures}, indent=2))
        page_token = data.get('nextPageToken')
        if not page_token:
            break
        time.sleep(.3)
    report = {'source': 'ClinicalTrials.gov API v2 and public protocol CDN', 'condition': condition,
        'distinct_downloaded_pdfs': len(entries), 'physical_pdf_pages': sum(e['pages'] for e in entries),
        'sources': entries, 'failures': failures}
    manifest.write_text(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--directory', type=Path, default=Path('../data/protocols'))
    p.add_argument('--target', type=int, default=150, choices=range(1, 501))
    p.add_argument('--condition', default='diabetes')
    p.add_argument('--from-manifest', type=Path)
    a = p.parse_args()
    r = replay_corpus(a.directory, a.from_manifest) if a.from_manifest else download_corpus(a.directory, a.target, a.condition)
    print(f"Downloaded {r['distinct_downloaded_pdfs']} distinct PDFs; {r['physical_pdf_pages']} pages (not yet indexed).")
    if r['distinct_downloaded_pdfs'] < a.target:
        raise SystemExit(1)
