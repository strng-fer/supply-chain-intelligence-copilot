"""Recommendation drafts + simulated approval workflow (CONTRACTS §7)."""
from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.analytics.query import Pagination
from app.api.deps import AnalystUser, DbSession, ManagerUser, ViewerUser, pagination
from app.approvals import service
from app.approvals.state_machine import Action
from app.audit import record_event_now
from app.core.errors import ApiError
from app.core.security import CurrentUser
from app.schemas.common import ERROR_RESPONSES
from app.schemas.recommendations import (
    DecisionRequest,
    Recommendation,
    RecommendationCreate,
    RecommendationDetail,
    RecommendationPage,
    TransitionRequest,
)

router = APIRouter(prefix="/recommendations", tags=["recommendations"],
                   responses={**ERROR_RESPONSES, 409: ERROR_RESPONSES[422] | {"description": "INVALID_TRANSITION"}})


def _detail(session, rec: dict, user: CurrentUser) -> dict:
    return {**service.present(rec, user), "events": service.events(session, rec["id"])}


def _transition(session, user: CurrentUser, rec_id: uuid.UUID, action: Action, body: TransitionRequest) -> dict:
    try:
        rec = service.transition(session, user, rec_id, action, comment=body.comment, expected_version=body.version)
    except ApiError as exc:
        if exc.status_code in (403, 409):
            record_event_now(event_type="recommendation.transition", user=user, resource=f"recommendation:{rec_id}",
                             action=action.value, status="rejected", details={"code": exc.code})
        raise
    return _detail(session, rec, user)


@router.post("", response_model=RecommendationDetail, status_code=201, summary="Create a recommendation DRAFT")
def create_recommendation(body: RecommendationCreate, session: DbSession, user: AnalystUser) -> dict:
    rec = service.create(
        session, user, type_=body.type, title=body.title.strip(), rationale=body.rationale,
        target=body.target.model_dump(), evidence_refs=body.evidence_refs, source_message_id=body.source_message_id,
    )
    return _detail(session, rec, user)


@router.get("", response_model=RecommendationPage, summary="List recommendations")
def list_recommendations(
    session: DbSession,
    user: ViewerUser,
    page: Annotated[Pagination, Depends(pagination(service.REC_SORTS, "created_at", "desc"))],
    status: Annotated[Literal["DRAFT", "PENDING_REVIEW", "APPROVED", "REJECTED", "CANCELLED"] | None, Query()] = None,
    type: Annotated[Literal["REORDER_SUGGESTION", "SUPPLIER_ESCALATION", "DELIVERY_INVESTIGATION"] | None,
                    Query()] = None,
    mine: bool = False,
) -> dict:
    items, total = service.list_recommendations(session, page, status=status, type_=type,
                                                mine_user_id=user.id if mine else None)
    return {"items": [service.present(r, user) for r in items], "total": total, "page": page.page,
            "page_size": page.page_size}


@router.get("/{rec_id}", response_model=RecommendationDetail, summary="Recommendation with approval history")
def get_recommendation(rec_id: uuid.UUID, session: DbSession, user: ViewerUser) -> dict:
    return _detail(session, service.get(session, rec_id), user)


@router.post("/{rec_id}/submit", response_model=RecommendationDetail, summary="DRAFT -> PENDING_REVIEW")
def submit_recommendation(rec_id: uuid.UUID, session: DbSession, user: AnalystUser,
                          body: TransitionRequest | None = None) -> dict:
    return _transition(session, user, rec_id, Action.SUBMIT, body or TransitionRequest())


@router.post("/{rec_id}/cancel", response_model=RecommendationDetail,
             summary="DRAFT|PENDING_REVIEW -> CANCELLED (creator or ADMIN)")
def cancel_recommendation(rec_id: uuid.UUID, session: DbSession, user: AnalystUser,
                          body: TransitionRequest | None = None) -> dict:
    return _transition(session, user, rec_id, Action.CANCEL, body or TransitionRequest())


@router.post("/{rec_id}/decision", response_model=RecommendationDetail,
             summary="APPROVE | REJECT | REQUEST_REVISION (MANAGER+, simulated only)")
def decide_recommendation(rec_id: uuid.UUID, body: DecisionRequest, session: DbSession, user: ManagerUser) -> dict:
    return _transition(session, user, rec_id, Action(body.decision), body)
