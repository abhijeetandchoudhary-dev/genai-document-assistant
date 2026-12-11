"""FastAPI backend for the GenAI Document Assistant platform."""

from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path
from typing import Any, Iterator

import pymupdf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from document_assistant.config import DATA_DIR, PROJECT_ROOT, get_config
from document_assistant.llm import ModelClient
from document_assistant.service import (
    generate_quiz,
    generate_summary,
    ingest_document,
    stream_rag_answer,
)
from document_assistant.storage import Storage
from document_assistant.vector_store import search_chunks

STATIC_DIR = PROJECT_ROOT / "static"


class DocUpdateRequest(BaseModel):
    filename: str | None = None
    collection: str | None = None


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    question: str = Field(..., min_length=1)
    doc_ids: list[str] = Field(default_factory=list)
    model: str | None = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(..., min_length=1)


class SummaryRequest(BaseModel):
    doc_id: str
    style: str = "structured"
    model: str | None = None


class QuizRequest(BaseModel):
    doc_id: str
    count: int = Field(default=5, ge=1, le=10)
    difficulty: str = "medium"
    q_type: str = "mixed"
    topic: str = ""
    model: str | None = None


class QuizAttemptRequest(BaseModel):
    doc_id: str
    difficulty: str
    score: int
    total: int


class SettingsUpdateRequest(BaseModel):
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    embed_model: str | None = None


def create_app(storage: Storage | None = None) -> FastAPI:
    cfg = get_config()
    db = storage or Storage()
    runtime_settings: dict[str, str] = {
        "ollama_base_url": cfg.ollama_base_url,
        "ollama_model": cfg.ollama_model,
        "embed_model": cfg.embed_model,
    }

    app = FastAPI(title="FolioAI — GenAI Document Assistant", version="2.0.0")
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def make_client(model_override: str | None = None) -> ModelClient:
        return ModelClient(
            model=model_override or runtime_settings["ollama_model"],
            base_url=runtime_settings["ollama_base_url"],
            embed_model=runtime_settings["embed_model"],
        )

    @app.get("/")
    def index() -> FileResponse:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            raise HTTPException(status_code=404, detail="Frontend assets not found")
        return FileResponse(str(index_file))

    @app.get("/api/dashboard")
    def dashboard() -> dict[str, Any]:
        stats = db.stats()
        docs = db.list_documents()[:5]
        convs = db.list_conversations()[:5]
        quizzes = db.list_quiz_attempts()[:5]
        return {
            "stats": stats,
            "recent_documents": docs,
            "recent_conversations": convs,
            "recent_quizzes": quizzes,
        }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        client = make_client()
        models = client.list_models()
        chat_models = [m for m in models if "embed" not in m.lower()]
        if runtime_settings["ollama_model"] not in models and chat_models:
            runtime_settings["ollama_model"] = chat_models[0]
        return {
            "ollama_connected": len(models) > 0,
            "ollama_base_url": runtime_settings["ollama_base_url"],
            "active_model": runtime_settings["ollama_model"],
            "embed_model": runtime_settings["embed_model"],
            "models": models,
            "chat_models": chat_models,
        }

    @app.get("/api/diagnostics")
    def diagnostics() -> dict[str, Any]:
        db_size = db.db_path.stat().st_size if db.db_path.exists() else 0
        uploads_size = sum(f.stat().st_size for f in (DATA_DIR / "uploads").glob("*") if f.is_file()) if (DATA_DIR / "uploads").exists() else 0
        return {
            "python_version": sys.version.split()[0],
            "os": f"{platform.system()} {platform.release()}",
            "db_size_kb": round(db_size / 1024, 1),
            "uploads_size_mb": round(uploads_size / (1024 * 1024), 2),
            "settings": runtime_settings,
            "stats": db.stats(),
        }

    @app.post("/api/settings")
    def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        if req.ollama_base_url:
            runtime_settings["ollama_base_url"] = req.ollama_base_url.strip().rstrip("/")
        if req.ollama_model:
            runtime_settings["ollama_model"] = req.ollama_model.strip()
        if req.embed_model:
            runtime_settings["embed_model"] = req.embed_model.strip()
        return {"settings": runtime_settings}

    # ── Documents & Semantic Search ──────────────────────────────────────
    @app.get("/api/documents")
    def list_documents(search: str = "", collection: str = "All") -> dict[str, Any]:
        docs = db.list_documents(search=search, collection=collection)
        all_docs = db.list_documents()
        collections = sorted({"All", "General", *(d["collection"] for d in all_docs)})
        return {"documents": docs, "collections": collections}

    @app.post("/api/documents/upload")
    async def upload_documents(
        files: list[UploadFile] = File(...),
        collection: str = Form("General"),
        enable_ocr: bool = Form(True),
    ) -> dict[str, Any]:
        client = make_client()
        uploaded: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        for f in files:
            try:
                raw = await f.read()
                doc = ingest_document(
                    db,
                    raw,
                    f.filename or "document.txt",
                    collection=collection,
                    enable_ocr=enable_ocr,
                    client=client,
                )
                uploaded.append(doc)
            except Exception as exc:
                errors.append({"filename": f.filename or "unknown", "error": str(exc)})
        if not uploaded and errors:
            raise HTTPException(status_code=400, detail=errors[0]["error"])
        return {"uploaded": uploaded, "errors": errors}

    @app.patch("/api/documents/{doc_id}")
    def patch_document(doc_id: str, req: DocUpdateRequest) -> dict[str, Any]:
        if not db.update_document(doc_id, filename=req.filename, collection=req.collection):
            raise HTTPException(status_code=404, detail="Document not found")
        return {"document": db.get_document(doc_id)}

    @app.delete("/api/documents/{doc_id}")
    def remove_document(doc_id: str) -> dict[str, str]:
        doc = db.delete_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        fp = Path(doc.get("file_path", ""))
        if fp.is_file():
            try:
                fp.unlink()
            except OSError:
                pass
        return {"status": "deleted", "id": doc_id}

    @app.get("/api/documents/{doc_id}/file")
    def view_document_file(doc_id: str) -> FileResponse:
        doc = db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        fp = Path(doc["file_path"])
        if not fp.is_file():
            raise HTTPException(status_code=404, detail="Original file not found on disk")
        media = "application/pdf" if doc["file_type"] == "PDF" else "text/plain; charset=utf-8"
        return FileResponse(str(fp), media_type=media, filename=doc["filename"])

    @app.get("/api/search")
    def semantic_search(q: str, doc_id: str = "", top_k: int = 6) -> dict[str, Any]:
        if not q.strip():
            return {"results": []}
        doc_ids = [doc_id] if doc_id else None
        results = search_chunks(db, q, doc_ids=doc_ids, top_k=top_k, client=make_client())
        return {
            "results": [
                {
                    "doc_id": r.doc_id,
                    "filename": r.filename,
                    "page_number": r.page_number,
                    "chunk_index": r.chunk_index,
                    "content": r.content,
                    "score": r.score,
                }
                for r in results
            ]
        }

    # ── Conversations & RAG Chat ─────────────────────────────────────────
    @app.get("/api/conversations")
    def list_conversations() -> dict[str, Any]:
        return {"conversations": db.list_conversations()}

    @app.get("/api/conversations/{conv_id}")
    def get_conversation(conv_id: str) -> dict[str, Any]:
        conv = db.get_conversation(conv_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conv

    @app.patch("/api/conversations/{conv_id}")
    def rename_conversation(conv_id: str, req: ConversationRenameRequest) -> dict[str, str]:
        if not db.rename_conversation(conv_id, req.title):
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {"status": "renamed"}

    @app.delete("/api/conversations/{conv_id}")
    def delete_conversation(conv_id: str) -> dict[str, str]:
        if not db.delete_conversation(conv_id):
            raise HTTPException(status_code=404, detail="Conversation not found")
        return {"status": "deleted"}

    @app.post("/api/chat/stream")
    def chat_stream(req: ChatRequest) -> StreamingResponse:
        conv_id = req.conversation_id
        if not conv_id:
            title = req.question.strip()[:48] + ("..." if len(req.question.strip()) > 48 else "")
            conv_id = db.create_conversation(title=title, doc_ids=req.doc_ids)

        existing = db.get_conversation(conv_id)
        history = existing["messages"] if existing else []
        db.add_message(conv_id, "user", req.question)

        client = make_client(req.model)
        citations, token_gen = stream_rag_answer(
            db,
            req.question,
            doc_ids=req.doc_ids,
            history=history,
            model_name=req.model or runtime_settings["ollama_model"],
            client=client,
        )

        def event_stream() -> Iterator[str]:
            yield f"data: {json.dumps({'meta': {'conversation_id': conv_id, 'citations': citations}})}\n\n"
            full_answer = ""
            try:
                for token in token_gen:
                    full_answer += token
                    yield f"data: {json.dumps({'token': token})}\n\n"
                db.add_message(conv_id, "assistant", full_answer, citations=citations)
                yield f"data: {json.dumps({'done': True, 'conversation_id': conv_id})}\n\n"
            except Exception as exc:
                err_text = f"Ollama error: {exc}"
                db.add_message(conv_id, "assistant", err_text, citations=citations)
                yield f"data: {json.dumps({'error': err_text})}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    # ── Summarization Studio ─────────────────────────────────────────────
    @app.get("/api/summaries")
    def list_summaries(doc_id: str | None = None) -> dict[str, Any]:
        return {"summaries": db.list_summaries(doc_id)}

    @app.post("/api/summaries")
    def create_summary(req: SummaryRequest) -> dict[str, Any]:
        try:
            summary = generate_summary(
                db,
                req.doc_id,
                style=req.style,
                model_name=req.model or runtime_settings["ollama_model"],
                client=make_client(req.model),
            )
            return {"summary": summary}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/summaries/{summary_id}/export")
    def export_summary(summary_id: str, fmt: str = "txt") -> Response:
        items = [s for s in db.list_summaries() if s["id"] == summary_id]
        if not items:
            raise HTTPException(status_code=404, detail="Summary not found")
        s = items[0]
        if fmt == "pdf":
            pdf = pymupdf.open()
            page = pdf.new_page()
            header = f"Summary: {s['filename']} ({s['style'].title()})\n\n"
            page.insert_textbox(pymupdf.Rect(50, 50, 545, 760), header + s["content"], fontsize=10.5)
            pdf_bytes = pdf.tobytes()
            pdf.close()
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="summary_{summary_id}.pdf"'},
            )
        return PlainTextResponse(
            content=f"# {s['filename']} ({s['style']})\n\n{s['content']}\n",
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="summary_{summary_id}.txt"'},
        )

    # ── Quiz & Learning Studio ───────────────────────────────────────────
    @app.post("/api/quiz/generate")
    def api_generate_quiz(req: QuizRequest) -> dict[str, Any]:
        try:
            questions = generate_quiz(
                db,
                req.doc_id,
                count=req.count,
                difficulty=req.difficulty,
                q_type=req.q_type,
                topic=req.topic,
                model_name=req.model or runtime_settings["ollama_model"],
                client=make_client(req.model),
            )
            return {"questions": questions}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/quiz/attempt")
    def api_save_quiz_attempt(req: QuizAttemptRequest) -> dict[str, Any]:
        qid = db.save_quiz_attempt(req.doc_id, req.difficulty, req.score, req.total)
        return {"id": qid, "attempts": db.list_quiz_attempts()}

    @app.get("/api/quiz/attempts")
    def api_list_quiz_attempts() -> dict[str, Any]:
        return {"attempts": db.list_quiz_attempts()}

    return app


app = create_app()
