"""Ollama adapters: ``/api/chat`` (chat, JSON mode) and ``/api/embed`` (embeddings).

``transport`` lets tests inject ``httpx.MockTransport``; production uses the default.
"""
from __future__ import annotations

from typing import Any

import httpx

from app.ai.providers.base import EMBEDDING_DIM, ChatMessage, ModelUnavailable, with_retries

MAX_NUM_CTX = 4096


class _RetryableHTTP(Exception):
    """5xx from the runtime: worth one more attempt."""


# Connection problems and 5xx are retried; read timeouts are not (a CPU model that
# timed out once will time out again and only burn the Copilot deadline).
_RETRY_ON = (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ConnectTimeout, _RetryableHTTP)


def _post(client: httpx.Client, path: str, payload: dict, *, provider: str, model: str) -> dict:
    try:
        resp = client.post(path, json=payload)
    except httpx.ReadTimeout as exc:
        raise ModelUnavailable(f"{provider} timed out", provider=provider, model=model, reason="timeout") from exc
    except httpx.HTTPError as exc:
        if isinstance(exc, _RETRY_ON):
            raise
        raise ModelUnavailable(f"{provider} request failed: {type(exc).__name__}", provider=provider,
                               model=model) from exc
    if resp.status_code >= 500:
        raise _RetryableHTTP(f"HTTP {resp.status_code}")
    if resp.status_code >= 400:
        raise ModelUnavailable(f"{provider} returned HTTP {resp.status_code}", provider=provider, model=model,
                               reason="bad_response")
    try:
        return resp.json()
    except ValueError as exc:
        raise ModelUnavailable(f"{provider} returned non-JSON body", provider=provider, model=model,
                               reason="bad_response") from exc


class _Base:
    def __init__(self, base_url: str, model: str, *, transport: httpx.BaseTransport | None,
                 backoff_s: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._transport = transport
        self.backoff_s = backoff_s

    def _client(self, timeout: float | httpx.Timeout) -> httpx.Client:
        kwargs: dict[str, Any] = {"base_url": self.base_url, "timeout": timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def _model_listed(self) -> bool:
        try:
            with self._client(3.0) as client:
                resp = client.get("/api/tags")
            if resp.status_code != 200:
                return False
            names = {m.get("name", "") for m in resp.json().get("models", [])}
            return self.model in names or f"{self.model}:latest" in names
        except (httpx.HTTPError, ValueError, AttributeError):
            return False


class OllamaChatModel(_Base):
    provider = "ollama"

    def __init__(self, base_url: str, model: str, *, temperature: float = 0.1, timeout_s: float = 45.0,
                 num_ctx: int = MAX_NUM_CTX, num_predict: int = 700, max_retries: int = 2,
                 transport: httpx.BaseTransport | None = None, backoff_s: float = 0.5,
                 keep_alive: str | None = None) -> None:
        super().__init__(base_url, model, transport=transport, backoff_s=backoff_s)
        self.temperature = temperature
        self.timeout_s = timeout_s
        self.num_ctx = max(512, min(int(num_ctx), MAX_NUM_CTX))
        self.num_predict = num_predict
        self.max_retries = max_retries
        self.keep_alive = keep_alive

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        timeout = max(1.0, float(timeout_s if timeout_s is not None else self.timeout_s))
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx, "num_predict": self.num_predict},
        }
        if json_mode:
            payload["format"] = "json"
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive

        def call() -> str:
            with self._client(httpx.Timeout(timeout, connect=5.0)) as client:
                body = _post(client, "/api/chat", payload, provider=self.provider, model=self.model)
            content = (body.get("message") or {}).get("content")
            if not isinstance(content, str):
                raise ModelUnavailable("ollama chat response has no message content", provider=self.provider,
                                       model=self.model, reason="bad_response")
            return content

        return with_retries(call, attempts=self.max_retries, provider=self.provider, model=self.model,
                            retry_on=_RETRY_ON, what="chat", backoff_s=self.backoff_s)

    def health(self) -> bool:
        return self._model_listed()


class OllamaEmbeddingModel(_Base):
    provider = "ollama"

    def __init__(self, base_url: str, model: str, *, dim: int = EMBEDDING_DIM, timeout_s: float = 60.0,
                 max_retries: int = 2, batch_size: int = 16, transport: httpx.BaseTransport | None = None,
                 backoff_s: float = 0.5) -> None:
        super().__init__(base_url, model, transport=transport, backoff_s=backoff_s)
        self.dim = dim
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.batch_size = batch_size

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]

            def call(batch: list[str] = batch) -> list[list[float]]:
                with self._client(httpx.Timeout(self.timeout_s, connect=5.0)) as c:
                    body = _post(c, "/api/embed", {"model": self.model, "input": batch},
                                 provider=self.provider, model=self.model)
                vectors = body.get("embeddings")
                if not isinstance(vectors, list) or len(vectors) != len(batch):
                    raise ModelUnavailable("ollama embed returned an unexpected payload", provider=self.provider,
                                           model=self.model, reason="bad_response")
                for v in vectors:
                    if not isinstance(v, list) or len(v) != self.dim:
                        raise ModelUnavailable(f"embedding dim != {self.dim}", provider=self.provider,
                                               model=self.model, reason="bad_response")
                return [[float(x) for x in v] for v in vectors]

            out.extend(with_retries(call, attempts=self.max_retries, provider=self.provider, model=self.model,
                                    retry_on=_RETRY_ON, what="embed", backoff_s=self.backoff_s))
        return out

    def health(self) -> bool:
        return self._model_listed()
