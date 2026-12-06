"""Helpers to convert between SQLAlchemy URLs and plain libpq DSNs."""
from __future__ import annotations

from sqlalchemy.engine import make_url


def to_libpq_dsn(url: str) -> str:
    """`postgresql+psycopg://...` -> `postgresql://...` for psycopg.connect()."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def with_database(url: str, database: str) -> str:
    """Same server/credentials, different database name. Keeps the driver name."""
    return make_url(url).set(database=database).render_as_string(hide_password=False)


def database_name(url: str) -> str:
    name = make_url(url).database
    if not name:
        raise ValueError("Database URL has no database name")
    return name
