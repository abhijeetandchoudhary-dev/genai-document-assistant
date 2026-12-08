"""Application services for ingestion, semantic RAG chat, citations, summaries, and quizzes."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Iterator

from .config import UPLOAD_DIR, get_config
from .document_loader import load_document
from .llm import ModelClient
from .storage import Storage
from .text_utils import chunk_text, extract_json_array, select_context
from .vector_store import RetrievedChunk, search_chunks


@dataclass(frozen=True, slots=True)
class Challenge:
    question: str
    answer: str
    evidence: str


def _context_limit() -> int:
    try:
        return max(2000, int(os.getenv("MAX_CONTEXT_CHARS", "8000")))
    except ValueError:
        return 8000


# ── Backward-compatible pure helpers (used by baseline unit tests) ───────
def summarise(text: str, client: ModelClient | None = None) -> str:
    model = client or ModelClient()
    context = select_context(text, "main themes findings conclusions", _context_limit())
    prompt = f"""You are summarising an uploaded document.
Use only the text between <document> tags.
Write no more than 150 words. Cover the purpose, main points and conclusion.
Do not invent missing details.

<document>
{context}
</document>
"""
    return model.invoke(prompt)


def answer_question(
    text: str, question: str, client: ModelClient | None = None
) -> tuple[str, str]:
    if not question.strip():
        raise ValueError("Question cannot be empty")
    model = client or ModelClient()
    context = select_context(text, question, _context_limit())
    prompt = f"""Answer the question using only the supplied document context.
If the context does not support an answer, say: "The document does not provide enough information."
Give a concise answer followed by one short evidence statement.

Question: {question}

<document_context>
{context}
</document_context>
"""
    return model.invoke(prompt), context


def create_challenges(
    text: str, count: int = 3, client: ModelClient | None = None
) -> list[Challenge]:
    if not 1 <= count <= 5:
        raise ValueError("count must be between 1 and 5")
    model = client or ModelClient()
    context = select_context(text, "important facts reasoning implications", _context_limit())
    schema_example = json.dumps(
        [{"question": "...", "answer": "...", "evidence": "..."}], indent=2
    )
    prompt = f"""Create {count} challenging comprehension or reasoning questions from the document.
Return only a valid JSON array. Each item must contain question, answer and evidence.
Evidence must be a short paraphrase grounded in the supplied text.

Required shape:
{schema_example}

<document>
{context}
</document>
"""
    raw = model.invoke(prompt)
    parsed = extract_json_array(raw)
    challenges: list[Challenge] = []
    for item in parsed:
        question = str(item.get("question", "")).strip()
        answer = str(item.get("answer", "")).strip()
        evidence = str(item.get("evidence", "")).strip()
        if question and answer and evidence:
            challenges.append(Challenge(question, answer, evidence))
    if not challenges:
        raise ValueError("The model response contained no valid challenge items")
    return challenges[:count]


# ── Upgraded Platform Services ───────────────────────────────────────────
def ingest_document(
    storage: Storage,
    raw_bytes: bytes,
    filename: str,
    collection: str = "General",
    enable_ocr: bool = True,
    client: ModelClient | None = None,
) -> dict[str, Any]:
    """Load, OCR (if needed), chunk per page, embed in batches, and persist in SQLite."""
    cfg = get_config()
    model = client or ModelClient()
    doc_content = load_document(BytesIO(raw_bytes), filename, enable_ocr=enable_ocr)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    dest_path = UPLOAD_DIR / safe_name
    if dest_path.exists():
        stem, suf = dest_path.stem, dest_path.suffix
        idx = 1
        while (UPLOAD_DIR / f"{stem}_{idx}{suf}").exists():
            idx += 1
        dest_path = UPLOAD_DIR / f"{stem}_{idx}{suf}"
    dest_path.write_bytes(raw_bytes)

    raw_chunks: list[tuple[int, int, str]] = []
    chunk_idx = 0
    for page in doc_content.pages:
        parts = chunk_text(page.text, chunk_size=cfg.chunk_size, overlap=cfg.chunk_overlap)
        for part in parts:
            raw_chunks.append((page.page_number, chunk_idx, part))
            chunk_idx += 1

    # Batch embeddings (max 16 per call to keep 16GB RAM / 4GB VRAM light)
    embeddings: list[list[float]] = []
    batch_size = 16
    for i in range(0, len(raw_chunks), batch_size):
        batch_texts = [c[2] for c in raw_chunks[i : i + batch_size]]
        embeddings.extend(model.embed_texts(batch_texts))

    doc_id = storage.create_document(
        filename=safe_name,
        file_type=str(doc_content.metadata.get("file_type", "PDF")),
        pages=int(doc_content.metadata.get("pages", 1)),
        characters=int(doc_content.metadata.get("characters", len(doc_content.text))),
        ocr_pages=list(doc_content.metadata.get("ocr_pages", [])),  # type: ignore[arg-type]
        file_path=str(dest_path),
        collection=collection,
    )
    storage.add_chunks(
        doc_id,
        [(p, idx, txt, emb) for (p, idx, txt), emb in zip(raw_chunks, embeddings)],
    )
    result = storage.get_document(doc_id)
    assert result is not None
    result["chunks_count"] = len(raw_chunks)
    result["embedded"] = any(bool(e) for e in embeddings)
    return result


def build_citations_payload(chunks: list[RetrievedChunk]) -> list[dict[str, Any]]:
    return [
        {
            "doc_id": c.doc_id,
            "filename": c.filename,
            "page_number": c.page_number,
            "chunk_index": c.chunk_index,
            "passage": c.content[:320] + ("..." if len(c.content) > 320 else ""),
            "score": c.score,
        }
        for c in chunks
    ]


def stream_rag_answer(
    storage: Storage,
    question: str,
    doc_ids: list[str] | None = None,
    history: list[dict[str, str]] | None = None,
    model_name: str | None = None,
    client: ModelClient | None = None,
) -> tuple[list[dict[str, Any]], Iterator[str]]:
    cfg = get_config()
    model = client or ModelClient(model=model_name)
    retrieved = search_chunks(
        storage,
        question,
        doc_ids=doc_ids or None,
        top_k=cfg.top_k,
        client=model,
    )
    citations = build_citations_payload(retrieved)

    if not retrieved:
        def empty_gen() -> Iterator[str]:
            yield "No documents are indexed yet. Please upload a PDF or TXT document first."
        return [], empty_gen()

    context_blocks = [
        f"[Source: {c.filename}, Page {c.page_number}]\n{c.content}"
        for c in retrieved
    ]
    joined_context = "\n\n---\n\n".join(context_blocks)[: cfg.max_context_chars]

    system_msg = (
        "You are a precise document intelligence assistant. Answer the user's question "
        "using ONLY the provided <document_context>. Always cite your sources inline as "
        "[Filename, p. X]. If the answer is not in the context, explicitly state: "
        "'The uploaded documents do not contain enough information to answer this.'"
    )

    chat_messages: list[dict[str, str]] = [{"role": "system", "content": system_msg}]
    for m in (history or [])[-6:]:
        if m.get("role") in {"user", "assistant"} and m.get("content"):
            chat_messages.append({"role": m["role"], "content": m["content"]})

    chat_messages.append(
        {
            "role": "user",
            "content": f"Question: {question}\n\n<document_context>\n{joined_context}\n</document_context>",
        }
    )

    return citations, model.stream_chat(chat_messages, model=model_name, temperature=0.2)


def generate_summary(
    storage: Storage,
    doc_id: str,
    style: str = "structured",
    model_name: str | None = None,
    client: ModelClient | None = None,
) -> dict[str, Any]:
    doc = storage.get_document(doc_id)
    if not doc:
        raise ValueError("Document not found")
    chunks = storage.get_chunks([doc_id])
    if not chunks:
        raise ValueError("Document has no indexed text")

    cfg = get_config()
    model = client or ModelClient(model=model_name)
    # Sample evenly across the document so long PDFs cover beginning, middle, and end
    step = max(1, len(chunks) // 8)
    sampled = chunks[::step][:8]
    context = "\n\n---\n\n".join(
        f"[Page {c['page_number']}] {c['content']}" for c in sampled
    )[: cfg.max_context_chars]

    style_instructions = {
        "quick": "Write a crisp 100-word quick summary covering purpose and main conclusion.",
        "detailed": "Write a comprehensive multi-paragraph summary covering methodology, findings, and conclusions.",
        "executive": "Write an executive brief with: 1) Overview, 2) Key Findings, 3) Action Items.",
        "structured": (
            "Write a structured study summary with clear markdown headings:\n"
            "## Overview\n## Key Takeaways (bullet points)\n## Important Concepts & Terminology\n## Action Items / Conclusions"
        ),
    }
    instruction = style_instructions.get(style, style_instructions["structured"])

    prompt = (
        f"You are summarizing '{doc['filename']}'. Use ONLY the text below. Do not invent facts.\n\n"
        f"Instructions:\n{instruction}\n\n<document>\n{context}\n</document>"
    )
    content = model.invoke(prompt, model=model_name)
    summary_id = storage.save_summary(doc_id, style, content)
    return {"id": summary_id, "doc_id": doc_id, "filename": doc["filename"], "style": style, "content": content}


def generate_quiz(
    storage: Storage,
    doc_id: str,
    count: int = 5,
    difficulty: str = "medium",
    q_type: str = "mixed",
    topic: str = "",
    model_name: str | None = None,
    client: ModelClient | None = None,
) -> list[dict[str, Any]]:
    doc = storage.get_document(doc_id)
    if not doc:
        raise ValueError("Document not found")

    cfg = get_config()
    model = client or ModelClient(model=model_name)
    query = topic.strip() or "key concepts definitions conclusions facts"
    retrieved = search_chunks(storage, query, doc_ids=[doc_id], top_k=6, client=model)
    context = "\n\n---\n\n".join(
        f"[Page {c.page_number}] {c.content}" for c in retrieved
    )[: cfg.max_context_chars]

    schema = json.dumps(
        [
            {
                "type": "mcq | true_false | short_answer",
                "question": "...",
                "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
                "answer": "...",
                "explanation": "...",
                "page_number": 1,
            }
        ],
        indent=2,
    )
    prompt = (
        f"Create {count} {difficulty}-difficulty {q_type} quiz questions grounded in '{doc['filename']}'.\n"
        f"{'Focus on topic: ' + topic if topic.strip() else ''}\n"
        "Return ONLY a valid JSON array matching this exact schema (for true_false use options [\"True\", \"False\"], "
        "for short_answer use options []):\n"
        f"{schema}\n\n<document>\n{context}\n</document>"
    )
    raw = model.invoke(prompt, model=model_name)
    parsed = extract_json_array(raw)
    cleaned: list[dict[str, Any]] = []
    for item in parsed[:count]:
        q = str(item.get("question", "")).strip()
        a = str(item.get("answer", "")).strip()
        if not q or not a:
            continue
        cleaned.append(
            {
                "type": str(item.get("type", "short_answer")).strip(),
                "question": q,
                "options": item.get("options") if isinstance(item.get("options"), list) else [],
                "answer": a,
                "explanation": str(item.get("explanation", "")).strip(),
                "page_number": int(item.get("page_number", 1)) if str(item.get("page_number", "1")).isdigit() else 1,
            }
        )
    if not cleaned:
        raise ValueError("Model returned no valid quiz questions. Try again or pick another model.")
    return cleaned
