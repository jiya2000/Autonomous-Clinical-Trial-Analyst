"""Shared vector schema; imports do not load models or contact services."""
from __future__ import annotations

from collections import OrderedDict
import atexit
from copy import deepcopy
from functools import lru_cache
import threading
import time
import re
from typing import Any

from qdrant_client import QdrantClient, models
from .config import settings
from . import hybrid

EMBED_DIM = 384
_model_lock = threading.Lock()
_cache_lock = threading.Lock()
_client_lock = threading.Lock()
_cache: OrderedDict[tuple, tuple[float, list[dict]]] = OrderedDict()
_generation = 0


@lru_cache(maxsize=1)
def _get_client() -> QdrantClient:
    if settings.qdrant_path:
        client = QdrantClient(path=settings.qdrant_path)
    else:
        client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=30)
    atexit.register(client.close)
    return client


def get_client() -> QdrantClient:
    # lru_cache alone permits simultaneous cache misses. Embedded Qdrant must
    # only be opened once, including the first concurrent cold requests.
    with _client_lock:
        return _get_client()


@lru_cache(maxsize=1)
def get_embedder():
    from sentence_transformers import SentenceTransformer
    if settings.local_inference_threads:
        import torch
        torch.set_num_threads(settings.local_inference_threads)
    return SentenceTransformer(settings.embedding_model, device=settings.inference_device)


@lru_cache(maxsize=1)
def get_reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(settings.reranker_model, device=settings.inference_device)


def embed_texts(texts: list[str]) -> list[list[float]]:
    with _model_lock:
        return get_embedder().encode(texts, batch_size=32, normalize_embeddings=True).tolist()


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def ensure_collection(client: QdrantClient | None = None, collection: str | None = None) -> None:
    client = client if client is not None else get_client()
    collection = collection or settings.clinical_collection
    if not client.collection_exists(collection):
        client.create_collection(collection, vectors_config=models.VectorParams(size=EMBED_DIM, distance=models.Distance.COSINE))
    vectors = client.get_collection(collection).config.params.vectors
    if isinstance(vectors, dict) or vectors.size != EMBED_DIM:
        raise ValueError(f"Collection {collection!r} has an incompatible schema; use a new collection.")


def invalidate_cache() -> None:
    global _generation
    hybrid.clear()
    with _cache_lock:
        _generation += 1
        _cache.clear()


def semantic_query(query: str) -> str:
    if not settings.retrieval_strip_nct:
        return query
    stripped = re.sub(r"\bNCT\d{8}\b", " ", query, flags=re.IGNORECASE)
    return " ".join(stripped.split()) or query


def qdrant_search(query: str, limit: int = 8) -> list[dict[str, Any]]:
    trial_ids = hybrid.trial_ids(query)
    if settings.qdrant_path and settings.retrieval_local_exact:
        index = hybrid.get_index(get_client(), settings.clinical_collection, trial_ids,
            identity=settings.qdrant_path, ttl=settings.retrieval_cache_ttl)
        return index.dense(embed_text(semantic_query(query)), limit)
    query_filter = models.Filter(must=[models.FieldCondition(
        key="nct_id", match=models.MatchAny(any=trial_ids))]) if trial_ids else None
    results = get_client().query_points(collection_name=settings.clinical_collection,
        query=embed_text(semantic_query(query)), limit=limit, with_payload=True, query_filter=query_filter)
    return [{"id": str(p.id), "score": p.score, "payload": p.payload or {}} for p in results.points]


def retrieve(query: str, *, optimized: bool = True, top_k: int | None = None) -> list[dict]:
    """Identical rankings in both modes; optimization caches repeated queries.

    Report cold and warm latency separately. In-process ingestion invalidates
    the cache; writes by another process expire by TTL.
    """
    k = top_k or settings.retrieval_top_k
    key = (settings.clinical_collection, query, k, settings.retrieval_candidates,
           settings.embedding_model, settings.reranker_model, settings.retrieval_strip_nct,
           settings.retrieval_hybrid, settings.retrieval_local_exact, settings.retrieval_filter_noise, _generation)
    if optimized:
        with _cache_lock:
            entry = _cache.get(key)
            if entry and time.monotonic() - entry[0] < settings.retrieval_cache_ttl:
                _cache.move_to_end(key)
                return deepcopy(entry[1])
    docs = qdrant_search(query, limit=settings.retrieval_candidates)
    if settings.retrieval_hybrid:
        index = hybrid.get_index(get_client(), settings.clinical_collection, hybrid.trial_ids(query),
            identity=settings.qdrant_path or settings.qdrant_url, ttl=settings.retrieval_cache_ttl,
            with_vectors=bool(settings.qdrant_path and settings.retrieval_local_exact))
        lexical = index.lexical(semantic_query(query), settings.retrieval_candidates)
        docs = hybrid.fuse(docs, lexical, settings.retrieval_candidates)
    if settings.retrieval_filter_noise:
        docs = [d for d in docs if not hybrid.is_noise(d['payload']['content'])]
    if docs:
        with _model_lock:
            pairs = [[semantic_query(query), d["payload"]["content"]] for d in docs]
            kwargs = {'batch_size': settings.retrieval_reranker_batch_size} if settings.retrieval_reranker_batch_size != 32 else {}
            scores = get_reranker().predict(pairs, **kwargs)
        for doc, score in zip(docs, scores):
            doc["vector_score"] = doc["score"]
            doc["score"] = float(score)
        docs = sorted(docs, key=lambda d: d["score"], reverse=True)[:k]
    if optimized and settings.retrieval_cache_size:
        with _cache_lock:
            if key[-1] == _generation:
                _cache[key] = (time.monotonic(), deepcopy(docs))
                _cache.move_to_end(key)
                while len(_cache) > settings.retrieval_cache_size:
                    _cache.popitem(last=False)
    return docs
