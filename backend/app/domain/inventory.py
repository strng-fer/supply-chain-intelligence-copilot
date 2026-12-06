"""Inventory risk list and SKU-location detail."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, inventory_conditions, where
from app.analytics.kpis import inventory_kpis
from app.analytics.query import Pagination, fetch_all, fetch_one, like_pattern, paginate
from app.core.errors import not_found

RISK_STATUSES = ("CRITICAL", "AT_RISK", "OK")

RISK_SORTS = {
    "risk": ("CASE risk_status WHEN 'CRITICAL' THEN 0 WHEN 'AT_RISK' THEN 1 ELSE 2 END", "shortfall_vs_safety"),
    "shortfall_vs_safety": "shortfall_vs_safety",
    "projected_available_7d": "projected_available_7d",
    "stock_cover_days": "stock_cover_days",
    "available_units": "available_units",
    "on_hand_units": "on_hand_units",
    "inventory_value_idr": "inventory_value_idr",
    "forecast_7d": "forecast_7d",
    "sku_id": "sku_id",
    "sku_name": "sku_name",
    "category": "category",
    "warehouse_id": "warehouse_id",
}
RISK_TIEBREAK = ("warehouse_id", "sku_id")

_RISK_COLUMNS = """
    r.warehouse_id, r.warehouse_name, r.region, r.sku_id, r.sku_name, r.category, r.uom, r.snapshot_date,
    r.on_hand_units, r.reserved_units, r.available_units, r.safety_stock_units, r.unit_cost_idr,
    r.inventory_value_idr, r.confirmed_inbound_7d, r.forecast_7d, r.avg_daily_forecast, r.stock_cover_days,
    r.projected_available_7d, r.shortfall_vs_safety, r.risk_status
"""


def list_risks(
    session: Session,
    f: ResolvedFilters,
    pagination: Pagination,
    *,
    risk_status: str | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    conditions = inventory_conditions(f)
    params = f.params()
    if risk_status:
        conditions.append("r.risk_status = :risk_status")
        params["risk_status"] = risk_status
    if q:
        conditions.append("(r.sku_id ILIKE :q ESCAPE '\\' OR r.sku_name ILIKE :q ESCAPE '\\')")
        params["q"] = like_pattern(q)
    base = f"SELECT {_RISK_COLUMNS} FROM analytics.v_inventory_risk_7d r {where(conditions)}"
    items, total = paginate(session, base, params, pagination, RISK_SORTS, RISK_TIEBREAK)
    return {"summary": inventory_kpis(session, f), "items": items, "total": total}


def sku_location_detail(session: Session, warehouse_id: str, sku_id: str, as_of) -> dict[str, Any]:
    params = {"warehouse_id": warehouse_id, "sku_id": sku_id}
    risk = fetch_one(
        session,
        f"SELECT {_RISK_COLUMNS} FROM analytics.v_inventory_risk_7d r "
        "WHERE r.warehouse_id = :warehouse_id AND r.sku_id = :sku_id",
        params,
    )
    if risk is None:
        raise not_found("No inventory position for this warehouse/SKU", {"warehouse_id": warehouse_id, "sku_id": sku_id})

    window = {**params, "hist_from": as_of - timedelta(days=29), "as_of": as_of,
              "fc_from": as_of + timedelta(days=1), "fc_to": as_of + timedelta(days=14),
              "in_to": as_of + timedelta(days=7)}
    history = fetch_all(
        session,
        """
        SELECT i.snapshot_date, i.on_hand_units, i.reserved_units, i.available_units, i.inbound_open_units
        FROM ops.inventory_snapshots i
        WHERE i.warehouse_id = :warehouse_id AND i.sku_id = :sku_id
          AND i.snapshot_date BETWEEN :hist_from AND :as_of
        ORDER BY i.snapshot_date
        """,
        window,
    )
    forecast = fetch_all(
        session,
        """
        SELECT f.forecast_date, f.forecast_qty, f.forecast_method
        FROM ops.demand_forecasts f
        WHERE f.warehouse_id = :warehouse_id AND f.sku_id = :sku_id
          AND f.forecast_date BETWEEN :fc_from AND :fc_to
        ORDER BY f.forecast_date
        """,
        window,
    )
    inbound = fetch_all(
        session,
        """
        SELECT o.po_id, o.po_line_id, o.supplier_id, o.supplier_name, o.ordered_qty, o.received_qty,
               o.outstanding_qty, o.promised_receipt_date, o.line_status, o.po_status, o.is_overdue,
               (o.line_status IN ('OPEN', 'IN_TRANSIT', 'PARTIAL')
                AND o.promised_receipt_date > :as_of AND o.promised_receipt_date <= :in_to) AS counts_as_confirmed_7d
        FROM analytics.v_po_open_risk o
        WHERE o.warehouse_id = :warehouse_id AND o.sku_id = :sku_id
        ORDER BY o.promised_receipt_date, o.po_line_id
        """,
        window,
    )
    return {
        "position": risk,
        "safety_stock_units": risk["safety_stock_units"],
        "history": history,
        "forecast": forecast,
        "open_inbound": inbound,
    }
