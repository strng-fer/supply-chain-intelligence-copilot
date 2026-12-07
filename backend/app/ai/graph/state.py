"""Typed state for the bounded Copilot graph.

Everything the graph needs is carried in one ``CopilotContext`` instance. The
LangGraph state is just ``{"ctx": CopilotContext}`` so nodes mutate the context
in place and the merge semantics stay trivial (and the nodes stay unit-testable
without LangGraph). Hard limits (steps / tool calls / wall-clock) are enforced
by the context, not by LangGraph recursion alone.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict

from app.ai.evidence import AnalyticsEvidence, DocumentEvidence
from app.ai.providers.base import ChatModel, EmbeddingModel
from app.ai.settings import AIConfig
from app.analytics.filters import ResolvedFilters
from app.core.security import CurrentUser

ProgressCallback = Callable[[str, str, str], None]

# Intents / statuses mirror app.schemas.copilot.
DATA_INTENTS = frozenset({"kpi_lookup", "trend", "hybrid_rca", "report"})


class GraphState(TypedDict):
    ctx: "CopilotContext"


@dataclass
class CopilotContext:
    # --- inputs ---
    question: str
    user: CurrentUser
    filters: ResolvedFilters
    response_mode: str
    chat: ChatModel
    embedder: EmbeddingModel | None
    config: AIConfig
    db: Any  # SQLAlchemy Session/Connection (scic_app) for templates + RAG
    progress_callback: ProgressCallback | None = None
    history: list[dict[str, str]] = field(default_factory=list)

    # --- plan (set by route) ---
    intent: str = "clarification"
    plan_templates: list[str] = field(default_factory=list)
    rag_query: str | None = None
    freeform_sql: str | None = None
    clarification_question: str | None = None
    clarification_reply: str | None = None
    is_greeting: bool = False
    route_model_unavailable: bool = False

    # --- evidence + synthesis ---
    analytics: list[AnalyticsEvidence] = field(default_factory=list)
    documents: list[DocumentEvidence] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(default_factory=list)  # {text, evidence_ids}
    sop_references: list[dict[str, Any]] = field(default_factory=list)
    hypotheses: list[dict[str, Any]] = field(default_factory=list)
    recommendations: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    summary: str = ""

    # --- bookkeeping ---
    status: str = "completed"
    steps: list[dict[str, Any]] = field(default_factory=list)  # {node, status, duration_ms}
    tool_calls: int = 0
    steps_used: int = 0
    started: float = field(default_factory=time.perf_counter)
    rag_mode: str = "none"

    # evidence id counters
    _a_seq: int = 0
    _d_seq: int = 0

    # --- budget helpers ---
    def over_deadline(self) -> bool:
        return (time.perf_counter() - self.started) > self.config.deadline_s

    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self.started) * 1000)

    def tool_budget_left(self) -> int:
        return max(0, self.config.max_tool_calls - self.tool_calls)

    def next_analytics_id(self) -> str:
        self._a_seq += 1
        return f"A{self._a_seq}"

    def note(self, text: str) -> None:
        if text and text not in self.limitations:
            self.limitations.append(text)

    def emit(self, node: str, status: str, message: str) -> None:
        if self.progress_callback is not None:
            try:
                self.progress_callback(node, status, message)
            except Exception:  # noqa: BLE001 - a bad callback must not break the graph
                pass

    def record_step(self, node: str, status: str, started: float, message: str = "") -> None:
        self.steps.append({"node": node, "status": status, "duration_ms": int((time.perf_counter() - started) * 1000)})
        self.emit(node, status, message)


__all__ = ["CopilotContext", "DATA_INTENTS", "GraphState", "ProgressCallback"]
