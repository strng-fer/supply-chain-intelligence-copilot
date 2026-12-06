"""Deterministic KPI services (CONTRACTS §4/§5). Single source for API, reports and Copilot tools.

Every function reads only ``analytics.*`` views and returns KPI value objects:
``{key, label, value, unit, numerator, denominator, status, definition}``.
A zero denominator (or empty population) gives ``value=None, status="na"``.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import (
    ResolvedFilters,
    inventory_conditions,
    po_line_conditions,
    shipment_conditions,
    where,
)
from app.analytics.query import fetch_one

KPI_DEFINITIONS: dict[str, tuple[str, str, str]] = {
    # key: (label, unit, definition)
    "otif": ("OTIF", "%", "count(is_otif) / count(is_due); shipments by promised_delivery_date in range"),
    "fill_rate": ("Fill Rate", "%", "sum(delivered_qty) / sum(ordered_qty); non-cancelled shipments, promised date in range"),
    "delay_rate": ("Delay Rate", "%", "count(is_late) / count(is_due)"),
    "delayed_shipments": ("Delayed Shipments", "count", "count(is_late); denominator = due shipments"),
    "due_shipments": ("Shipments Due", "count", "count(is_due): delivered, or undelivered past promised date"),
    "delivered_shipments": ("Delivered", "count", "non-cancelled shipments with status DELIVERED; denominator = non-cancelled shipments"),
    "in_transit_shipments": ("In Transit", "count", "non-cancelled shipments with status IN_TRANSIT or DELAYED; denominator = non-cancelled shipments"),
    "supplier_otd": ("Supplier OTD", "%", "on-time eligible PO lines / eligible PO lines; promised_receipt_date in range"),
    "supplier_in_full": ("Supplier In-Full", "%", "in-full eligible PO lines / eligible PO lines"),
    "inventory_value_idr": ("Inventory Value", "IDR", "sum(on_hand × unit_cost) at latest snapshot <= AS_OF; denominator = SKU-locations"),
    "stockout_risk_count": ("Stockout Risk", "count", "SKU-locations AT_RISK or CRITICAL in 7-day projection at AS_OF; denominator = SKU-locations"),
    "critical_count": ("Critical Stockout", "count", "SKU-locations with projected 7-day availability < 0"),
    "on_hand_units": ("On Hand", "count", "sum(on_hand_units) at latest snapshot"),
    "reserved_units": ("Reserved", "count", "sum(reserved_units) at latest snapshot"),
    "available_units": ("Available", "count", "sum(available_units) at latest snapshot"),
    "inbound_7d_units": ("Inbound 7d", "count", "confirmed PO inbound with promised receipt in (AS_OF, AS_OF+7]"),
    "open_pos": ("Open PO", "count", "distinct POs (status APPROVED/IN_TRANSIT/PARTIALLY_RECEIVED/OVERDUE) with lines in range"),
    "overdue_pos": ("Overdue PO", "count", "distinct POs with an open line promised before AS_OF and outstanding > 0"),
    "in_transit_pos": ("In-Transit PO", "count", "distinct POs with status IN_TRANSIT with lines in range"),
    "received_pos": ("Received PO", "count", "distinct POs with status RECEIVED with lines in range"),
    "short_received_lines": ("Short-Received Lines", "count", "eligible received lines with received_qty < ordered_qty; denominator = eligible received lines"),
    "avg_lead_time_variance_days": ("Avg Lead-Time Variance", "days", "avg(actual - promised receipt date) over received eligible lines"),
}


def _round(value: float, places: int = 2) -> float:
    return round(float(value), places)


def kpi(key: str, numerator: Any, denominator: Any, *, kind: str = "ratio") -> dict[str, Any]:
    """Build a KPI value object.

    kind="ratio": value = 100 * num / den (percent, 2 dp).
    kind="count" / "sum": value = num; na when the population (den) is 0.
    kind="mean": value = num / den (2 dp).
    """
    label, unit, definition = KPI_DEFINITIONS[key]
    num = None if numerator is None else (numerator if isinstance(numerator, int) else float(numerator))
    den = None if denominator is None else int(denominator)
    na = den is None or den == 0
    if na:
        value = None
    elif kind == "ratio":
        value = _round(100.0 * float(num or 0) / den)
    elif kind == "mean":
        value = None if num is None else _round(float(num) / den)
    else:
        value = num if num is not None else 0
    return {
        "key": key,
        "label": label,
        "value": value,
        "unit": unit,
        "numerator": num,
        "denominator": den,
        "status": "na" if value is None else "ok",
        "definition": definition,
    }


# ---------------------------------------------------------------- shipments

def shipment_counts(session: Session, f: ResolvedFilters) -> dict[str, int]:
    row = fetch_one(
        session,
        f"""
        SELECT
            count(*) FILTER (WHERE NOT sp.is_cancelled)                                   AS non_cancelled,
            count(*) FILTER (WHERE sp.is_due)                                             AS due,
            count(*) FILTER (WHERE sp.is_otif)                                            AS otif,
            count(*) FILTER (WHERE sp.is_late)                                            AS late,
            count(*) FILTER (WHERE NOT sp.is_cancelled AND sp.status = 'DELIVERED')       AS delivered,
            count(*) FILTER (WHERE NOT sp.is_cancelled AND sp.status IN ('IN_TRANSIT', 'DELAYED')) AS in_transit,
            coalesce(sum(sp.ordered_qty)   FILTER (WHERE NOT sp.is_cancelled), 0)         AS ordered_qty,
            coalesce(sum(sp.delivered_qty) FILTER (WHERE NOT sp.is_cancelled), 0)         AS delivered_qty
        FROM analytics.v_shipment_performance sp
        {where(shipment_conditions(f))}
        """,
        f.params(),
    ) or {}
    return {k: int(v or 0) for k, v in row.items()}


def shipment_kpis(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    c = shipment_counts(session, f)
    return {
        "otif": kpi("otif", c["otif"], c["due"]),
        "fill_rate": kpi("fill_rate", c["delivered_qty"], c["ordered_qty"]),
        "delay_rate": kpi("delay_rate", c["late"], c["due"]),
        "delayed_shipments": kpi("delayed_shipments", c["late"], c["due"], kind="count"),
        "due_shipments": kpi("due_shipments", c["due"], c["non_cancelled"], kind="count"),
        "delivered_shipments": kpi("delivered_shipments", c["delivered"], c["non_cancelled"], kind="count"),
        "in_transit_shipments": kpi("in_transit_shipments", c["in_transit"], c["non_cancelled"], kind="count"),
    }


# ---------------------------------------------------------------- suppliers

def supplier_kpis(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    row = fetch_one(
        session,
        f"""
        SELECT
            count(*)                              AS eligible,
            count(*) FILTER (WHERE l.is_on_time)  AS on_time,
            count(*) FILTER (WHERE l.is_in_full)  AS in_full
        FROM analytics.v_po_line_performance l
        {where(["l.is_eligible", *po_line_conditions(f)])}
        """,
        f.params(),
    ) or {}
    eligible = int(row.get("eligible") or 0)
    return {
        "supplier_otd": kpi("supplier_otd", int(row.get("on_time") or 0), eligible),
        "supplier_in_full": kpi("supplier_in_full", int(row.get("in_full") or 0), eligible),
    }


# ---------------------------------------------------------------- inventory

def inventory_kpis(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    """Point-in-time at AS_OF; date window does not apply (CONTRACTS §4)."""
    row = fetch_one(
        session,
        f"""
        SELECT
            count(*)                                                        AS locations,
            coalesce(sum(r.inventory_value_idr), 0)                         AS inventory_value_idr,
            count(*) FILTER (WHERE r.risk_status IN ('AT_RISK', 'CRITICAL')) AS at_risk,
            count(*) FILTER (WHERE r.risk_status = 'CRITICAL')               AS critical,
            coalesce(sum(r.on_hand_units), 0)                               AS on_hand,
            coalesce(sum(r.reserved_units), 0)                              AS reserved,
            coalesce(sum(r.available_units), 0)                             AS available,
            coalesce(sum(r.confirmed_inbound_7d), 0)                        AS inbound_7d
        FROM analytics.v_inventory_risk_7d r
        {where(inventory_conditions(f))}
        """,
        f.params(),
    ) or {}
    n = int(row.get("locations") or 0)
    return {
        "inventory_value_idr": kpi("inventory_value_idr", int(row.get("inventory_value_idr") or 0), n, kind="sum"),
        "stockout_risk_count": kpi("stockout_risk_count", int(row.get("at_risk") or 0), n, kind="count"),
        "critical_count": kpi("critical_count", int(row.get("critical") or 0), n, kind="count"),
        "on_hand_units": kpi("on_hand_units", int(row.get("on_hand") or 0), n, kind="sum"),
        "reserved_units": kpi("reserved_units", int(row.get("reserved") or 0), n, kind="sum"),
        "available_units": kpi("available_units", int(row.get("available") or 0), n, kind="sum"),
        "inbound_7d_units": kpi("inbound_7d_units", int(row.get("inbound_7d") or 0), n, kind="sum"),
    }


def inventory_value_from_latest(session: Session, f: ResolvedFilters) -> dict[str, Any]:
    """Inventory value straight from v_inventory_latest (same grain/result as the risk view)."""
    row = fetch_one(
        session,
        f"""
        SELECT count(*) AS n, coalesce(sum(r.inventory_value_idr), 0) AS v
        FROM analytics.v_inventory_latest r {where(inventory_conditions(f))}
        """,
        f.params(),
    ) or {}
    return kpi("inventory_value_idr", int(row.get("v") or 0), int(row.get("n") or 0), kind="sum")


# ---------------------------------------------------------------- procurement

def procurement_kpis(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    row = fetch_one(
        session,
        f"""
        WITH lines AS (
            SELECT l.*,
                   (l.line_status NOT IN ('RECEIVED', 'CANCELLED') AND NOT l.is_cancelled
                    AND l.promised_receipt_date < analytics.as_of_date() AND l.outstanding_qty > 0) AS is_overdue
            FROM analytics.v_po_line_performance l
            {where(po_line_conditions(f))}
        )
        SELECT
            count(DISTINCT po_id)                                                        AS pos,
            count(DISTINCT po_id) FILTER (WHERE po_status IN ('APPROVED', 'IN_TRANSIT', 'PARTIALLY_RECEIVED', 'OVERDUE')) AS open_pos,
            count(DISTINCT po_id) FILTER (WHERE is_overdue)                              AS overdue_pos,
            count(DISTINCT po_id) FILTER (WHERE po_status = 'IN_TRANSIT')                AS in_transit_pos,
            count(DISTINCT po_id) FILTER (WHERE po_status = 'RECEIVED')                  AS received_pos,
            count(*) FILTER (WHERE is_eligible AND actual_receipt_date IS NOT NULL)      AS received_lines,
            count(*) FILTER (WHERE is_eligible AND actual_receipt_date IS NOT NULL AND NOT is_in_full) AS short_lines,
            sum(lead_time_variance_days) FILTER (WHERE is_eligible AND lead_time_variance_days IS NOT NULL) AS variance_sum,
            count(*) FILTER (WHERE is_eligible AND lead_time_variance_days IS NOT NULL)  AS variance_n
        FROM lines
        """,
        f.params(),
    ) or {}
    g = {k: (0 if v is None else v) for k, v in row.items()}
    pos = int(g["pos"])
    return {
        "open_pos": kpi("open_pos", int(g["open_pos"]), pos, kind="count"),
        "overdue_pos": kpi("overdue_pos", int(g["overdue_pos"]), pos, kind="count"),
        "in_transit_pos": kpi("in_transit_pos", int(g["in_transit_pos"]), pos, kind="count"),
        "received_pos": kpi("received_pos", int(g["received_pos"]), pos, kind="count"),
        "short_received_lines": kpi("short_received_lines", int(g["short_lines"]), int(g["received_lines"]), kind="count"),
        "avg_lead_time_variance_days": kpi(
            "avg_lead_time_variance_days", row.get("variance_sum"), int(g["variance_n"]), kind="mean"
        ),
    }


# ---------------------------------------------------------------- composite

OVERVIEW_KPI_KEYS = (
    "otif", "fill_rate", "stockout_risk_count", "inventory_value_idr", "supplier_otd", "delayed_shipments", "delay_rate",
)


def overview_kpis(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    """The seven Overview KPIs. Same functions back logistics/procurement pages and reports (KPI-008)."""
    merged = {**shipment_kpis(session, f), **supplier_kpis(session, f), **inventory_kpis(session, f)}
    return {k: merged[k] for k in OVERVIEW_KPI_KEYS}
