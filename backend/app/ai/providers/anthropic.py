"""Anthropic Messages API (/v1/messages) adapter for Claude models.

The API key is sent only in the x-api-key header and is never logged, returned by
``info()``, or exposed in error messages.
"""
from __future__ import annotations

import json

import httpx

from app.ai.providers.base import ChatMessage, ModelUnavailable, normalize_v1_base_url, with_retries
from app.core.logging import get_logger

log = get_logger("ai.providers.anthropic")

ANTHROPIC_VERSION = "2023-06-01"
_JSON_SYSTEM_HINT = "Kembalikan HANYA objek JSON valid tanpa markdown atau teks tambahan."


class _RetryableHTTP(Exception):
    pass


_RETRY_ON = (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ConnectTimeout, _RetryableHTTP)


def _extract_anthropic_sse(raw_text: str, provider: str, model: str) -> str:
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
        delta = chunk.get("delta") if isinstance(chunk.get("delta"), dict) else {}
        if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
            parts.append(delta["text"])
        elif isinstance(delta.get("text"), str):
            parts.append(delta["text"])
        elif isinstance(chunk.get("content"), list):
            for block in chunk["content"]:
                if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                    parts.append(block["text"])
    joined = "".join(parts)
    if not joined:
        log.warning("empty anthropic SSE response", extra={"provider": provider, "model": model, "reason": "bad_response"})
        raise ModelUnavailable("anthropic response has no text content", provider=provider, model=model,
                               reason="bad_response")
    return joined


class AnthropicChatModel:
    provider = "anthropic"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        *,
        temperature: float = 0.1,
        timeout_s: float = 45.0,
        max_tokens: int = 700,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        backoff_s: float = 0.5,
    ) -> None:
        if not api_key:
            raise ValueError("anthropic requires LLM_API_KEY")
        self.base_url = normalize_v1_base_url(base_url)
        self.model = model
        self._api_key = api_key
        self.temperature = temperature
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self._transport = transport
        self.backoff_s = backoff_s

    def __repr__(self) -> str:
        return f"AnthropicChatModel(model={self.model!r})"

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def _client(self, timeout: float | httpx.Timeout) -> httpx.Client:
        kwargs: dict = {"base_url": self.base_url, "timeout": timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }

    def complete(
        self,
        messages: list[ChatMessage],
        *,
        json_mode: bool = True,
        timeout_s: float | None = None,
    ) -> str:
        timeout = max(1.0, float(timeout_s if timeout_s is not None else self.timeout_s))
        system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
        if json_mode and not any("json" in p.lower() for p in system_parts):
            system_parts.append(_JSON_SYSTEM_HINT)
        non_system = [
            {"role": m["role"], "content": m["content"]}
            for m in messages
            if m.get("role") in ("user", "assistant")
        ]
        if not non_system:
            non_system = [{"role": "user", "content": ""}]
        payload: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": non_system,
            "stream": False,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        def call() -> str:
            try:
                with self._client(httpx.Timeout(timeout, connect=5.0)) as c:
                    resp = c.post("/messages", json=payload, headers=self._headers())
            except httpx.ReadTimeout as exc:
                log.warning("anthropic timed out", extra={"provider": self.provider, "model": self.model,
                                                          "reason": "timeout"})
                raise ModelUnavailable("anthropic timed out", provider=self.provider, model=self.model,
                                       reason="timeout") from exc
            except httpx.HTTPError as exc:
                if isinstance(exc, _RETRY_ON):
                    raise
                log.warning("anthropic request failed", extra={"provider": self.provider, "model": self.model,
                                                               "reason": "unavailable", "error": type(exc).__name__})
                raise ModelUnavailable(f"anthropic request failed: {type(exc).__name__}",
                                       provider=self.provider, model=self.model) from exc
            if resp.status_code >= 500 or resp.status_code == 429:
                raise _RetryableHTTP(f"HTTP {resp.status_code}")
            if resp.status_code >= 400:
                log.warning("anthropic HTTP error", extra={"provider": self.provider, "model": self.model,
                                                           "status_code": resp.status_code, "reason": "unavailable"})
                raise ModelUnavailable(f"anthropic returned HTTP {resp.status_code}",
                                       provider=self.provider, model=self.model)
            ctype = (resp.headers.get("content-type") or "").lower()
            raw_text = resp.text or ""
            if "text/event-stream" in ctype or raw_text.lstrip().startswith("data:"):
                return _extract_anthropic_sse(raw_text, self.provider, self.model)
            try:
                blocks = resp.json()["content"]
                if not isinstance(blocks, list):
                    raise TypeError("content is not a list")
                parts = [
                    b["text"]
                    for b in blocks
                    if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
                ]
            except (ValueError, KeyError, TypeError) as exc:
                log.warning("anthropic malformed JSON", extra={"provider": self.provider, "model": self.model,
                                                               "reason": "bad_response"})
                raise ModelUnavailable("anthropic response malformed", provider=self.provider,
                                       model=self.model, reason="bad_response") from exc
            if not parts:
                log.warning("anthropic empty text", extra={"provider": self.provider, "model": self.model,
                                                           "reason": "bad_response"})
                raise ModelUnavailable("anthropic response has no text content", provider=self.provider,
                                       model=self.model, reason="bad_response")
            return "".join(parts)

        return with_retries(call, attempts=self.max_retries, provider=self.provider, model=self.model,
                            retry_on=_RETRY_ON, what="chat", backoff_s=self.backoff_s)

    def health(self) -> bool:
        try:
            with self._client(3.0) as c:
                return c.get("/models", headers=self._headers()).status_code == 200
        except httpx.HTTPError:
            return False
