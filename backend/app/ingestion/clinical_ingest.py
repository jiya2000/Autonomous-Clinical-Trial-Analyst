"""PDF/Markdown ingestion using the same unnamed-vector/content schema as retrieval."""
from __future__ import annotations

import asyncio
import hashlib
import os
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import models
from app.config import settings
from app.retrieval import embed_texts, ensure_collection, get_client, invalidate_cache
from app.ingestion.cloud_budget import CloudPageBudget, single_upload_guard


def chunk_markdown(markdown_text: str, max_words: int = 160, overlap: int = 24) -> list[dict]:
    if max_words < 1 or not 0 <= overlap < max_words:
        raise ValueError("Require max_words > overlap >= 0")
    chunks = []
    header = ""
    words: list[str] = []

    def flush():
        for start in range(0, len(words), max_words - overlap):
            text = " ".join(words[start:start + max_words])
            if text:
                chunks.append({"header": header, "text": text})
            if start + max_words >= len(words):
                break

    for line in markdown_text.splitlines():
        if re.match(r"^#{1,6}\s", line):
            flush()
            words = []
            header = line.lstrip("# ").strip()
        else:
            words.extend(line.split())
    flush()
    return chunks


def index_protocol_markdown(markdown_text: str, nct_id: str | None = None,
        client=None, collection_name: str | None = None, *, source_id: str | None = None,
        metadata: dict | None = None, chunking_strategy: str = "fixed") -> dict:
    client = client if client is not None else get_client()
    collection = collection_name or settings.clinical_collection
    ensure_collection(client, collection)
    source_id = source_id or hashlib.sha256(markdown_text.encode()).hexdigest()
    removed = []
    if chunking_strategy == 'fixed':
        chunks = chunk_markdown(markdown_text)
    elif chunking_strategy in ['sections-v4', 'sections-v4b']:
        from app.ingestion.sections import chunk_section_markdown
        chunks, removed = chunk_section_markdown(markdown_text, refined=chunking_strategy == 'sections-v4b')
    else:
        raise ValueError('Unknown chunking strategy')
    if not chunks:
        raise ValueError("Document has no extractable text; nothing indexed")
    ids = []
    for start in range(0, len(chunks), 32):
        group = chunks[start:start + 32]
        texts = [(c["header"] + "\n" + c["text"]).strip() for c in group]
        vectors = embed_texts(texts)
        points = []
        for index, (chunk, content, vector) in enumerate(zip(group, texts, vectors), start):
            identity = f"{source_id}:{index}" if chunking_strategy == 'fixed' else f"{source_id}:{chunking_strategy}:{index}"
            point_id = str(uuid5(NAMESPACE_URL, identity))
            ids.append(point_id)
            chunk_metadata = {k:v for k,v in chunk.items() if k not in ["header", "text"]}
            payload = {**(metadata or {}), **chunk_metadata, "source_id": source_id, "nct_id": nct_id,
                "section_header": chunk["header"], "chunk_index": index,
                "content": content, "title": (metadata or {}).get("title") or nct_id or "Clinical protocol"}
            points.append(models.PointStruct(id=point_id, vector=vector, payload=payload))
        client.upsert(collection, points=points, wait=True)
    # Remove every older point for this source, including versioned IDs from repairs,
    # only after the complete replacement has been indexed successfully.
    client.delete(collection, points_selector=models.FilterSelector(filter=models.Filter(
        must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=source_id))],
        must_not=[models.HasIdCondition(has_id=ids)])), wait=True)
    invalidate_cache()
    return {"source_id": source_id, "nct_id": nct_id, "chunks": len(ids), "point_ids": ids,
        "chunking_strategy": chunking_strategy, "removed_layout_lines": removed}


def ingest_markdown_file(path: str | Path, nct_id: str | None = None) -> dict:
    path = Path(path)
    return index_protocol_markdown(path.read_text(encoding="utf-8"), nct_id,
        metadata={"source_file": path.name, "parser": "markdown"})


async def parse_pdf(pdf_path: str | Path, parser: str = "llamaparse") -> tuple[str, int]:
    from pypdf import PdfReader
    path = Path(pdf_path)

    def read_local():
        reader = PdfReader(path)
        if parser == "pypdf":
            return "\n\n".join(f"# Page {i}\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages, 1)), len(reader.pages)
        return "", len(reader.pages)

    local_text, pages = await asyncio.to_thread(read_local)
    if parser == "pypdf":
        return local_text, pages
    if parser != "llamaparse":
        raise ValueError("parser must be llamaparse or pypdf")
    key = os.getenv("LLAMA_CLOUD_API_KEY") or (settings.llama_cloud_api_key.get_secret_value() if settings.llama_cloud_api_key else None)
    if not key:
        raise RuntimeError("Configure LLAMA_CLOUD_API_KEY locally to use LlamaParse; or explicitly choose --parser pypdf.")
    from llama_parse import LlamaParse
    import httpx
    budget = CloudPageBudget(settings.llama_cloud_budget_ledger,
        settings.llama_cloud_page_budget, settings.llama_cloud_max_document_pages)
    digest = await asyncio.to_thread(lambda: hashlib.sha256(path.read_bytes()).hexdigest())
    cached = await asyncio.to_thread(budget.reserve, digest, pages)
    if cached is not None:
        return cached, pages
    try:
        async with httpx.AsyncClient(event_hooks={'request': [single_upload_guard()]}) as client:
            engine = LlamaParse(api_key=key, result_type="markdown", custom_client=client,
                parse_mode='parse_page_with_llm', premium_mode=False, auto_mode=False,
                num_workers=1, max_pages=pages, ignore_errors=False, check_for_updates=False,
                parsing_instruction="Preserve protocol headings, eligibility criteria, outcomes and assessment tables.")
            docs = await engine.aload_data(str(path))
        text = "\n\n".join(d.text for d in docs if getattr(d, "text", None))
        if not text.strip():
            raise ValueError("LlamaParse returned no text")
        await asyncio.to_thread(budget.finish, digest, text)
    except BaseException:
        # A timed-out/cancelled request may already be billable; never refund it automatically.
        await asyncio.to_thread(budget.finish, digest, None)
        raise
    return text, pages


def parse_protocol_pdf_to_markdown(pdf_path: str | Path, extra_instructions=None) -> str:
    return asyncio.run(parse_pdf(pdf_path))[0]


def ingest_pdf_with_llamaparse(pdf_path: str | Path, nct_id: str | None = None) -> dict:
    path = Path(pdf_path)
    text, pages = asyncio.run(parse_pdf(path))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return index_protocol_markdown(text, nct_id, source_id=digest,
        metadata={"source_file": path.name, "page_count": pages, "parser": "llamaparse"})
