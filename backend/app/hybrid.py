"""Exact local dense search and BM25 over a bounded, invalidatable corpus cache.

Qdrant remains the source of vectors/payloads. Remote dense queries still use
Qdrant; this cache accelerates embedded operation without replacing its schema.
"""
from collections import Counter, OrderedDict, defaultdict
from copy import deepcopy
from dataclasses import dataclass
import math
import re
import threading
import time
import numpy as np
from qdrant_client import models

STOP = set('a an and are as at be by does for from how in is it of on or s the to was what when which who with'.split())
_lock = threading.Lock()
_cache = OrderedDict()


def tokens(text):
    return [t for t in re.findall(r'[a-z]+|\d+(?:\.\d+)?', text.lower()) if t not in STOP]


def trial_ids(query):
    return tuple(sorted(set(re.findall(r'\bNCT\d{8}\b', query.upper()))))


def trial_filter(ids):
    return models.Filter(must=[models.FieldCondition(key='nct_id', match=models.MatchAny(any=list(ids)))]) if ids else None


def is_noise(content):
    # Repeated dot leaders are a document-layout signal, not a clinical keyword.
    return len(re.findall(r'\.{5,}', content)) >= 2


@dataclass
class Index:
    docs: list
    vectors: np.ndarray | None
    postings: dict
    lengths: np.ndarray
    average: float

    def dense(self, vector, limit):
        query = np.asarray(vector, dtype=np.float32)
        norm = np.linalg.norm(query)
        if self.vectors is None or not norm:
            return []
        scores = self.vectors @ (query / norm)
        order = np.argsort(-scores, kind='stable')[:limit]
        return [{**deepcopy(self.docs[i]), 'score': float(scores[i])} for i in order]

    def lexical(self, query, limit):
        scores = defaultdict(float)
        n = len(self.docs)
        for term in set(tokens(query)):
            hits = self.postings.get(term, [])
            if not hits:
                continue
            idf = math.log(1 + (n-len(hits)+.5)/(len(hits)+.5))
            for i, count in hits:
                denom = count + 1.2 * (.25 + .75 * self.lengths[i] / self.average)
                scores[i] += idf * count * 2.2 / denom
        order = sorted(scores, key=lambda i: (-scores[i], self.docs[i]['id']))[:limit]
        return [{**deepcopy(self.docs[i]), 'score': float(scores[i])} for i in order]


def clear():
    with _lock:
        _cache.clear()


def get_index(client, collection, ids, *, identity, ttl=300, with_vectors=True):
    key = (identity, collection, tuple(ids), with_vectors)
    with _lock:
        cached = _cache.get(key)
        if cached and time.monotonic()-cached[0] < ttl:
            _cache.move_to_end(key)
            return cached[1]
        points, offset = [], None
        while True:
            batch, offset = client.scroll(collection, scroll_filter=trial_filter(ids),
                limit=512, offset=offset, with_payload=True, with_vectors=with_vectors)
            points.extend(batch)
            if offset is None:
                break
        docs, vectors, postings, lengths = [], [], defaultdict(list), []
        for i, point in enumerate(points):
            docs.append({'id': str(point.id), 'payload': point.payload or {}})
            if with_vectors:
                if isinstance(point.vector, dict):
                    raise ValueError('Exact local cache requires unnamed dense vectors')
                vectors.append(point.vector)
            counts = Counter(tokens((point.payload or {}).get('content', '')))
            lengths.append(sum(counts.values()))
            for term, count in counts.items():
                postings[term].append((i, count))
        matrix = np.asarray(vectors, dtype=np.float32).reshape((-1, 384)) if with_vectors else None
        if matrix is not None and len(matrix):
            matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
        index = Index(docs, matrix, dict(postings), np.asarray(lengths), max(1, sum(lengths)/max(1,len(lengths))))
        _cache[key] = (time.monotonic(), index)
        while len(_cache) > 16 or sum(len(entry[1].docs) for entry in _cache.values()) > 60000:
            _cache.popitem(last=False)
        return index


def fuse(dense, lexical, limit):
    docs, scores = {}, defaultdict(float)
    for name, rows in [('dense', dense), ('lexical', lexical)]:
        for rank, doc in enumerate(rows, 1):
            pid = doc['id']
            docs.setdefault(pid, deepcopy(doc))
            docs[pid][name + '_score'] = doc['score']
            scores[pid] += 1/(60+rank)
    return [{**docs[pid], 'score': scores[pid], 'fusion_score': scores[pid]}
            for pid in sorted(scores, key=lambda pid: (-scores[pid],pid))[:limit]]
