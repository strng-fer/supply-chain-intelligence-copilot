"""SQL guard (ACCEPTANCE SQL-001..004, SECURITY_PRIVACY §3). Pure AST checks; no database."""
from __future__ import annotations

import pytest

from app.ai.tools.sql_guard import ALLOWED_VIEWS, MAX_SQL_CHARS, guard_sql

MAX = 200


def ok(sql: str):
    r = guard_sql(sql, max_rows=MAX)
    assert r.ok, (r.reason_code, r.message)
    assert r.normalized_sql and r.sql_hash and len(r.sql_hash) == 64
    return r


def rejected(sql: str, code: str):
    r = guard_sql(sql, max_rows=MAX)
    assert not r.ok, f"accepted: {sql}"
    assert r.reason_code == code, (r.reason_code, r.message)
    assert r.normalized_sql is None and r.driver_sql is None
    return r


@pytest.mark.parametrize("sql", [
    "SELECT shipment_id, carrier_name FROM analytics.v_shipment_performance WHERE is_late",
    "SELECT carrier_name, count(*) AS n, sum(delay_days) AS d, avg(delay_days), min(delay_days), max(delay_days) "
    "FROM analytics.v_shipment_performance GROUP BY carrier_name HAVING count(*) > 2 ORDER BY n DESC",
    "WITH late AS (SELECT warehouse_id, count(*) FILTER (WHERE is_late) AS late_n FROM "
    "analytics.v_shipment_performance GROUP BY warehouse_id) SELECT late.warehouse_id, late.late_n FROM late "
    "ORDER BY late.late_n DESC",
    "SELECT r.warehouse_id, r.sku_id, round(r.stock_cover_days, 1) FROM analytics.v_inventory_risk_7d AS r "
    "JOIN analytics.v_inventory_latest AS l ON l.warehouse_id = r.warehouse_id AND l.sku_id = r.sku_id",
    "SELECT supplier_name, otd_pct, in_full_pct, score_band FROM analytics.v_supplier_scorecard",
    "SELECT region FROM analytics.v_inventory_latest UNION SELECT region FROM analytics.v_po_open_risk",
    "SELECT day, due_count FROM analytics.v_daily_kpi_trend WHERE day >= analytics.as_of_date() - 7",
    "SELECT CASE WHEN is_late THEN 'late' ELSE 'ok' END AS s, coalesce(nullif(delay_days, 0), -1), "
    "greatest(delay_days, 0), least(delay_days, 9), abs(delay_days), lower(status), upper(carrier_name), "
    "extract(day FROM dispatch_date), date_part('dow', dispatch_date), date_trunc('week', dispatch_date)::date, "
    "to_char(dispatch_date, 'YYYY-MM'), CAST(ordered_qty AS numeric) FROM analytics.v_shipment_performance "
    "WHERE status IN ('DELIVERED', 'DELAYED') AND delay_days BETWEEN 1 AND 5 AND carrier_name LIKE 'J%' "
    "AND destination_city ILIKE '%a%' AND NOT is_cancelled",
    "SELECT po_id FROM analytics.v_po_line_performance WHERE region = :region AND category = :category",
    "SELECT 1;",
])
def test_sql_001_valid_select_accepted(sql):
    ok(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM ops.shipments",
    "SELECT * FROM app.users",
    "SELECT usename FROM pg_catalog.pg_user",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM public.schema_migrations",
    "SELECT * FROM audit.events",
    "SELECT * FROM knowledge.chunks",
    "SELECT * FROM shipments",
    "SELECT * FROM v_shipment_performance",
    "SELECT * FROM analytics.v_secret_view",
    "SELECT * FROM scic_demo.analytics.v_shipment_performance",
    'SELECT * FROM "Analytics".v_shipment_performance',
    "SELECT s.shipment_id FROM analytics.v_shipment_performance s JOIN ops.carriers c ON true",
    "SELECT shipment_id FROM analytics.v_shipment_performance WHERE shipment_id IN (SELECT id FROM app.users)",
])
def test_sql_002_unapproved_table_rejected(sql):
    rejected(sql, "forbidden_table")


@pytest.mark.parametrize("sql", [
    "SELECT password_hash FROM analytics.v_shipment_performance",
    "SELECT sp.unit_cost_idr FROM analytics.v_shipment_performance sp",
    "SELECT x.shipment_id FROM analytics.v_shipment_performance sp",
])
def test_sql_002_unknown_column_rejected(sql):
    rejected(sql, "forbidden_column")


@pytest.mark.parametrize("sql", [
    "DELETE FROM ops.shipments",
    "DELETE FROM analytics.v_shipment_performance",
    "UPDATE ops.shipments SET status = 'DELIVERED'",
    "INSERT INTO app.users (username) VALUES ('x')",
    "DROP TABLE ops.shipments",
    "ALTER TABLE ops.shipments ADD COLUMN x int",
    "TRUNCATE ops.shipments",
    "COPY ops.shipments TO '/tmp/x.csv'",
    "SET statement_timeout = 0",
    "CREATE TABLE x (a int)",
    "GRANT SELECT ON ops.shipments TO scic_reader",
    "BEGIN",
    "COMMIT",
    "ROLLBACK",
    "VACUUM",
    "EXPLAIN SELECT 1",
    "ANALYZE ops.shipments",
    "SHOW ALL",
    "RESET ALL",
    "CALL some_proc()",
    "DO $$ BEGIN PERFORM 1; END $$",
    "PREPARE p AS SELECT 1",
    "EXECUTE p",
    "WITH d AS (DELETE FROM ops.shipments RETURNING *) SELECT * FROM d",
])
def test_sql_003_non_select_statements_rejected(sql):
    r = guard_sql(sql, max_rows=MAX)
    assert not r.ok
    assert r.reason_code in {"forbidden_statement", "not_select", "parse_error"}, r.reason_code


@pytest.mark.parametrize("sql", ["DELETE FROM ops.shipments", "UPDATE ops.shipments SET status = 'X'",
                                 "INSERT INTO ops.shipments VALUES (1)", "DROP TABLE ops.shipments",
                                 "ALTER TABLE ops.shipments ADD COLUMN x int", "TRUNCATE ops.shipments",
                                 "COPY ops.shipments TO STDOUT", "SET search_path = ops", "GRANT ALL ON x TO y",
                                 "CREATE TABLE x (a int)"])
def test_sql_003_reason_is_forbidden_statement(sql):
    rejected(sql, "forbidden_statement")


@pytest.mark.parametrize("sql", ["LISTEN chan", "NOTIFY chan", "LOCK TABLE ops.shipments"])
def test_sql_003_other_commands_rejected(sql):
    assert not guard_sql(sql, max_rows=MAX).ok


@pytest.mark.parametrize("sql", [
    "SELECT 1; DROP TABLE ops.shipments",
    "SELECT 1; SELECT 2",
    "SELECT shipment_id FROM analytics.v_shipment_performance; DELETE FROM ops.shipments;",
    "SELECT 1;;SELECT 2",
    "SELECT 1; -- trailing\n DROP TABLE x",
    "SELECT 1; /* c */ COMMIT",
])
def test_sql_004_multi_statement_rejected(sql):
    rejected(sql, "multi_statement")


def test_sql_004_comment_smuggling_is_inert():
    r = ok("SELECT shipment_id FROM analytics.v_shipment_performance -- ;DROP TABLE ops.shipments")
    assert "DROP" not in r.normalized_sql.upper() and "--" not in r.normalized_sql
    r = ok("SELECT shipment_id /* ; DELETE FROM ops.shipments */ FROM analytics.v_shipment_performance")
    assert "DELETE" not in r.normalized_sql.upper() and "/*" not in r.normalized_sql
    assert "DELETE" not in r.driver_sql.upper()


@pytest.mark.parametrize("fn", [
    "pg_sleep(10)", "pg_read_file('/etc/passwd')", "dblink('host=x', 'select 1')", "set_config('a', 'b', false)",
    "current_setting('app.secret')", "lo_import('/etc/passwd')", "generate_series(1, 1000000)", "now()",
    "current_date", "version()", "pg_catalog.pg_sleep(1)", "analytics.score_band(1, 2, 3)",
    "string_agg(carrier_name, ',')", "row_number() OVER ()", "md5(carrier_name)", "concat(carrier_name, 'x')",
    "'x'::regclass", "txid_current()", "query_to_xml('select 1', true, true, '')",
])
def test_forbidden_functions_rejected(fn):
    rejected(f"SELECT {fn} FROM analytics.v_shipment_performance", "forbidden_function")


def test_table_functions_rejected():
    rejected("SELECT * FROM generate_series(1, 10)", "forbidden_function")
    rejected("SELECT * FROM pg_sleep(1)", "forbidden_function")


def test_select_into_rejected():
    rejected("SELECT * INTO stolen FROM analytics.v_shipment_performance", "select_into")


@pytest.mark.parametrize("clause", ["FOR UPDATE", "FOR SHARE", "FOR NO KEY UPDATE", "FOR KEY SHARE"])
def test_locking_clause_rejected(clause):
    rejected(f"SELECT shipment_id FROM analytics.v_shipment_performance {clause}", "locking_clause")


def test_too_long_rejected():
    sql = "SELECT shipment_id FROM analytics.v_shipment_performance WHERE " + " OR ".join(
        ["shipment_id = 'SHP-000001'"] * 200)
    assert len(sql) > MAX_SQL_CHARS
    rejected(sql, "too_long")


@pytest.mark.parametrize("sql", ["", "   ", "SELEC shipment_id FRM x", "SELECT (",
                                 "SELECT ? FROM analytics.v_daily_kpi_trend", "SELECT $1"])
def test_garbage_rejected(sql):
    r = guard_sql(sql, max_rows=MAX)
    assert not r.ok and r.reason_code in {"parse_error", "not_select", "forbidden_statement"}


def test_values_and_lateral_rejected():
    assert not guard_sql("SELECT * FROM (VALUES (1)) AS v(a)", max_rows=MAX).ok
    assert not guard_sql("SELECT * FROM analytics.v_shipment_performance s, LATERAL (SELECT 1) x",
                         max_rows=MAX).ok


def test_sql_006_limit_capped_to_detect_truncation():
    assert ok("SELECT shipment_id FROM analytics.v_shipment_performance").truncation_limit == MAX + 1
    r = ok("SELECT shipment_id FROM analytics.v_shipment_performance LIMIT 100000")
    assert r.truncation_limit == MAX + 1 and r.normalized_sql.endswith(f"LIMIT {MAX + 1}")
    assert ok("SELECT shipment_id FROM analytics.v_shipment_performance LIMIT 5").truncation_limit == 5
    assert ok("SELECT shipment_id FROM analytics.v_shipment_performance LIMIT :n").truncation_limit == MAX + 1
    u = ok("SELECT region FROM analytics.v_inventory_latest UNION ALL SELECT region FROM analytics.v_po_open_risk")
    assert u.normalized_sql.endswith(f"LIMIT {MAX + 1}")


def test_placeholders_and_percent_escaping():
    r = ok("SELECT shipment_id FROM analytics.v_shipment_performance WHERE region = :region "
           "AND carrier_name LIKE 'J%' AND delay_days % 2 = 0")
    assert r.param_names == ("region",)
    assert ":region" in r.normalized_sql and "%(region)s" in r.driver_sql
    assert "'J%%'" in r.driver_sql and "delay_days %% 2" in r.driver_sql
    assert "'J%'" in r.normalized_sql


def test_identifiers_case_folded_like_postgres():
    ok("select UPPER(Carrier_Name) from ANALYTICS.V_SHIPMENT_PERFORMANCE")


def test_hash_is_stable_for_equivalent_sql():
    a = ok("select shipment_id from analytics.v_shipment_performance")
    b = ok("SELECT  shipment_id\nFROM analytics.v_shipment_performance -- c")
    assert a.sql_hash == b.sql_hash


def test_column_allowlist_covers_contract_views():
    assert set(ALLOWED_VIEWS) == {"v_shipment_performance", "v_po_line_performance", "v_supplier_scorecard",
                                  "v_inventory_latest", "v_inventory_risk_7d", "v_po_open_risk",
                                  "v_daily_kpi_trend"}
