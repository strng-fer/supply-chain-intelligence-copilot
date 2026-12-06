"""Logistics summary, shipment list and shipment detail."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, shipment_conditions, where
from app.analytics.kpis import shipment_kpis
from app.analytics.overview import daily_shipment_trend
from app.analytics.query import Pagination, fetch_all, fetch_one, paginate
from app.core.errors import not_found

SHIPMENT_STATUSES = ("PENDING", "IN_TRANSIT", "DELIVERED", "DELAYED", "CANCELLED")
SCAN_GAP_NOTE = "observed data gap, not a proven cause of delay"

SHIPMENT_SORTS = {
    "promised_delivery_date": "promised_delivery_date",
    "actual_delivery_date": "actual_delivery_date",
    "dispatch_date": "dispatch_date",
    "delay_days": "delay_days",
    "shipment_id": "shipment_id",
    "carrier_name": "carrier_name",
    "warehouse_id": "warehouse_id",
    "destination_region": "destination_region",
    "status": "status",
    "ordered_qty": "ordered_qty",
    "delivered_qty": "delivered_qty",
}
SHIPMENT_TIEBREAK = ("shipment_id",)

_SHIPMENT_COLUMNS = """
    sp.shipment_id, sp.sales_order_id, sp.customer_id, sp.warehouse_id, sp.warehouse_name, sp.region,
    sp.destination_city, sp.destination_region, sp.carrier_name, sp.transport_mode, sp.dispatch_date,
    sp.promised_delivery_date, sp.actual_delivery_date, sp.status, sp.delay_reason_code,
    sp.ordered_qty, sp.shipped_qty, sp.delivered_qty, sp.categories, sp.is_cancelled, sp.is_due,
    sp.is_on_time, sp.is_in_full, sp.is_otif, sp.is_late, sp.delay_days, sp.event_count, sp.has_scan_gap
"""


def _pct(num: int, den: int) -> float | None:
    return round(100.0 * num / den, 2) if den else None


def logistics_summary(session: Session, f: ResolvedFilters) -> dict[str, Any]:
    params = f.params()
    cond = shipment_conditions(f)
    by_status = fetch_all(
        session,
        f"""
        SELECT sp.status, count(*) AS count
        FROM analytics.v_shipment_performance sp {where(cond)}
        GROUP BY sp.status ORDER BY count DESC, sp.status
        """,
        params,
    )
    by_carrier = fetch_all(
        session,
        f"""
        SELECT sp.carrier_name,
               count(*) FILTER (WHERE sp.is_due)  AS due,
               count(*) FILTER (WHERE sp.is_late) AS late,
               count(*) FILTER (WHERE sp.is_due AND sp.is_on_time) AS on_time,
               count(*) FILTER (WHERE sp.actual_delivery_date IS NOT NULL AND sp.dispatch_date IS NOT NULL
                                AND NOT sp.is_cancelled) AS delivered_count,
               round(avg(sp.actual_delivery_date - sp.dispatch_date)
                     FILTER (WHERE sp.actual_delivery_date IS NOT NULL AND sp.dispatch_date IS NOT NULL
                             AND NOT sp.is_cancelled), 2) AS avg_lead_time_days
        FROM analytics.v_shipment_performance sp {where(cond)}
        GROUP BY sp.carrier_name ORDER BY sp.carrier_name
        """,
        params,
    )
    by_origin = fetch_all(
        session,
        f"""
        SELECT sp.warehouse_id, sp.warehouse_name, sp.region,
               count(*) FILTER (WHERE sp.is_due)  AS due,
               count(*) FILTER (WHERE sp.is_late) AS late,
               round(avg(sp.delay_days) FILTER (WHERE sp.is_late), 2) AS avg_delay_days
        FROM analytics.v_shipment_performance sp {where(cond)}
        GROUP BY sp.warehouse_id, sp.warehouse_name, sp.region ORDER BY sp.region, sp.warehouse_id
        """,
        params,
    )
    by_destination = fetch_all(
        session,
        f"""
        SELECT sp.destination_region,
               count(*) FILTER (WHERE sp.is_due)  AS due,
               count(*) FILTER (WHERE sp.is_late) AS late,
               round(avg(sp.delay_days) FILTER (WHERE sp.is_late), 2) AS avg_delay_days
        FROM analytics.v_shipment_performance sp {where(cond)}
        GROUP BY sp.destination_region ORDER BY sp.destination_region
        """,
        params,
    )
    for r in by_carrier:
        r["on_time_pct"] = _pct(r["on_time"], r["due"])
        r["delay_rate_pct"] = _pct(r["late"], r["due"])
    for r in [*by_origin, *by_destination]:
        r["delay_rate_pct"] = _pct(r["late"], r["due"])
    return {
        "kpis": shipment_kpis(session, f),
        "charts": {
            "by_status": by_status,
            "on_time_trend": daily_shipment_trend(session, f),
            "lead_time_by_carrier": by_carrier,
            "delay_by_origin_warehouse": by_origin,
            "delay_by_destination_region": by_destination,
        },
    }


def list_shipments(
    session: Session,
    f: ResolvedFilters,
    pagination: Pagination,
    *,
    status: str | None = None,
    carrier: str | None = None,
    late_only: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    cond = shipment_conditions(f)
    params = f.params()
    if status:
        cond.append("sp.status = :status")
        params["status"] = status
    if carrier:
        cond.append("sp.carrier_name = :carrier")
        params["carrier"] = carrier
    if late_only:
        cond.append("sp.is_late")
    base = f"SELECT {_SHIPMENT_COLUMNS} FROM analytics.v_shipment_performance sp {where(cond)}"
    return paginate(session, base, params, pagination, SHIPMENT_SORTS, SHIPMENT_TIEBREAK)


def carrier_exists(session: Session, carrier: str) -> bool:
    row = fetch_one(session, "SELECT 1 AS ok FROM ops.shipments WHERE carrier_name = :c LIMIT 1", {"c": carrier})
    return row is not None


def shipment_detail(session: Session, shipment_id: str) -> dict[str, Any]:
    params = {"shipment_id": shipment_id}
    header = fetch_one(
        session,
        f"SELECT {_SHIPMENT_COLUMNS} FROM analytics.v_shipment_performance sp WHERE sp.shipment_id = :shipment_id",
        params,
    )
    if header is None:
        raise not_found("Shipment not found", {"shipment_id": shipment_id})
    lines = fetch_all(
        session,
        """
        SELECT sl.shipment_line_id, sl.order_line_id, sl.sku_id, p.sku_name, p.category, p.uom,
               sl.ordered_qty, sl.shipped_qty, sl.delivered_qty,
               (sl.ordered_qty - sl.delivered_qty) AS short_qty
        FROM ops.shipment_lines sl
        JOIN ops.products p ON p.sku_id = sl.sku_id
        WHERE sl.shipment_id = :shipment_id
        ORDER BY sl.shipment_line_id
        """,
        params,
    )
    events = fetch_all(
        session,
        """
        SELECT e.event_id, e.event_type, e.event_timestamp, e.event_location, e.event_note
        FROM ops.shipment_events e
        WHERE e.shipment_id = :shipment_id
        ORDER BY e.event_timestamp, e.event_id
        """,
        params,
    )
    reference = fetch_one(
        session,
        """
        SELECT so.sales_order_id, so.order_date, so.requested_delivery_date, so.order_status, so.channel,
               c.customer_id, c.customer_name, c.customer_type, c.city AS customer_city,
               c.region AS customer_region, c.service_tier
        FROM ops.sales_orders so
        JOIN ops.customers c ON c.customer_id = so.customer_id
        WHERE so.sales_order_id = :sales_order_id
        """,
        {"sales_order_id": header["sales_order_id"]},
    )
    types = {e["event_type"] for e in events}
    missing: list[str] = []
    if header["status"] in ("IN_TRANSIT", "DELAYED", "DELIVERED") and "DISPATCHED" not in types:
        missing.append("DISPATCHED")
    if header["status"] == "DELIVERED" and "OUT_FOR_DELIVERY" not in types:
        missing.append("OUT_FOR_DELIVERY")
    return {
        "shipment": header,
        "lines": lines,
        "events": events,
        "scan_gap": {
            "has_scan_gap": bool(header["has_scan_gap"]),
            "missing_events": missing,
            "note": SCAN_GAP_NOTE,
        },
        "order_reference": reference,
    }
