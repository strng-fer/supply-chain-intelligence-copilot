"""Overview page data: KPIs, daily trends, exceptions and breakdowns (analytics views only)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, inventory_conditions, shipment_conditions, where
from app.analytics.kpis import overview_kpis
from app.analytics.query import fetch_all


def build_meta(f: ResolvedFilters | None, *, as_of=None, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """`meta` block carried by every analytics response (CONTRACTS §5)."""
    as_of_value = as_of if as_of is not None else (f.as_of_date if f else None)
    return {
        "as_of_date": as_of_value.isoformat() if as_of_value else None,
        "filters": filters if filters is not None else (f.as_dict() if f else {}),
        "synthetic": True,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def daily_shipment_trend(session: Session, f: ResolvedFilters) -> list[dict[str, Any]]:
    """One row per day in [date_from, date_to] (zero-filled), from v_shipment_performance."""
    join_on = " AND ".join(["sp.promised_delivery_date = d.day", *shipment_conditions(f, dates=False)])
    rows = fetch_all(
        session,
        f"""
        WITH days AS (
            SELECT g::date AS day
            FROM generate_series(CAST(:date_from AS date), CAST(:date_to AS date), interval '1 day') AS g
        )
        SELECT
            d.day,
            count(sp.shipment_id) FILTER (WHERE sp.is_due)  AS due,
            count(sp.shipment_id) FILTER (WHERE sp.is_otif) AS otif,
            count(sp.shipment_id) FILTER (WHERE sp.is_late) AS late
        FROM days d
        LEFT JOIN analytics.v_shipment_performance sp ON {join_on}
        GROUP BY d.day
        ORDER BY d.day
        """,
        f.params(),
    )
    for r in rows:
        due = r["due"]
        r["otif_pct"] = round(100.0 * r["otif"] / due, 2) if due else None
        r["delay_rate_pct"] = round(100.0 * r["late"] / due, 2) if due else None
    return rows


def top_stockout(session: Session, f: ResolvedFilters, limit: int = 5) -> list[dict[str, Any]]:
    return fetch_all(
        session,
        f"""
        SELECT r.warehouse_id, r.warehouse_name, r.region, r.sku_id, r.sku_name, r.category, r.uom,
               r.available_units, r.safety_stock_units, r.forecast_7d, r.confirmed_inbound_7d,
               r.projected_available_7d, r.shortfall_vs_safety, r.stock_cover_days, r.risk_status
        FROM analytics.v_inventory_risk_7d r
        {where(["r.risk_status IN ('AT_RISK', 'CRITICAL')", *inventory_conditions(f)])}
        ORDER BY r.shortfall_vs_safety ASC, r.warehouse_id, r.sku_id
        LIMIT :_limit
        """,
        {**f.params(), "_limit": limit},
    )


def top_delayed(session: Session, f: ResolvedFilters, limit: int = 5) -> list[dict[str, Any]]:
    return fetch_all(
        session,
        f"""
        SELECT sp.shipment_id, sp.sales_order_id, sp.warehouse_id, sp.warehouse_name, sp.region,
               sp.destination_city, sp.destination_region, sp.carrier_name, sp.promised_delivery_date,
               sp.actual_delivery_date, sp.status, sp.delay_reason_code, sp.delay_days, sp.has_scan_gap
        FROM analytics.v_shipment_performance sp
        {where(["sp.is_late", *shipment_conditions(f)])}
        ORDER BY sp.delay_days DESC, sp.promised_delivery_date ASC, sp.shipment_id
        LIMIT :_limit
        """,
        {**f.params(), "_limit": limit},
    )


def by_warehouse(session: Session, f: ResolvedFilters) -> list[dict[str, Any]]:
    wh_conditions = []
    if f.region:
        wh_conditions.append("w.region = :region")
    if f.warehouse_id:
        wh_conditions.append("w.warehouse_id = :warehouse_id")
    rows = fetch_all(
        session,
        f"""
        WITH s AS (
            SELECT sp.warehouse_id,
                   count(*) FILTER (WHERE sp.is_due)  AS due,
                   count(*) FILTER (WHERE sp.is_otif) AS otif,
                   count(*) FILTER (WHERE sp.is_late) AS late
            FROM analytics.v_shipment_performance sp
            {where(shipment_conditions(f))}
            GROUP BY sp.warehouse_id
        ),
        i AS (
            SELECT r.warehouse_id,
                   count(*) FILTER (WHERE r.risk_status IN ('AT_RISK', 'CRITICAL')) AS at_risk_count,
                   coalesce(sum(r.inventory_value_idr), 0)                         AS inventory_value_idr
            FROM analytics.v_inventory_risk_7d r
            {where(inventory_conditions(f))}
            GROUP BY r.warehouse_id
        )
        SELECT w.warehouse_id, w.warehouse_name AS name, w.region,
               coalesce(s.due, 0) AS due, coalesce(s.otif, 0) AS otif, coalesce(s.late, 0) AS late,
               coalesce(i.at_risk_count, 0) AS at_risk_count,
               coalesce(i.inventory_value_idr, 0) AS inventory_value_idr
        FROM ops.warehouses w
        LEFT JOIN s ON s.warehouse_id = w.warehouse_id
        LEFT JOIN i ON i.warehouse_id = w.warehouse_id
        {where(wh_conditions)}
        ORDER BY w.region, w.warehouse_id
        """,
        f.params(),
    )
    for r in rows:
        due = r["due"]
        r["otif_pct"] = round(100.0 * r["otif"] / due, 2) if due else None
        r["delay_rate_pct"] = round(100.0 * r["late"] / due, 2) if due else None
    return rows


def category_mix(session: Session, f: ResolvedFilters) -> list[dict[str, Any]]:
    return fetch_all(
        session,
        f"""
        SELECT r.category,
               count(*)                                                        AS sku_locations,
               coalesce(sum(r.inventory_value_idr), 0)                         AS inventory_value_idr,
               count(*) FILTER (WHERE r.risk_status IN ('AT_RISK', 'CRITICAL')) AS at_risk_count
        FROM analytics.v_inventory_risk_7d r
        {where(inventory_conditions(f))}
        GROUP BY r.category
        ORDER BY inventory_value_idr DESC, r.category
        """,
        f.params(),
    )


def overview(session: Session, f: ResolvedFilters) -> dict[str, Any]:
    trend = daily_shipment_trend(session, f)
    return {
        "meta": build_meta(f),
        "kpis": overview_kpis(session, f),
        "otif_trend": trend,
        "delay_trend": trend,
        "top_stockout": top_stockout(session, f),
        "top_delayed": top_delayed(session, f),
        "by_warehouse": by_warehouse(session, f),
        "category_mix": category_mix(session, f),
    }
