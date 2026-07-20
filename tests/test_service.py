from document_assistant.service import create_challenges, summarise


class FakeClient:
    def __init__(self, response: str) -> None:
        self.response = response
        self.prompt = ""

    def invoke(self, prompt: str) -> str:
        self.prompt = prompt
        return self.response


def test_summarise_uses_document_context() -> None:
    client = FakeClient("A concise summary")
    result = summarise("A report about data quality.", client=client)
    assert result == "A concise summary"
    assert "data quality" in client.prompt


def test_create_challenges_validates_json_fields() -> None:
    client = FakeClient(
        '[{"question":"Why?","answer":"Because.","evidence":"The text explains it."}]'
    )
    challenges = create_challenges("Source text", count=1, client=client)
    assert challenges[0].question == "Why?"
