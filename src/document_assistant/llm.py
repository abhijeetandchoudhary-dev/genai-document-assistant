"""Local Ollama LLM and embedding client with Windows proxy bypass and VRAM-friendly defaults."""

from __future__ import annotations

from typing import Any, Iterator

from ollama import Client

from .config import get_config


class ModelClient:
    """Wrapper around official Ollama Python SDK with lazy connection and trust_env=False."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        embed_model: str | None = None,
    ) -> None:
        cfg = get_config()
        self.model_name = model or cfg.ollama_model
        self.base_url = (base_url or cfg.ollama_base_url).rstrip("/")
        self.embed_model = embed_model or cfg.embed_model
        self.keep_alive = cfg.keep_alive
        self.timeout = cfg.request_timeout
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if self._client is None:
            self._client = Client(
                host=self.base_url,
                timeout=self.timeout,
                trust_env=False,
            )
        return self._client

    def list_models(self) -> list[str]:
        try:
            resp = self._get_client().list()
            models = getattr(resp, "models", resp)
            names = []
            for m in models:
                name = getattr(m, "model", None) or getattr(m, "name", None)
                if name:
                    names.append(str(name))
            return sorted(dict.fromkeys(names))
        except Exception:
            return []

    def is_available(self) -> bool:
        return len(self.list_models()) > 0

    def invoke(self, prompt: str, model: str | None = None) -> str:
        target = model or self.model_name
        try:
            res = self._get_client().generate(
                model=target,
                prompt=prompt,
                keep_alive=self.keep_alive,
            )
            return str(getattr(res, "response", "") or res.get("response", "")).strip()
        except Exception as exc:
            raise RuntimeError(
                f"Unable to use Ollama model {target!r}. "
                "Confirm Ollama is running and the model has been pulled."
            ) from exc

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.3,
    ) -> Iterator[str]:
        target = model or self.model_name
        try:
            stream = self._get_client().chat(
                model=target,
                messages=messages,
                options={"temperature": temperature},
                keep_alive=self.keep_alive,
                stream=True,
            )
            for chunk in stream:
                if isinstance(chunk, dict):
                    text = str(chunk.get("message", {}).get("content", ""))
                else:
                    msg = getattr(chunk, "message", None)
                    text = str(getattr(msg, "content", "") or "")
                if text:
                    yield text
        except Exception as exc:
            raise RuntimeError(
                f"Unable to stream from Ollama model {target!r}. "
                "Confirm Ollama is running and the model has been pulled."
            ) from exc

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings locally in small batches; returns empty lists if embed model unavailable."""
        if not texts:
            return []
        try:
            client = self._get_client()
            resp = client.embed(
                model=self.embed_model,
                input=texts,
                keep_alive="2m",
            )
            embeddings = getattr(resp, "embeddings", None)
            if embeddings is None and isinstance(resp, dict):
                embeddings = resp.get("embeddings")
            if isinstance(embeddings, list) and len(embeddings) == len(texts):
                return [[float(x) for x in vec] for vec in embeddings]
        except Exception:
            pass
        return [[] for _ in texts]
