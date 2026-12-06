"""SQLAlchemy engines and session helpers.

- ``get_app_engine()``: runtime role ``scic_app`` (DATABASE_URL).
- ``get_reader_engine()``: AI Text-to-SQL role ``scic_reader`` (DATABASE_READONLY_URL).
  The role itself enforces read-only transactions and a 5 s statement timeout.
"""
from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_app_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)


@lru_cache
def get_reader_engine() -> Engine:
    return create_engine(get_settings().database_readonly_url, pool_pre_ping=True, pool_size=2, max_overflow=2)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_app_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one app-role session per request, rolled back on error."""
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_reader_connection() -> Iterator[Connection]:
    """FastAPI dependency: read-only connection for AI SQL; always rolled back."""
    with get_reader_engine().connect() as conn:
        try:
            yield conn
        finally:
            conn.rollback()


def dispose_engines() -> None:
    for factory in (get_app_engine, get_reader_engine):
        if factory.cache_info().currsize:
            factory().dispose()
    get_app_engine.cache_clear()
    get_reader_engine.cache_clear()
    _session_factory.cache_clear()
