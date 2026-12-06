"""Deterministic fake models for tests and offline demos (no network)."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Sequence

from app.ai.providers.base import EMBEDDING_DIM, ChatMessage, ModelUnavailable

_TOKEN = re.compile(r"[a-z0-9]+")
_EVIDENCE_ID = re.compile(r"\b([AD]\d{1,2})\b")

Responder = Callable[[list[ChatMessage]], str]


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 2]


class FakeEmbeddingModel:
    """Hashed bag-of-words, L2-normalised, ``dim``-length vectors.

    Deterministic across processes (sha256 of each token). Texts sharing more
    tokens have higher cosine similarity; texts sharing none have cosine 0.
    """

    provider = "fake"

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim
        self.calls = 0

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": "fake-embed"}

    def health(self) -> bool:
        return True

    def _vector(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in _tokens(text):
            h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
            v[h % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v))
        if norm == 0:  # no tokens: tiny constant vector so cosine distance stays defined
            v[0] = 1.0
            norm = 1.0
        return [x / norm for x in v]

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [self._vector(t) for t in texts]


class FailingEmbeddingModel:
    """Simulates an embedding outage: every call raises ModelUnavailable."""

    provider = "fake"
    dim = EMBEDDING_DIM

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": "fake-embed-down"}

    def health(self) -> bool:
        return False

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise ModelUnavailable("fake embeddings down", provider="fake", model="fake-embed-down")


def task_of(messages: list[ChatMessage]) -> str:
    """Prompts may declare ``TASK: <name>`` in the system message (used for task-mapped fakes)."""
    for m in messages:
        if m.get("role") == "system":
            match = re.search(r"TASK:\s*([a-z_]+)", m.get("content", ""))
            if match:
                return match.group(1)
    return ""


def default_synthesis(messages: list[ChatMessage]) -> dict:
    """A plausible synthesis JSON that only cites ids present in the user prompt."""
    user = "\n".join(m["content"] for m in messages if m["role"] == "user")
    ids = sorted(set(_EVIDENCE_ID.findall(user)), key=lambda s: (s[0], int(s[1:])))
    a_ids = [i for i in ids if i.startswith("A")]
    d_ids = [i for i in ids if i.startswith("D")]
    return {
        "summary": "Ringkasan berdasarkan bukti yang tersedia.",
        "sop_references": [{"text": "Prosedur terkait sesuai SOP yang dikutip.", "citation_ids": d_ids[:2]}]
        if d_ids else [],
        "hypotheses": [{"text": "Hipotesis: pola ini mungkin berkaitan dengan carrier tertentu.",
                        "confidence": "low", "evidence_ids": a_ids[:1]}] if a_ids else [],
        "recommendations": [{"text": "Lakukan investigasi pengiriman untuk kelompok yang paling terdampak.",
                             "type": "DELIVERY_INVESTIGATION", "target": {}}] if a_ids else [],
        "limitations": [],
    }


class FakeChatModel:
    """Scriptable chat model.

    ``responses`` may be:
    - a callable ``(messages) -> str`` used for every call;
    - a sequence of strings/callables consumed in order (the last one repeats);
    - a single string returned for every call;
    - a dict mapping a task name (``TASK: <name>`` in the system prompt) to a
      string or callable; unmapped tasks get defaults (``synthesize`` -> a
      citation-safe JSON, otherwise ``"{}"``).
    Every call is recorded in ``calls`` (task, messages, json_mode, timeout_s).
    """

    provider = "fake"

    def __init__(self, responses: dict[str, str | Responder] | Sequence[str | Responder] | str | Responder
                 | None = None, model: str = "fake-chat") -> None:
        self.responses = responses
        self.model = model
        self.calls: list[dict] = []

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def health(self) -> bool:
        return True

    def _pick(self, task: str, messages: list[ChatMessage]) -> str | Responder | None:
        r = self.responses
        if r is None:
            return None
        if callable(r) or isinstance(r, str):
            return r
        if isinstance(r, dict):
            return r.get(task)
        seq = list(r)
        if not seq:
            return None
        return seq[min(len(self.calls) - 1, len(seq) - 1)]

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        task = task_of(messages)
        self.calls.append({"task": task, "messages": [dict(m) for m in messages], "json_mode": json_mode,
                           "timeout_s": timeout_s})
        resp = self._pick(task, messages)
        if callable(resp):
            return resp(messages)
        if isinstance(resp, str):
            return resp
        if task == "synthesize":
            return json.dumps(default_synthesis(messages), ensure_ascii=False)
        return "{}"


class FailingChatModel:
    """Simulates an LLM outage: every call raises ModelUnavailable."""

    provider = "fake"

    def __init__(self, model: str = "fake-chat-down", reason: str = "unavailable") -> None:
        self.model = model
        self.reason = reason
        self.calls = 0

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def health(self) -> bool:
        return False

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        self.calls += 1
        raise ModelUnavailable("fake LLM down", provider=self.provider, model=self.model, reason=self.reason)


UnavailableChatModel = FailingChatModel  # backwards-compatible alias

__all__ = ["FakeChatModel", "FailingChatModel", "FakeEmbeddingModel", "FailingEmbeddingModel",
           "UnavailableChatModel", "default_synthesis", "task_of"]
