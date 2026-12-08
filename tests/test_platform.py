from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient

from document_assistant.document_loader import load_document
from document_assistant.storage import Storage
from server import create_app


def _make_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    raw = doc.tobytes()
    doc.close()
    return raw


def test_pdf_loader_preserves_pages_and_runs_selective_ocr() -> None:
    pdf_bytes = _make_pdf_bytes(["Page one selectable text.", ""])
    with patch("document_assistant.document_loader._ocr_pixmap_bytes", return_value="Scanned page two text") as mock_ocr:
        content = load_document(BytesIO(pdf_bytes), "sample.pdf", enable_ocr=True)

    assert len(content.pages) == 2
    assert content.pages[0].page_number == 1
    assert content.pages[0].used_ocr is False
    assert content.pages[1].page_number == 2
    assert content.pages[1].used_ocr is True
    assert content.metadata["ocr_pages"] == [2]
    mock_ocr.assert_called_once()


def test_full_platform_workflow_and_persistence(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    app = create_app(Storage(db_path))
    client = TestClient(app)

    pdf_bytes = _make_pdf_bytes([
        "Project Alpha uses quantized local models for 4GB VRAM efficiency.",
        "Page two concludes that SQLite caching avoids recomputing embeddings.",
    ])

    with patch("document_assistant.llm.ModelClient.embed_texts", side_effect=lambda texts: [[1.0, 0.0] for _ in texts]):
        up = client.post(
            "/api/documents/upload",
            files={"files": ("alpha.pdf", pdf_bytes, "application/pdf")},
            data={"collection": "Research", "enable_ocr": "false"},
        )
    assert up.status_code == 200
    doc_id = up.json()["uploaded"][0]["id"]

    # Semantic search returns page-level metadata
    with patch("document_assistant.llm.ModelClient.embed_texts", return_value=[[1.0, 0.0]]):
        sr = client.get("/api/search?q=SQLite%20caching")
    assert sr.status_code == 200
    assert len(sr.json()["results"]) >= 1
    assert sr.json()["results"][0]["filename"] == "alpha.pdf"

    # RAG chat stream includes citations & persists conversation
    with patch("document_assistant.llm.ModelClient.embed_texts", return_value=[[1.0, 0.0]]):
        with patch("document_assistant.llm.ModelClient.stream_chat", return_value=iter(["Cached embeddings ", "save RAM [alpha.pdf, p. 2]."])):
            chat_res = client.post("/api/chat/stream", json={"question": "How are embeddings cached?", "doc_ids": [doc_id]})
    assert chat_res.status_code == 200
    assert "Cached embeddings" in chat_res.text

    # Persistence check across new Storage instance
    reloaded = Storage(db_path)
    assert len(reloaded.list_documents()) == 1
    assert len(reloaded.list_conversations()) == 1

    # Summary + TXT/PDF export
    with patch("document_assistant.llm.ModelClient.invoke", return_value="## Overview\nLocal quantized summary."):
        sum_res = client.post("/api/summaries", json={"doc_id": doc_id, "style": "structured"})
    assert sum_res.status_code == 200
    sid = sum_res.json()["summary"]["id"]
    assert client.get(f"/api/summaries/{sid}/export?fmt=txt").status_code == 200
    assert client.get(f"/api/summaries/{sid}/export?fmt=pdf").status_code == 200

    # Quiz generation & score persistence
    quiz_json = '[{"type":"mcq","question":"What VRAM size?","options":["4GB","16GB"],"answer":"4GB","explanation":"Stated on page 1.","page_number":1}]'
    with patch("document_assistant.llm.ModelClient.embed_texts", return_value=[[1.0, 0.0]]):
        with patch("document_assistant.llm.ModelClient.invoke", return_value=quiz_json):
            q_res = client.post("/api/quiz/generate", json={"doc_id": doc_id, "count": 1})
    assert q_res.status_code == 200
    assert q_res.json()["questions"][0]["page_number"] == 1

    attempt_res = client.post("/api/quiz/attempt", json={"doc_id": doc_id, "difficulty": "medium", "score": 1, "total": 1})
    assert attempt_res.status_code == 200
    assert attempt_res.json()["attempts"][0]["score"] == 1
