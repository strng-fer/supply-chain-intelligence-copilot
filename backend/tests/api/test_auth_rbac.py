"""Authentication (DEC-007) and role enforcement (APP-003, SECURITY §2/§9)."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.db


def _last_login_event(db, username):
    return db.execute(
        "SELECT * FROM audit.events WHERE event_type = 'auth.login' AND username = %s ORDER BY id DESC LIMIT 1",
        (username,),
    ).fetchone()


def test_login_ok_and_me(client, db):
    r = client.post("/api/v1/auth/login", json={"username": "analyst", "password": "analyst-demo"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"] == {"id": body["user"]["id"], "username": "analyst", "display_name": "Analyst Demo",
                            "role": "ANALYST"}
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["role"] == "ANALYST"
    ev = _last_login_event(db, "analyst")
    assert ev["status"] == "success"
    assert "analyst-demo" not in str(ev["details"]) and body["access_token"] not in str(ev["details"])


@pytest.mark.parametrize("username,password", [("analyst", "wrong"), ("nobody", "x")])
def test_login_bad_credentials(client, db, username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"
    ev = _last_login_event(db, username)
    assert ev["status"] == "failure" and password not in str(ev["details"])


def test_inactive_user_cannot_login(client, db):
    db.execute("UPDATE app.users SET is_active = false WHERE username = 'viewer'")
    try:
        r = client.post("/api/v1/auth/login", json={"username": "viewer", "password": "viewer-demo"})
        assert r.status_code == 401
    finally:
        db.execute("UPDATE app.users SET is_active = true WHERE username = 'viewer'")


def test_demo_login_disabled_outside_development(client, auth, settings_override):
    settings_override(app_env="production", app_secret_key="a-real-test-secret-key")
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin-demo"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_demo_token_rejected_outside_development(client, auth, settings_override):
    from app.core.config import _DEV_FALLBACK_SECRET

    headers = auth("viewer")
    # Same signing key, so the token signature is still valid; the demo-account rule must reject it.
    settings_override(app_env="production", app_secret_key=_DEV_FALLBACK_SECRET)
    r = client.get("/api/v1/overview", headers=headers)
    assert r.status_code == 401
    assert "Demo accounts" in r.json()["error"]["message"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-token"}, {"Authorization": "Basic abc"}])
def test_401_without_valid_token(client, headers):
    r = client.get("/api/v1/overview", headers=headers)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_tampered_token_rejected(client, tokens):
    t = tokens["viewer"]
    tampered = t[:-2] + ("AA" if not t.endswith("AA") else "BB")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


VIEWER_FORBIDDEN = [
    ("post", "/api/v1/recommendations", {"type": "REORDER_SUGGESTION", "title": "x"}),
    ("post", "/api/v1/recommendations/00000000-0000-0000-0000-000000000000/decision", {"decision": "APPROVE"}),
    ("post", "/api/v1/recommendations/00000000-0000-0000-0000-000000000000/submit", {}),
    ("get", "/api/v1/audit/events", None),
    ("get", "/api/v1/admin/users", None),
    ("get", "/api/v1/admin/system", None),
    ("post", "/api/v1/reports/weekly", {}),
    ("post", "/api/v1/reports/weekly/pdf", {}),
    ("get", "/api/v1/reports", None),
]


@pytest.mark.parametrize("method,path,body", VIEWER_FORBIDDEN)
def test_viewer_forbidden(client, auth, method, path, body):
    r = client.request(method, path, headers=auth("viewer"), json=body)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("method,path,body", [
    ("post", "/api/v1/recommendations/00000000-0000-0000-0000-000000000000/decision", {"decision": "APPROVE"}),
    ("get", "/api/v1/audit/events", None),
    ("get", "/api/v1/admin/users", None),
])
def test_analyst_forbidden(client, auth, method, path, body):
    assert client.request(method, path, headers=auth("analyst"), json=body).status_code == 403


def test_manager_forbidden_on_admin_but_reads_audit(client, auth):
    assert client.get("/api/v1/admin/users", headers=auth("manager")).status_code == 403
    assert client.get("/api/v1/audit/events", headers=auth("manager")).status_code == 200


def test_forbidden_attempt_is_audited(client, auth, db):
    client.get("/api/v1/admin/system", headers=auth("viewer"))
    ev = db.execute("SELECT * FROM audit.events WHERE event_type = 'auth.forbidden' AND username = 'viewer' "
                    "ORDER BY id DESC LIMIT 1").fetchone()
    assert ev and ev["status"] == "denied"


def test_admin_users_has_no_hashes(client, auth):
    r = client.get("/api/v1/admin/users", headers=auth("admin"))
    assert r.status_code == 200
    assert "pbkdf2" not in r.text and "password" not in r.text
    assert {u["username"] for u in r.json()["items"]} >= {"admin", "manager", "analyst", "viewer"}


def test_admin_system_no_secrets(client, auth):
    r = client.get("/api/v1/admin/system", headers=auth("admin"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["database"]["row_counts"]["ops.shipments"] == 300
    assert "001_extensions_schemas_roles.sql" in body["database"]["migrations_on_disk"]
    assert "change-me" not in r.text and "scic_app:" not in r.text
    assert body["llm"]["provider"]


def test_audit_events_filters_and_pagination(client, auth):
    r = client.get("/api/v1/audit/events", headers=auth("manager"),
                   params={"event_type": "auth.login", "username": "manager", "page_size": 5})
    assert r.status_code == 200
    body = r.json()
    assert body["page_size"] == 5 and body["total"] >= 1
    assert all(e["event_type"] == "auth.login" and e["username"] == "manager" for e in body["items"])
