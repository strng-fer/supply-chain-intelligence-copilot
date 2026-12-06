"""Persistence for app.reports."""
from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.query import Pagination, fetch_one, paginate

REPORT_SORTS = {"created_at": "created_at", "title": "title", "period_to": "period_to", "period_from": "period_from"}

_SELECT = """
    SELECT r.id, r.title, r.period_from, r.period_to, r.filters, r.created_at,
           r.created_by AS created_by_id, u.username AS created_by_username, u.display_name AS created_by_name
    FROM app.reports r
    JOIN app.users u ON u.id = r.created_by
"""


def jsonable(content: dict[str, Any]) -> dict[str, Any]:
    """Normalise to what JSONB stores (dates -> ISO strings) so responses equal stored content."""
    return json.loads(json.dumps(content, default=str, ensure_ascii=False))


def insert_report(session: Session, report_id: uuid.UUID, created_by: int, content: dict[str, Any]) -> dict[str, Any]:
    return fetch_one(
        session,
        """
        INSERT INTO app.reports (id, created_by, title, period_from, period_to, filters, content)
        VALUES (:id, :created_by, :title, :period_from, :period_to, CAST(:filters AS jsonb), CAST(:content AS jsonb))
        RETURNING id, created_at
        """,
        {
            "id": report_id,
            "created_by": created_by,
            "title": content["title"],
            "period_from": date.fromisoformat(content["period"]["date_from"]),
            "period_to": date.fromisoformat(content["period"]["date_to"]),
            "filters": json.dumps(content["filters"]),
            "content": json.dumps(content, ensure_ascii=False),
        },
    ) or {}


def get_report(session: Session, report_id: uuid.UUID) -> dict[str, Any] | None:
    return fetch_one(session, _SELECT.replace("SELECT r.id,", "SELECT r.content, r.id,") + " WHERE r.id = :id",
                     {"id": report_id})


def list_reports(session: Session, pagination: Pagination) -> tuple[list[dict[str, Any]], int]:
    return paginate(session, _SELECT, {}, pagination, REPORT_SORTS, ("id",))
