"""Shared filter semantics (CONTRACTS §4), used by every page, KPI, report and Copilot.

``resolve_filters`` validates raw values and fills defaults (AS_OF-29..AS_OF).
The ``*_conditions`` helpers return SQL predicate strings that reference only
fixed bind parameter names (:date_from, :date_to, :region, :warehouse_id,
:category); values always travel as bind parameters.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.query import fetch_one, scalar
from app.core.errors import ApiError, INTERNAL_ERROR, validation_error

DEFAULT_WINDOW_DAYS = 30
MAX_SPAN_DAYS = 120


@dataclass(frozen=True)
class ResolvedFilters:
    date_from: date
    date_to: date
    region: str | None
    warehouse_id: str | None
    category: str | None
    as_of_date: date

    @property
    def span_days(self) -> int:
        return (self.date_to - self.date_from).days + 1

    def as_dict(self) -> dict[str, Any]:
        """Echoed in `meta.filters` and stored with reports."""
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "region": self.region,
            "warehouse_id": self.warehouse_id,
            "category": self.category,
        }

    def params(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from,
            "date_to": self.date_to,
            "region": self.region,
            "warehouse_id": self.warehouse_id,
            "category": self.category,
        }

    def with_period(self, date_from: date, date_to: date) -> "ResolvedFilters":
        return replace(self, date_from=date_from, date_to=date_to)


def as_of_date(session: Session) -> date:
    value = scalar(session, "SELECT analytics.as_of_date()")
    if value is None:
        raise ApiError(500, INTERNAL_ERROR, "Dataset not loaded (as_of_date missing). Run python -m app.db.seed.")
    return value


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def resolve_filters(
    session: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    region: str | None = None,
    warehouse_id: str | None = None,
    category: str | None = None,
    default_days: int = DEFAULT_WINDOW_DAYS,
) -> ResolvedFilters:
    """Validate + default. Raises 422 VALIDATION_ERROR on any violation.

    Defaults: date_to = AS_OF; date_from = date_to - (default_days - 1).
    """
    as_of = as_of_date(session)
    region, warehouse_id, category = map(_blank_to_none, (region, warehouse_id, category))

    if date_to is None:
        date_to = as_of if date_from is None or date_from <= as_of else date_from
    if date_from is None:
        date_from = date_to - timedelta(days=default_days - 1)

    problems: list[dict[str, Any]] = []
    if date_from > date_to:
        problems.append({"field": "date_from", "msg": "date_from must be on or before date_to"})
    elif (date_to - date_from).days + 1 > MAX_SPAN_DAYS:
        problems.append({"field": "date_to", "msg": f"date range may span at most {MAX_SPAN_DAYS} days"})

    if region is not None or warehouse_id is not None or category is not None:
        found = fetch_one(
            session,
            """
            SELECT
                EXISTS (SELECT 1 FROM ops.warehouses WHERE region = :region)            AS region_ok,
                EXISTS (SELECT 1 FROM ops.warehouses WHERE warehouse_id = :warehouse_id) AS warehouse_ok,
                EXISTS (SELECT 1 FROM ops.products WHERE category = :category)           AS category_ok
            """,
            {"region": region, "warehouse_id": warehouse_id, "category": category},
        ) or {}
        if region is not None and not found.get("region_ok"):
            problems.append({"field": "region", "msg": "unknown region"})
        if warehouse_id is not None and not found.get("warehouse_ok"):
            problems.append({"field": "warehouse_id", "msg": "unknown warehouse_id"})
        if category is not None and not found.get("category_ok"):
            problems.append({"field": "category", "msg": "unknown category"})

    if problems:
        raise validation_error("Invalid filters", problems)
    return ResolvedFilters(date_from, date_to, region, warehouse_id, category, as_of)


# ---------------------------------------------------------------- predicates

def where(conditions: list[str]) -> str:
    return ("WHERE " + " AND ".join(conditions)) if conditions else ""


def shipment_conditions(f: ResolvedFilters, alias: str = "sp", *, dates: bool = True) -> list[str]:
    """v_shipment_performance: promised date window, origin region/warehouse, any line in category."""
    c: list[str] = []
    if dates:
        c.append(f"{alias}.promised_delivery_date BETWEEN :date_from AND :date_to")
    if f.region:
        c.append(f"{alias}.region = :region")
    if f.warehouse_id:
        c.append(f"{alias}.warehouse_id = :warehouse_id")
    if f.category:
        c.append(f"CAST(:category AS text) = ANY({alias}.categories)")
    return c


def po_line_conditions(f: ResolvedFilters, alias: str = "l", *, dates: bool = True) -> list[str]:
    """v_po_line_performance / v_po_open_risk: promised receipt window, destination warehouse, line category."""
    c: list[str] = []
    if dates:
        c.append(f"{alias}.promised_receipt_date BETWEEN :date_from AND :date_to")
    if f.region:
        c.append(f"{alias}.region = :region")
    if f.warehouse_id:
        c.append(f"{alias}.warehouse_id = :warehouse_id")
    if f.category:
        c.append(f"{alias}.category = :category")
    return c


def inventory_conditions(f: ResolvedFilters, alias: str = "r") -> list[str]:
    """v_inventory_latest / v_inventory_risk_7d: always at AS_OF (no date window)."""
    c: list[str] = []
    if f.region:
        c.append(f"{alias}.region = :region")
    if f.warehouse_id:
        c.append(f"{alias}.warehouse_id = :warehouse_id")
    if f.category:
        c.append(f"{alias}.category = :category")
    return c
