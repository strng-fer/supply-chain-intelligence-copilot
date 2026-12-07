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
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.ai.copilot_service import answer_question
from app.ai.model_settings import is_cfg_ready, load_effective_ai_config
from app.analytics.filters import resolve_filters
from app.api.deps import AnalystUser, DbSession
from app.core.errors import ApiError, INTERNAL_ERROR, error_body, not_found
from app.core.logging import get_logger
from app.core.security import Role
from app.schemas.common import ERROR_RESPONSES
from app.schemas.copilot import (
    CopilotAnswer,
    CopilotRequest,
    SessionCreateRequest,
    SessionCreateResponse,
    SessionDetailResponse,
    SessionListResponse,
)
from app.schemas.llm_settings import ActiveModelResponse

log = get_logger("api.copilot")

router = APIRouter(prefix="/copilot", tags=["copilot"], responses=ERROR_RESPONSES)

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def _iso(value: Any) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _load_session(session: DbSession, session_id: uuid.UUID, user) -> dict:
    row = session.execute(
        text("SELECT id::text AS id, user_id, title, created_at FROM app.copilot_sessions WHERE id = :id"),
        {"id": str(session_id)},
    ).mappings().first()
    if row is None:
        raise not_found("Session not found", {"session_id": str(session_id)})
    if row["user_id"] != user.id and not user.has_role(Role.ADMIN):
        raise not_found("Session not found", {"session_id": str(session_id)})
    return dict(row)


# ---------------------------------------------------------------- model status

@router.get("/model", response_model=ActiveModelResponse, summary="Active LLM model summary (ANALYST+)")
def get_active_model(session: DbSession, _user: AnalystUser) -> dict:
    cfg = load_effective_ai_config(session)
    return {"provider": cfg.llm_provider, "model": cfg.llm_model, "configured": is_cfg_ready(cfg)}


# ---------------------------------------------------------------- sessions

@router.post("/sessions", response_model=SessionCreateResponse, status_code=201, summary="Create a Copilot session")
def create_session(body: SessionCreateRequest, session: DbSession, user: AnalystUser) -> dict:
    row = session.execute(
        text("INSERT INTO app.copilot_sessions (user_id, title) VALUES (:u, :t) "
             "RETURNING id::text AS id, created_at"),
        {"u": user.id, "t": body.title},
    ).mappings().one()
    return {"session_id": row["id"], "created_at": _iso(row["created_at"])}


@router.get("/sessions", response_model=SessionListResponse, summary="List the caller's Copilot sessions")
def list_sessions(session: DbSession, user: AnalystUser) -> dict:
    rows = session.execute(
        text("""
            SELECT s.id::text AS id, s.title, s.created_at,
                   count(m.id) FILTER (WHERE m.role = 'assistant') AS message_count
            FROM app.copilot_sessions s
            LEFT JOIN app.copilot_messages m ON m.session_id = s.id
            WHERE s.user_id = :u
            GROUP BY s.id, s.title, s.created_at
            ORDER BY s.created_at DESC
        """),
        {"u": user.id},
    ).mappings().all()
    items = [{"session_id": r["id"], "title": r["title"], "created_at": _iso(r["created_at"]),
              "message_count": int(r["message_count"] or 0)} for r in rows]
    return {"items": items, "total": len(items)}


@router.get("/sessions/{session_id}", response_model=SessionDetailResponse, summary="Session with its messages")
def get_session(session_id: uuid.UUID, session: DbSession, user: AnalystUser) -> dict:
    row = _load_session(session, session_id, user)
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
    return {"session_id": row["id"], "title": row["title"], "created_at": _iso(row["created_at"]),
            "messages": out_messages}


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
    row = _load_session(session, session_id, user)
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
