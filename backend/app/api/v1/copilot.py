"""Copilot API (CONTRACTS §6/§8), all endpoints ANALYST+.

``POST /sessions/{id}/messages`` runs the bounded graph and returns a
``CopilotAnswer``. With ``?stream=true`` it returns an SSE stream: one
``progress`` event per node, then exactly one ``result`` event with the full
answer (or one ``error`` event with the standard error envelope). The graph runs
in a worker thread and progress is handed back through a queue so the event loop
is never blocked.
"""
from __future__ import annotations

import json
import queue
import threading
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.ai.copilot_service import answer_question, summarize_session
from app.ai.model_settings import is_cfg_ready, load_effective_ai_config
from app.analytics.filters import resolve_filters
from app.api.deps import AnalystUser, DbSession
from app.audit import record_event
from app.core.errors import ApiError, INTERNAL_ERROR, error_body, not_found, validation_error
from app.core.logging import get_logger
from app.core.security import Role
from app.schemas.common import ERROR_RESPONSES
from app.schemas.copilot import (
    CopilotAnswer,
    CopilotRequest,
    SessionCreateRequest,
    SessionCreateResponse,
    SessionDeleteResponse,
    SessionDetailResponse,
    SessionExecutiveSummary,
    SessionListResponse,
    SessionSummary,
    SessionUpdateRequest,
)
from app.schemas.llm_settings import ActiveModelResponse

log = get_logger("api.copilot")

router = APIRouter(prefix="/copilot", tags=["copilot"], responses=ERROR_RESPONSES)

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def _iso(value: Any) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _iso_opt(value: Any) -> str | None:
    return None if value is None else _iso(value)


def _load_session(session: DbSession, session_id: uuid.UUID, user, *, owner_only: bool = False) -> dict:
    row = session.execute(
        text(
            "SELECT id::text AS id, user_id, title, created_at, updated_at, archived_at, "
            "       summary_json, summary_updated_at "
            "FROM app.copilot_sessions WHERE id = :id"
        ),
        {"id": str(session_id)},
    ).mappings().first()
    if row is None:
        raise not_found("Session not found", {"session_id": str(session_id)})
    if owner_only:
        if row["user_id"] != user.id:
            raise not_found("Session not found", {"session_id": str(session_id)})
    elif row["user_id"] != user.id and not user.has_role(Role.ADMIN):
        raise not_found("Session not found", {"session_id": str(session_id)})
    return dict(row)


def _session_summary_row(session: DbSession, session_id: str) -> dict[str, Any]:
    r = session.execute(
        text("""
            SELECT s.id::text AS id, s.title, s.created_at, s.updated_at, s.archived_at,
                   (s.summary_json IS NOT NULL) AS has_summary,
                   count(m.id) FILTER (WHERE m.role = 'assistant') AS message_count,
                   (
                       SELECT left(m2.content, 120)
                       FROM app.copilot_messages m2
                       WHERE m2.session_id = s.id
                       ORDER BY m2.created_at DESC, m2.id DESC
                       LIMIT 1
                   ) AS last_message_preview
            FROM app.copilot_sessions s
            LEFT JOIN app.copilot_messages m ON m.session_id = s.id
            WHERE s.id = CAST(:id AS uuid)
            GROUP BY s.id, s.title, s.created_at, s.updated_at, s.archived_at, s.summary_json
        """),
        {"id": session_id},
    ).mappings().one()
    return {
        "session_id": r["id"],
        "title": r["title"],
        "created_at": _iso(r["created_at"]),
        "updated_at": _iso(r["updated_at"]),
        "archived_at": _iso_opt(r["archived_at"]),
        "is_archived": r["archived_at"] is not None,
        "message_count": int(r["message_count"] or 0),
        "last_message_preview": r["last_message_preview"],
        "has_summary": bool(r["has_summary"]),
    }


# ---------------------------------------------------------------- model status

@router.get("/model", response_model=ActiveModelResponse, summary="Active LLM model summary (ANALYST+)")
def get_active_model(session: DbSession, _user: AnalystUser) -> dict:
    cfg = load_effective_ai_config(session)
    return {"provider": cfg.llm_provider, "model": cfg.llm_model, "configured": is_cfg_ready(cfg)}


# ---------------------------------------------------------------- sessions

@router.post("/sessions", response_model=SessionCreateResponse, status_code=201, summary="Create a Copilot session")
def create_session(body: SessionCreateRequest, session: DbSession, user: AnalystUser) -> dict:
    clean_title = body.title.strip() if body.title is not None else None
    row = session.execute(
        text("INSERT INTO app.copilot_sessions (user_id, title) VALUES (:u, :t) "
             "RETURNING id::text AS id, created_at"),
        {"u": user.id, "t": clean_title or None},
    ).mappings().one()
    return {"session_id": row["id"], "created_at": _iso(row["created_at"])}


@router.get("/sessions", response_model=SessionListResponse, summary="List the caller's Copilot sessions")
def list_sessions(
    session: DbSession,
    user: AnalystUser,
    archived: Annotated[Literal["active", "archived", "all"], Query()] = "active",
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> dict:
    counts = session.execute(
        text("""
            SELECT
                count(*) FILTER (WHERE archived_at IS NULL)     AS active_count,
                count(*) FILTER (WHERE archived_at IS NOT NULL) AS archived_count
            FROM app.copilot_sessions
            WHERE user_id = :u
        """),
        {"u": user.id},
    ).mappings().one()

    where_clauses = ["s.user_id = :u"]
    params: dict[str, Any] = {"u": user.id}
    if archived == "active":
        where_clauses.append("s.archived_at IS NULL")
    elif archived == "archived":
        where_clauses.append("s.archived_at IS NOT NULL")

    search = (q or "").strip()
    if search:
        params["q"] = f"%{search}%"
        where_clauses.append(
            "(coalesce(s.title, '') ILIKE :q OR EXISTS ("
            "SELECT 1 FROM app.copilot_messages mq WHERE mq.session_id = s.id AND mq.content ILIKE :q"
            "))"
        )

    rows = session.execute(
        text(f"""
            SELECT s.id::text AS id, s.title, s.created_at, s.updated_at, s.archived_at,
                   (s.summary_json IS NOT NULL) AS has_summary,
                   count(m.id) FILTER (WHERE m.role = 'assistant') AS message_count,
                   (
                       SELECT left(m2.content, 120)
                       FROM app.copilot_messages m2
                       WHERE m2.session_id = s.id
                       ORDER BY m2.created_at DESC, m2.id DESC
                       LIMIT 1
                   ) AS last_message_preview
            FROM app.copilot_sessions s
            LEFT JOIN app.copilot_messages m ON m.session_id = s.id
            WHERE {' AND '.join(where_clauses)}
            GROUP BY s.id, s.title, s.created_at, s.updated_at, s.archived_at, s.summary_json
            ORDER BY s.updated_at DESC, s.created_at DESC
        """),
        params,
    ).mappings().all()

    items = [{
        "session_id": r["id"],
        "title": r["title"],
        "created_at": _iso(r["created_at"]),
        "updated_at": _iso(r["updated_at"]),
        "archived_at": _iso_opt(r["archived_at"]),
        "is_archived": r["archived_at"] is not None,
        "message_count": int(r["message_count"] or 0),
        "last_message_preview": r["last_message_preview"],
        "has_summary": bool(r["has_summary"]),
    } for r in rows]
    return {
        "items": items,
        "total": len(items),
        "active_count": int(counts["active_count"] or 0),
        "archived_count": int(counts["archived_count"] or 0),
    }


@router.get("/sessions/{session_id}", response_model=SessionDetailResponse, summary="Session with its messages")
def get_session(session_id: uuid.UUID, session: DbSession, user: AnalystUser) -> dict:
    row = _load_session(session, session_id, user, owner_only=False)
    messages = session.execute(
        text("SELECT id::text AS id, role, content, answer, created_at FROM app.copilot_messages "
             "WHERE session_id = :s ORDER BY created_at, id"),
        {"s": row["id"]},
    ).mappings().all()
    out_messages = [
        {"message_id": m["id"], "role": m["role"], "content": m["content"], "created_at": _iso(m["created_at"]),
         "answer": m["answer"] if m["role"] == "assistant" else None}
        for m in messages
    ]
    return {
        "session_id": row["id"],
        "title": row["title"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
        "archived_at": _iso_opt(row["archived_at"]),
        "is_archived": row["archived_at"] is not None,
        "session_summary": row["summary_json"],
        "summary_updated_at": _iso_opt(row["summary_updated_at"]),
        "messages": out_messages,
    }


@router.put("/sessions/{session_id}", response_model=SessionSummary, summary="Rename, archive, or restore a Copilot session")
def update_session(session_id: uuid.UUID, body: SessionUpdateRequest, session: DbSession, user: AnalystUser) -> dict:
    row = _load_session(session, session_id, user, owner_only=True)
    sets: list[str] = []
    params: dict[str, Any] = {"id": row["id"], "u": user.id}
    action = "update"

    if body.title is not None:
        clean_title = body.title.strip()
        if not clean_title:
            raise validation_error("Judul sesi tidak boleh kosong.", {"field": "title"})
        sets.append("title = :title")
        params["title"] = clean_title[:200]
    if body.archived is not None:
        if body.archived:
            sets.append("archived_at = coalesce(archived_at, clock_timestamp())")
            action = "archive"
        else:
            sets.append("archived_at = NULL")
            action = "restore"

    if sets:
        sets.append("updated_at = clock_timestamp()")
        session.execute(
            text(f"UPDATE app.copilot_sessions SET {', '.join(sets)} WHERE id = CAST(:id AS uuid) AND user_id = :u"),
            params,
        )
        record_event(
            session,
            event_type="ai.copilot_session",
            user=user,
            resource=f"copilot:{row['id']}",
            action=action,
            status="success",
            details={"archived": body.archived, "title_updated": body.title is not None},
        )
    return _session_summary_row(session, row["id"])


@router.delete("/sessions/{session_id}", response_model=SessionDeleteResponse, summary="Delete an owned Copilot session")
def delete_session(session_id: uuid.UUID, session: DbSession, user: AnalystUser) -> dict:
    row = _load_session(session, session_id, user, owner_only=True)
    session.execute(
        text("DELETE FROM app.copilot_sessions WHERE id = CAST(:id AS uuid) AND user_id = :u"),
        {"id": row["id"], "u": user.id},
    )
    record_event(
        session,
        event_type="ai.copilot_session",
        user=user,
        resource=f"copilot:{row['id']}",
        action="delete",
        status="success",
        details={},
    )
    return {"deleted": True, "session_id": row["id"]}


@router.post("/sessions/{session_id}/summary", response_model=SessionExecutiveSummary,
             summary="Create or refresh an executive summary across the entire Copilot session")
def create_session_summary(session_id: uuid.UUID, session: DbSession, user: AnalystUser) -> SessionExecutiveSummary:
    row = _load_session(session, session_id, user, owner_only=True)
    return summarize_session(session_id=row["id"], user=user)


# ---------------------------------------------------------------- messages

def _resolve(session: DbSession, body: CopilotRequest):
    fp = body.filters
    return resolve_filters(session, date_from=fp.date_from, date_to=fp.date_to, region=fp.region,
                           warehouse_id=fp.warehouse_id, category=fp.category)


@router.post("/sessions/{session_id}/messages", response_model=CopilotAnswer,
             summary="Ask the Copilot a question (append ?stream=true for SSE)")
def post_message(
    session_id: uuid.UUID,
    body: CopilotRequest,
    session: DbSession,
    user: AnalystUser,
    stream: Annotated[bool, Query(description="Stream progress + result as text/event-stream")] = False,
):
    row = _load_session(session, session_id, user, owner_only=True)
    filters = _resolve(session, body)  # raises 422 on invalid filters (before any streaming starts)
    sid = row["id"]

    if not stream:
        return answer_question(session_id=sid, user=user, question=body.question, filters=filters,
                               response_mode=body.response_mode)

    return StreamingResponse(_sse_stream(sid, user, body, filters), media_type="text/event-stream",
                             headers=_SSE_HEADERS)


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def _sse_stream(session_id: str, user, body: CopilotRequest, filters):
    events: queue.Queue = queue.Queue()
    sentinel = object()

    def on_progress(node: str, status: str, message: str) -> None:
        events.put(("progress", {"node": node, "status": status, "message": message}))

    def worker() -> None:
        try:
            answer = answer_question(session_id=session_id, user=user, question=body.question, filters=filters,
                                     response_mode=body.response_mode, progress_callback=on_progress)
            events.put(("result", answer.model_dump()))
        except ApiError as exc:
            events.put(("error", error_body(exc.code, exc.message, exc.details, None)))
        except Exception as exc:  # noqa: BLE001 - surface as an SSE error event, never crash the stream
            log.error("copilot stream failed", exc_info=exc)
            events.put(("error", error_body(INTERNAL_ERROR, "An unexpected error occurred", None, None)))
        finally:
            events.put(sentinel)

    thread = threading.Thread(target=worker, name="copilot-graph", daemon=True)
    thread.start()
    while True:
        item = events.get()
        if item is sentinel:
            break
        event, data = item
        yield _sse(event, data)
    thread.join(timeout=1)


__all__ = ["router"]
