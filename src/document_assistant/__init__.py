"""Core package exports for GenAI Document Assistant."""

from .document_loader import DocumentContent, PageContent, load_document
from .llm import ModelClient
from .service import (
    Challenge,
    answer_question,
    create_challenges,
    generate_quiz,
    generate_summary,
    ingest_document,
    stream_rag_answer,
    summarise,
)
from .storage import Storage

__all__ = [
    "Challenge",
    "DocumentContent",
    "ModelClient",
    "PageContent",
    "Storage",
    "answer_question",
    "create_challenges",
    "generate_quiz",
    "generate_summary",
    "ingest_document",
    "load_document",
    "stream_rag_answer",
    "summarise",
]
