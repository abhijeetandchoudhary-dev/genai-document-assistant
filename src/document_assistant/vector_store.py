"""Lightweight hybrid semantic + lexical vector retrieval over SQLite-cached chunks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .llm import ModelClient
from .storage import Storage
from .text_utils import _tokens


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    doc_id: str
    filename: str
    page_number: int
    chunk_index: int
    content: str
    score: float


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def _lexical_score(query: str, content: str) -> float:
    q_tokens = _tokens(query)
    if not q_tokens:
        return 0.0
    c_tokens = _tokens(content)
    overlap = sum(min(cnt, c_tokens[tok]) for tok, cnt in q_tokens.items())
    coverage = sum(1 for tok in q_tokens if tok in c_tokens)
    return min(1.0, (overlap + coverage * 2) / max(1.0, len(q_tokens) * 3.0))


def search_chunks(
    storage: Storage,
    query: str,
    doc_ids: list[str] | None = None,
    top_k: int = 5,
    client: ModelClient | None = None,
) -> list[RetrievedChunk]:
    """Retrieve the most relevant chunks with page-level provenance."""
    chunks = storage.get_chunks(doc_ids)
    if not chunks:
        return []

    query_vec: list[float] = []
    has_embeddings = any(bool(c.get("embedding")) for c in chunks)
    if has_embeddings and client is not None and query.strip():
        vecs = client.embed_texts([query])
        if vecs and vecs[0]:
            query_vec = vecs[0]

    scored: list[RetrievedChunk] = []
    for c in chunks:
        lex = _lexical_score(query, c["content"])
        sem = _cosine_similarity(query_vec, c.get("embedding", [])) if query_vec else 0.0
        combined = (0.72 * sem + 0.28 * lex) if query_vec else lex
        scored.append(
            RetrievedChunk(
                doc_id=c["doc_id"],
                filename=c["filename"],
                page_number=int(c["page_number"]),
                chunk_index=int(c["chunk_index"]),
                content=c["content"],
                score=round(combined, 4),
            )
        )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]
