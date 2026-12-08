"""PDF and TXT document loading with page-level metadata and selective OCR."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_OCR_ENGINE = None


def _get_ocr_engine():
    """Lazy-load RapidOCR only when a scanned page actually needs OCR."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


@dataclass(frozen=True, slots=True)
class PageContent:
    page_number: int
    text: str
    used_ocr: bool = False


@dataclass(frozen=True, slots=True)
class DocumentContent:
    """Extracted text, per-page breakdown, and displayable metadata."""

    text: str
    pages: list[PageContent]
    metadata: dict[str, str | int | list[int]]


def _ocr_pixmap_bytes(png_bytes: bytes) -> str:
    try:
        ocr = _get_ocr_engine()
        result, _ = ocr(png_bytes)
        if not result:
            return ""
        return "\n".join(str(item[1]).strip() for item in result if len(item) >= 2 and item[1]).strip()
    except Exception:
        return ""


def load_document(file: BinaryIO, filename: str, enable_ocr: bool = True) -> DocumentContent:
    """Load a PDF or UTF-8 TXT file from a seekable binary stream with page-level text."""
    suffix = Path(filename).suffix.casefold()
    if suffix not in {".pdf", ".txt"}:
        raise ValueError("Only PDF and TXT files are supported")

    file.seek(0)
    raw = file.read()
    if not raw:
        raise ValueError("The uploaded file is empty")

    if suffix == ".txt":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("TXT files must use UTF-8 encoding") from exc
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("The uploaded text file is empty")
        pages = [PageContent(page_number=1, text=cleaned, used_ocr=False)]
        return DocumentContent(
            text=cleaned,
            pages=pages,
            metadata={
                "filename": filename,
                "file_type": "TXT",
                "pages": 1,
                "characters": len(cleaned),
                "ocr_pages": [],
            },
        )

    import pymupdf

    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Could not open PDF: {exc}") from exc

    if doc.is_encrypted and not doc.authenticate(""):
        doc.close()
        raise ValueError("Encrypted PDFs require a password and are not supported")

    pages: list[PageContent] = []
    ocr_pages: list[int] = []

    try:
        for idx in range(doc.page_count):
            page = doc[idx]
            page_no = idx + 1
            extracted = (page.get_text("text") or "").strip()
            used_ocr = False

            # Only run OCR if the page has essentially no selectable text
            if enable_ocr and len(extracted) < 25:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
                ocr_text = _ocr_pixmap_bytes(pix.tobytes("png"))
                if ocr_text:
                    extracted = ocr_text
                    used_ocr = True
                    ocr_pages.append(page_no)

            if extracted:
                pages.append(PageContent(page_number=page_no, text=extracted, used_ocr=used_ocr))
        page_count = doc.page_count
        meta = doc.metadata or {}
    finally:
        doc.close()

    full_text = "\n\n".join(p.text for p in pages).strip()
    if not full_text:
        raise ValueError("No extractable text was found even after OCR.")

    return DocumentContent(
        text=full_text,
        pages=pages,
        metadata={
            "filename": filename,
            "file_type": "PDF",
            "pages": page_count,
            "title": str(meta.get("title") or "").strip(),
            "author": str(meta.get("author") or "").strip(),
            "characters": len(full_text),
            "ocr_pages": ocr_pages,
        },
    )
