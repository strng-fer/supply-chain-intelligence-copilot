"""Health, error envelope, request id, logging redaction."""
from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.core.logging import JsonFormatter, redact

pytestmark = pytest.mark.db


def test_health_ok_public(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok", "version": "0.1.0"}
    assert r.headers["X-Request-ID"]


def test_health_db_down_still_200(client, monkeypatch):
    dead = create_engine("postgresql+psycopg://scic_app:x@127.0.0.1:1/none", connect_args={"connect_timeout": 2})
    monkeypatch.setattr("app.api.v1.health.get_app_engine", lambda: dead)
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["db"] == "down" and r.json()["status"] == "degraded"


def test_request_id_echoed_and_in_error_envelope(client):
    r = client.get("/api/v1/overview", headers={"X-Request-ID": "test-req-123"})
    assert r.status_code == 401
    assert r.headers["X-Request-ID"] == "test-req-123"
    err = r.json()["error"]
    assert err == {"code": "UNAUTHORIZED", "message": err["message"], "details": None, "request_id": "test-req-123"}


def test_malformed_request_id_is_replaced(client):
    r = client.get("/api/v1/health", headers={"X-Request-ID": "bad id with spaces & <script>"})
    assert r.headers["X-Request-ID"] != "bad id with spaces & <script>"
    assert len(r.headers["X-Request-ID"]) == 32


def test_unknown_route_404_envelope(client):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "NOT_FOUND" and body["request_id"]


def test_validation_error_envelope(client):
    r = client.post("/api/v1/auth/login", json={"username": ""})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR" and err["request_id"]
    assert isinstance(err["details"], list) and all("input" not in d for d in err["details"])


def test_unhandled_error_500_without_stack_trace(app, auth, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("app.api.v1.analytics.overview", boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/v1/overview", headers=auth("viewer"))
    assert r.status_code == 500
    err = r.json()["error"]
    assert err["code"] == "INTERNAL_ERROR" and err["request_id"]
    assert "secret internal detail" not in r.text and "Traceback" not in r.text


def test_log_redaction():
    assert redact({"password": "p", "access_token": "t", "Authorization": "Bearer x", "token_count": 3}) == {
        "password": "***", "access_token": "***", "Authorization": "***", "token_count": 3}
    record = logging.LogRecord("scic.t", logging.INFO, __file__, 1,
                               "auth Bearer abc.def.ghi password=hunter2 url=postgresql://u:pw@h/db", None, None)
    record.headers = {"authorization": "Bearer zzz"}
    out = json.loads(JsonFormatter().format(record))
    text = json.dumps(out)
    assert "abc.def.ghi" not in text and "hunter2" not in text and ":pw@" not in text and "zzz" not in text


def test_cors_allows_frontend_origin(client):
    r = client.options("/api/v1/overview", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
