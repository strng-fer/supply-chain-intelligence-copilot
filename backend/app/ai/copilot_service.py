"""Copilot application service: run the bounded graph, persist the exchange, audit.

``answer_question`` opens its own scic_app connection (the graph may run in a
worker thread for SSE, so it must not share the request session), runs the graph,
builds the ``CopilotAnswer`` wire object, stores the user + assistant messages in
``app.copilot_messages`` (the assistant row keeps the full answer JSON), and
writes one ``audit.events`` row (``ai.copilot``) with no raw rows and no secrets.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import text

from app.ai.graph import CopilotContext, run_graph
from app.ai.model_settings import load_effective_ai_config
from app.ai.providers import get_chat_model, get_embedding_model
from app.analytics.filters import ResolvedFilters
from app.audit import record_event_now
from app.core.logging import get_logger
from app.core.security import CurrentUser
from app.db.session import get_app_engine
from app.schemas.copilot import (
    AnalyticsEvidenceOut,
    CopilotAnswer,
    DocumentEvidenceOut,
    Evidence,
    Fact,
    Hypothesis,
    Recommendation,
    SopReference,
    Workflow,
    WorkflowStep,
)

log = get_logger("ai.copilot")

ProgressCallback = "typing.Callable[[str, str, str], None]"


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _build_answer(ctx: CopilotContext, *, session_id: str, message_id: str, question: str) -> CopilotAnswer:
    info = ctx.chat.info() if ctx.chat is not None else {"provider": "", "model": ""}
    return CopilotAnswer(
        message_id=message_id,
        session_id=session_id,
        question=question,
        intent=ctx.intent,  # type: ignore[arg-type]
        status=ctx.status,  # type: ignore[arg-type]
        summary=ctx.summary,
        facts=[Fact(text=f["text"], evidence_ids=list(f["evidence_ids"])) for f in ctx.facts],
        sop_references=[SopReference(text=s["text"], citation_ids=list(s["citation_ids"]))
                        for s in ctx.sop_references],
        hypotheses=[Hypothesis(text=h["text"], confidence=h["confidence"], evidence_ids=list(h["evidence_ids"]))
                    for h in ctx.hypotheses],
        recommendations=[Recommendation(text=r["text"], type=r.get("type"), target=r.get("target") or {})
                         for r in ctx.recommendations],
        limitations=list(ctx.limitations),
        evidence=Evidence(
            analytics=[AnalyticsEvidenceOut(**e.model_dump()) for e in ctx.analytics],
            documents=[DocumentEvidenceOut(**d.model_dump()) for d in ctx.documents],
        ),
        workflow=Workflow(
            steps=[WorkflowStep(**s) for s in ctx.steps],
            tool_calls=ctx.tool_calls,
            provider=str(info.get("provider", "")),
            model=str(info.get("model", "")),
        ),
        filters_applied=ctx.filters.as_dict(),
        created_at=_now_iso(),
    )


def _persist(conn, *, session_id: str, message_id: str, question: str, answer: CopilotAnswer) -> None:
    conn.execute(
        text("INSERT INTO app.copilot_messages (session_id, role, content, created_at) "
             "VALUES (CAST(:s AS uuid), 'user', :c, clock_timestamp())"),
        {"s": session_id, "c": question},
    )
    conn.execute(
        text("INSERT INTO app.copilot_messages (id, session_id, role, content, answer, created_at) "
             "VALUES (CAST(:id AS uuid), CAST(:s AS uuid), 'assistant', :c, CAST(:a AS jsonb), clock_timestamp())"),
        {"id": message_id, "s": session_id, "c": answer.summary,
         "a": json.dumps(answer.model_dump(), default=str, ensure_ascii=False)},
    )


def _audit(*, user: CurrentUser, session_id: str, answer: CopilotAnswer, ctx: CopilotContext) -> None:
    record_event_now(
        event_type="ai.copilot",
        user=user,
        resource=f"copilot:{session_id}",
        action="answer",
        status=answer.status,
        details={
            "message_id": answer.message_id,
            "intent": answer.intent,
            "status": answer.status,
            "tool_calls": answer.workflow.tool_calls,
            "evidence_ids": [e.evidence_id for e in answer.evidence.analytics],
            "document_ids": [d.document_id for d in answer.evidence.documents],
            "provider": answer.workflow.provider,
            "model": answer.workflow.model,
            "duration_ms": ctx.elapsed_ms(),
            "filters": answer.filters_applied,
            "steps": [s.node for s in answer.workflow.steps],
        },
    )


def answer_question(*, session_id: str, user: CurrentUser, question: str, filters: ResolvedFilters,
                    response_mode: str = "concise", progress_callback=None) -> CopilotAnswer:
    """Run the Copilot graph for one question and persist + audit the exchange."""
    message_id = str(uuid.uuid4())
    engine = get_app_engine()
    with engine.connect() as conn:
        cfg = load_effective_ai_config(conn)
        ctx = CopilotContext(
            question=question, user=user, filters=filters, response_mode=response_mode,
            chat=get_chat_model(cfg), embedder=get_embedding_model(cfg), config=cfg, db=conn,
            progress_callback=progress_callback,
        )
        ctx = run_graph(ctx)
        answer = _build_answer(ctx, session_id=session_id, message_id=message_id, question=question)
        _persist(conn, session_id=session_id, message_id=message_id, question=question, answer=answer)
        conn.commit()
    _audit(user=user, session_id=session_id, answer=answer, ctx=ctx)
    return answer


__all__ = ["answer_question"]
