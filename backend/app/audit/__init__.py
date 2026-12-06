"""Append-only audit trail (audit.events). Reusable by every module, incl. AI.

- ``record_event(session, ...)``: insert inside the caller's transaction (commits
  with the request; rolled back if the request fails).
- ``record_event_now(...)``: insert in its own short transaction, so the row
  survives even when the caller then raises (failed login, rejected SQL, timeout).

Details are passed through ``sanitize_details``: sensitive keys are masked,
strings truncated, nesting bounded. Never put passwords/tokens in details.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.context import get_request_id
from app.core.logging import get_logger, redact
from app.core.security import CurrentUser

log = get_logger("audit")

MAX_STRING = 2000
MAX_ITEMS = 100

_INSERT = text(
    """
    INSERT INTO audit.events (request_id, user_id, username, role, event_type, resource, action, status, details)
    VALUES (:request_id, :user_id, :username, :role, :event_type, :resource, :action, :status,
            CAST(:details AS jsonb))
    RETURNING id
    """
)


def _bound(value: Any, depth: int = 0) -> Any:
    if depth > 5:
        return "…"
    if isinstance(value, Mapping):
        return {str(k)[:100]: _bound(v, depth + 1) for k, v in list(value.items())[:MAX_ITEMS]}
    if isinstance(value, (list, tuple, set)):
        return [_bound(v, depth + 1) for v in list(value)[:MAX_ITEMS]]
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING else value[:MAX_STRING] + "…"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:MAX_STRING]


def sanitize_details(details: Mapping[str, Any] | None) -> dict[str, Any]:
    return redact(_bound(dict(details or {})))


def _params(
    *,
    event_type: str,
    user: CurrentUser | None,
    resource: str | None,
    action: str | None,
    status: str,
    details: Mapping[str, Any] | None,
    request_id: str | None,
    username: str | None,
    user_id: int | None,
    role: str | None,
) -> dict[str, Any]:
    return {
        "request_id": request_id or get_request_id(),
        "user_id": user.id if user else user_id,
        "username": (user.username if user else username),
        "role": user.role if user else role,
        "event_type": event_type,
        "resource": resource,
        "action": action,
        "status": status,
        "details": json.dumps(sanitize_details(details), default=str, ensure_ascii=False),
    }


def record_event(
    session: Session,
    *,
    event_type: str,
    user: CurrentUser | None = None,
    resource: str | None = None,
    action: str | None = None,
    status: str = "success",
    details: Mapping[str, Any] | None = None,
    request_id: str | None = None,
    username: str | None = None,
    user_id: int | None = None,
    role: str | None = None,
) -> int:
    """Insert an audit row in the caller's transaction. Returns the event id."""
    params = _params(event_type=event_type, user=user, resource=resource, action=action, status=status,
                     details=details, request_id=request_id, username=username, user_id=user_id, role=role)
    return int(session.execute(_INSERT, params).scalar_one())


def record_event_now(
    *,
    event_type: str,
    user: CurrentUser | None = None,
    resource: str | None = None,
    action: str | None = None,
    status: str = "success",
    details: Mapping[str, Any] | None = None,
    request_id: str | None = None,
    username: str | None = None,
    user_id: int | None = None,
    role: str | None = None,
) -> int | None:
    """Insert an audit row in an independent committed transaction (app role).

    Never raises: audit failure is logged and returns None so it cannot mask the
    original error path.
    """
    from app.db.session import get_app_engine

    params = _params(event_type=event_type, user=user, resource=resource, action=action, status=status,
                     details=details, request_id=request_id, username=username, user_id=user_id, role=role)
    try:
        with get_app_engine().begin() as conn:
            return int(conn.execute(_INSERT, params).scalar_one())
    except Exception:  # noqa: BLE001 - audit must not break the caller
        log.exception("audit write failed", extra={"event_type": event_type})
        return None


__all__ = ["record_event", "record_event_now", "sanitize_details"]
