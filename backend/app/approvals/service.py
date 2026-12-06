"""Recommendation drafts and simulated approvals. Writes app.* and audit.* only — never ops.*."""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.query import Pagination, fetch_all, fetch_one, paginate
from app.approvals.state_machine import (
    COMMENT_REQUIRED,
    SIMULATED_NOTICE,
    Action,
    allowed_actions,
    next_status,
)
from app.audit import record_event
from app.core.errors import forbidden, invalid_transition, not_found, validation_error
from app.core.security import CurrentUser, Role

REC_SORTS = {"created_at": "created_at", "updated_at": "updated_at", "status": "status", "type": "type",
             "title": "title"}

_TARGET_CHECKS = {
    "warehouse_id": "SELECT 1 FROM ops.warehouses WHERE warehouse_id = :v",
    "sku_id": "SELECT 1 FROM ops.products WHERE sku_id = :v",
    "supplier_id": "SELECT 1 FROM ops.suppliers WHERE supplier_id = :v",
    "shipment_id": "SELECT 1 FROM ops.shipments WHERE shipment_id = :v",
}

_SELECT = """
    SELECT r.id, r.type, r.title, r.rationale, r.target, r.evidence_refs, r.source_message_id, r.status,
           r.created_at, r.updated_at, r.version,
           r.created_by AS created_by_id, u.username AS created_by_username, u.display_name AS created_by_name
    FROM app.recommendations r
    JOIN app.users u ON u.id = r.created_by
"""


def validate_target(session: Session, target: dict[str, Any]) -> dict[str, str]:
    clean = {k: v for k, v in target.items() if v is not None}
    problems = []
    for key, value in clean.items():
        if fetch_one(session, _TARGET_CHECKS[key], {"v": value}) is None:
            problems.append({"field": f"target.{key}", "msg": f"unknown {key}"})
    if problems:
        raise validation_error("Invalid recommendation target", problems)
    return clean


def _actions_for(user: CurrentUser, rec: dict[str, Any]) -> list[str]:
    out = []
    for action in allowed_actions(rec["status"]):
        a = Action(action)
        if a in (Action.APPROVE, Action.REJECT, Action.REQUEST_REVISION) and not user.has_role(Role.MANAGER):
            continue
        if a == Action.CANCEL and not (user.id == rec["created_by_id"] or user.has_role(Role.ADMIN)):
            continue
        if a == Action.SUBMIT and not user.has_role(Role.ANALYST):
            continue
        out.append(action)
    return out


def present(rec: dict[str, Any], user: CurrentUser) -> dict[str, Any]:
    return {
        "id": rec["id"], "type": rec["type"], "title": rec["title"], "rationale": rec["rationale"],
        "target": rec["target"], "evidence_refs": rec["evidence_refs"], "source_message_id": rec["source_message_id"],
        "status": rec["status"], "version": rec["version"], "created_at": rec["created_at"],
        "updated_at": rec["updated_at"],
        "created_by": {"id": rec["created_by_id"], "username": rec["created_by_username"],
                       "display_name": rec["created_by_name"]},
        "available_actions": _actions_for(user, rec),
        "simulated": True,
        "notice": SIMULATED_NOTICE,
    }


def get(session: Session, rec_id: uuid.UUID, *, for_update: bool = False) -> dict[str, Any]:
    sql = _SELECT + " WHERE r.id = :id" + (" FOR UPDATE OF r" if for_update else "")
    rec = fetch_one(session, sql, {"id": rec_id})
    if rec is None:
        raise not_found("Recommendation not found", {"id": str(rec_id)})
    return rec


def events(session: Session, rec_id: uuid.UUID) -> list[dict[str, Any]]:
    return fetch_all(
        session,
        """
        SELECT e.id, e.from_status, e.to_status, e.action, e.comment, e.created_at,
               e.actor_id, u.username AS actor_username, u.role AS actor_role
        FROM app.approval_events e JOIN app.users u ON u.id = e.actor_id
        WHERE e.recommendation_id = :id
        ORDER BY e.created_at, e.id
        """,
        {"id": rec_id},
    )


def _approval_event(session: Session, rec_id, from_status, to_status, action: Action, comment, actor: CurrentUser) -> None:
    fetch_one(
        session,
        """
        INSERT INTO app.approval_events (recommendation_id, from_status, to_status, action, comment, actor_id)
        VALUES (:rid, :from_status, :to_status, :action, :comment, :actor) RETURNING id
        """,
        {"rid": rec_id, "from_status": from_status, "to_status": to_status, "action": action.value,
         "comment": comment, "actor": actor.id},
    )


def create(session: Session, user: CurrentUser, *, type_: str, title: str, rationale: str, target: dict[str, Any],
           evidence_refs: list[Any], source_message_id: uuid.UUID | None) -> dict[str, Any]:
    clean_target = validate_target(session, target)
    if source_message_id is not None and fetch_one(
        session, "SELECT 1 FROM app.copilot_messages WHERE id = :id", {"id": source_message_id}
    ) is None:
        raise validation_error("Invalid source_message_id", [{"field": "source_message_id", "msg": "unknown message"}])
    row = fetch_one(
        session,
        """
        INSERT INTO app.recommendations (type, title, rationale, target, evidence_refs, source_message_id, created_by)
        VALUES (:type, :title, :rationale, CAST(:target AS jsonb), CAST(:evidence AS jsonb), :smid, :uid)
        RETURNING id
        """,
        {"type": type_, "title": title, "rationale": rationale, "target": json.dumps(clean_target),
         "evidence": json.dumps(evidence_refs, default=str), "smid": source_message_id, "uid": user.id},
    )
    rec_id = row["id"]
    _approval_event(session, rec_id, None, "DRAFT", Action.CREATE, None, user)
    record_event(session, event_type="recommendation.create", user=user, resource=f"recommendation:{rec_id}",
                 action=Action.CREATE.value, details={"type": type_, "target": clean_target, "to_status": "DRAFT"})
    return get(session, rec_id)


def transition(session: Session, user: CurrentUser, rec_id: uuid.UUID, action: Action, *,
               comment: str | None = None, expected_version: int | None = None) -> dict[str, Any]:
    """Apply one state-machine transition with optimistic concurrency.

    409 INVALID_TRANSITION when the transition is not allowed from the current
    status, when ``expected_version`` is stale, or when a concurrent writer won.
    """
    comment = (comment or "").strip() or None
    if action in COMMENT_REQUIRED and not comment:
        raise validation_error("A comment is required for this decision", [{"field": "comment", "msg": "required"}])

    rec = get(session, rec_id)
    if action == Action.CANCEL and not (rec["created_by_id"] == user.id or user.has_role(Role.ADMIN)):
        raise forbidden("Only the creator or an ADMIN can cancel this recommendation")

    current = rec["status"]
    target_status = next_status(action, current)
    if target_status is None:
        raise invalid_transition(f"Cannot {action.value} a recommendation in status {current}",
                                 {"status": current, "action": action.value, "allowed": allowed_actions(current)})
    if expected_version is not None and expected_version != rec["version"]:
        raise invalid_transition("Recommendation was modified by someone else (stale version)",
                                 {"expected_version": expected_version, "current_version": rec["version"]})

    updated = fetch_one(
        session,
        """
        UPDATE app.recommendations
        SET status = :to_status, version = version + 1, updated_at = now()
        WHERE id = :id AND status = :expected AND version = :v
        RETURNING id
        """,
        {"to_status": target_status, "id": rec_id, "expected": current, "v": rec["version"]},
    )
    if updated is None:
        raise invalid_transition("Recommendation changed concurrently; reload and retry",
                                 {"status": current, "version": rec["version"]})

    _approval_event(session, rec_id, current, target_status, action, comment, user)
    record_event(
        session, event_type="recommendation.transition", user=user, resource=f"recommendation:{rec_id}",
        action=action.value,
        details={"from_status": current, "to_status": target_status, "version": rec["version"] + 1,
                 "has_comment": comment is not None, "simulated": True},
    )
    return get(session, rec_id)


def list_recommendations(session: Session, pagination: Pagination, *, status: str | None, type_: str | None,
                         mine_user_id: int | None) -> tuple[list[dict[str, Any]], int]:
    cond, params = [], {}
    if status:
        cond.append("r.status = :status")
        params["status"] = status
    if type_:
        cond.append("r.type = :type")
        params["type"] = type_
    if mine_user_id is not None:
        cond.append("r.created_by = :uid")
        params["uid"] = mine_user_id
    base = _SELECT + (" WHERE " + " AND ".join(cond) if cond else "")
    return paginate(session, base, params, pagination, REC_SORTS, ("id",))
