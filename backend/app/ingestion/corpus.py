"""Concurrent PDF ingestion with a resumable, content-deduplicated audit manifest."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time
import os
from app.config import settings
from app.ingestion.clinical_ingest import index_protocol_markdown, parse_pdf
from app.retrieval import ensure_collection, get_client
from app.ingestion.cloud_budget import CloudPageBudget


async def ingest_corpus(directory: Path, manifest: Path, parser: str, concurrency: int) -> dict:
    ensure_collection()
    files = sorted(directory.rglob("*.pdf"))
    previous = json.loads(manifest.read_text()) if manifest.exists() else {}
    entries = {e["sha256"]: e for e in previous.get("sources", [])}
    slots = asyncio.Semaphore(concurrency)
    # Qdrant embedded writes and local embedding inference are serialized;
    # parsing/network I/O overlaps, with bounded in-flight files.
    index_lock = asyncio.Lock()
    seen = set()
    started = time.perf_counter()
    cloud_enabled = bool(settings.llama_cloud_page_budget and
        (os.getenv('LLAMA_CLOUD_API_KEY') or settings.llama_cloud_api_key))

    def save():
        report = {"collection": settings.clinical_collection, "sources": list(entries.values())}
        manifest.parent.mkdir(parents=True, exist_ok=True)
        temporary = manifest.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2))
        temporary.replace(manifest)

    async def one(path):
        async with slots:
            digest = await asyncio.to_thread(lambda: hashlib.sha256(path.read_bytes()).hexdigest())
            if digest in seen:
                return
            seen.add(digest)
            old = entries.get(digest, {})
            reusable = False
            if old.get("status") == "indexed" and previous.get("collection") == settings.clinical_collection:
                points = await asyncio.to_thread(get_client().retrieve, settings.clinical_collection, old["point_ids"], with_payload=False)
                if len(points) == old["chunks"]:
                    reusable = True
            if reusable and (old.get('parser') == parser or
                    (parser == 'hybrid' and (old.get('parser') == 'llamaparse' or not cloud_enabled or
                     old.get('pages', 0) > settings.llama_cloud_max_document_pages))):
                    return
            try:
                actual_parser = parser
                fallback_reason = None
                if parser == 'hybrid':
                    actual_parser = 'llamaparse' if cloud_enabled else 'pypdf'
                print(f"Parsing {path.parent.name}/{path.name} with {actual_parser}", flush=True)
                try:
                    text, pages = await parse_pdf(path, actual_parser)
                except Exception as exc:
                    if parser != 'hybrid' or actual_parser != 'llamaparse':
                        raise
                    fallback_reason = type(exc).__name__
                    if reusable:
                        # Preserve already indexed local data when cloud is capped/unavailable.
                        entries[digest]['cloud_fallback_reason'] = fallback_reason
                        save()
                        return
                    actual_parser = 'pypdf'
                    text, pages = await parse_pdf(path, actual_parser)
                print(f"Parsed {path.parent.name}/{path.name}: {pages} pages; indexing", flush=True)
                nct_id = next((p for p in path.parts if p.startswith("NCT") and len(p) == 11), None)
                async with index_lock:
                    result = await asyncio.to_thread(index_protocol_markdown, text, nct_id,
                        source_id=digest, metadata={"source_file": str(path), "parser": actual_parser, "page_count": pages})
                entries[digest] = {**result, "sha256": digest, "path": str(path), "parser": actual_parser,
                    "cloud_fallback_reason": fallback_reason,
                    "pages": pages, "status": "indexed"}
                print(f"Indexed {path.name}: {pages} pages, {result['chunks']} chunks", flush=True)
            except Exception as exc:
                entries[digest] = {"sha256": digest, "path": str(path), "parser": parser,
                    "status": "failed", "error": str(exc)}
                print(f"FAILED {path}: {exc}", flush=True)
            save()

    await asyncio.gather(*(one(p) for p in files))
    current = [entries[digest] for digest in seen]
    successful = [e for e in current if e["status"] == "indexed"]
    report = {"collection": settings.clinical_collection, "parser": parser,
        "parser_documents": {name: sum(e['parser'] == name for e in successful) for name in ['llamaparse', 'pypdf']},
        "distinct_documents_indexed": len(successful), "physical_pdf_pages": sum(e["pages"] for e in successful),
        "chunks": sum(e["chunks"] for e in successful), "failed": len(current) - len(successful),
        "duration_seconds": time.perf_counter() - started,
        "targets": {"150_documents": len(successful) >= 150, "500_pages": sum(e["pages"] for e in successful) >= 500},
        "sources": current}
    if parser in ['llamaparse', 'hybrid']:
        report['cloud_budget'] = CloudPageBudget(settings.llama_cloud_budget_ledger,
            settings.llama_cloud_page_budget, settings.llama_cloud_max_document_pages).usage()
    manifest.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--manifest", type=Path, default=Path("../docs/pdf-ingestion-report.json"))
    p.add_argument("--parser", choices=["llamaparse", "pypdf", "hybrid"], default="hybrid")
    p.add_argument("--concurrency", type=int, default=settings.ingestion_concurrency, choices=range(1, 9))
    a = p.parse_args()
    if not a.directory.is_dir():
        p.error("PDF directory does not exist")
    if a.parser == "llamaparse":
        if not (os.getenv("LLAMA_CLOUD_API_KEY") or settings.llama_cloud_api_key):
            p.error("Configure LLAMA_CLOUD_API_KEY before LlamaParse ingestion")
        if not settings.llama_cloud_page_budget:
            p.error('Cloud parsing is disabled: set LLAMA_CLOUD_PAGE_BUDGET (maximum 20) after checking your free credits')
    r = asyncio.run(ingest_corpus(a.directory, a.manifest, a.parser, a.concurrency))
    print(json.dumps({k: v for k, v in r.items() if k != "sources"}, indent=2))
    if r["failed"]:
        raise SystemExit(1)
