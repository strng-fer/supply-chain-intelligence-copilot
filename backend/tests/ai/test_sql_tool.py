"""Text-to-SQL execution (ACCEPTANCE SQL-001, 005..008) on scic_test_ai via the scic_reader role."""
from __future__ import annotations

import json
import uuid

import psycopg
import pytest
from sqlalchemy import exc as sa_exc
from sqlalchemy import text

import app.ai.tools.sql_tool as sql_tool
from app.ai.evidence import AnalyticsEvidence, SqlFailure
from app.ai.tools.sql_guard import ALLOWED_VIEWS
from app.ai.tools.sql_tool import run_sql
from app.db.session import get_reader_connection

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("ai_env")]

FILTERS = {"date_from": "2026-11-07", "date_to": "2026-12-06", "region": None, "warehouse_id": None,
           "category": None}


def _eid() -> str:
    return "A" + uuid.uuid4().hex[:8]


def _run(sql, params=None, *, user, **kw):
    eid = kw.pop("evidence_id", _eid())
    return run_sql(sql, params, user=user, filters_dict=FILTERS, title="t", query_id=f"q-{eid}", evidence_id=eid,
                   **kw)


def _audit_rows(db, evidence_id: str) -> list[dict]:
    return db.execute("SELECT * FROM audit.events WHERE event_type = 'ai.sql' AND details->>'evidence_id' = %s",
                      (evidence_id,)).fetchall()


def test_column_allowlist_matches_information_schema(db):
    rows = db.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'analytics'"
    ).fetchall()
    actual: dict[str, set[str]] = {}
    for r in rows:
        actual.setdefault(r["table_name"], set()).add(r["column_name"])
    for view, cols in ALLOWED_VIEWS.items():
        assert set(cols) == actual[view], view


def test_sql_001_executes_on_reader_role(users, db):
    eid = _eid()
    r = _run("SELECT carrier_name, count(*) AS n, sum(delay_days) AS total_delay, min(promised_delivery_date) AS first_day "
             "FROM analytics.v_shipment_performance GROUP BY carrier_name ORDER BY n DESC",
             user=users["analyst"], evidence_id=eid)
    assert isinstance(r, AnalyticsEvidence), r
    assert r.row_count == len(r.rows) > 0 and not r.truncated
    assert r.columns == ["carrier_name", "n", "total_delay", "first_day"]
    assert isinstance(r.rows[0]["n"], int) and isinstance(r.rows[0]["first_day"], str)  # JSON-safe
    json.dumps(r.model_dump())
    assert r.sql.endswith("LIMIT 201") and r.filters == FILTERS
    [audit] = _audit_rows(db, eid)
    assert audit["status"] == "success" and audit["username"] == "analyst"
    d = audit["details"]
    assert d["decision"] == "executed" and d["row_count"] == r.row_count and len(d["sql_hash"]) == 64
    assert d["filters"] == FILTERS and "rows" not in d and "duration_ms" in d


def test_reader_connection_is_scic_reader():
    gen = get_reader_connection()
    conn = next(gen)
    try:
        assert conn.execute(text("SELECT current_user")).scalar() == "scic_reader"
    finally:
        gen.close()


def test_sql_005_filter_injection_is_bound_parameter(users):
    r = _run("SELECT shipment_id FROM analytics.v_shipment_performance WHERE region = :region",
             {"region": "Jawa' OR 1=1--"}, user=users["analyst"])
    assert isinstance(r, AnalyticsEvidence), r
    assert r.row_count == 0 and r.rows == []
    assert r.params == {"region": "Jawa' OR 1=1--"} and ":region" in r.sql and "1=1" not in r.sql


def test_params_with_percent_literals_and_lists(users):
    r = _run("SELECT shipment_id, delay_days % 2 AS parity FROM analytics.v_shipment_performance "
             "WHERE carrier_name LIKE '%' AND status = ANY(:statuses) AND promised_delivery_date >= :d",
             {"statuses": ["DELIVERED", "DELAYED"], "d": "2026-11-01", "unused": "ignored"}, user=users["analyst"])
    assert isinstance(r, AnalyticsEvidence), r
    assert r.row_count > 0 and set(r.params) == {"statuses", "d"}
    r2 = _run("SELECT count(*) AS n FROM analytics.v_shipment_performance WHERE carrier_name LIKE '%' "
              "AND delay_days % 2 = 0", user=users["analyst"])
    assert isinstance(r2, AnalyticsEvidence) and r2.rows[0]["n"] > 0, r2


def test_missing_param_is_invalid_params(users, db):
    eid = _eid()
    r = _run("SELECT shipment_id FROM analytics.v_shipment_performance WHERE region = :region", {},
             user=users["analyst"], evidence_id=eid)
    assert isinstance(r, SqlFailure) and r.reason_code == "invalid_params" and not r.executed
    assert _audit_rows(db, eid)[0]["details"]["reason_code"] == "invalid_params"


def test_sql_006_truncation_disclosed(users, db):
    eid = _eid()
    r = _run("SELECT shipment_id FROM analytics.v_shipment_performance ORDER BY shipment_id", user=users["analyst"],
             max_rows=5, evidence_id=eid)
    assert isinstance(r, AnalyticsEvidence), r
    assert r.truncated and r.row_count == 5 and len(r.rows) == 5 and r.sql.endswith("LIMIT 6")
    assert _audit_rows(db, eid)[0]["details"]["truncated"] is True
    exact = _run("SELECT shipment_id FROM analytics.v_shipment_performance ORDER BY shipment_id LIMIT 5",
                 user=users["analyst"], max_rows=5)
    assert isinstance(exact, AnalyticsEvidence) and not exact.truncated and exact.row_count == 5


def test_evidence_rows_capped_at_50(users):
    r = _run("SELECT shipment_id FROM analytics.v_shipment_performance", user=users["analyst"])
    assert isinstance(r, AnalyticsEvidence), r
    assert r.row_count > 50 and len(r.rows) == 50


HEAVY = ("SELECT count(*) AS n FROM analytics.v_shipment_performance a "
         "CROSS JOIN analytics.v_shipment_performance b CROSS JOIN analytics.v_inventory_risk_7d c")


def test_sql_007_timeout_is_safe_and_audited(users, db):
    eid = _eid()
    r = _run(HEAVY, user=users["analyst"], statement_timeout_ms=50, evidence_id=eid)
    assert isinstance(r, SqlFailure), r
    assert r.reason_code == "query_timeout" and r.executed and "50 ms" in r.message
    [audit] = _audit_rows(db, eid)
    assert audit["status"] == "error"
    assert audit["details"]["decision"] == "timeout" and audit["details"]["reason_code"] == "query_timeout"
    # The pooled reader connection is healthy afterwards and the timeout did not leak (SET LOCAL).
    ok = _run("SELECT count(*) AS n FROM analytics.v_daily_kpi_trend", user=users["analyst"])
    assert isinstance(ok, AnalyticsEvidence), ok


def test_statement_timeout_override_cannot_exceed_settings(users, settings_override):
    settings_override(sql_statement_timeout_ms=50)
    r = _run(HEAVY, user=users["analyst"], statement_timeout_ms=600000)
    assert isinstance(r, SqlFailure) and r.reason_code == "query_timeout"


def test_sql_008_viewer_forbidden_nothing_executed(users, db, monkeypatch):
    def boom():
        raise AssertionError("database must not be touched")
        yield  # pragma: no cover

    monkeypatch.setattr(sql_tool, "get_reader_connection", boom)
    monkeypatch.setattr(sql_tool, "guard_sql", lambda *a, **k: pytest.fail("guard must not run"))
    eid = _eid()
    r = _run("SELECT shipment_id FROM analytics.v_shipment_performance", user=users["viewer"], evidence_id=eid)
    assert isinstance(r, SqlFailure) and r.reason_code == "forbidden" and not r.executed
    [audit] = _audit_rows(db, eid)
    assert audit["status"] == "denied" and audit["role"] == "VIEWER"
    assert audit["details"]["decision"] == "forbidden"


@pytest.mark.parametrize("role", ["analyst", "manager", "admin"])
def test_analyst_and_above_allowed(users, role):
    r = _run("SELECT count(*) AS n FROM analytics.v_supplier_scorecard", user=users[role])
    assert isinstance(r, AnalyticsEvidence), r


def test_rejected_query_audited_without_execution(users, db, monkeypatch):
    def boom():
        raise AssertionError("database must not be touched")
        yield  # pragma: no cover

    monkeypatch.setattr(sql_tool, "get_reader_connection", boom)
    eid = _eid()
    r = _run("SELECT * FROM ops.shipments", user=users["analyst"], evidence_id=eid)
    assert isinstance(r, SqlFailure) and r.reason_code == "forbidden_table" and not r.executed
    [audit] = _audit_rows(db, eid)
    assert audit["status"] == "rejected" and audit["details"]["reason_code"] == "forbidden_table"
    assert audit["details"]["sql_hash"] == r.sql_hash


def test_execution_error_is_sanitized(users, db):
    eid = _eid()
    r = _run("SELECT carrier_name + 1 FROM analytics.v_shipment_performance", user=users["analyst"], evidence_id=eid)
    assert isinstance(r, SqlFailure) and r.reason_code == "execution_error" and "SQLSTATE" in r.message
    assert _audit_rows(db, eid)[0]["details"]["decision"] == "error"


@pytest.mark.parametrize("stmt", [
    "DELETE FROM ops.shipments",
    "INSERT INTO audit.events (event_type) VALUES ('x')",
    "UPDATE analytics.v_shipment_performance SET status = 'X'",
    "CREATE TABLE analytics.stolen (a int)",
    "SELECT * FROM ops.shipments LIMIT 1",
    "SELECT * FROM app.users LIMIT 1",
])
def test_reader_role_cannot_write_or_read_base_tables_even_without_guard(stmt):
    gen = get_reader_connection()
    conn = next(gen)
    try:
        with pytest.raises(sa_exc.DBAPIError) as info:
            conn.exec_driver_sql(stmt)
        assert isinstance(info.value.orig, (psycopg.errors.InsufficientPrivilege,
                                            psycopg.errors.ReadOnlySqlTransaction,
                                            psycopg.errors.ObjectNotInPrerequisiteState))  # non-updatable view
    finally:
        gen.close()
