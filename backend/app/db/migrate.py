"""Apply ordered plain-SQL migrations from backend/sql/migrations.

Usage (from backend/):
    python -m app.db.migrate [--database-url URL]

Connects with the admin URL (DATABASE_ADMIN_URL). Each file runs in its own
transaction together with its row in public.schema_migrations, so a failed
file leaves no partial state. Already-applied files are skipped; a changed
checksum on an applied file is an error. Role passwords for scic_app and
scic_reader are (re)set from SCIC_APP_PASSWORD / SCIC_READER_PASSWORD on
every run (dev default: change-me).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from app.core.config import get_settings
from app.db.urls import to_libpq_dsn

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "sql" / "migrations"
FILENAME_RE = re.compile(r"^\d{3}_[a-z0-9_]+\.sql$")
DEFAULT_ROLE_PASSWORD = "change-me"


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    filename: str
    path: Path
    checksum: str

    @property
    def sql_text(self) -> str:
        return self.path.read_text(encoding="utf-8")


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    files = sorted(p for p in directory.glob("*.sql"))
    bad = [p.name for p in files if not FILENAME_RE.match(p.name)]
    if bad:
        raise MigrationError(f"Migration filenames must match NNN_name.sql: {bad}")
    prefixes = [p.name[:3] for p in files]
    if len(prefixes) != len(set(prefixes)):
        raise MigrationError(f"Duplicate migration number in {directory}")
    return [
        Migration(p.name, p, hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
        for p in files
    ]


def _ensure_tracking_table(conn: psycopg.Connection) -> None:
    with conn.transaction():
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS public.schema_migrations (
                filename   text PRIMARY KEY,
                checksum   text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )


def _set_role_passwords(conn: psycopg.Connection) -> None:
    passwords = {
        "scic_app": os.environ.get("SCIC_APP_PASSWORD", DEFAULT_ROLE_PASSWORD),
        "scic_reader": os.environ.get("SCIC_READER_PASSWORD", DEFAULT_ROLE_PASSWORD),
    }
    with conn.transaction():
        for role, password in passwords.items():
            conn.execute(
                sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password))
            )


def apply_migrations(database_url: str, *, verbose: bool = True) -> list[str]:
    """Apply pending migrations. Returns the filenames applied in this run."""
    migrations = discover()
    applied_now: list[str] = []
    with psycopg.connect(to_libpq_dsn(database_url), autocommit=True, connect_timeout=10) as conn:
        _ensure_tracking_table(conn)
        rows = conn.execute("SELECT filename, checksum FROM public.schema_migrations").fetchall()
        applied = {name: checksum for name, checksum in rows}

        for m in migrations:
            if m.filename in applied:
                if applied[m.filename] != m.checksum:
                    raise MigrationError(
                        f"{m.filename} was already applied with a different checksum. "
                        "Applied migrations are immutable; add a new NNN_*.sql file instead."
                    )
                continue
            try:
                with conn.transaction():
                    conn.execute(m.sql_text)
                    conn.execute(
                        "INSERT INTO public.schema_migrations (filename, checksum) VALUES (%s, %s)",
                        (m.filename, m.checksum),
                    )
            except psycopg.Error as exc:
                raise MigrationError(f"{m.filename} failed: {exc}") from exc
            applied_now.append(m.filename)
            if verbose:
                print(f"applied  {m.filename}")

        _set_role_passwords(conn)
    if verbose and not applied_now:
        print("up to date")
    return applied_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply SQL migrations (admin role).")
    parser.add_argument("--database-url", default=None, help="Defaults to DATABASE_ADMIN_URL")
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_admin_url
    try:
        apply_migrations(url)
    except (MigrationError, psycopg.OperationalError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
