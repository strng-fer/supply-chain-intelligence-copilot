"""Read side of audit.events."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.query import Pagination, paginate

AUDIT_SORTS = {"occurred_at": "occurred_at", "event_type": "event_type", "username": "username", "id": "id"}


def list_events(
    session: Session,
    pagination: Pagination,
    *,
    event_type: str | None = None,
    username: str | None = None,
    resource: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    cond, params = [], {}
    if event_type:
        cond.append("e.event_type = :event_type")
        params["event_type"] = event_type
    if username:
        cond.append("e.username = :username")
        params["username"] = username
    if resource:
        cond.append("e.resource = :resource")
        params["resource"] = resource
    base = ("SELECT e.id, e.occurred_at, e.request_id, e.user_id, e.username, e.role, e.event_type, e.resource, "
            "e.action, e.status, e.details FROM audit.events e" + (" WHERE " + " AND ".join(cond) if cond else ""))
    return paginate(session, base, params, pagination, AUDIT_SORTS, ("id",))
