"""AI test fixtures.

Dedicated database ``scic_test_ai`` (override with SCIC_AI_TEST_DATABASE): recreated
once per session, migrated, seeded with the real generated dataset + demo users,
and the SOP knowledge base + test-fixture SOPs + one ADMIN-only SOP indexed with
the deterministic ``FakeEmbeddingModel``. ``scic_demo`` is never touched.

DB modules use ``pytestmark = pytest.mark.usefixtures("ai_env")``: settings URLs
point at ``scic_test_ai`` for that module and are restored afterwards.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection

from app.ai.providers.fake import FakeEmbeddingModel
from app.core.config import get_settings
from app.core.security import CurrentUser
from app.db.migrate import apply_migrations
from app.db.seed import DEFAULT_DATA_DIR, seed
from app.db.session import dispose_engines, get_app_engine
from app.db.urls import database_name, to_libpq_dsn, with_database
from app.knowledge.index import default_paths, index_sources

AI_TEST_DB = os.environ.get("SCIC_AI_TEST_DATABASE", "scic_test_ai")

ADMIN_ONLY_SOP = """# SOP Rahasia: Kalibrasi Timbangan Gudang

> Dokumen fiktif khusus ADMIN untuk pengujian kontrol akses RAG.

## 1. Prosedur kalibrasi zebrakuantum

Kalibrasi timbangan zebrakuantum dilakukan setiap kuartal oleh tim audit internal dengan kode akses khusus.
"""
ADMIN_ONLY_QUERY = "kalibrasi timbangan zebrakuantum"


@pytest.fixture(scope="session")
def fake_embedder() -> FakeEmbeddingModel:
    return FakeEmbeddingModel()


@pytest.fixture(scope="session")
def admin_only_sop(tmp_path_factory) -> Path:
    p = tmp_path_factory.mktemp("restricted") / "sop_admin_only_calibration.md"
    p.write_text(ADMIN_ONLY_SOP, encoding="utf-8")
    return p


@pytest.fixture(scope="session")
def ai_db(admin_url: str, fake_embedder: FakeEmbeddingModel, admin_only_sop: Path) -> str:
    """Admin URL of the freshly built, seeded and indexed ``scic_test_ai`` database."""
    if AI_TEST_DB == database_name(admin_url):
        pytest.fail(f"AI test database {AI_TEST_DB!r} must differ from the demo database")
    maintenance = to_libpq_dsn(with_database(admin_url, "postgres"))
    try:
        with psycopg.connect(maintenance, autocommit=True, connect_timeout=5) as conn:
            name = sql.Identifier(AI_TEST_DB)
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
            conn.execute(sql.SQL("CREATE DATABASE {}").format(name))
    except psycopg.OperationalError as exc:
        pytest.fail(f"PostgreSQL not reachable via DATABASE_ADMIN_URL ({exc}). Run: docker compose up -d db")
    url = with_database(admin_url, AI_TEST_DB)
    apply_migrations(url, verbose=False)
    seed(url, DEFAULT_DATA_DIR, seed_users=True)

    engine = create_engine(with_database(get_settings().database_url, AI_TEST_DB))  # scic_app, like the CLI
    try:
        index_sources(engine, default_paths(include_test_fixtures=True), embedder=fake_embedder)
        index_sources(engine, [admin_only_sop], embedder=fake_embedder, access_roles=["ADMIN"])
    finally:
        engine.dispose()
    return url


@pytest.fixture(scope="module")
def ai_env(ai_db: str) -> Iterator[str]:
    """Point app/reader engines (and audit writes) at scic_test_ai for one test module."""
    settings = get_settings()
    saved = (settings.database_url, settings.database_readonly_url)
    settings.database_url = with_database(saved[0], AI_TEST_DB)
    settings.database_readonly_url = with_database(saved[1], AI_TEST_DB)
    dispose_engines()
    yield ai_db
    dispose_engines()
    settings.database_url, settings.database_readonly_url = saved


@pytest.fixture()
def app_conn(ai_env: str) -> Iterator[Connection]:
    """scic_app connection (SQLAlchemy), rolled back after the test."""
    with get_app_engine().connect() as conn:
        yield conn
        conn.rollback()


@pytest.fixture()
def db(ai_env: str) -> Iterator[psycopg.Connection]:
    """Admin psycopg connection (dict rows, autocommit) for direct assertions."""
    with psycopg.connect(to_libpq_dsn(ai_env), row_factory=dict_row, autocommit=True) as conn:
        yield conn


@pytest.fixture()
def users(db: psycopg.Connection) -> dict[str, CurrentUser]:
    rows = db.execute("SELECT id, username, display_name, role FROM app.users").fetchall()
    by_role = {r["role"]: CurrentUser(r["id"], r["username"], r["display_name"], r["role"]) for r in rows}
    return {role.lower(): user for role, user in by_role.items()}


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


# ---------------------------------------------------------------- M4b Copilot fixtures (additive)

import uuid as _uuid  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

_DEMO_PASSWORDS = {"admin": "admin-demo", "manager": "manager-demo", "analyst": "analyst-demo",
                   "viewer": "viewer-demo"}


@pytest.fixture()
def make_session(db: psycopg.Connection, users: dict[str, CurrentUser]):
    """Factory: create a committed Copilot session for a role, return its id (str)."""

    def _make(role: str = "analyst", title: str | None = None) -> str:
        sid = str(_uuid.uuid4())
        db.execute("INSERT INTO app.copilot_sessions (id, user_id, title) VALUES (%s, %s, %s)",
                   (sid, users[role].id, title))
        return sid

    return _make


@pytest.fixture(scope="module")
def ai_client(ai_env: str):
    """FastAPI TestClient bound to scic_test_ai (knowledge base already indexed with the fake embedder)."""
    from app.main import create_app

    with TestClient(create_app()) as client:
        yield client


@pytest.fixture(scope="module")
def ai_tokens(ai_client: TestClient) -> dict[str, str]:
    out: dict[str, str] = {}
    for username, password in _DEMO_PASSWORDS.items():
        r = ai_client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        out[username] = r.json()["access_token"]
    return out


@pytest.fixture()
def ai_auth(ai_tokens: dict[str, str]):
    return lambda username: {"Authorization": f"Bearer {ai_tokens[username]}"}
