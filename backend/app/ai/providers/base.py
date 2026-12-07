"""Provider-neutral interfaces for chat and embedding models.

Every adapter raises ``ModelUnavailable`` (never a raw httpx error) when the
runtime is not configured, unreachable, times out, or returns an unusable body.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, Protocol, TypeVar, runtime_checkable
from urllib.parse import urlparse

from app.core.logging import get_logger

log = get_logger("ai.providers")

ChatMessage = dict[str, str]  # {"role": "system"|"user"|"assistant", "content": "..."}
T = TypeVar("T")

EMBEDDING_DIM = 1024  # knowledge.chunks.embedding is vector(1024)
MAX_RETRIES = 2


class ModelUnavailable(RuntimeError):
    """The model runtime is not configured, unreachable, timed out or returned an unusable response.

    ``reason`` is one of ``not_configured``, ``timeout``, ``unavailable``, ``bad_response``.
    """

    def __init__(self, message: str, *, provider: str = "", model: str = "", reason: str = "unavailable") -> None:
        super().__init__(message)
        self.provider = provider
        self.model = model
        self.reason = reason


@runtime_checkable
class ChatModel(Protocol):
    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        """Return the assistant message text. Raises ``ModelUnavailable``."""
        ...

    def info(self) -> dict[str, str]:
        """``{"provider": ..., "model": ...}``; never contains secrets."""
        ...

    def health(self) -> bool: ...


@runtime_checkable
class EmbeddingModel(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One ``dim``-length vector per input text. Raises ``ModelUnavailable``."""
        ...

    def info(self) -> dict[str, str]: ...

    def health(self) -> bool: ...


def with_retries(fn: Callable[[], T], *, attempts: int, provider: str, model: str,
                 retry_on: tuple[type[BaseException], ...], what: str, backoff_s: float = 0.5) -> T:
    """Run ``fn`` up to 1 + attempts times (attempts clamped to 0..2) with a short linear backoff.

    Only exceptions in ``retry_on`` are retried; ``ModelUnavailable`` raised by ``fn``
    propagates immediately.
    """
    last: BaseException | None = None
    total = 1 + max(0, min(attempts, MAX_RETRIES))
    for i in range(total):
        try:
            return fn()
        except retry_on as exc:  # noqa: PERF203
            last = exc
            log.warning("model call failed", extra={"provider": provider, "model": model, "what": what,
                                                    "attempt": i + 1, "error": type(exc).__name__})
            if i + 1 < total and backoff_s > 0:
                time.sleep(backoff_s * (i + 1))
    reason = "timeout" if last is not None and "timeout" in type(last).__name__.lower() else "unavailable"
    raise ModelUnavailable(f"{provider} {what} failed after {total} attempt(s): {type(last).__name__}",
                           provider=provider, model=model, reason=reason) from last


def describe(provider: str, model: str) -> dict[str, Any]:
    return {"provider": provider, "model": model}


def normalize_v1_base_url(base_url: str) -> str:
    """Append /v1 only when no path prefix is present (preserves paths like /v1beta/openai)."""
    base = base_url.rstrip("/")
    parsed = urlparse(base)
    return f"{base}/v1" if parsed.path in ("", "/") else base
