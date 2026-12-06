"""Procurement summary, purchase-order list and PO detail."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, po_line_conditions, where
from app.analytics.kpis import procurement_kpis, supplier_kpis
from app.analytics.query import Pagination, fetch_all, fetch_one, paginate
from app.core.errors import not_found

PO_STATUSES = ("APPROVED", "IN_TRANSIT", "PARTIALLY_RECEIVED", "RECEIVED", "OVERDUE", "CANCELLED")

PO_SORTS = {
    "promised_receipt_date": "promised_receipt_date",
    "created_date": "created_date",
    "requested_receipt_date": "requested_receipt_date",
    "po_id": "po_id",
    "supplier_name": "supplier_name",
    "warehouse_id": "warehouse_id",
    "status": "status",
    "outstanding_qty": "outstanding_qty",
    "ordered_qty": "ordered_qty",
}
PO_TIEBREAK = ("po_id",)

_OVERDUE_EXPR = (
    "(l.line_status NOT IN ('RECEIVED', 'CANCELLED') AND NOT l.is_cancelled "
    "AND l.promised_receipt_date < analytics.as_of_date() AND l.outstanding_qty > 0)"
)


def procurement_summary(session: Session, f: ResolvedFilters) -> dict[str, Any]:
    return {"kpis": {**procurement_kpis(session, f), **supplier_kpis(session, f)}}


def list_purchase_orders(
    session: Session,
    f: ResolvedFilters,
    pagination: Pagination,
    *,
    status: str | None = None,
    supplier_id: str | None = None,
    overdue_only: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    """One row per PO aggregated over its lines matching the filters."""
    cond = po_line_conditions(f)
    params = f.params()
    if supplier_id:
        cond.append("l.supplier_id = :supplier_id")
        params["supplier_id"] = supplier_id
    outer: list[str] = []
    if status:
        outer.append("p.status = :status")
        params["status"] = status
    if overdue_only:
        outer.append("p.is_overdue")
    base = f"""
        SELECT p.* FROM (
            SELECT l.po_id, l.supplier_id, l.supplier_name, l.warehouse_id, l.region,
                   l.po_status AS status, po.created_date, po.requested_receipt_date,
                   count(*)                          AS line_count,
                   sum(l.ordered_qty)                AS ordered_qty,
                   sum(l.received_qty)               AS received_qty,
                   sum(l.outstanding_qty)            AS outstanding_qty,
                   min(l.promised_receipt_date)      AS promised_receipt_date,
                   max(l.actual_receipt_date)        AS last_receipt_date,
                   bool_or({_OVERDUE_EXPR})          AS is_overdue,
                   array_agg(DISTINCT l.category ORDER BY l.category) AS categories
            FROM analytics.v_po_line_performance l
            JOIN ops.purchase_orders po ON po.po_id = l.po_id
            {where(cond)}
            GROUP BY l.po_id, l.supplier_id, l.supplier_name, l.warehouse_id, l.region, l.po_status,
                     po.created_date, po.requested_receipt_date
        ) p
        {where(outer)}
    """
    return paginate(session, base, params, pagination, PO_SORTS, PO_TIEBREAK)


def supplier_exists(session: Session, supplier_id: str) -> bool:
    return fetch_one(session, "SELECT 1 AS ok FROM ops.suppliers WHERE supplier_id = :s", {"s": supplier_id}) is not None


def purchase_order_detail(session: Session, po_id: str) -> dict[str, Any]:
    header = fetch_one(
        session,
        """
        SELECT po.po_id, po.supplier_id, s.supplier_name, s.supplier_category, po.warehouse_id,
               w.warehouse_name, w.region, po.created_date, po.requested_receipt_date, po.status,
               po.currency, po.created_by
        FROM ops.purchase_orders po
        JOIN ops.suppliers s  ON s.supplier_id = po.supplier_id
        JOIN ops.warehouses w ON w.warehouse_id = po.warehouse_id
        WHERE po.po_id = :po_id
        """,
        {"po_id": po_id},
    )
    if header is None:
        raise not_found("Purchase order not found", {"po_id": po_id})
    lines = fetch_all(
        session,
        f"""
        SELECT l.po_line_id, pol.line_number, l.sku_id, p.sku_name, l.category, p.uom,
               l.ordered_qty, l.received_qty, l.outstanding_qty, pol.unit_cost_idr,
               l.promised_receipt_date, l.actual_receipt_date, l.line_status,
               l.is_eligible, l.is_on_time, l.is_in_full, l.lead_time_variance_days,
               {_OVERDUE_EXPR} AS is_overdue
        FROM analytics.v_po_line_performance l
        JOIN ops.purchase_order_lines pol ON pol.po_line_id = l.po_line_id
        JOIN ops.products p ON p.sku_id = l.sku_id
        WHERE l.po_id = :po_id
        ORDER BY pol.line_number
        """,
        {"po_id": po_id},
    )
    totals = {
        "line_count": len(lines),
        "ordered_qty": sum(r["ordered_qty"] for r in lines),
        "received_qty": sum(r["received_qty"] for r in lines),
        "outstanding_qty": sum(r["outstanding_qty"] for r in lines),
        "overdue_lines": sum(1 for r in lines if r["is_overdue"]),
    }
    return {"purchase_order": header, "lines": lines, "totals": totals}
