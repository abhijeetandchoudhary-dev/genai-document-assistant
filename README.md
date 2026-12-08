# DocuMind — GenAI Document Assistant

A local-first, hardware-optimized AI Document Intelligence Platform built on top of `govardhanreddi/genai-document-assistant` (MIT License). Designed for Windows 11 laptops with 4GB VRAM (e.g., ASUS TUF A15 RTX 3050 + 16GB RAM) using **Ollama** local inference.

## Features

- **Dashboard**: KPI metrics, quick PDF/TXT upload with live ingestion pipeline tracker, recent documents, and activity.
- **My Documents**: Multi-file PDF & TXT uploads, collections, search & filtering, rename/delete, and **Semantic Search** across all documents.
- **Selective OCR**: Automatic **RapidOCR** fallback only on scanned PDF pages with no selectable text (zero overhead on digital PDFs).
- **AI Workspace**: Multi-document RAG chat with streaming responses, persistent conversation history, and **clickable page-level citations** (`#page=X`).
- **Summarization Studio**: Quick, Detailed, Executive, and Structured study summaries with **TXT** and **PDF** export.
- **Quiz & Learning Studio**: Grounded MCQ, True/False, and Short-Answer quizzes with difficulty levels, **3D Flip Cards** for answer/citation reveal, and score tracking.
- **Settings & Diagnostics**: Ollama connection status, model selection, Dark/Light themes, and storage diagnostics.

## Technology Stack

- **Backend**: Python 3.10+, FastAPI, Uvicorn, SQLite
- **Document & OCR**: PyMuPDF (`pymupdf`), RapidOCR (`rapidocr-onnxruntime`)
- **Vector Retrieval**: Ollama `nomic-embed-text:latest` + NumPy cosine similarity + lexical hybrid scoring
- **Local LLM**: Ollama (`llama3.2:1b` default for 4GB VRAM)
- **Frontend**: Custom Linear/Notion-inspired SaaS UI (HTML/CSS/JS) with Dark/Light themes & interactive motion FX

## Recommended Ollama Models (4GB VRAM)

```powershell
ollama pull llama3.2:1b
ollama pull nomic-embed-text
```

## Quick Start (Windows 11)

1. **One-time setup**: Double-click `setup.bat` (or run `.\setup.bat` in terminal).
2. **Launch app**: Double-click `run.bat` (or run `.\run.bat` in terminal).
3. Open **http://127.0.0.1:8001** in Brave or your default browser.

## Project Structure

```text
genai-document-assistant/
├── server.py                  # FastAPI REST & SSE server
├── setup.bat                  # Windows 11 venv + dependency setup
├── run.bat                    # One-click launch (opens port 8001)
├── requirements.txt           # Minimal runtime dependencies
├── .env.example               # Hardware-tuned environment defaults
├── DEVELOPMENT_LOG.md         # Phase-by-phase engineering log
├── src/document_assistant/
│   ├── config.py              # Hardware-aware defaults
│   ├── storage.py             # SQLite persistence
│   ├── document_loader.py     # PyMuPDF + selective RapidOCR
│   ├── vector_store.py        # Hybrid semantic + lexical retrieval
│   ├── llm.py                 # Ollama client (proxy-safe trust_env=False)
│   ├── service.py             # RAG chat, summaries, quizzes
│   └── text_utils.py          # Chunking & JSON helpers
├── static/                    # Custom SaaS frontend (HTML, CSS, JS, FX)
└── tests/                     # Unit & integration test suite
```

## Troubleshooting

- **Ollama shows Offline**: Make sure Ollama is running (`ollama serve`) and at least `llama3.2:1b` is pulled (`ollama list`).
- **Port 8001 in use**: Edit `run.bat` to change `--port 8001` to another free port.
