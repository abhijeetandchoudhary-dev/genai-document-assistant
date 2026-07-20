"""Deterministic text chunking, retrieval and JSON parsing helpers."""

from __future__ import annotations

import json
import re
from collections import Counter

WORD_PATTERN = re.compile(r"[A-Za-z0-9']+")


def chunk_text(text: str, chunk_size: int = 2500, overlap: int = 250) -> list[str]:
    """Split text into overlapping character chunks, preferring paragraph boundaries."""
    if chunk_size < 200:
        raise ValueError("chunk_size must be at least 200")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between 0 and chunk_size - 1")

    clean = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not clean:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(clean):
        hard_end = min(start + chunk_size, len(clean))
        end = hard_end
        if hard_end < len(clean):
            paragraph_break = clean.rfind("\n\n", start + chunk_size // 2, hard_end)
            sentence_break = clean.rfind(". ", start + chunk_size // 2, hard_end)
            best_break = max(paragraph_break, sentence_break)
            if best_break > start:
                end = best_break + (1 if best_break == paragraph_break else 2)
        chunk = clean[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _tokens(text: str) -> Counter[str]:
    return Counter(word.casefold() for word in WORD_PATTERN.findall(text) if len(word) > 2)


def select_context(text: str, query: str, max_chars: int = 12000) -> str:
    """Select query-relevant chunks using transparent lexical overlap scoring."""
    chunks = chunk_text(text)
    if not chunks:
        return ""
    query_tokens = _tokens(query)
    if not query_tokens:
        return "\n\n---\n\n".join(chunks)[:max_chars]

    scored: list[tuple[float, int, str]] = []
    for index, chunk in enumerate(chunks):
        chunk_tokens = _tokens(chunk)
        overlap = sum(min(count, chunk_tokens[token]) for token, count in query_tokens.items())
        coverage = sum(1 for token in query_tokens if token in chunk_tokens)
        score = overlap + coverage * 2
        scored.append((score, -index, chunk))

    selected: list[str] = []
    total = 0
    for _, _, chunk in sorted(scored, reverse=True):
        addition = len(chunk) + (7 if selected else 0)
        if selected and total + addition > max_chars:
            continue
        selected.append(chunk)
        total += addition
        if total >= max_chars:
            break
    return "\n\n---\n\n".join(selected)


def extract_json_array(raw_text: str) -> list[dict[str, object]]:
    """Extract and decode the first JSON array from an LLM response."""
    start = raw_text.find("[")
    end = raw_text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("The model response did not contain a JSON array")
    try:
        value = json.loads(raw_text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError("The model returned invalid JSON") from exc
    if not isinstance(value, list):
        raise ValueError("Expected a JSON array")
    return [item for item in value if isinstance(item, dict)]
