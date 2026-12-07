"""Copilot API + SSE (CONTRACTS §6/§8, ACCEPTANCE SQL-008). Fakes only, scic_test_ai."""
from __future__ import annotations

import json

import pytest

from app.ai.providers import use_providers
from app.ai.providers.fake import FakeChatModel

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("ai_env")]

KPI_Q = "Berapa OTIF dan fill rate periode ini?"


def _create_session(client, auth, who="analyst") -> str:
    r = client.post("/api/v1/copilot/sessions", json={"title": "t"}, headers=auth(who))
    assert r.status_code == 201, r.text
    return r.json()["session_id"]


# ---------------------------------------------------------------- RBAC (SQL-008)

def test_viewer_forbidden_on_sessions_and_messages(ai_client, ai_auth):
    assert ai_client.post("/api/v1/copilot/sessions", json={}, headers=ai_auth("viewer")).status_code == 403
    r = ai_client.post("/api/v1/copilot/sessions/00000000-0000-0000-0000-000000000000/messages",
                       json={"question": KPI_Q}, headers=ai_auth("viewer"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_unauthenticated_is_401(ai_client):
    assert ai_client.get("/api/v1/copilot/sessions").status_code == 401


# ---------------------------------------------------------------- sessions

def test_create_list_and_get_session(ai_client, ai_auth):
    sid = _create_session(ai_client, ai_auth)
    listed = ai_client.get("/api/v1/copilot/sessions", headers=ai_auth("analyst")).json()
    assert any(s["session_id"] == sid for s in listed["items"])
    detail = ai_client.get(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("analyst"))
    assert detail.status_code == 200 and detail.json()["session_id"] == sid


def test_other_users_session_is_404_but_admin_may_read(ai_client, ai_auth):
    sid = _create_session(ai_client, ai_auth, "analyst")
    assert ai_client.get(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("manager")).status_code == 404
    assert ai_client.get(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("admin")).status_code == 200


# ---------------------------------------------------------------- messages

def test_post_message_returns_answer_and_persists(ai_client, ai_auth, db):
    sid = _create_session(ai_client, ai_auth)
    with use_providers(chat=FakeChatModel(), embedding=None):
        r = ai_client.post(f"/api/v1/copilot/sessions/{sid}/messages", json={"question": KPI_Q},
                           headers=ai_auth("analyst"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["intent"] == "kpi_lookup" and body["session_id"] == sid
    assert body["workflow"]["steps"] and body["filters_applied"]
    # messages persisted (one user, one assistant with the answer attached)
    detail = ai_client.get(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("analyst")).json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
    assistant = detail["messages"][1]
    assert assistant["answer"]["message_id"] == body["message_id"]
    # audit row written, carries no secret-looking content
    row = db.execute("SELECT details FROM audit.events WHERE event_type = 'ai.copilot' ORDER BY id DESC LIMIT 1"
                     ).fetchone()
    assert row is not None
    blob = json.dumps(row["details"])
    assert "password" not in blob.lower() and "secret" not in blob.lower()
    assert row["details"]["intent"] == "kpi_lookup"


def test_invalid_filter_returns_422_envelope(ai_client, ai_auth):
    sid = _create_session(ai_client, ai_auth)
    with use_providers(chat=FakeChatModel(), embedding=None):
        r = ai_client.post(f"/api/v1/copilot/sessions/{sid}/messages",
                           json={"question": KPI_Q, "filters": {"region": "Nowhere-X"}},
                           headers=ai_auth("analyst"))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------- SSE stream

def _parse_sse(text: str):
    events = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        ev, data = None, None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data = line[len("data:"):].strip()
        events.append((ev, data))
    return events


def test_sse_stream_emits_progress_then_single_result(ai_client, ai_auth):
    sid = _create_session(ai_client, ai_auth)
    with use_providers(chat=FakeChatModel(), embedding=None):
        r = ai_client.post(f"/api/v1/copilot/sessions/{sid}/messages", params={"stream": "true"},
                           json={"question": KPI_Q}, headers=ai_auth("analyst"))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds.count("progress") >= 1
    assert kinds.count("result") == 1
    assert "error" not in kinds
    result = next(d for e, d in events if e == "result")
    answer = json.loads(result)
    assert answer["message_id"] and answer["intent"] == "kpi_lookup" and answer["status"] == "completed"


# ---------------------------------------------------------------- session archive + summary

def test_session_archive_rename_search_delete_and_owner_isolation(ai_client, ai_auth):
    sid = _create_session(ai_client, ai_auth, "analyst")
    with use_providers(chat=FakeChatModel(), embedding=None):
        r = ai_client.post(f"/api/v1/copilot/sessions/{sid}/messages", json={"question": KPI_Q},
                           headers=ai_auth("analyst"))
        assert r.status_code == 200

    # Other account cannot rename, archive, delete, or summarize analyst's session.
    assert ai_client.put(f"/api/v1/copilot/sessions/{sid}", json={"title": "hijack"},
                         headers=ai_auth("manager")).status_code == 404
    assert ai_client.delete(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("admin")).status_code == 404
    assert ai_client.post(f"/api/v1/copilot/sessions/{sid}/summary", headers=ai_auth("admin")).status_code == 404

    # Rename & archive as owner
    upd = ai_client.put(f"/api/v1/copilot/sessions/{sid}",
                        json={"title": "Analisis OTIF Mingguan", "archived": True},
                        headers=ai_auth("analyst"))
    assert upd.status_code == 200, upd.text
    assert upd.json()["title"] == "Analisis OTIF Mingguan" and upd.json()["is_archived"] is True

    active = ai_client.get("/api/v1/copilot/sessions", params={"archived": "active"}, headers=ai_auth("analyst")).json()
    assert all(item["session_id"] != sid for item in active["items"])
    archived = ai_client.get("/api/v1/copilot/sessions", params={"archived": "archived", "q": "OTIF"},
                             headers=ai_auth("analyst")).json()
    assert any(item["session_id"] == sid for item in archived["items"])

    # Restore and delete
    restored = ai_client.put(f"/api/v1/copilot/sessions/{sid}", json={"archived": False},
                             headers=ai_auth("analyst"))
    assert restored.status_code == 200 and restored.json()["is_archived"] is False
    deleted = ai_client.delete(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("analyst"))
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert ai_client.get(f"/api/v1/copilot/sessions/{sid}", headers=ai_auth("analyst")).status_code == 404


def test_session_create_summary_persists_and_handles_empty_or_down_llm(ai_client, ai_auth):
    from app.ai.providers.fake import FailingChatModel

    empty_sid = _create_session(ai_client, ai_auth, "analyst")
    empty_res = ai_client.post(f"/api/v1/copilot/sessions/{empty_sid}/summary", headers=ai_auth("analyst"))
    assert empty_res.status_code == 422

    with use_providers(chat=FakeChatModel(), embedding=None):
        r = ai_client.post(f"/api/v1/copilot/sessions/{empty_sid}/messages", json={"question": KPI_Q},
                           headers=ai_auth("analyst"))
        assert r.status_code == 200

    summary_json = json.dumps({
        "title": "Ringkasan OTIF & Fill Rate",
        "executive_summary": "Ringkasan menyeluruh sesi analisis operasional.",
        "key_findings": ["OTIF dan fill rate telah dievaluasi pada periode aktif."],
        "risks_and_issues": ["Perlu pemantauan shipment terlambat."],
        "action_items": [{"text": "Review shipment keterlambatan tertinggi.", "priority": "high"}],
        "open_questions": [],
    })
    with use_providers(chat=FakeChatModel({"session_summary": summary_json}), embedding=None):
        res = ai_client.post(f"/api/v1/copilot/sessions/{empty_sid}/summary", headers=ai_auth("analyst"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "completed" and body["turn_count"] == 1
    assert body["title"] == "Ringkasan OTIF & Fill Rate"

    detail = ai_client.get(f"/api/v1/copilot/sessions/{empty_sid}", headers=ai_auth("analyst")).json()
    assert detail["session_summary"]["title"] == "Ringkasan OTIF & Fill Rate"

    with use_providers(chat=FailingChatModel(), embedding=None):
        fb = ai_client.post(f"/api/v1/copilot/sessions/{empty_sid}/summary", headers=ai_auth("analyst"))
    assert fb.status_code == 200 and fb.json()["status"] == "ai_unavailable" and fb.json()["key_findings"]
