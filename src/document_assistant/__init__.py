"""Document assistant package."""

from .document_loader import DocumentContent, load_document
from .service import answer_question, create_challenges, summarise

__all__ = [
    "DocumentContent",
    "load_document",
    "answer_question",
    "create_challenges",
    "summarise",
]
