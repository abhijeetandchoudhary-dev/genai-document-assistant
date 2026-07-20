# Design decisions

## Lazy LLM initialisation

The Ollama client is created only when an LLM operation is requested. This allows deterministic parsing and utility tests to run without a model server.

## Lightweight retrieval

The project uses overlapping character chunks and lexical overlap. This is transparent and dependency-light, but less capable than embedding retrieval for synonyms and conceptual similarity.

## Strict JSON challenges

The challenge prompt asks for a JSON array. The parser also extracts a JSON array from surrounding text and validates the required fields before returning items to the UI.

## Upload constraints

The Streamlit configuration limits uploads to 25 MB. PDF extraction can still be expensive for complex files, and scanned PDFs require OCR, which is outside this prototype.
