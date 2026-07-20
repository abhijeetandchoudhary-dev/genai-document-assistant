"""Application services for summarisation, grounded Q&A and challenges."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .llm import ModelClient
from .text_utils import extract_json_array, select_context


@dataclass(frozen=True, slots=True)
class Challenge:
    question: str
    answer: str
    evidence: str


def _context_limit() -> int:
    try:
        return max(2000, int(os.getenv("MAX_CONTEXT_CHARS", "12000")))
    except ValueError:
        return 12000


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
