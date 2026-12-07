"""Role boundaries (CONTRACTS §2): scic_reader is view-only, scic_app is append-only on audit."""
from __future__ import annotations

import psycopg
import pytest
from psycopg import errors

from app.db.urls import to_libpq_dsn

pytestmark = pytest.mark.db

ANALYTICS_VIEWS = [
    "v_shipment_performance", "v_po_line_performance", "v_supplier_scorecard", "v_inventory_latest",
    "v_inventory_risk_7d", "v_po_open_risk", "v_daily_kpi_trend",
]


@pytest.fixture()
def reader(kpi_db, test_db_reader_url):
    with psycopg.connect(to_libpq_dsn(test_db_reader_url), autocommit=True) as conn:
        yield conn


@pytest.fixture()
def app_conn(kpi_db, test_db_app_url):
    with psycopg.connect(to_libpq_dsn(test_db_app_url), autocommit=True) as conn:
        yield conn


@pytest.mark.parametrize("view", ANALYTICS_VIEWS)
def test_reader_can_select_allowlisted_views(reader, view):
    reader.execute(f"SELECT * FROM analytics.{view} LIMIT 1").fetchall()


@pytest.mark.parametrize("table", ["ops.shipments", "ops.dataset_metadata", "app.users", "app.llm_settings",
                                   "app.llm_provider_credentials", "audit.events",
                                   "knowledge.chunks", "public.schema_migrations"])
def test_reader_cannot_select_base_tables(reader, table):
    with pytest.raises(errors.InsufficientPrivilege):
        reader.execute(f"SELECT 1 FROM {table} LIMIT 1")


def test_reader_session_is_read_only_with_timeout(reader):
    assert reader.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
    assert reader.execute("SHOW statement_timeout").fetchone()[0] == "5s"


@pytest.mark.parametrize("view", ANALYTICS_VIEWS)
def test_reader_cannot_insert_into_view(reader, view):
    for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
        has = reader.execute(
            "SELECT has_table_privilege(current_user, %s, %s)", (f"analytics.{view}", priv)
        ).fetchone()[0]
        assert has is False, (view, priv)
    with pytest.raises(psycopg.Error):
        reader.execute(f"INSERT INTO analytics.{view} (warehouse_id) VALUES ('X')")


def test_reader_write_denied_by_privileges_even_in_read_write_txn(reader):
    with reader.transaction():
        reader.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(errors.InsufficientPrivilege):
            reader.execute("INSERT INTO ops.warehouses (warehouse_id) VALUES ('X')")
        raise psycopg.Rollback()


def test_reader_cannot_create_temp_table(reader):
    with reader.transaction():
        reader.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(errors.InsufficientPrivilege):
            reader.execute("CREATE TEMP TABLE t_probe (x int)")
        raise psycopg.Rollback()


def test_app_role_reads_ops_but_cannot_write_it(app_conn):
    assert app_conn.execute("SELECT count(*) FROM ops.shipments").fetchone()[0] == 8
    with pytest.raises(errors.InsufficientPrivilege):
        app_conn.execute("DELETE FROM ops.shipments")


def test_app_role_audit_is_insert_select_only(app_conn):
    with app_conn.transaction():
        row = app_conn.execute(
            "INSERT INTO audit.events (event_type, details) VALUES ('test.probe', '{}') RETURNING id"
        ).fetchone()
        assert app_conn.execute("SELECT count(*) FROM audit.events WHERE id = %s", (row[0],)).fetchone()[0] == 1
        raise psycopg.Rollback()
    for stmt in ("UPDATE audit.events SET status = 'x'", "DELETE FROM audit.events"):
        with pytest.raises(errors.InsufficientPrivilege):
            app_conn.execute(stmt)


def test_app_role_can_write_app_and_knowledge(app_conn):
    with app_conn.transaction():
        doc = app_conn.execute(
            "INSERT INTO knowledge.documents (source_path, title, version, content_hash) "
            "VALUES ('probe.md', 'Probe', 'v1', 'h') RETURNING id"
        ).fetchone()[0]
        app_conn.execute(
            "INSERT INTO knowledge.chunks (document_id, chunk_index, section, content, version, embedding) "
            "VALUES (%s, 0, 'Intro', 'stok pengaman gudang', 'v1', NULL)", (doc,)
        )
        hit = app_conn.execute(
            "SELECT count(*) FROM knowledge.chunks WHERE tsv @@ plainto_tsquery('simple', 'gudang')"
        ).fetchone()[0]
        assert hit == 1
        raise psycopg.Rollback()
