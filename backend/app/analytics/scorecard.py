"""Supplier scorecard under active filters.

Same predicates as ``analytics.v_supplier_scorecard`` (eligible lines only,
DEC-010 rounding) and the same band function ``analytics.score_band`` (DEC-004),
but over the filtered cohort of ``v_po_line_performance``.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, po_line_conditions, where
from app.analytics.query import fetch_all

THRESHOLDS = {
    "GOOD": {"otd_pct_min": 90, "in_full_pct_min": 95},
    "WATCH": {"otd_pct_min": 75, "in_full_pct_min": 85},
    "POOR": "otherwise",
    "NA": "no eligible lines",
    "source": "DEC-004",
}
BAND_ORDER = {"POOR": 0, "WATCH": 1, "GOOD": 2, "NA": 3}


def supplier_scorecard(session: Session, f: ResolvedFilters) -> list[dict[str, Any]]:
    rows = fetch_all(
        session,
        f"""
        WITH elig AS (
            SELECT l.*,
                   greatest(coalesce(l.actual_receipt_date, analytics.as_of_date()) - l.promised_receipt_date, 0)
                       AS delay_days
            FROM analytics.v_po_line_performance l
            {where(["l.is_eligible", *po_line_conditions(f)])}
        ),
        agg AS (
            SELECT s.supplier_id,
                   count(DISTINCT e.po_id)                           AS po_count,
                   count(e.po_line_id)                               AS eligible_lines,
                   count(e.po_line_id) FILTER (WHERE e.is_on_time)   AS on_time_lines,
                   count(e.po_line_id) FILTER (WHERE e.is_in_full)   AS in_full_lines,
                   avg(e.lead_time_variance_days)                    AS avg_lead_time_variance_days,
                   avg(e.delay_days)                                 AS avg_delay_days,
                   coalesce(sum(greatest(e.ordered_qty - e.received_qty, 0)), 0)::bigint AS short_receipt_qty
            FROM ops.suppliers s
            LEFT JOIN elig e ON e.supplier_id = s.supplier_id
            GROUP BY s.supplier_id
        ),
        pct AS (
            SELECT g.*,
                   100.0 * g.on_time_lines / nullif(g.eligible_lines, 0) AS otd_raw,
                   100.0 * g.in_full_lines / nullif(g.eligible_lines, 0) AS in_full_raw
            FROM agg g
        )
        SELECT s.supplier_id, s.supplier_name, s.supplier_category, s.region,
               p.po_count, p.eligible_lines, p.on_time_lines, p.in_full_lines,
               round(p.otd_raw, 2)                     AS otd_pct,
               round(p.in_full_raw, 2)                 AS in_full_pct,
               round(p.avg_lead_time_variance_days, 2) AS avg_lead_time_variance_days,
               round(p.avg_delay_days, 2)              AS avg_delay_days,
               p.short_receipt_qty,
               analytics.score_band(p.otd_raw, p.in_full_raw, p.eligible_lines) AS score_band
        FROM ops.suppliers s
        JOIN pct p ON p.supplier_id = s.supplier_id
        """,
        f.params(),
    )
    for r in rows:
        for k in ("otd_pct", "in_full_pct", "avg_lead_time_variance_days", "avg_delay_days"):
            if r[k] is not None:
                r[k] = float(r[k])
    rows.sort(key=lambda r: (BAND_ORDER.get(r["score_band"], 9),
                             r["otd_pct"] if r["otd_pct"] is not None else 101.0, r["supplier_id"]))
    return rows


def scorecard_population(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "suppliers": len(rows),
        "suppliers_with_eligible_lines": sum(1 for r in rows if r["eligible_lines"]),
        "eligible_lines": sum(int(r["eligible_lines"] or 0) for r in rows),
    }
