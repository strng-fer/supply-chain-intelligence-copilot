"""OpenAI-compatible ``/chat/completions`` adapter (OpenAI, DeepSeek, Gemini, OpenRouter, etc.).

Disabled unless a key-requiring OpenAI-compatible provider and ``LLM_API_KEY`` are set
(the factory enforces this). The key is sent only in the Authorization header and is
never logged, returned by ``info()``, or put into error messages.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from app.ai.providers.base import ChatMessage, ModelUnavailable, normalize_v1_base_url, with_retries
from app.core.logging import get_logger

log = get_logger("ai.providers.openai_compat")


class _RetryableHTTP(Exception):
    pass


_RETRY_ON = (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ConnectTimeout, _RetryableHTTP)


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                txt = item.get("text")
                if isinstance(txt, str):
                    parts.append(txt)
        return "".join(parts)
    return ""


def _extract_sse_content(raw_text: str, provider: str, model: str) -> str:
    parts: list[str] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("data:"):
            continue
        data_str = stripped[5:].strip()
        if not data_str or data_str == "[DONE]":
            continue
        try:
            chunk = json.loads(data_str)
        except ValueError:
            continue
        if not isinstance(chunk, dict):
            continue
        choices = chunk.get("choices")
        if not isinstance(choices, list) or not choices:
            continue
        c0 = choices[0] if isinstance(choices[0], dict) else {}
        delta = c0.get("delta") if isinstance(c0.get("delta"), dict) else {}
        text = _text_from_content(delta.get("content"))
        if not text:
            msg = c0.get("message") if isinstance(c0.get("message"), dict) else {}
            text = _text_from_content(msg.get("content"))
        if not text and isinstance(c0.get("text"), str):
            text = c0["text"]
        if text:
            parts.append(text)
    joined = "".join(parts)
    if not joined:
        log.warning("empty SSE response", extra={"provider": provider, "model": model, "reason": "bad_response"})
        raise ModelUnavailable(f"{provider} response has no content", provider=provider, model=model,
                               reason="bad_response")
    return joined


def _extract_content(resp: httpx.Response, provider: str, model: str) -> str:
    ctype = (resp.headers.get("content-type") or "").lower()
    raw_text = resp.text or ""
    if "text/event-stream" in ctype or raw_text.lstrip().startswith("data:"):
        return _extract_sse_content(raw_text, provider, model)
    try:
        body = resp.json()
        choices = body["choices"]
        if not isinstance(choices, list) or not choices:
            raise ValueError("empty choices")
        c0 = choices[0]
        msg = c0.get("message") if isinstance(c0.get("message"), dict) else {}
        raw_content = msg.get("content")
        if raw_content is None:
            raw_content = c0.get("text")
        text = _text_from_content(raw_content)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        log.warning("malformed JSON response", extra={"provider": provider, "model": model, "reason": "bad_response"})
        raise ModelUnavailable(f"{provider} response malformed", provider=provider, model=model,
                               reason="bad_response") from exc
    if not text:
        log.warning("empty response content", extra={"provider": provider, "model": model, "reason": "bad_response"})
        raise ModelUnavailable(f"{provider} response has no content", provider=provider, model=model,
                               reason="bad_response")
    return text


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

    def _post_chat(self, client: httpx.Client, payload: dict) -> httpx.Response:
        try:
            return client.post("/chat/completions", json=payload, headers=self._headers())
        except httpx.ReadTimeout as exc:
            log.warning("chat request timed out", extra={"provider": self.provider, "model": self.model,
                                                         "reason": "timeout"})
            raise ModelUnavailable(f"{self.provider} timed out", provider=self.provider, model=self.model,
                                   reason="timeout") from exc
        except httpx.HTTPError as exc:
            if isinstance(exc, _RETRY_ON):
                raise
            log.warning("chat request failed", extra={"provider": self.provider, "model": self.model,
                                                      "reason": "unavailable", "error": type(exc).__name__})
            raise ModelUnavailable(f"{self.provider} request failed: {type(exc).__name__}",
                                   provider=self.provider, model=self.model) from exc

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        timeout = max(1.0, float(timeout_s if timeout_s is not None else self.timeout_s))
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        def call() -> str:
            with self._client(httpx.Timeout(timeout, connect=5.0)) as c:
                resp = self._post_chat(c, payload)
                if resp.status_code in (400, 422) and "response_format" in payload:
                    fallback_payload = {k: v for k, v in payload.items() if k != "response_format"}
                    resp = self._post_chat(c, fallback_payload)
            if resp.status_code >= 500 or resp.status_code == 429:
                raise _RetryableHTTP(f"HTTP {resp.status_code}")
            if resp.status_code >= 400:
                log.warning("chat HTTP error", extra={"provider": self.provider, "model": self.model,
                                                      "status_code": resp.status_code, "reason": "unavailable"})
                raise ModelUnavailable(f"{self.provider} returned HTTP {resp.status_code}", provider=self.provider,
                                       model=self.model)
            return _extract_content(resp, self.provider, self.model)

        return with_retries(call, attempts=self.max_retries, provider=self.provider, model=self.model,
                            retry_on=_RETRY_ON, what="chat", backoff_s=self.backoff_s)

    def health(self) -> bool:
        try:
            with self._client(3.0) as c:
                return c.get("/models", headers=self._headers()).status_code == 200
        except httpx.HTTPError:
            return False
