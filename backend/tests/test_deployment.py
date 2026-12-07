import json
from pathlib import Path
from app.config import settings
from app.evidence import OriginalPDFs

ROOT=Path(__file__).resolve().parents[2]


def test_configured_manifest_and_pdf_directory_are_used(monkeypatch,tmp_path):
    manifest=tmp_path/'manifest.json';manifest.write_text(json.dumps({'sources':[]}))
    monkeypatch.setattr(settings,'source_manifest_path',manifest)
    monkeypatch.setattr(settings,'original_pdf_root',tmp_path/'originals')
    originals=OriginalPDFs()
    assert originals.pdf_root==tmp_path/'originals' and originals.sources=={}


def test_nginx_routes_collection_and_run_descendants():
    config=(ROOT/'frontend/nginx.conf').read_text()
    assert 'location = /runs { proxy_pass http://backend:8000; }' in config
    assert 'location /runs/ { proxy_pass http://backend:8000; }' in config


def test_compose_source_paths_match_read_only_manifest_mount():
    config=(ROOT/'docker-compose.yml').read_text()
    assert 'SOURCE_MANIFEST_PATH: /reports/source-corpus.json' in config
    assert 'ORIGINAL_PDF_ROOT: /data/protocols' in config
    assert './docs:/reports:ro' in config
