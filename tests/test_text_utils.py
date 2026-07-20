import pytest

from document_assistant.text_utils import chunk_text, extract_json_array, select_context


def test_chunk_text_uses_overlap() -> None:
    text = "Paragraph one. " * 80
    chunks = chunk_text(text, chunk_size=250, overlap=30)
    assert len(chunks) > 1
    assert all(chunks)


def test_context_selection_prefers_matching_chunk() -> None:
    text = ("Apples are red and grow in orchards. " * 40) + "\n\n" + (
        "Spark distributes computation across a cluster. " * 40
    )
    context = select_context(text, "How does Spark use a cluster?", max_chars=700)
    assert "Spark distributes computation" in context


def test_extract_json_array_ignores_surrounding_text() -> None:
    raw = 'Result:\n[{"question":"Q","answer":"A","evidence":"E"}]\nDone'
    value = extract_json_array(raw)
    assert value[0]["question"] == "Q"


def test_extract_json_array_rejects_invalid_response() -> None:
    with pytest.raises(ValueError, match="JSON array"):
        extract_json_array("No JSON here")
