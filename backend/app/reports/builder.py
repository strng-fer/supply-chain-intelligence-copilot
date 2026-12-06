"""Weekly report builder: deterministic KPI services + templated Bahasa Indonesia text (no LLM)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters
from app.analytics.kpis import inventory_kpis, shipment_kpis, supplier_kpis
from app.analytics.overview import top_delayed, top_stockout
from app.analytics.query import scalar
from app.analytics.scorecard import supplier_scorecard
from app.domain.reference import dataset_metadata, disclaimer_text
from app.reports.format import fmt_date, fmt_decimal, fmt_idr, fmt_int, fmt_pct

WEEKLY_DAYS = 7
EXCEPTION_LIMIT = 10

# (key, source, comparable across periods)
REPORT_KPIS: tuple[tuple[str, str, bool], ...] = (
    ("otif", "shipment", True),
    ("fill_rate", "shipment", True),
    ("delay_rate", "shipment", True),
    ("delayed_shipments", "shipment", True),
    ("supplier_otd", "supplier", True),
    ("supplier_in_full", "supplier", True),
    ("stockout_risk_count", "inventory", False),
    ("inventory_value_idr", "inventory", False),
)
POINT_IN_TIME_NOTE = "Posisi per AS_OF (7 hari ke depan); tidak dibandingkan antar periode."


def comparison_period(f: ResolvedFilters) -> ResolvedFilters:
    """Preceding period of equal length, ending the day before date_from."""
    length = f.span_days
    return f.with_period(f.date_from - timedelta(days=length), f.date_from - timedelta(days=1))


def _period(f: ResolvedFilters) -> dict[str, Any]:
    return {"date_from": f.date_from.isoformat(), "date_to": f.date_to.isoformat(), "days": f.span_days}


def _changes(current: Any, previous: Any) -> tuple[float | None, float | None]:
    if current is None or previous is None:
        return None, None
    abs_change = round(float(current) - float(previous), 2)
    rel_change = round(100.0 * abs_change / float(previous), 2) if float(previous) != 0 else None
    return abs_change, rel_change


def _kpi_sets(session: Session, f: ResolvedFilters) -> dict[str, dict[str, Any]]:
    return {"shipment": shipment_kpis(session, f), "supplier": supplier_kpis(session, f)}


def build_kpi_rows(session: Session, f: ResolvedFilters, prev: ResolvedFilters | None) -> tuple[list[dict], dict]:
    cur_sets = {**_kpi_sets(session, f), "inventory": inventory_kpis(session, f)}
    prev_sets = _kpi_sets(session, prev) if prev else None
    rows: list[dict[str, Any]] = []
    for key, source, comparable in REPORT_KPIS:
        cur = cur_sets[source][key]
        previous = prev_sets[source][key]["value"] if (prev_sets and comparable) else None
        abs_change, rel_change = _changes(cur["value"], previous)
        rows.append({
            "key": key,
            "label": cur["label"],
            "unit": cur["unit"],
            "current": cur["value"],
            "previous": previous,
            "abs_change": abs_change,
            "rel_change": rel_change,
            "numerator": cur["numerator"],
            "denominator": cur["denominator"],
            "status": cur["status"],
            "definition": cur["definition"],
            "note": None if comparable else POINT_IN_TIME_NOTE,
        })
    return rows, cur_sets


def _trend_words(row: dict[str, Any]) -> str:
    if row["abs_change"] is None:
        return ""
    if row["abs_change"] > 0:
        word = "naik"
    elif row["abs_change"] < 0:
        word = "turun"
    else:
        return f", tidak berubah dibanding periode pembanding ({fmt_pct(row['previous'])})"
    return (f", {word} {fmt_decimal(abs(row['abs_change']))} poin persentase dibanding periode pembanding "
            f"({fmt_pct(row['previous'])})")


def summary_bullets(kpis: dict[str, dict[str, Any]], inv: dict[str, Any], poor_count: int, as_of) -> list[str]:
    otif, delay, stock, sotd, value = (kpis["otif"], kpis["delay_rate"], kpis["stockout_risk_count"],
                                       kpis["supplier_otd"], kpis["inventory_value_idr"])
    bullets: list[str] = []
    if otif["status"] == "ok":
        bullets.append(f"OTIF {fmt_pct(otif['current'])} ({fmt_int(otif['numerator'])} dari "
                       f"{fmt_int(otif['denominator'])} pengiriman jatuh tempo){_trend_words(otif)}.")
    else:
        bullets.append("OTIF: N/A — tidak ada pengiriman jatuh tempo pada periode ini.")
    if delay["status"] == "ok":
        bullets.append(f"{fmt_int(delay['numerator'])} pengiriman terlambat dari {fmt_int(delay['denominator'])} "
                       f"yang jatuh tempo (tingkat keterlambatan {fmt_pct(delay['current'])}){_trend_words(delay)}.")
    else:
        bullets.append("Tingkat keterlambatan: N/A — tidak ada pengiriman jatuh tempo pada periode ini.")
    if stock["status"] == "ok":
        bullets.append(f"{fmt_int(stock['current'])} kombinasi SKU–gudang berisiko stockout dalam 7 hari per "
                       f"{fmt_date(as_of)} ({fmt_int(inv['critical_count']['value'])} berstatus CRITICAL).")
    else:
        bullets.append("Risiko stockout: N/A — tidak ada posisi persediaan untuk filter ini.")
    if sotd["status"] == "ok":
        bullets.append(f"Supplier OTD {fmt_pct(sotd['current'])} dari {fmt_int(sotd['denominator'])} baris PO yang "
                       f"layak dinilai; {fmt_int(poor_count)} supplier berada di band POOR.")
    else:
        bullets.append("Supplier OTD: N/A — tidak ada baris PO yang layak dinilai pada periode ini.")
    if value["status"] == "ok":
        bullets.append(f"Nilai persediaan per {fmt_date(as_of)}: {fmt_idr(value['current'])}.")
    return bullets[:5]


def follow_ups(kpis: dict[str, dict[str, Any]], late: list[dict], stockout: list[dict], poor: list[dict]) -> list[str]:
    items: list[str] = []
    if late:
        items.append(f"Tinjau {len(late)} pengiriman terlambat teratas dan terapkan SOP eskalasi pengiriman "
                     "(sop_shipment_escalation).")
        if any(r.get("has_scan_gap") for r in late):
            items.append("Lengkapi/verifikasi scan event pada pengiriman yang memiliki data gap sebelum menyimpulkan "
                         "penyebab keterlambatan.")
    if stockout:
        items.append("Verifikasi stok fisik dan PO masuk untuk SKU berisiko stockout sesuai SOP replenishment "
                     "(sop_inventory_replenishment).")
    if poor:
        items.append("Jadwalkan review kinerja dengan supplier band POOR sesuai SOP scorecard supplier "
                     "(sop_supplier_scorecard).")
    if any(k["status"] == "na" for k in kpis.values()):
        items.append("Periksa KPI berstatus N/A: tidak ada data sumber untuk filter/periode ini.")
    items.append("Konfirmasi angka dengan pemilik data sebelum tindakan operasional; laporan memakai data sintetis demo.")
    return items


def _title(f: ResolvedFilters) -> str:
    scope = [s for s in (f.region, f.warehouse_id, f.category) if s]
    suffix = f" — {' / '.join(scope)}" if scope else ""
    return f"Laporan Kinerja Mingguan {fmt_date(f.date_from)} – {fmt_date(f.date_to)}{suffix}"


def build_weekly_report(session: Session, f: ResolvedFilters, *, compare: bool = True,
                        report_id: uuid.UUID | None = None) -> dict[str, Any]:
    prev = comparison_period(f) if compare else None
    kpi_rows, cur_sets = build_kpi_rows(session, f, prev)
    by_key = {r["key"]: r for r in kpi_rows}

    stockout = top_stockout(session, f, EXCEPTION_LIMIT)
    late = top_delayed(session, f, EXCEPTION_LIMIT)
    poor = [
        {k: r[k] for k in ("supplier_id", "supplier_name", "eligible_lines", "otd_pct", "in_full_pct",
                           "avg_delay_days", "score_band")}
        for r in supplier_scorecard(session, f) if r["score_band"] == "POOR"
    ][:EXCEPTION_LIMIT]

    metadata = dataset_metadata(session)
    latest_snapshot = scalar(session, "SELECT max(snapshot_date) FROM analytics.v_inventory_latest")
    return {
        "report_id": str(report_id) if report_id else None,
        "type": "weekly",
        "title": _title(f),
        "period": _period(f),
        "comparison_period": _period(prev) if prev else None,
        "filters": f.as_dict(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of_date": f.as_of_date.isoformat(),
        "data_freshness": {
            "as_of_date": f.as_of_date.isoformat(),
            "dataset_generated_at": metadata.get("generated_at"),
            "latest_inventory_snapshot": latest_snapshot.isoformat() if latest_snapshot else None,
            "note": "Dataset statis; 'hari ini' = as_of_date dataset (DEC-006).",
        },
        "kpis": kpi_rows,
        "exceptions": {"stockout_risk": stockout, "late_shipments": late, "poor_suppliers": poor},
        "summary_bullets": summary_bullets(by_key, cur_sets["inventory"], len(poor), f.as_of_date),
        "hypotheses": [],
        "follow_ups": follow_ups(by_key, late, stockout, poor),
        "disclaimer": disclaimer_text(metadata),
        "synthetic": True,
    }


__all__ = ["build_weekly_report", "comparison_period", "WEEKLY_DAYS"]
