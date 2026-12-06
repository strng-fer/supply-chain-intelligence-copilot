"""Small SQL helpers: parameterised execution, JSON-friendly rows, safe paging.

All values are bound with SQLAlchemy ``text()`` parameters. ORDER BY uses only
expressions from per-endpoint allowlist maps, never client strings.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50


def to_py(value: Any) -> Any:
    """Decimal -> int/float so JSON never carries numeric strings."""
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [to_py(v) for v in value]
    return value


def fetch_all(session: Session, sql: str, params: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    rows = session.execute(text(sql), dict(params or {})).mappings().all()
    return [{k: to_py(v) for k, v in r.items()} for r in rows]


def fetch_one(session: Session, sql: str, params: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    row = session.execute(text(sql), dict(params or {})).mappings().first()
    return None if row is None else {k: to_py(v) for k, v in row.items()}


def scalar(session: Session, sql: str, params: Mapping[str, Any] | None = None) -> Any:
    return to_py(session.execute(text(sql), dict(params or {})).scalar())


@dataclass(frozen=True)
class Pagination:
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE
    sort: str | None = None
    order: str = "asc"

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


# Allowlist map value: one SQL expression or a tuple of expressions (compound sort).
SortMap = Mapping[str, str | Sequence[str]]


def order_by_sql(sorts: SortMap, pagination: Pagination, tiebreak: Sequence[str]) -> str:
    if pagination.sort not in sorts:  # defensive: dependency already validated
        raise ValueError(f"sort {pagination.sort!r} not in allowlist")
    direction = "DESC" if pagination.order == "desc" else "ASC"
    exprs = sorts[pagination.sort]
    exprs = (exprs,) if isinstance(exprs, str) else tuple(exprs)
    parts = [f"{e} {direction} NULLS LAST" for e in exprs]
    parts += [f"{t} ASC" for t in tiebreak]
    return "ORDER BY " + ", ".join(parts)


def paginate(
    session: Session,
    base_sql: str,
    params: Mapping[str, Any],
    pagination: Pagination,
    sorts: SortMap,
    tiebreak: Sequence[str],
) -> tuple[list[dict[str, Any]], int]:
    """Run ``base_sql`` (a SELECT) as a subquery: total count + one ordered page."""
    total = int(scalar(session, f"SELECT count(*) FROM ({base_sql}) AS q", params) or 0)
    page_params = {**params, "_limit": pagination.page_size, "_offset": pagination.offset}
    sql = f"SELECT * FROM ({base_sql}) AS q {order_by_sql(sorts, pagination, tiebreak)} LIMIT :_limit OFFSET :_offset"
    return fetch_all(session, sql, page_params), total


def like_pattern(term: str) -> str:
    """Escape LIKE wildcards in user input (used with ESCAPE '\\')."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
