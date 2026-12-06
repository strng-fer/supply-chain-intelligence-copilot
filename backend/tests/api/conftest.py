"""API test fixtures.

The API suite uses its own database (default ``scic_test_api``, override with
SCIC_API_TEST_DATABASE) on the same server as DATABASE_ADMIN_URL, recreated once
per session, migrated, and seeded with the real generated dataset + demo users.
It is separate from ``scic_test`` because the data suite truncates/reloads
``scic_test`` with the KPI fixture set; sharing one database would make results
depend on test order. ``scic_demo`` is never touched.
"""
from __future__ import annotations

import os
from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from app.core.config import get_settings
from app.db.migrate import apply_migrations
from app.db.seed import DEFAULT_DATA_DIR, seed
from app.db.session import dispose_engines
from app.db.urls import database_name, to_libpq_dsn, with_database

API_TEST_DB = os.environ.get("SCIC_API_TEST_DATABASE", "scic_test_api")
DEMO_PASSWORDS = {"admin": "admin-demo", "manager": "manager-demo", "analyst": "analyst-demo", "viewer": "viewer-demo"}


@pytest.fixture(scope="session")
def api_db_admin_url(admin_url: str) -> str:
    if API_TEST_DB == database_name(admin_url):
        pytest.fail(f"API test database {API_TEST_DB!r} must differ from the demo database")
    maintenance = to_libpq_dsn(with_database(admin_url, "postgres"))
    try:
        with psycopg.connect(maintenance, autocommit=True, connect_timeout=5) as conn:
            name = sql.Identifier(API_TEST_DB)
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
            conn.execute(sql.SQL("CREATE DATABASE {}").format(name))
    except psycopg.OperationalError as exc:
        pytest.fail(f"PostgreSQL not reachable via DATABASE_ADMIN_URL ({exc}). Run: docker compose up -d db")
    url = with_database(admin_url, API_TEST_DB)
    apply_migrations(url, verbose=False)
    seed(url, DEFAULT_DATA_DIR, seed_users=True)
    return url


@pytest.fixture(scope="session")
def app(api_db_admin_url: str):
    """App bound to the API test database (settings patched for the session, then restored)."""
    settings = get_settings()
    original = (settings.database_url, settings.database_readonly_url, settings.app_env)
    settings.database_url = with_database(original[0], API_TEST_DB)
    settings.database_readonly_url = with_database(original[1], API_TEST_DB)
    settings.app_env = "development"
    dispose_engines()
    from app.main import create_app

    application = create_app()
    yield application
    dispose_engines()
    settings.database_url, settings.database_readonly_url, settings.app_env = original


@pytest.fixture(scope="session")
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client: TestClient) -> dict[str, str]:
    out = {}
    for username, password in DEMO_PASSWORDS.items():
        r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        out[username] = r.json()["access_token"]
    return out


@pytest.fixture(scope="session")
def auth(tokens: dict[str, str]):
    """auth("viewer") -> headers dict."""
    return lambda username: {"Authorization": f"Bearer {tokens[username]}"}


@pytest.fixture()
def db(api_db_admin_url: str) -> Iterator[psycopg.Connection]:
    """Admin connection to the API test DB for direct-SQL assertions."""
    with psycopg.connect(to_libpq_dsn(api_db_admin_url), row_factory=dict_row, autocommit=True) as conn:
        yield conn


@pytest.fixture()
def settings_override():
    """Temporarily change settings attributes; restored after the test."""
    settings = get_settings()
    saved: dict[str, object] = {}

    def apply(**kwargs):
        for k, v in kwargs.items():
            saved.setdefault(k, getattr(settings, k))
            setattr(settings, k, v)

    yield apply
    for k, v in saved.items():
        setattr(settings, k, v)
