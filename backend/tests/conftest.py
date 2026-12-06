"""Shared pytest fixtures.

DB fixtures use a separate database (default ``scic_test``, override with
SCIC_TEST_DATABASE) on the server from DATABASE_ADMIN_URL. It is dropped and
recreated once per test session, then migrated from backend/sql/migrations.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from app.core.config import REPO_ROOT, get_settings
from app.db.migrate import apply_migrations
from app.db.seed import seed
from app.db.urls import database_name, to_libpq_dsn, with_database

TEST_DB_NAME = os.environ.get("SCIC_TEST_DATABASE", "scic_test")
KPI_FIXTURE_DIR = REPO_ROOT / "data" / "test_fixtures"
KPI_FIXTURE_PREFIX = "kpi_"


@pytest.fixture(scope="session")
def admin_url() -> str:
    return get_settings().database_admin_url


@pytest.fixture(scope="session")
def test_db_admin_url(admin_url: str) -> str:
    """Fresh, migrated test database (admin credentials)."""
    if TEST_DB_NAME == database_name(admin_url):
        pytest.fail(f"Test database name {TEST_DB_NAME!r} must differ from the demo database")
    maintenance = to_libpq_dsn(with_database(admin_url, "postgres"))
    try:
        with psycopg.connect(maintenance, autocommit=True, connect_timeout=5) as conn:
            name = sql.Identifier(TEST_DB_NAME)
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
            conn.execute(sql.SQL("CREATE DATABASE {}").format(name))
    except psycopg.OperationalError as exc:
        pytest.fail(f"PostgreSQL not reachable via DATABASE_ADMIN_URL ({exc}). Run: docker compose up -d db")
    url = with_database(admin_url, TEST_DB_NAME)
    apply_migrations(url, verbose=False)
    return url


@pytest.fixture(scope="session")
def test_db_app_url(test_db_admin_url: str) -> str:
    return with_database(get_settings().database_url, TEST_DB_NAME)


@pytest.fixture(scope="session")
def test_db_reader_url(test_db_admin_url: str) -> str:
    return with_database(get_settings().database_readonly_url, TEST_DB_NAME)


@pytest.fixture(scope="session")
def kpi_db(test_db_admin_url: str) -> str:
    """Test database loaded with the hand-built KPI fixture set (data/test_fixtures/kpi_*)."""
    seed(test_db_admin_url, KPI_FIXTURE_DIR, prefix=KPI_FIXTURE_PREFIX, seed_users=False)
    return test_db_admin_url


@pytest.fixture()
def kpi_conn(kpi_db: str) -> Iterator[psycopg.Connection]:
    """Admin connection to the KPI fixture DB, dict rows, rolled back after the test."""
    with psycopg.connect(to_libpq_dsn(kpi_db), row_factory=dict_row) as conn:
        yield conn
        conn.rollback()


@pytest.fixture(scope="session")
def kpi_fixture_dir() -> Path:
    return KPI_FIXTURE_DIR
