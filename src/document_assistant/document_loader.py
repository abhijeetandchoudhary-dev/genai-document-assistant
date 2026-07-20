"""PDF and plain-text document loading."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True, slots=True)
class DocumentContent:
    """Extracted text and displayable metadata."""

    text: str
    metadata: dict[str, str | int]


def _safe_metadata(value: object) -> str:
    return str(value).strip() if value is not None else ""


def load_document(file: BinaryIO, filename: str) -> DocumentContent:
    """Load a PDF or UTF-8 TXT file from a seekable binary stream."""
    suffix = Path(filename).suffix.casefold()
    if suffix not in {".pdf", ".txt"}:
        raise ValueError("Only PDF and TXT files are supported")

    file.seek(0)
    if suffix == ".txt":
        raw = file.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("TXT files must use UTF-8 encoding") from exc
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("The uploaded text file is empty")
        return DocumentContent(
            text=cleaned,
            metadata={"filename": filename, "file_type": "TXT", "characters": len(cleaned)},
        )

    from pypdf import PdfReader

    reader = PdfReader(file, strict=False)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("Encrypted PDFs require a password and are not supported") from exc

    page_text = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n\n".join(part for part in page_text if part)
    if not text:
        raise ValueError(
            "No extractable text was found. The PDF may be scanned and require OCR."
        )

    metadata = reader.metadata or {}
    return DocumentContent(
        text=text,
        metadata={
            "filename": filename,
            "file_type": "PDF",
            "pages": len(reader.pages),
            "title": _safe_metadata(getattr(metadata, "title", "")),
            "author": _safe_metadata(getattr(metadata, "author", "")),
            "characters": len(text),
        },
    )
