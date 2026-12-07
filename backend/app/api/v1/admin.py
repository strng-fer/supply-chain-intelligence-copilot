"""Audit log (MANAGER+) and admin status (ADMIN). Never returns hashes or secrets."""
from __future__ import annotations

from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Query

from app.ai.model_settings import is_cfg_ready, load_effective_ai_config
from app.analytics.query import Pagination, fetch_all, fetch_one, scalar
from app.api.deps import DEMO_USERNAMES, AdminUser, DbSession, ManagerUser, pagination
from app.audit.queries import AUDIT_SORTS, list_events
from app.core.config import APP_VERSION, get_settings
from app.db.migrate import discover
from app.db.seed import TABLES
from app.domain.reference import dataset_metadata
from app.schemas.admin import AdminSystemResponse, AdminUsersResponse, AuditPage
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(responses=ERROR_RESPONSES)

_PLACEHOLDER_MODEL = "CHANGE_ME"
# Fixed identifiers (not user input) — safe to interpolate.
_COUNT_TABLES = tuple(f"ops.{t}" for t in TABLES) + (
    "app.users", "app.reports", "app.recommendations", "app.approval_events", "app.copilot_sessions",
    "app.copilot_messages", "audit.events", "knowledge.documents", "knowledge.chunks",
)


@router.get("/audit/events", response_model=AuditPage, tags=["audit"], summary="Audit trail (MANAGER+)")
def get_audit_events(
    session: DbSession,
    _user: ManagerUser,
    page: Annotated[Pagination, Depends(pagination(AUDIT_SORTS, "occurred_at", "desc"))],
    event_type: Annotated[str | None, Query(max_length=100)] = None,
    username: Annotated[str | None, Query(max_length=64)] = None,
    resource: Annotated[str | None, Query(max_length=200)] = None,
) -> dict:
    items, total = list_events(session, page, event_type=event_type or None, username=username or None,
                               resource=resource or None)
    return {"items": items, "total": total, "page": page.page, "page_size": page.page_size}


@router.get("/admin/users", response_model=AdminUsersResponse, tags=["admin"], summary="Users and roles (ADMIN)")
def get_users(session: DbSession, _user: AdminUser) -> dict:
    rows = fetch_all(session, "SELECT id, username, display_name, role, is_active, created_at FROM app.users ORDER BY id")
    for r in rows:
        r["is_demo_account"] = r["username"] in DEMO_USERNAMES
    return {"items": rows, "total": len(rows)}


def _host(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if not parsed.hostname:
        return None
    return f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname


@router.get("/admin/system", response_model=AdminSystemResponse, tags=["admin"], summary="System status (ADMIN)")
def get_system(session: DbSession, _user: AdminUser) -> dict:
    s = get_settings()
    cfg = load_effective_ai_config(session)
    counts = {t: int(scalar(session, f"SELECT count(*) FROM {t}") or 0) for t in _COUNT_TABLES}
    metadata = dataset_metadata(session)
    as_of = scalar(session, "SELECT analytics.as_of_date()")
    can_read = fetch_one(session, "SELECT has_table_privilege('public.schema_migrations', 'SELECT') AS ok")
    applied, note = None, None
    if can_read and can_read["ok"]:
        applied = fetch_all(session, "SELECT filename, applied_at FROM public.schema_migrations ORDER BY filename")
    else:
        note = "Runtime role cannot read public.schema_migrations; run `python -m app.db.migrate` to check."
    return {
        "app": {"name": s.app_name, "version": APP_VERSION, "env": s.app_env},
        "database": {
            "status": "ok",
            "as_of_date": as_of,
            "dataset_name": metadata.get("dataset_name"),
            "dataset_generated_at": metadata.get("generated_at"),
            "row_counts": counts,
            "migrations_on_disk": [m.filename for m in discover()],
            "migrations_applied": applied,
            "migrations_note": note,
        },
        "llm": {
            "provider": cfg.llm_provider,
            "model": cfg.llm_model,
            "base_url_host": _host(cfg.llm_base_url),
            "configured": is_cfg_ready(cfg),
            "embedding_provider": cfg.embedding_provider,
            "embedding_model": cfg.embedding_model,
            "embedding_configured": cfg.embedding_configured,
        },
        "limits": {
            "sql_max_rows": s.sql_max_rows,
            "sql_statement_timeout_ms": s.sql_statement_timeout_ms,
            "copilot_max_tool_calls": s.copilot_max_tool_calls,
            "copilot_max_steps": s.copilot_max_steps,
            "max_page_size": 200,
            "max_filter_span_days": 120,
        },
    }
