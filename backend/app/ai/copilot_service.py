"""Copilot application service: run the bounded graph, persist exchanges, summarize sessions, audit.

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
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import text

from app.ai.graph import CopilotContext, run_graph
from app.ai.graph.nodes import _extract_json, _secret_values, load_prompt, redact_secrets
from app.ai.model_settings import load_effective_ai_config
from app.ai.providers import get_chat_model, get_embedding_model
from app.ai.providers.base import ModelUnavailable
from app.analytics.filters import ResolvedFilters
from app.audit import record_event_now
from app.core.errors import not_found, validation_error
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
    SessionExecutiveSummary,
    SopReference,
    SummaryActionItem,
    Workflow,
    WorkflowStep,
)

log = get_logger("ai.copilot")

ProgressCallback = "typing.Callable[[str, str, str], None]"
_VALID_PRIORITIES = frozenset({"high", "medium", "low"})


class _SummaryActionLlm(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    priority: str = "medium"


class _SessionSummaryLlm(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = ""
    executive_summary: str
    key_findings: list[str] = []
    risks_and_issues: list[str] = []
    action_items: list[_SummaryActionLlm] = []
    open_questions: list[str] = []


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


def _load_recent_history(conn, session_id: str, limit: int = 6) -> list[dict[str, str]]:
    rows = conn.execute(
        text(
            "SELECT role, content FROM app.copilot_messages "
            "WHERE session_id = CAST(:s AS uuid) "
            "ORDER BY created_at DESC, id DESC LIMIT :lim"
        ),
        {"s": session_id, "lim": limit},
    ).mappings().all()
    return [{"role": str(r["role"]), "content": str(r["content"])} for r in reversed(rows)]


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
    conn.execute(
        text(
            "UPDATE app.copilot_sessions "
            "SET updated_at = clock_timestamp(), "
            "    archived_at = NULL, "
            "    title = CASE WHEN title IS NULL OR btrim(title) = '' THEN :t ELSE title END "
            "WHERE id = CAST(:s AS uuid)"
        ),
        {"s": session_id, "t": question[:80]},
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
        history = _load_recent_history(conn, session_id)
        ctx = CopilotContext(
            question=question, user=user, filters=filters, response_mode=response_mode,
            chat=get_chat_model(cfg), embedder=get_embedding_model(cfg), config=cfg, db=conn,
            progress_callback=progress_callback, history=history,
        )
        ctx = run_graph(ctx)
        answer = _build_answer(ctx, session_id=session_id, message_id=message_id, question=question)
        _persist(conn, session_id=session_id, message_id=message_id, question=question, answer=answer)
        conn.commit()
    _audit(user=user, session_id=session_id, answer=answer, ctx=ctx)
    return answer


# ---------------------------------------------------------------- session summary

def _parse_answer(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def _clean_text(text_val: str, secrets: list[str]) -> str:
    return redact_secrets(text_val or "", secrets).replace("—", "-").strip()


def _dedup_keep_order(items: list[str], limit: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        s = item.strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
            if len(out) >= limit:
                break
    return out


def _deterministic_session_summary(
    *,
    session_title: str | None,
    turns: list[tuple[str, dict[str, Any]]],
    provider: str,
    model: str,
    status: str,
    note: str,
    secrets: list[str],
) -> SessionExecutiveSummary:
    fallback_title = _clean_text(session_title or (turns[0][0] if turns else "Ringkasan Sesi"), secrets)[:80]
    summaries = [_clean_text(str(ans.get("summary") or ""), secrets) for _, ans in turns if ans.get("summary")]
    all_facts: list[str] = []
    all_risks: list[str] = []
    all_actions: list[SummaryActionItem] = []
    seen_actions: set[str] = set()
    for _, ans in turns:
        for f in ans.get("facts") or []:
            if isinstance(f, dict) and f.get("text"):
                t = _clean_text(str(f["text"]), secrets)
                if not t.startswith("Cakupan filter:"):
                    all_facts.append(t)
        for h in ans.get("hypotheses") or []:
            if isinstance(h, dict) and h.get("text"):
                all_risks.append(_clean_text(str(h["text"]), secrets))
        for lim in ans.get("limitations") or []:
            if isinstance(lim, str) and lim.strip():
                all_risks.append(_clean_text(lim, secrets))
        for r in ans.get("recommendations") or []:
            if isinstance(r, dict) and r.get("text"):
                rt = _clean_text(str(r["text"]), secrets)
                if rt and rt not in seen_actions:
                    seen_actions.add(rt)
                    all_actions.append(SummaryActionItem(text=rt, priority="medium"))
    exec_text = "\n\n".join(summaries[:4]) if summaries else "Sesi analisis selesai tanpa ringkasan teks."
    return SessionExecutiveSummary(
        title=fallback_title or "Ringkasan Sesi Copilot",
        executive_summary=exec_text,
        key_findings=_dedup_keep_order(all_facts, 6),
        risks_and_issues=_dedup_keep_order(all_risks, 5),
        action_items=all_actions[:5],
        open_questions=[],
        turn_count=len(turns),
        status=status,  # type: ignore[arg-type]
        provider=provider,
        model=model,
        generated_at=_now_iso(),
        note=note,
    )


def summarize_session(*, session_id: str, user: CurrentUser) -> SessionExecutiveSummary:
    """Synthesize a persisted executive summary across all turns of a Copilot session."""
    engine = get_app_engine()
    with engine.connect() as conn:
        srow = conn.execute(
            text("SELECT id::text AS id, user_id, title FROM app.copilot_sessions WHERE id = CAST(:id AS uuid)"),
            {"id": session_id},
        ).mappings().first()
        if srow is None or int(srow["user_id"]) != user.id:
            raise not_found("Session not found", {"session_id": session_id})

        msg_rows = conn.execute(
            text(
                "SELECT role, content, answer, created_at FROM app.copilot_messages "
                "WHERE session_id = CAST(:s AS uuid) ORDER BY created_at, id"
            ),
            {"s": session_id},
        ).mappings().all()

        turns: list[tuple[str, dict[str, Any]]] = []
        pending_user = ""
        for m in msg_rows:
            if m["role"] == "user":
                pending_user = str(m["content"] or "").strip()
            elif m["role"] == "assistant":
                ans = _parse_answer(m.get("answer"))
                if ans:
                    q_label = pending_user or str(ans.get("question") or "")
                    turns.append((q_label, ans))
                    pending_user = ""

        if not turns:
            raise validation_error("Belum ada hasil analisis di sesi ini untuk diringkas.", {"session_id": session_id})

        cfg = load_effective_ai_config(conn)
        chat = get_chat_model(cfg)
        info = chat.info()
        provider = str(info.get("provider", ""))
        model = str(info.get("model", ""))
        secrets = _secret_values()
        if cfg.llm_api_key and len(cfg.llm_api_key) >= 6:
            secrets.append(cfg.llm_api_key)

        digest_lines: list[str] = [
            f"Judul sesi saat ini: {srow['title'] or '(tanpa judul)'}",
            f"Jumlah giliran analisis: {len(turns)}",
            "",
        ]
        for idx, (q_text, ans) in enumerate(turns, start=1):
            digest_lines.append(f"=== Giliran {idx} ===")
            digest_lines.append(f"Pertanyaan: {q_text}")
            digest_lines.append(f"Intent: {ans.get('intent', '')} | Status: {ans.get('status', '')}")
            if ans.get("filters_applied"):
                digest_lines.append(f"Filter: {json.dumps(ans['filters_applied'], ensure_ascii=False)}")
            digest_lines.append(f"Ringkasan jawaban: {str(ans.get('summary') or '')[:900]}")
            facts = [f.get("text", "") for f in (ans.get("facts") or []) if isinstance(f, dict) and f.get("text")]
            if facts:
                digest_lines.append("Fakta terverifikasi:")
                for ft in facts[:8]:
                    digest_lines.append(f"- {ft}")
            sops = [s.get("text", "") for s in (ans.get("sop_references") or []) if isinstance(s, dict) and s.get("text")]
            if sops:
                digest_lines.append("Referensi SOP:")
                for st in sops[:4]:
                    digest_lines.append(f"- {st}")
            hyps = [h.get("text", "") for h in (ans.get("hypotheses") or []) if isinstance(h, dict) and h.get("text")]
            if hyps:
                digest_lines.append("Hipotesis:")
                for ht in hyps[:4]:
                    digest_lines.append(f"- {ht}")
            recs = [r.get("text", "") for r in (ans.get("recommendations") or []) if isinstance(r, dict) and r.get("text")]
            if recs:
                digest_lines.append("Rekomendasi:")
                for rt in recs[:4]:
                    digest_lines.append(f"- {rt}")
            digest_lines.append("")

        messages = [
            {"role": "system", "content": load_prompt("session_summary_v1.md")},
            {"role": "user", "content": "\n".join(digest_lines)},
        ]

        summary_obj: SessionExecutiveSummary | None = None
        try:
            raw = chat.complete(messages, json_mode=True, timeout_s=cfg.llm_timeout_s)
            parsed = _extract_json(raw)
            if parsed:
                try:
                    llm_out = _SessionSummaryLlm.model_validate(parsed)
                    title_clean = _clean_text(llm_out.title, secrets)[:80] or _clean_text(
                        srow["title"] or turns[0][0], secrets
                    )[:80]
                    actions: list[SummaryActionItem] = []
                    for act in llm_out.action_items[:6]:
                        txt = _clean_text(act.text, secrets)
                        if not txt:
                            continue
                        prio = act.priority.lower() if act.priority.lower() in _VALID_PRIORITIES else "medium"
                        actions.append(SummaryActionItem(text=txt, priority=prio))  # type: ignore[arg-type]
                    summary_obj = SessionExecutiveSummary(
                        title=title_clean,
                        executive_summary=_clean_text(llm_out.executive_summary, secrets),
                        key_findings=_dedup_keep_order([_clean_text(x, secrets) for x in llm_out.key_findings], 6),
                        risks_and_issues=_dedup_keep_order([_clean_text(x, secrets) for x in llm_out.risks_and_issues], 5),
                        action_items=actions,
                        open_questions=_dedup_keep_order([_clean_text(x, secrets) for x in llm_out.open_questions], 4),
                        turn_count=len(turns),
                        status="completed",
                        provider=provider,
                        model=model,
                        generated_at=_now_iso(),
                        note=None,
                    )
                except ValidationError:
                    summary_obj = None
            if summary_obj is None:
                summary_obj = _deterministic_session_summary(
                    session_title=srow["title"],
                    turns=turns,
                    provider=provider,
                    model=model,
                    status="partial",
                    note="Format keluaran model tidak valid; ringkasan sesi disusun otomatis dari hasil percakapan.",
                    secrets=secrets,
                )
        except ModelUnavailable:
            summary_obj = _deterministic_session_summary(
                session_title=srow["title"],
                turns=turns,
                provider=provider,
                model=model,
                status="ai_unavailable",
                note="Model AI tidak tersedia; ringkasan sesi disusun otomatis dari hasil percakapan.",
                secrets=secrets,
            )

        summary_payload = json.dumps(summary_obj.model_dump(), default=str, ensure_ascii=False)
        conn.execute(
            text(
                "UPDATE app.copilot_sessions "
                "SET summary_json = CAST(:sj AS jsonb), "
                "    summary_updated_at = clock_timestamp(), "
                "    updated_at = clock_timestamp(), "
                "    title = CASE WHEN title IS NULL OR btrim(title) = '' THEN :t ELSE title END "
                "WHERE id = CAST(:id AS uuid)"
            ),
            {"id": session_id, "sj": summary_payload, "t": summary_obj.title[:80]},
        )
        conn.commit()

    record_event_now(
        event_type="ai.copilot_summary",
        user=user,
        resource=f"copilot:{session_id}",
        action="summarize",
        status=summary_obj.status,
        details={
            "turn_count": summary_obj.turn_count,
            "provider": summary_obj.provider,
            "model": summary_obj.model,
        },
    )
    return summary_obj


__all__ = ["answer_question", "summarize_session"]
