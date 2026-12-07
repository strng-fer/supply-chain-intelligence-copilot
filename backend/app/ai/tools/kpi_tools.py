"""Deterministic KPI templates for the Copilot (TECHNICAL_BLUEPRINT §11.2 "prefer templates").

Each template: ``(session_or_conn, ResolvedFilters, *, evidence_id) -> TemplateResult``.
SQL reads only ``analytics.*`` and is built only from the shared filter helpers
(``shipment_conditions`` / ``po_line_conditions`` / ``inventory_conditions``) with
bound parameters, so numbers match the dashboard. The exact SQL text and params
are recorded in the evidence. Facts are Indonesian sentences computed by code;
the LLM never calculates KPI values. Zero denominators give "N/A", never 0.
"""
from __future__ import annotations

import textwrap
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.ai.evidence import EVIDENCE_ROW_CAP, AnalyticsEvidence, TemplateResult
from app.ai.tools.sql_tool import json_safe
from app.analytics.filters import (
    ResolvedFilters,
    inventory_conditions,
    po_line_conditions,
    shipment_conditions,
    where,
)
from app.analytics.kpis import OVERVIEW_KPI_KEYS, kpi
from app.analytics.query import fetch_all

ASSOCIATION = "asosiasi, bukan penyebab terbukti"
_MONTHS_ID = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


# ---------------------------------------------------------------- formatting (id-ID)

def fmt_date(d: date | str) -> str:
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return f"{d.day:02d} {_MONTHS_ID[d.month - 1]} {d.year}"


def fmt_period(f: ResolvedFilters) -> str:
    return f"{fmt_date(f.date_from)}–{fmt_date(f.date_to)}"


def fmt_int(n: Any) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


def fmt_pct(v: float | None) -> str:
    return "N/A" if v is None else f"{float(v):.1f}".replace(".", ",") + "%"


def fmt_idr(v: Any) -> str:
    return "Rp " + fmt_int(v)


def pct(num: Any, den: Any) -> float | None:
    den = int(den or 0)
    return None if den == 0 else round(100.0 * float(num or 0) / den, 2)


def scope_fact(f: ResolvedFilters) -> str:
    parts = [f"periode {fmt_period(f)}"]
    if f.region:
        parts.append(f"region {f.region}")
    if f.warehouse_id:
        parts.append(f"warehouse {f.warehouse_id}")
    if f.category:
        parts.append(f"kategori {f.category}")
    return "Cakupan filter: " + ", ".join(parts) + f" (as-of {fmt_date(f.as_of_date)})."


def _run(conn: Any, f: ResolvedFilters, *, evidence_id: str, name: str, title: str, sql: str,
         extra_params: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], AnalyticsEvidence]:
    params = {**f.params(), **(extra_params or {})}
    started = time.perf_counter()
    rows = [json_safe(r) for r in fetch_all(conn, sql, params)]
    duration = int((time.perf_counter() - started) * 1000)
    columns = list(rows[0].keys()) if rows else []
    evidence = AnalyticsEvidence(
        evidence_id=evidence_id, query_id=f"tpl.{name}", title=title, sql=textwrap.dedent(sql).strip(),
        params=json_safe(params), filters=f.as_dict(), row_count=len(rows), truncated=False,
        duration_ms=duration, columns=columns, rows=rows[:EVIDENCE_ROW_CAP],
    )
    return rows, evidence


def _finish(evidence: AnalyticsEvidence, rows: list[dict[str, Any]], *, truncated: bool = False) -> None:
    """Replace evidence rows (e.g. after dropping a placeholder row) and set the truncation flag."""
    evidence.rows = rows[:EVIDENCE_ROW_CAP]
    evidence.row_count = len(rows)
    evidence.truncated = truncated
    if rows and not evidence.columns:
        evidence.columns = list(rows[0].keys())


# ---------------------------------------------------------------- kpi_summary

def kpi_summary(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Overview KPIs (same predicates and ``kpi()`` builder as ``overview_kpis``) + supplier in-full."""
    sql = f"""
        WITH s AS (
            SELECT
                count(*) FILTER (WHERE sp.is_due)                                  AS due,
                count(*) FILTER (WHERE sp.is_otif)                                 AS otif,
                count(*) FILTER (WHERE sp.is_late)                                 AS late,
                coalesce(sum(sp.ordered_qty)   FILTER (WHERE NOT sp.is_cancelled), 0) AS ordered_qty,
                coalesce(sum(sp.delivered_qty) FILTER (WHERE NOT sp.is_cancelled), 0) AS delivered_qty
            FROM analytics.v_shipment_performance sp
            {where(shipment_conditions(f))}
        ),
        p AS (
            SELECT
                count(*)                             AS eligible,
                count(*) FILTER (WHERE l.is_on_time) AS on_time,
                count(*) FILTER (WHERE l.is_in_full) AS in_full
            FROM analytics.v_po_line_performance l
            {where(["l.is_eligible", *po_line_conditions(f)])}
        ),
        i AS (
            SELECT
                count(*)                                                         AS locations,
                coalesce(sum(r.inventory_value_idr), 0)                          AS inventory_value_idr,
                count(*) FILTER (WHERE r.risk_status IN ('AT_RISK', 'CRITICAL')) AS at_risk,
                count(*) FILTER (WHERE r.risk_status = 'CRITICAL')               AS critical
            FROM analytics.v_inventory_risk_7d r
            {where(inventory_conditions(f))}
        )
        SELECT * FROM s CROSS JOIN p CROSS JOIN i
    """
    raw, evidence = _run(conn, f, evidence_id=evidence_id, name="kpi_summary", sql=sql,
                         title="Ringkasan KPI (OTIF, fill rate, delay, supplier, inventory)")
    c = {k: int(v or 0) for k, v in (raw[0] if raw else {}).items()}
    kpis = {
        "otif": kpi("otif", c.get("otif", 0), c.get("due", 0)),
        "fill_rate": kpi("fill_rate", c.get("delivered_qty", 0), c.get("ordered_qty", 0)),
        "stockout_risk_count": kpi("stockout_risk_count", c.get("at_risk", 0), c.get("locations", 0), kind="count"),
        "inventory_value_idr": kpi("inventory_value_idr", c.get("inventory_value_idr", 0), c.get("locations", 0),
                                   kind="sum"),
        "supplier_otd": kpi("supplier_otd", c.get("on_time", 0), c.get("eligible", 0)),
        "delayed_shipments": kpi("delayed_shipments", c.get("late", 0), c.get("due", 0), kind="count"),
        "delay_rate": kpi("delay_rate", c.get("late", 0), c.get("due", 0)),
        "supplier_in_full": kpi("supplier_in_full", c.get("in_full", 0), c.get("eligible", 0)),
    }
    keys = [*OVERVIEW_KPI_KEYS, "supplier_in_full"]
    rows = [{k: kpis[key][k] for k in ("key", "label", "value", "unit", "numerator", "denominator", "status")}
            for key in keys]
    _finish(evidence, rows)
    evidence.columns = ["key", "label", "value", "unit", "numerator", "denominator", "status"]
    return TemplateResult(evidence=evidence, facts=_summary_facts(f, kpis, c))


def _summary_facts(f: ResolvedFilters, k: dict[str, dict[str, Any]], c: dict[str, int]) -> list[str]:
    period = fmt_period(f)
    as_of = fmt_date(f.as_of_date)
    due, late = c.get("due", 0), c.get("late", 0)
    facts = [scope_fact(f)]
    if k["otif"]["status"] == "na":
        facts.append(f"OTIF N/A (tidak ada shipment due) untuk periode {period}.")
    else:
        facts.append(f"OTIF {fmt_pct(k['otif']['value'])} ({fmt_int(c['otif'])} dari {fmt_int(due)} shipment due) "
                     f"untuk periode {period}.")
    if k["fill_rate"]["status"] == "na":
        facts.append(f"Fill rate N/A (tidak ada qty dipesan pada shipment non-cancelled) untuk periode {period}.")
    else:
        facts.append(f"Fill rate {fmt_pct(k['fill_rate']['value'])} ({fmt_int(c['delivered_qty'])} dari "
                     f"{fmt_int(c['ordered_qty'])} unit dipesan terkirim) untuk periode {period}.")
    if k["delay_rate"]["status"] == "na":
        facts.append(f"Delay rate N/A (tidak ada shipment due) untuk periode {period}.")
    else:
        facts.append(f"Delay rate {fmt_pct(k['delay_rate']['value'])}: {fmt_int(late)} dari {fmt_int(due)} "
                     f"shipment due terlambat untuk periode {period}.")
    eligible = c.get("eligible", 0)
    if eligible == 0:
        facts.append(f"Supplier OTD dan in-full N/A (tidak ada line PO eligible) untuk periode {period}.")
    else:
        facts.append(f"Supplier OTD {fmt_pct(k['supplier_otd']['value'])} ({fmt_int(c['on_time'])} dari "
                     f"{fmt_int(eligible)} line PO eligible); in-full {fmt_pct(k['supplier_in_full']['value'])} "
                     f"({fmt_int(c['in_full'])} dari {fmt_int(eligible)}) untuk periode {period}.")
    locations = c.get("locations", 0)
    if locations == 0:
        facts.append(f"Stockout risk dan nilai inventory N/A (tidak ada SKU-lokasi) per {as_of}.")
    else:
        facts.append(f"Stockout risk: {fmt_int(c['at_risk'])} dari {fmt_int(locations)} SKU-lokasi AT_RISK/CRITICAL "
                     f"({fmt_int(c['critical'])} CRITICAL) dalam proyeksi 7 hari per {as_of}.")
        facts.append(f"Nilai inventory {fmt_idr(c['inventory_value_idr'])} ({fmt_int(locations)} SKU-lokasi, "
                     f"snapshot terakhir ≤ {as_of}).")
    return facts


# ---------------------------------------------------------------- stockout_top

STOCKOUT_TOP_N = 10


def stockout_top(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Top 10 SKU-locations by shortfall vs safety stock (AT_RISK/CRITICAL, 7-day projection at AS_OF)."""
    sql = f"""
        WITH pop AS (
            SELECT r.*
            FROM analytics.v_inventory_risk_7d r
            {where(inventory_conditions(f))}
        ),
        ranked AS (
            SELECT r.warehouse_id, r.warehouse_name, r.sku_id, r.sku_name, r.category,
                   r.available_units, r.confirmed_inbound_7d, r.forecast_7d, r.projected_available_7d,
                   r.safety_stock_units, r.shortfall_vs_safety, r.stock_cover_days, r.risk_status,
                   count(*) OVER ()                                          AS total_at_risk,
                   count(*) FILTER (WHERE r.risk_status = 'CRITICAL') OVER () AS total_critical
            FROM pop r
            WHERE r.risk_status IN ('AT_RISK', 'CRITICAL')
            ORDER BY r.shortfall_vs_safety ASC, r.warehouse_id, r.sku_id
            LIMIT :_limit
        )
        SELECT (SELECT count(*) FROM pop) AS locations, ranked.*
        FROM (SELECT 1) AS one
        LEFT JOIN ranked ON true
        ORDER BY ranked.shortfall_vs_safety ASC NULLS LAST, ranked.warehouse_id, ranked.sku_id
    """
    raw, evidence = _run(conn, f, evidence_id=evidence_id, name="stockout_top", sql=sql,
                         title="Top SKU-lokasi berisiko stockout (7 hari)", extra_params={"_limit": STOCKOUT_TOP_N})
    locations = int(raw[0]["locations"]) if raw else 0
    rows = [{k: v for k, v in r.items() if k not in ("locations", "total_at_risk", "total_critical")}
            for r in raw if r.get("warehouse_id") is not None]
    total = int(raw[0]["total_at_risk"] or 0) if rows else 0
    critical = int(raw[0]["total_critical"] or 0) if rows else 0
    _finish(evidence, rows, truncated=total > len(rows))
    evidence.columns = list(rows[0].keys()) if rows else [c for c in evidence.columns
                                                          if c not in ("locations", "total_at_risk", "total_critical")]
    as_of = fmt_date(f.as_of_date)
    facts = [scope_fact(f), "Risiko inventory selalu dihitung pada as-of; rentang tanggal filter tidak berlaku."]
    if locations == 0:
        facts.append(f"Stockout risk N/A: tidak ada SKU-lokasi untuk filter ini per {as_of}.")
    elif total == 0:
        facts.append(f"Tidak ada SKU-lokasi AT_RISK/CRITICAL dari {fmt_int(locations)} SKU-lokasi per {as_of}.")
    else:
        facts.append(f"{fmt_int(total)} dari {fmt_int(locations)} SKU-lokasi berisiko stockout dalam 7 hari "
                     f"({fmt_int(critical)} CRITICAL) per {as_of}; {len(rows)} terburuk ditampilkan.")
        for r in rows[:3]:
            facts.append(
                f"{r['warehouse_id']} / {r['sku_id']} ({r['sku_name']}): tersedia {fmt_int(r['available_units'])}, "
                f"inbound terkonfirmasi 7 hari {fmt_int(r['confirmed_inbound_7d'])}, forecast 7 hari "
                f"{fmt_int(r['forecast_7d'])} → proyeksi {fmt_int(r['projected_available_7d'])} vs safety stock "
                f"{fmt_int(r['safety_stock_units'])} ({r['risk_status']})."
            )
    return TemplateResult(evidence=evidence, facts=facts)


# ---------------------------------------------------------------- inventory_health

INVENTORY_HEALTH_TOP_N = 10


def inventory_health(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Category-level stock health and safest SKUs (status OK, 7-day projection at AS_OF)."""
    sql = f"""
        WITH pop AS (
            SELECT r.*
            FROM analytics.v_inventory_risk_7d r
            {where(inventory_conditions(f))}
        ),
        cat_agg AS (
            SELECT
                'category' AS row_kind,
                r.category,
                NULL::text AS warehouse_id,
                NULL::text AS warehouse_name,
                NULL::text AS sku_id,
                NULL::text AS sku_name,
                count(*)::integer AS sku_locations,
                count(*) FILTER (WHERE r.risk_status = 'OK')::integer AS healthy_count,
                round(100.0 * count(*) FILTER (WHERE r.risk_status = 'OK') / nullif(count(*), 0), 2) AS healthy_pct,
                count(*) FILTER (WHERE r.risk_status = 'AT_RISK')::integer AS at_risk_count,
                count(*) FILTER (WHERE r.risk_status = 'CRITICAL')::integer AS critical_count,
                NULL::bigint AS available_units,
                NULL::bigint AS safety_stock_units,
                NULL::bigint AS projected_available_7d,
                NULL::bigint AS buffer_vs_safety,
                round(avg(r.stock_cover_days), 2) AS stock_cover_days,
                CASE
                    WHEN count(*) FILTER (WHERE r.risk_status = 'CRITICAL') = 0
                     AND count(*) FILTER (WHERE r.risk_status = 'AT_RISK') = 0 THEN 'OK'
                    WHEN count(*) FILTER (WHERE r.risk_status = 'OK') >= count(*) FILTER (WHERE r.risk_status <> 'OK') THEN 'WATCH'
                    ELSE 'AT_RISK'
                END AS risk_status,
                1 AS ord_grp
            FROM pop r
            GROUP BY r.category
        ),
        safest AS (
            SELECT
                'safest_sku' AS row_kind,
                r.category,
                r.warehouse_id,
                r.warehouse_name,
                r.sku_id,
                r.sku_name,
                1::integer AS sku_locations,
                1::integer AS healthy_count,
                100.0::numeric AS healthy_pct,
                0::integer AS at_risk_count,
                0::integer AS critical_count,
                r.available_units::bigint,
                r.safety_stock_units::bigint,
                r.projected_available_7d::bigint,
                r.shortfall_vs_safety::bigint AS buffer_vs_safety,
                r.stock_cover_days,
                r.risk_status,
                2 AS ord_grp
            FROM pop r
            WHERE r.risk_status = 'OK'
            ORDER BY r.stock_cover_days DESC NULLS LAST, r.shortfall_vs_safety DESC, r.warehouse_id, r.sku_id
            LIMIT :_limit
        )
        SELECT row_kind, category, warehouse_id, warehouse_name, sku_id, sku_name,
               sku_locations, healthy_count, healthy_pct, at_risk_count, critical_count,
               available_units, safety_stock_units, projected_available_7d, buffer_vs_safety,
               stock_cover_days, risk_status
        FROM (
            SELECT * FROM cat_agg
            UNION ALL
            SELECT * FROM safest
        ) combined
        ORDER BY ord_grp, healthy_pct DESC NULLS LAST, stock_cover_days DESC NULLS LAST,
                 buffer_vs_safety DESC NULLS LAST, category, warehouse_id, sku_id
    """
    rows, evidence = _run(conn, f, evidence_id=evidence_id, name="inventory_health", sql=sql,
                          title="Kesehatan stok per kategori dan SKU paling aman (7 hari)",
                          extra_params={"_limit": INVENTORY_HEALTH_TOP_N})
    cats = [r for r in rows if r.get("row_kind") == "category"]
    safest = [r for r in rows if r.get("row_kind") == "safest_sku"]
    as_of = fmt_date(f.as_of_date)
    total_locs = sum(int(r.get("sku_locations") or 0) for r in cats)
    total_ok = sum(int(r.get("healthy_count") or 0) for r in cats)
    facts = [scope_fact(f), "Risiko inventory selalu dihitung pada as-of; rentang tanggal filter tidak berlaku."]
    if total_locs == 0:
        facts.append(f"Kesehatan stok N/A: tidak ada SKU-lokasi untuk filter ini per {as_of}.")
        return TemplateResult(evidence=evidence, facts=facts)
    facts.append(f"Total {fmt_int(total_ok)} dari {fmt_int(total_locs)} SKU-lokasi berstatus aman (OK, proyeksi 7 hari "
                 f">= safety stock) per {as_of}.")
    for c in cats[:3]:
        cover = f"{float(c['stock_cover_days']):.1f}".replace(".", ",") if c.get("stock_cover_days") is not None else "N/A"
        facts.append(
            f"Kategori {c['category']}: {fmt_int(c['healthy_count'])} dari {fmt_int(c['sku_locations'])} SKU-lokasi "
            f"aman ({fmt_pct(c['healthy_pct'])}), {fmt_int(c['at_risk_count'])} AT_RISK, "
            f"{fmt_int(c['critical_count'])} CRITICAL, rata-rata stock cover {cover} hari."
        )
    if not safest:
        facts.append(f"Tidak ada SKU-lokasi berstatus OK per {as_of}.")
    else:
        for r in safest[:3]:
            cover = f"{float(r['stock_cover_days']):.1f}".replace(".", ",") if r.get("stock_cover_days") is not None else "N/A"
            facts.append(
                f"SKU aman: {r['warehouse_id']} / {r['sku_id']} ({r['sku_name']}, kategori {r['category']}): "
                f"tersedia {fmt_int(r['available_units'])}, proyeksi 7 hari {fmt_int(r['projected_available_7d'])} vs "
                f"safety stock {fmt_int(r['safety_stock_units'])} (surplus +{fmt_int(r['buffer_vs_safety'])} unit, "
                f"cover {cover} hari, status {r['risk_status']})."
            )
    return TemplateResult(evidence=evidence, facts=facts)


# ---------------------------------------------------------------- late_breakdown

_LATE_DIMENSIONS = (("carrier", "carrier"), ("origin_warehouse", "warehouse asal"),
                    ("destination_region", "region tujuan"))


def late_breakdown(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Late rate per carrier / origin warehouse / destination region, delay reason codes and scan gaps.

    Row columns: dimension, value, base_count, count, pct. For carrier/origin_warehouse/
    destination_region: base_count = due shipments, count = late. For delay_reason_code
    and scan_gap: base_count = late shipments, count = late shipments in that group.
    """
    late_pct = "round(100.0 * count(*) FILTER (WHERE b.is_late) / nullif(count(*), 0), 2)"
    late_n = "count(*) FILTER (WHERE b.is_late)"
    sql = f"""
        WITH base AS (
            SELECT sp.*
            FROM analytics.v_shipment_performance sp
            {where(["sp.is_due", *shipment_conditions(f)])}
        ),
        late AS (SELECT * FROM base WHERE is_late),
        late_total AS (SELECT count(*) AS n FROM late)
        SELECT 0 AS dim_order, 'overall' AS dimension, 'all' AS value, count(*) AS base_count,
               {late_n} AS count, {late_pct} AS pct
        FROM base b
        UNION ALL
        SELECT 1, 'carrier', coalesce(b.carrier_name, '(kosong)'), count(*), {late_n}, {late_pct}
        FROM base b GROUP BY b.carrier_name
        UNION ALL
        SELECT 2, 'origin_warehouse', b.warehouse_id, count(*), {late_n}, {late_pct}
        FROM base b GROUP BY b.warehouse_id
        UNION ALL
        SELECT 3, 'destination_region', coalesce(b.destination_region, '(kosong)'), count(*), {late_n}, {late_pct}
        FROM base b GROUP BY b.destination_region
        UNION ALL
        SELECT 4, 'delay_reason_code', coalesce(l.delay_reason_code, '(tanpa kode)'), max(t.n), count(*),
               round(100.0 * count(*) / nullif(max(t.n), 0), 2)
        FROM late l CROSS JOIN late_total t GROUP BY l.delay_reason_code
        UNION ALL
        SELECT 5, 'scan_gap', CASE WHEN l.has_scan_gap THEN 'has_scan_gap' ELSE 'no_scan_gap' END, max(t.n), count(*),
               round(100.0 * count(*) / nullif(max(t.n), 0), 2)
        FROM late l CROSS JOIN late_total t GROUP BY l.has_scan_gap
        ORDER BY dim_order, pct DESC NULLS LAST, count DESC, value
    """
    raw, evidence = _run(conn, f, evidence_id=evidence_id, name="late_breakdown", sql=sql,
                         title="Breakdown keterlambatan: carrier, warehouse asal, region tujuan, kode alasan")
    rows = [{k: v for k, v in r.items() if k != "dim_order"} for r in raw]
    _finish(evidence, rows)
    evidence.columns = ["dimension", "value", "base_count", "count", "pct"]
    return TemplateResult(evidence=evidence, facts=_late_facts(f, rows))


def _late_facts(f: ResolvedFilters, rows: list[dict[str, Any]]) -> list[str]:
    period = fmt_period(f)
    facts = [scope_fact(f)]
    overall = next((r for r in rows if r["dimension"] == "overall"), None)
    due = int(overall["base_count"]) if overall else 0
    late = int(overall["count"]) if overall else 0
    if due == 0:
        facts.append(f"Delay rate N/A (tidak ada shipment due) untuk periode {period}.")
        return facts
    facts.append(f"Delay rate keseluruhan {fmt_pct(overall['pct'])} ({fmt_int(late)} dari {fmt_int(due)} "
                 f"shipment due terlambat) untuk periode {period}.")
    for dim, label in _LATE_DIMENSIONS:
        group = [r for r in rows if r["dimension"] == dim and int(r["count"] or 0) > 0]
        if group:
            worst = max(group, key=lambda r: (float(r["pct"] or 0), int(r["count"])))
            facts.append(f"Late rate tertinggi per {label}: {worst['value']} {fmt_pct(worst['pct'])} "
                         f"({fmt_int(worst['count'])} dari {fmt_int(worst['base_count'])} shipment due) — "
                         f"{ASSOCIATION}.")
    if late == 0:
        return facts
    reasons = [r for r in rows if r["dimension"] == "delay_reason_code"]
    if reasons:
        top = max(reasons, key=lambda r: (int(r["count"]), str(r["value"])))
        facts.append(f"Kode alasan terbanyak di antara shipment terlambat: {top['value']} "
                     f"({fmt_int(top['count'])} dari {fmt_int(late)}) — {ASSOCIATION}.")
    gap = next((r for r in rows if r["dimension"] == "scan_gap" and r["value"] == "has_scan_gap"), None)
    gap_n = int(gap["count"]) if gap else 0
    facts.append(f"{fmt_int(gap_n)} dari {fmt_int(late)} shipment terlambat memiliki scan gap — ini data gap, "
                 f"bukan bukti keterlambatan fisik pada tahap tersebut.")
    return facts


# ---------------------------------------------------------------- supplier_performance

def supplier_performance(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Supplier OTD and in-full (separately, with denominators) over eligible PO lines, worst first."""
    sql = f"""
        WITH agg AS (
            SELECT l.supplier_id, l.supplier_name,
                   count(*)                             AS eligible_lines,
                   count(*) FILTER (WHERE l.is_on_time) AS on_time_lines,
                   count(*) FILTER (WHERE l.is_in_full) AS in_full_lines
            FROM analytics.v_po_line_performance l
            {where(["l.is_eligible", *po_line_conditions(f)])}
            GROUP BY l.supplier_id, l.supplier_name
        )
        SELECT a.supplier_id, a.supplier_name, a.eligible_lines, a.on_time_lines, a.in_full_lines,
               round(100.0 * a.on_time_lines / nullif(a.eligible_lines, 0), 2) AS otd_pct,
               round(100.0 * a.in_full_lines / nullif(a.eligible_lines, 0), 2) AS in_full_pct,
               analytics.score_band(100.0 * a.on_time_lines / nullif(a.eligible_lines, 0),
                                    100.0 * a.in_full_lines / nullif(a.eligible_lines, 0),
                                    a.eligible_lines) AS score_band
        FROM agg a
        ORDER BY otd_pct ASC NULLS LAST, in_full_pct ASC NULLS LAST, a.supplier_id
    """
    rows, evidence = _run(conn, f, evidence_id=evidence_id, name="supplier_performance", sql=sql,
                          title="Performa supplier: OTD dan in-full per supplier (terburuk dulu)")
    period = fmt_period(f)
    eligible = sum(int(r["eligible_lines"]) for r in rows)
    on_time = sum(int(r["on_time_lines"]) for r in rows)
    in_full = sum(int(r["in_full_lines"]) for r in rows)
    facts = [scope_fact(f)]
    if eligible == 0:
        facts.append(f"Supplier OTD dan in-full N/A (tidak ada line PO eligible) untuk periode {period}.")
        return TemplateResult(evidence=evidence, facts=facts)
    facts.append(f"Supplier OTD {fmt_pct(pct(on_time, eligible))} ({fmt_int(on_time)} dari {fmt_int(eligible)} "
                 f"line PO eligible) untuk periode {period}.")
    facts.append(f"Supplier in-full {fmt_pct(pct(in_full, eligible))} ({fmt_int(in_full)} dari "
                 f"{fmt_int(eligible)} line PO eligible) untuk periode {period}.")
    for r in rows[:3]:
        n = int(r["eligible_lines"])
        facts.append(f"{r['supplier_name']} ({r['supplier_id']}): OTD {fmt_pct(r['otd_pct'])} "
                     f"({fmt_int(r['on_time_lines'])} dari {fmt_int(n)} line), in-full {fmt_pct(r['in_full_pct'])} "
                     f"({fmt_int(r['in_full_lines'])} dari {fmt_int(n)} line), band {r['score_band']}.")
    facts.append("Band (DEC-004: GOOD OTD≥90% & in-full≥95%; WATCH OTD≥75% & in-full≥85%; selain itu POOR) "
                 "adalah alat prioritisasi, bukan penilaian vendor.")
    return TemplateResult(evidence=evidence, facts=facts)


# ---------------------------------------------------------------- po_overdue_partial

PO_LINES_LIMIT = 200


def po_overdue_partial(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Open PO lines that are overdue or PARTIAL: ordered/received/outstanding, header vs line status."""
    sql = f"""
        SELECT l.po_id, l.po_line_id, l.supplier_id, l.supplier_name, l.warehouse_id, l.sku_id, l.category,
               l.ordered_qty, l.received_qty, l.outstanding_qty, l.promised_receipt_date,
               l.po_status, l.line_status, l.is_overdue,
               CASE WHEN l.is_overdue THEN analytics.as_of_date() - l.promised_receipt_date ELSE 0 END AS days_overdue,
               count(*) OVER ()                                                  AS total_lines,
               count(*) FILTER (WHERE l.is_overdue) OVER ()                      AS overdue_lines,
               count(*) FILTER (WHERE l.line_status = 'PARTIAL') OVER ()         AS partial_lines,
               coalesce(sum(l.outstanding_qty) FILTER (WHERE l.is_overdue) OVER (), 0) AS overdue_outstanding_qty
        FROM analytics.v_po_open_risk l
        {where(["(l.is_overdue OR l.line_status = 'PARTIAL')", *po_line_conditions(f)])}
        ORDER BY l.is_overdue DESC, days_overdue DESC, l.po_id, l.po_line_id
        LIMIT :_limit
    """
    raw, evidence = _run(conn, f, evidence_id=evidence_id, name="po_overdue_partial", sql=sql,
                         title="Line PO overdue dan PARTIAL", extra_params={"_limit": PO_LINES_LIMIT})
    totals = ("total_lines", "overdue_lines", "partial_lines", "overdue_outstanding_qty")
    head = raw[0] if raw else {k: 0 for k in totals}
    rows = [{k: v for k, v in r.items() if k not in totals} for r in raw]
    total = int(head["total_lines"] or 0)
    _finish(evidence, rows, truncated=total > len(rows))
    period = fmt_period(f)
    facts = [scope_fact(f)]
    if total == 0:
        facts.append(f"Tidak ada line PO overdue atau PARTIAL dengan janji terima pada periode {period}.")
        return TemplateResult(evidence=evidence, facts=facts)
    facts.append(f"{fmt_int(head['overdue_lines'])} line PO overdue (outstanding {fmt_int(head['overdue_outstanding_qty'])}"
                 f" unit) dan {fmt_int(head['partial_lines'])} line berstatus PARTIAL, janji terima periode {period} "
                 f"(overdue = janji terima < as-of {fmt_date(f.as_of_date)} dan outstanding > 0).")
    for r in rows[:3]:
        state = f"overdue {r['days_overdue']} hari" if r["is_overdue"] else "belum jatuh tempo"
        facts.append(f"{r['po_id']} / {r['po_line_id']} ({r['supplier_name']}, {r['sku_id']}): {state}; dipesan "
                     f"{fmt_int(r['ordered_qty'])}, diterima {fmt_int(r['received_qty'])}, outstanding "
                     f"{fmt_int(r['outstanding_qty'])}; status header {r['po_status']}, status line {r['line_status']}.")
    combos: dict[tuple[str, str], int] = {}
    for r in rows:
        key = (r["po_status"], r["line_status"])
        combos[key] = combos.get(key, 0) + 1
    combo_text = "; ".join(f"header {h} / line {ln}: {fmt_int(n)}" for (h, ln), n in sorted(combos.items()))
    facts.append(f"Status header PO dan status line diukur terpisah ({combo_text}).")
    return TemplateResult(evidence=evidence, facts=facts)


# ---------------------------------------------------------------- otif_trend

def otif_trend(conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
    """Daily OTIF / delay rate by promised delivery date (zero-filled days; same SQL as the overview trend)."""
    join_on = " AND ".join(["sp.promised_delivery_date = d.day", *shipment_conditions(f, dates=False)])
    sql = f"""
        WITH days AS (
            SELECT g::date AS day
            FROM generate_series(CAST(:date_from AS date), CAST(:date_to AS date), interval '1 day') AS g
        )
        SELECT
            d.day,
            count(sp.shipment_id) FILTER (WHERE sp.is_due)  AS due,
            count(sp.shipment_id) FILTER (WHERE sp.is_otif) AS otif,
            count(sp.shipment_id) FILTER (WHERE sp.is_late) AS late,
            round(100.0 * count(sp.shipment_id) FILTER (WHERE sp.is_otif)
                  / nullif(count(sp.shipment_id) FILTER (WHERE sp.is_due), 0), 2) AS otif_pct,
            round(100.0 * count(sp.shipment_id) FILTER (WHERE sp.is_late)
                  / nullif(count(sp.shipment_id) FILTER (WHERE sp.is_due), 0), 2) AS delay_rate_pct
        FROM days d
        LEFT JOIN analytics.v_shipment_performance sp ON {join_on}
        GROUP BY d.day
        ORDER BY d.day
    """
    rows, evidence = _run(conn, f, evidence_id=evidence_id, name="otif_trend", sql=sql,
                          title="Tren OTIF harian (tanggal janji kirim)")
    # Evidence keeps the first 50 days; facts use every day.
    evidence.truncated = len(rows) > EVIDENCE_ROW_CAP
    period = fmt_period(f)
    facts = [scope_fact(f)]
    due = sum(int(r["due"]) for r in rows)
    otif = sum(int(r["otif"]) for r in rows)
    if due == 0:
        facts.append(f"OTIF N/A untuk seluruh periode {period} (tidak ada shipment due).")
        return TemplateResult(evidence=evidence, facts=facts)
    facts.append(f"OTIF periode {period}: {fmt_pct(pct(otif, due))} ({fmt_int(otif)} dari {fmt_int(due)} "
                 f"shipment due), {len(rows)} hari.")
    active = [r for r in rows if int(r["due"]) > 0]
    worst = min(active, key=lambda r: (float(r["otif_pct"]), r["day"]))
    best = max(active, key=lambda r: (float(r["otif_pct"]), r["day"]))
    facts.append(f"OTIF harian terendah: {fmt_date(worst['day'])} {fmt_pct(worst['otif_pct'])} "
                 f"({fmt_int(worst['otif'])} dari {fmt_int(worst['due'])} shipment due).")
    facts.append(f"OTIF harian tertinggi: {fmt_date(best['day'])} {fmt_pct(best['otif_pct'])} "
                 f"({fmt_int(best['otif'])} dari {fmt_int(best['due'])} shipment due).")
    empty = len(rows) - len(active)
    if empty:
        facts.append(f"{fmt_int(empty)} hari tanpa shipment due (OTIF N/A pada hari tersebut, bukan 0%).")
    if len(rows) > EVIDENCE_ROW_CAP:
        facts.append(f"Evidence hanya memuat {EVIDENCE_ROW_CAP} hari pertama; angka periode dihitung dari semua hari.")
    return TemplateResult(evidence=evidence, facts=facts)


# ---------------------------------------------------------------- registry

TemplateFn = Callable[..., TemplateResult]


@dataclass(frozen=True)
class KpiTemplate:
    """Callable registry entry: ``TEMPLATES[name](conn, filters, evidence_id="A1")``."""

    name: str
    description: str
    fn: TemplateFn

    def __call__(self, conn: Any, f: ResolvedFilters, *, evidence_id: str) -> TemplateResult:
        return self.fn(conn, f, evidence_id=evidence_id)


TEMPLATES: dict[str, KpiTemplate] = {
    t.name: t for t in (
        KpiTemplate("kpi_summary", "Ringkasan KPI utama: OTIF, fill rate, delay rate, shipment terlambat, "
                    "supplier OTD/in-full, stockout risk, nilai inventory (sama dengan Overview).", kpi_summary),
        KpiTemplate("stockout_top", "10 SKU-lokasi dengan shortfall terbesar vs safety stock dalam proyeksi 7 hari "
                    "(AT_RISK/CRITICAL) beserta available, inbound terkonfirmasi, forecast.", stockout_top),
        KpiTemplate("inventory_health", "Kesehatan stok per kategori (jumlah dan % SKU-lokasi aman/OK) serta "
                    "daftar SKU-lokasi paling aman berdasarkan stock cover dan surplus safety stock.", inventory_health),
        KpiTemplate("late_breakdown", "Late rate per carrier, warehouse asal, region tujuan; jumlah kode alasan "
                    "keterlambatan dan scan gap di antara shipment terlambat (asosiasi, bukan kausalitas).",
                    late_breakdown),
        KpiTemplate("supplier_performance", "OTD dan in-full per supplier (terpisah, dengan denominator), "
                    "terburuk dulu, plus score band DEC-004.", supplier_performance),
        KpiTemplate("po_overdue_partial", "Line PO overdue dan PARTIAL: qty dipesan/diterima/outstanding, "
                    "status header vs status line.", po_overdue_partial),
        KpiTemplate("otif_trend", "Tren OTIF dan delay rate harian berdasarkan tanggal janji kirim.", otif_trend),
    )
}

__all__ = ["ASSOCIATION", "KpiTemplate", "TEMPLATES", "fmt_date", "fmt_idr", "fmt_int", "fmt_pct", "fmt_period",
           "inventory_health", "kpi_summary", "late_breakdown", "otif_trend", "po_overdue_partial", "stockout_top",
           "supplier_performance"]
