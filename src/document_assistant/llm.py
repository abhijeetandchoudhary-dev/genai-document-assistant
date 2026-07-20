"""Lazy Ollama model client."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


class ModelClient:
    """Thin wrapper around LangChain's Ollama integration."""

    def __init__(self, model: str | None = None, base_url: str | None = None) -> None:
        self.model_name = model or os.getenv("OLLAMA_MODEL", "gemma:2b")
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from langchain_ollama import OllamaLLM
            except ImportError as exc:
                raise RuntimeError(
                    "langchain-ollama is not installed. Run pip install -r requirements.txt"
                ) from exc
            self._client = OllamaLLM(model=self.model_name, base_url=self.base_url)
        return self._client

    def invoke(self, prompt: str) -> str:
        try:
            response = self._get_client().invoke(prompt)
        except Exception as exc:
            raise RuntimeError(
                f"Unable to use Ollama model {self.model_name!r}. "
                "Confirm Ollama is running and the model has been pulled."
            ) from exc
        return str(response).strip()
