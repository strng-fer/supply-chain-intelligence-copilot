from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.approvals.state_machine import SIMULATED_NOTICE

RecType = Literal["REORDER_SUGGESTION", "SUPPLIER_ESCALATION", "DELIVERY_INVESTIGATION"]
RecStatus = Literal["DRAFT", "PENDING_REVIEW", "APPROVED", "REJECTED", "CANCELLED"]


class RecommendationTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    warehouse_id: str | None = Field(default=None, max_length=64)
    sku_id: str | None = Field(default=None, max_length=64)
    supplier_id: str | None = Field(default=None, max_length=64)
    shipment_id: str | None = Field(default=None, max_length=64)


class RecommendationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: RecType
    title: str = Field(min_length=1, max_length=200)
    rationale: str = Field(default="", max_length=4000)
    target: RecommendationTarget = Field(default_factory=RecommendationTarget)
    evidence_refs: list[dict[str, Any] | str] = Field(default_factory=list, max_length=50)
    source_message_id: UUID | None = None


class TransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str | None = Field(default=None, max_length=2000)
    version: int | None = Field(default=None, ge=1, description="Optimistic-concurrency check (optional)")


class DecisionRequest(TransitionRequest):
    decision: Literal["APPROVE", "REJECT", "REQUEST_REVISION"]


class UserRef(BaseModel):
    id: int
    username: str
    display_name: str


class ApprovalEvent(BaseModel):
    id: int
    from_status: str | None
    to_status: str
    action: str
    comment: str | None
    created_at: datetime
    actor_id: int
    actor_username: str
    actor_role: str


class Recommendation(BaseModel):
    id: UUID
    type: RecType
    title: str
    rationale: str
    target: dict[str, Any]
    evidence_refs: list[Any]
    source_message_id: UUID | None
    status: RecStatus
    version: int
    created_at: datetime
    updated_at: datetime
    created_by: UserRef
    available_actions: list[str]
    simulated: Literal[True] = True
    notice: str = SIMULATED_NOTICE


class RecommendationDetail(Recommendation):
    events: list[ApprovalEvent]


class RecommendationPage(BaseModel):
    items: list[Recommendation]
    total: int
    page: int
    page_size: int
