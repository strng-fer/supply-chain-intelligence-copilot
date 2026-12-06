"""Migration runner behaviour and PBKDF2 helpers."""
from __future__ import annotations

import psycopg
import pytest

from app.db.migrate import apply_migrations, discover
from app.db.passwords import hash_password, verify_password
from app.db.urls import to_libpq_dsn


@pytest.mark.db
def test_migrations_recorded_and_rerun_is_noop(test_db_admin_url):
    expected = [m.filename for m in discover()]
    assert expected[0].startswith("001_") and len(expected) >= 5
    with psycopg.connect(to_libpq_dsn(test_db_admin_url)) as conn:
        rows = [r[0] for r in conn.execute("SELECT filename FROM public.schema_migrations ORDER BY filename")]
    assert rows == expected
    assert apply_migrations(test_db_admin_url, verbose=False) == []


@pytest.mark.db
def test_expected_schemas_and_extension(test_db_admin_url):
    with psycopg.connect(to_libpq_dsn(test_db_admin_url)) as conn:
        schemas = {r[0] for r in conn.execute("SELECT nspname FROM pg_namespace")}
        assert {"ops", "analytics", "knowledge", "app", "audit"} <= schemas
        assert conn.execute("SELECT count(*) FROM pg_extension WHERE extname = 'vector'").fetchone()[0] == 1
        idx = {r[0] for r in conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE schemaname = 'knowledge' AND tablename = 'chunks'")}
        assert any("USING gin (tsv)" in i for i in idx)
        assert any("USING hnsw (embedding vector_cosine_ops)" in i for i in idx)


def test_password_hash_format_and_verify():
    h = hash_password("analyst-demo", iterations=1000)
    algo, iterations, salt_hex, hash_hex = h.split("$")
    assert algo == "pbkdf2_sha256" and iterations == "1000"
    assert len(bytes.fromhex(salt_hex)) == 16 and len(bytes.fromhex(hash_hex)) == 32
    assert verify_password("analyst-demo", h)
    assert not verify_password("wrong", h)
    assert hash_password("x", iterations=1000) != hash_password("x", iterations=1000)  # random salt


@pytest.mark.parametrize("bad", ["", "plain", "md5$1$00$00", "pbkdf2_sha256$x$00$00", "pbkdf2_sha256$0$00$00"])
def test_verify_rejects_malformed_hashes(bad):
    assert verify_password("anything", bad) is False
