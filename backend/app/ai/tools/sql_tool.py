"""Validated, read-only Text-to-SQL execution (ACCEPTANCE SQL-001..008).

Order: role check (ANALYST+) -> ``guard_sql`` -> bound-parameter check ->
execute on the ``scic_reader`` connection inside ``SET TRANSACTION READ ONLY``
with a transaction-local ``statement_timeout`` -> JSON-safe rows, truncation
disclosure. Every call writes one ``audit.events`` row (``event_type=ai.sql``)
with hash/decision/reason/row_count/duration/filters; never raw rows or values.
"""
from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.ai.evidence import EVIDENCE_ROW_CAP, AnalyticsEvidence, SqlFailure
from app.ai.tools.sql_guard import guard_sql
from app.audit import record_event_now
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import CurrentUser, Role
from app.db.session import get_reader_connection

log = get_logger("ai.sql")

_SCALARS = (str, int, float, bool, date, datetime, Decimal, type(None))


def json_safe(value: Any) -> Any:
    """Decimal -> int/float, date/datetime/time -> ISO string, UUID -> str, lists recursively."""
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (datetime, date, dtime)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    return str(value)


def _audit(*, user: CurrentUser | None, decision: str, status: str, reason_code: str | None, sql_hash: str | None,
           query_id: str, evidence_id: str, filters: Mapping[str, Any] | None, row_count: int | None = None,
           truncated: bool | None = None, duration_ms: int = 0, param_names: list[str] | None = None) -> None:
    record_event_now(
        event_type="ai.sql",
        user=user,
        resource="analytics",
        action="text_to_sql",
        status=status,
        details={
            "decision": decision,  # executed | rejected | forbidden | timeout | error
            "reason_code": reason_code,
            "sql_hash": sql_hash,
            "query_id": query_id,
            "evidence_id": evidence_id,
            "row_count": row_count,
            "truncated": truncated,
            "duration_ms": duration_ms,
            "filters": dict(filters or {}),
            "param_names": param_names or [],
        },
    )


def _validate_params(names: tuple[str, ...], params: Mapping[str, Any] | None) -> dict[str, Any] | str:
    given = dict(params or {})
    missing = [n for n in names if n not in given]
    if missing:
        return f"Missing bind parameter(s): {', '.join(missing)}"
    bound: dict[str, Any] = {}
    for n in names:
        v = given[n]
        if isinstance(v, (list, tuple)):
            if not all(isinstance(x, _SCALARS) for x in v):
                return f"Parameter {n} must be a scalar or a list of scalars"
            v = list(v)
        elif not isinstance(v, _SCALARS):
            return f"Parameter {n} must be a scalar or a list of scalars"
        bound[n] = v
    return bound


@contextmanager
def _reader_connection():
    """``get_reader_connection`` (always rolled back) as a context manager."""
    gen = get_reader_connection()
    conn = next(gen)
    try:
        yield conn
    finally:
        gen.close()


def _unique_columns(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    return out


def _fail(code: str, message: str, *, query_id: str, evidence_id: str, sql_hash: str | None,
          duration_ms: int = 0, executed: bool = False) -> SqlFailure:
    return SqlFailure(reason_code=code, message=message, query_id=query_id, evidence_id=evidence_id,
                      sql_hash=sql_hash, duration_ms=duration_ms, executed=executed)


def run_sql(sql: str, params: Mapping[str, Any] | None, *, user: CurrentUser, filters_dict: Mapping[str, Any],
            title: str, query_id: str, evidence_id: str, max_rows: int | None = None,
            statement_timeout_ms: int | None = None) -> AnalyticsEvidence | SqlFailure:
    """Validate and execute one LLM-generated SELECT on the read-only role.

    ``params``: values for the ``:name`` placeholders (only referenced names are bound).
    ``max_rows`` / ``statement_timeout_ms`` default to settings and can only be lowered.
    Returns ``AnalyticsEvidence`` or ``SqlFailure`` (never raises for bad SQL/DB errors).
    """
    settings = get_settings()
    limit_rows = min(int(max_rows or settings.sql_max_rows), int(settings.sql_max_rows))
    timeout_ms = int(settings.sql_statement_timeout_ms)
    if statement_timeout_ms is not None:
        timeout_ms = max(1, min(int(statement_timeout_ms), timeout_ms))
    common = {"query_id": query_id, "evidence_id": evidence_id}

    if user is None or not user.has_role(Role.ANALYST):  # SQL-008: nothing reaches the database
        _audit(user=user, decision="forbidden", status="denied", reason_code="forbidden", sql_hash=None,
               filters=filters_dict, **common)
        return _fail("forbidden", "Role is not allowed to run analytics queries", sql_hash=None, **common)

    guard = guard_sql(sql, max_rows=limit_rows)
    if not guard.ok:
        _audit(user=user, decision="rejected", status="rejected", reason_code=guard.reason_code,
               sql_hash=guard.sql_hash, filters=filters_dict, **common)
        return _fail(guard.reason_code or "parse_error", f"Query rejected: {guard.message}",
                     sql_hash=guard.sql_hash, **common)

    bound = _validate_params(guard.param_names, params)
    if isinstance(bound, str):
        _audit(user=user, decision="rejected", status="rejected", reason_code="invalid_params",
               sql_hash=guard.sql_hash, filters=filters_dict, param_names=list(guard.param_names), **common)
        return _fail("invalid_params", bound, sql_hash=guard.sql_hash, **common)

    return _execute(guard, bound, user=user, filters_dict=filters_dict, title=title, limit_rows=limit_rows,
                    timeout_ms=timeout_ms, **common)


def _execute(guard, bound: dict[str, Any], *, user: CurrentUser, filters_dict: Mapping[str, Any], title: str,
             limit_rows: int, timeout_ms: int, query_id: str, evidence_id: str) -> AnalyticsEvidence | SqlFailure:
    common = {"query_id": query_id, "evidence_id": evidence_id}
    names = list(guard.param_names)
    started = time.perf_counter()
    try:
        with _reader_connection() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.execute(text("SELECT set_config('statement_timeout', :v, true)"), {"v": str(timeout_ms)})
            raw = conn.connection.driver_connection
            with raw.cursor() as cur:
                if names:
                    cur.execute(guard.driver_sql, bound)
                else:  # no placeholders: psycopg does no %-processing, so use the unescaped text
                    cur.execute(guard.normalized_sql)
                columns = _unique_columns([d.name for d in (cur.description or [])])
                fetched = cur.fetchmany(guard.truncation_limit)
    except (psycopg.errors.QueryCanceled, DBAPIError, psycopg.Error) as exc:
        duration = int((time.perf_counter() - started) * 1000)
        orig = getattr(exc, "orig", exc)
        if isinstance(orig, psycopg.errors.QueryCanceled):
            _audit(user=user, decision="timeout", status="error", reason_code="query_timeout",
                   sql_hash=guard.sql_hash, filters=filters_dict, duration_ms=duration, param_names=names, **common)
            return _fail("query_timeout", f"Query exceeded the {timeout_ms} ms time limit", sql_hash=guard.sql_hash,
                         duration_ms=duration, executed=True, **common)
        sqlstate = getattr(orig, "sqlstate", None)
        log.warning("ai sql execution failed", extra={"sqlstate": sqlstate, "sql_hash": guard.sql_hash})
        _audit(user=user, decision="error", status="error", reason_code="execution_error", sql_hash=guard.sql_hash,
               filters=filters_dict, duration_ms=duration, param_names=names, **common)
        return _fail("execution_error", f"Query failed during execution (SQLSTATE {sqlstate or 'unknown'})",
                     sql_hash=guard.sql_hash, duration_ms=duration, executed=True, **common)

    duration = int((time.perf_counter() - started) * 1000)
    truncated = len(fetched) > limit_rows
    rows = [dict(zip(columns, (json_safe(v) for v in r))) for r in fetched[:limit_rows]]
    _audit(user=user, decision="executed", status="success", reason_code=None, sql_hash=guard.sql_hash,
           filters=filters_dict, row_count=len(rows), truncated=truncated, duration_ms=duration,
           param_names=names, **common)
    return AnalyticsEvidence(
        evidence_id=evidence_id, query_id=query_id, title=title, sql=guard.normalized_sql or "",
        params=json_safe(bound), filters=json_safe(dict(filters_dict or {})), row_count=len(rows),
        truncated=truncated, duration_ms=duration, columns=columns, rows=rows[:EVIDENCE_ROW_CAP],
    )


__all__ = ["json_safe", "run_sql"]
