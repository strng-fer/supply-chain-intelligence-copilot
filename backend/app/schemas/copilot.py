"""Copilot request/response models (CONTRACTS §8).

``CopilotAnswer`` is the exact wire shape returned by the Copilot API and emitted
as the SSE ``result`` event. The evidence objects reuse the M4a
``AnalyticsEvidence`` / ``DocumentEvidence`` dumps so their shapes stay identical.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import FilterParams

Intent = Literal["kpi_lookup", "trend", "sop_qa", "hybrid_rca", "report", "unsupported", "clarification"]
Status = Literal["completed", "partial", "abstained", "rejected", "ai_unavailable"]
Confidence = Literal["low", "medium", "high"]
RecommendationType = Literal["REORDER_SUGGESTION", "SUPPLIER_ESCALATION", "DELIVERY_INVESTIGATION"]


# ---------------------------------------------------------------- request

class CopilotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    filters: FilterParams = Field(default_factory=FilterParams)
    response_mode: Literal["concise", "detailed"] = "concise"


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)


class SessionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    archived: bool | None = None


class SessionDeleteResponse(BaseModel):
    deleted: bool = True
    session_id: str


class SummaryActionItem(BaseModel):
    text: str
    priority: Literal["high", "medium", "low"] = "medium"


class SessionExecutiveSummary(BaseModel):
    title: str
    executive_summary: str
    key_findings: list[str] = Field(default_factory=list)
    risks_and_issues: list[str] = Field(default_factory=list)
    action_items: list[SummaryActionItem] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    turn_count: int = 0
    status: Literal["completed", "partial", "ai_unavailable"] = "completed"
    provider: str = ""
    model: str = ""
    generated_at: str
    note: str | None = None


# ---------------------------------------------------------------- answer parts

class Fact(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class SopReference(BaseModel):
    text: str
    citation_ids: list[str] = Field(default_factory=list)


class Hypothesis(BaseModel):
    text: str
    confidence: Confidence = "low"
    evidence_ids: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    text: str
    type: RecommendationType | None = None
    target: dict[str, Any] = Field(default_factory=dict)


class AnalyticsEvidenceOut(BaseModel):
    evidence_id: str
    query_id: str
    title: str
    sql: str
    params: dict[str, Any] = Field(default_factory=dict)
    filters: dict[str, Any] = Field(default_factory=dict)
    row_count: int = 0
    truncated: bool = False
    duration_ms: int = 0
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)


class DocumentEvidenceOut(BaseModel):
    citation_id: str
    document_id: str
    chunk_id: str
    title: str
    section: str
    version: str
    snippet: str
    score: float = 0.0
    retrieval: Literal["vector", "lexical"] = "lexical"


class Evidence(BaseModel):
    analytics: list[AnalyticsEvidenceOut] = Field(default_factory=list)
    documents: list[DocumentEvidenceOut] = Field(default_factory=list)


class WorkflowStep(BaseModel):
    node: str
    status: str
    duration_ms: int = 0


class Workflow(BaseModel):
    steps: list[WorkflowStep] = Field(default_factory=list)
    tool_calls: int = 0
    provider: str = ""
    model: str = ""


class CopilotAnswer(BaseModel):
    message_id: str
    session_id: str
    question: str
    intent: Intent
    status: Status
    summary: str
    facts: list[Fact] = Field(default_factory=list)
    sop_references: list[SopReference] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    recommendations: list[Recommendation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    evidence: Evidence = Field(default_factory=Evidence)
    workflow: Workflow = Field(default_factory=Workflow)
    filters_applied: dict[str, Any] = Field(default_factory=dict)
    created_at: str


# ---------------------------------------------------------------- session views

class SessionSummary(BaseModel):
    session_id: str
    title: str | None = None
    created_at: str
    updated_at: str | None = None
    archived_at: str | None = None
    is_archived: bool = False
    message_count: int = 0
    last_message_preview: str | None = None
    has_summary: bool = False


class SessionCreateResponse(BaseModel):
    session_id: str
    created_at: str


class SessionListResponse(BaseModel):
    items: list[SessionSummary] = Field(default_factory=list)
    total: int = 0
    active_count: int = 0
    archived_count: int = 0


class SessionMessage(BaseModel):
    message_id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: str
    answer: CopilotAnswer | None = None


class SessionDetailResponse(BaseModel):
    session_id: str
    title: str | None = None
    created_at: str
    updated_at: str | None = None
    archived_at: str | None = None
    is_archived: bool = False
    session_summary: SessionExecutiveSummary | None = None
    summary_updated_at: str | None = None
    messages: list[SessionMessage] = Field(default_factory=list)


__all__ = [
    "AnalyticsEvidenceOut", "Confidence", "CopilotAnswer", "CopilotRequest", "DocumentEvidenceOut", "Evidence",
    "Fact", "Hypothesis", "Intent", "Recommendation", "RecommendationType", "SessionCreateRequest",
    "SessionCreateResponse", "SessionDeleteResponse", "SessionDetailResponse", "SessionExecutiveSummary",
    "SessionListResponse", "SessionMessage", "SessionSummary", "SessionUpdateRequest", "SopReference", "Status",
    "SummaryActionItem", "Workflow", "WorkflowStep",
]
