"""OpenAI-compatible ``/chat/completions`` adapter (OpenAI, DeepSeek, Gemini, OpenRouter, etc.).

Disabled unless a key-requiring OpenAI-compatible provider and ``LLM_API_KEY`` are set
(the factory enforces this). The key is sent only in the Authorization header and is
never logged, returned by ``info()``, or put into error messages.
"""
from __future__ import annotations

import httpx

from app.ai.providers.base import ChatMessage, ModelUnavailable, normalize_v1_base_url, with_retries


class _RetryableHTTP(Exception):
    pass


_RETRY_ON = (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ConnectTimeout, _RetryableHTTP)


class OpenAICompatChatModel:
    provider = "openai_compat"

    def __init__(self, base_url: str, model: str, api_key: str, *, provider_name: str = "openai_compat",
                 temperature: float = 0.1, timeout_s: float = 45.0, max_tokens: int = 700,
                 max_retries: int = 2, transport: httpx.BaseTransport | None = None,
                 backoff_s: float = 0.5) -> None:
        if not api_key:
            raise ValueError(f"{provider_name} requires LLM_API_KEY")
        self.provider = provider_name
        self.base_url = normalize_v1_base_url(base_url)
        self.model = model
        self._api_key = api_key
        self.temperature = temperature
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self._transport = transport
        self.backoff_s = backoff_s

    def __repr__(self) -> str:  # never show the key
        return f"OpenAICompatChatModel(provider={self.provider!r}, model={self.model!r})"

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def _client(self, timeout: float | httpx.Timeout) -> httpx.Client:
        kwargs: dict = {"base_url": self.base_url, "timeout": timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        timeout = max(1.0, float(timeout_s if timeout_s is not None else self.timeout_s))
        payload: dict = {"model": self.model, "messages": messages, "temperature": self.temperature,
                         "max_tokens": self.max_tokens}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        def call() -> str:
            try:
                with self._client(httpx.Timeout(timeout, connect=5.0)) as c:
                    resp = c.post("/chat/completions", json=payload, headers=self._headers())
            except httpx.ReadTimeout as exc:
                raise ModelUnavailable(f"{self.provider} timed out", provider=self.provider, model=self.model,
                                       reason="timeout") from exc
            except httpx.HTTPError as exc:
                if isinstance(exc, _RETRY_ON):
                    raise
                raise ModelUnavailable(f"{self.provider} request failed: {type(exc).__name__}",
                                       provider=self.provider, model=self.model) from exc
            if resp.status_code >= 500 or resp.status_code == 429:
                raise _RetryableHTTP(f"HTTP {resp.status_code}")
            if resp.status_code >= 400:
                raise ModelUnavailable(f"{self.provider} returned HTTP {resp.status_code}", provider=self.provider,
                                       model=self.model)
            try:
                content = resp.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise ModelUnavailable(f"{self.provider} response malformed", provider=self.provider,
                                       model=self.model) from exc
            if not isinstance(content, str):
                raise ModelUnavailable(f"{self.provider} response has no content", provider=self.provider,
                                       model=self.model)
            return content

        return with_retries(call, attempts=self.max_retries, provider=self.provider, model=self.model,
                            retry_on=_RETRY_ON, what="chat", backoff_s=self.backoff_s)

    def health(self) -> bool:
        try:
            with self._client(3.0) as c:
                return c.get("/models", headers=self._headers()).status_code == 200
        except httpx.HTTPError:
            return False
