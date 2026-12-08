"""SQLite persistent storage for documents, chunks, embeddings, chats, summaries, and quizzes."""

from __future__ import annotations

import datetime
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from .config import DB_PATH


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Storage:
    """Thread-safe lightweight SQLite repository."""

    def __init__(self, db_path: Path | str = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    collection TEXT NOT NULL DEFAULT 'General',
                    file_type TEXT NOT NULL,
                    pages INTEGER NOT NULL DEFAULT 1,
                    characters INTEGER NOT NULL DEFAULT 0,
                    ocr_pages TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'ready',
                    file_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL DEFAULT 1,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    doc_ids TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    style TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    difficulty TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # ── Documents ────────────────────────────────────────────────────────
    def create_document(
        self,
        filename: str,
        file_type: str,
        pages: int,
        characters: int,
        ocr_pages: list[int],
        file_path: str,
        collection: str = "General",
        status: str = "ready",
    ) -> str:
        doc_id = uuid.uuid4().hex[:12]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (id, filename, collection, file_type, pages, characters, ocr_pages, status, file_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    filename,
                    collection.strip() or "General",
                    file_type,
                    pages,
                    characters,
                    json.dumps(ocr_pages),
                    status,
                    file_path,
                    _utc_now(),
                ),
            )
        return doc_id

    def add_chunks(self, doc_id: str, rows: list[tuple[int, int, str, list[float]]]) -> None:
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO chunks (doc_id, page_number, chunk_index, content, embedding) VALUES (?, ?, ?, ?, ?)",
                [(doc_id, page_no, idx, content, json.dumps(emb)) for page_no, idx, content, emb in rows],
            )

    def list_documents(self, search: str = "", collection: str = "") -> list[dict[str, Any]]:
        query = "SELECT * FROM documents WHERE 1=1"
        params: list[Any] = []
        if search.strip():
            query += " AND LOWER(filename) LIKE ?"
            params.append(f"%{search.strip().lower()}%")
        if collection.strip() and collection != "All":
            query += " AND collection = ?"
            params.append(collection.strip())
        query += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                **dict(r),
                "ocr_pages": json.loads(r["ocr_pages"] or "[]"),
            }
            for r in rows
        ]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return None
        return {**dict(row), "ocr_pages": json.loads(row["ocr_pages"] or "[]")}

    def update_document(self, doc_id: str, filename: str | None = None, collection: str | None = None) -> bool:
        doc = self.get_document(doc_id)
        if not doc:
            return False
        new_name = filename.strip() if filename and filename.strip() else doc["filename"]
        new_col = collection.strip() if collection and collection.strip() else doc["collection"]
        with self._connect() as conn:
            conn.execute(
                "UPDATE documents SET filename = ?, collection = ? WHERE id = ?",
                (new_name, new_col, doc_id),
            )
        return True

    def delete_document(self, doc_id: str) -> dict[str, Any] | None:
        doc = self.get_document(doc_id)
        if not doc:
            return None
        with self._connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return doc

    def get_chunks(self, doc_ids: list[str] | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if doc_ids:
                placeholders = ",".join("?" for _ in doc_ids)
                rows = conn.execute(
                    f"""
                    SELECT c.*, d.filename
                    FROM chunks c
                    JOIN documents d ON c.doc_id = d.id
                    WHERE c.doc_id IN ({placeholders})
                    ORDER BY c.doc_id, c.chunk_index
                    """,
                    doc_ids,
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT c.*, d.filename
                    FROM chunks c
                    JOIN documents d ON c.doc_id = d.id
                    ORDER BY c.doc_id, c.chunk_index
                    """
                ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["embedding"] = json.loads(item["embedding"] or "[]")
            result.append(item)
        return result

    # ── Conversations & Messages ─────────────────────────────────────────
    def create_conversation(self, title: str, doc_ids: list[str]) -> str:
        conv_id = uuid.uuid4().hex[:12]
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, doc_ids, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, title.strip() or "New Conversation", json.dumps(doc_ids), now, now),
            )
        return conv_id

    def list_conversations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM conversations ORDER BY updated_at DESC").fetchall()
        return [{**dict(r), "doc_ids": json.loads(r["doc_ids"] or "[]")} for r in rows]

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
            if not row:
                return None
            msgs = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
                (conv_id,),
            ).fetchall()
        return {
            **dict(row),
            "doc_ids": json.loads(row["doc_ids"] or "[]"),
            "messages": [{**dict(m), "citations": json.loads(m["citations"] or "[]")} for m in msgs],
        }

    def rename_conversation(self, conv_id: str, title: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title.strip() or "Untitled Chat", _utc_now(), conv_id),
            )
        return cur.rowcount > 0

    def delete_conversation(self, conv_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        return cur.rowcount > 0

    def add_message(
        self,
        conv_id: str,
        role: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
    ) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (conversation_id, role, content, citations, created_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, role, content, json.dumps(citations or []), now),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))

    # ── Summaries & Quizzes ──────────────────────────────────────────────
    def save_summary(self, doc_id: str, style: str, content: str) -> str:
        sid = uuid.uuid4().hex[:12]
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO summaries (id, doc_id, style, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (sid, doc_id, style, content, _utc_now()),
            )
        return sid

    def list_summaries(self, doc_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if doc_id:
                rows = conn.execute(
                    "SELECT s.*, d.filename FROM summaries s JOIN documents d ON s.doc_id = d.id WHERE s.doc_id = ? ORDER BY s.created_at DESC",
                    (doc_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT s.*, d.filename FROM summaries s JOIN documents d ON s.doc_id = d.id ORDER BY s.created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def save_quiz_attempt(self, doc_id: str, difficulty: str, score: int, total: int) -> str:
        qid = uuid.uuid4().hex[:12]
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO quiz_attempts (id, doc_id, difficulty, score, total, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (qid, doc_id, difficulty, score, total, _utc_now()),
            )
        return qid

    def list_quiz_attempts(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT q.*, d.filename FROM quiz_attempts q JOIN documents d ON q.doc_id = d.id ORDER BY q.created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            convs = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
            quizzes = conn.execute("SELECT COUNT(*) FROM quiz_attempts").fetchone()[0]
        return {
            "total_documents": docs,
            "total_chunks": chunks,
            "total_conversations": convs,
            "total_quizzes": quizzes,
        }
