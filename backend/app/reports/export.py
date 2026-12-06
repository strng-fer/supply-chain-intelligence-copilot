"""Markdown / CSV exports rendered only from the stored report content (REP-004).

Missing KPI values render as "N/A" (REP-003). Both formats include the
synthetic-data disclaimer.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from app.reports.format import NA, fmt_change, fmt_date, fmt_decimal, fmt_int, fmt_pct, fmt_value

CSV_COLUMNS = ("section", "key", "label", "unit", "current", "previous", "abs_change", "rel_change_pct",
               "numerator", "denominator", "status", "note")


def _md(text: Any) -> str:
    """Escape table-breaking characters in a markdown cell."""
    return str(text if text is not None else NA).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _filters_text(filters: dict[str, Any]) -> str:
    return (f"Region: {filters.get('region') or 'Semua'}; Gudang: {filters.get('warehouse_id') or 'Semua'}; "
            f"Kategori: {filters.get('category') or 'Semua'}")


def _period_text(period: dict[str, Any] | None) -> str:
    if not period:
        return "Tidak ada"
    return f"{fmt_date(period['date_from'])} s.d. {fmt_date(period['date_to'])} ({period['days']} hari)"


def to_markdown(content: dict[str, Any]) -> str:
    out: list[str] = [f"# {content['title']}", "", f"> {content['disclaimer']}", ""]
    fresh = content.get("data_freshness") or {}
    out += [
        f"- Periode: {_period_text(content.get('period'))}",
        f"- Periode pembanding: {_period_text(content.get('comparison_period'))}",
        f"- Filter: {_filters_text(content.get('filters') or {})}",
        f"- Dibuat: {content.get('generated_at')}",
        f"- As-of data: {fmt_date(content.get('as_of_date'))}",
        f"- Snapshot persediaan terakhir: {fmt_date(fresh.get('latest_inventory_snapshot'))}",
        "",
        "## Ringkasan eksekutif",
        "",
        *[f"- {b}" for b in content.get("summary_bullets", [])],
        "",
        "## KPI",
        "",
        "| KPI | Saat ini | Pembanding | Perubahan | Perubahan relatif | Pembilang / Penyebut | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for k in content.get("kpis", []):
        rel = NA if k.get("rel_change") is None else fmt_decimal(k["rel_change"]) + "%"
        ratio = f"{fmt_int(k['numerator']) if k.get('numerator') is not None else NA} / " \
                f"{fmt_int(k['denominator']) if k.get('denominator') is not None else NA}"
        out.append("| " + " | ".join(_md(x) for x in (
            k["label"], fmt_value(k.get("current"), k["unit"]), fmt_value(k.get("previous"), k["unit"]),
            fmt_change(k.get("abs_change"), k["unit"]), rel, ratio, k["status"].upper(),
        )) + " |")
    notes = sorted({k["note"] for k in content.get("kpis", []) if k.get("note")})
    out += [""] + [f"_Catatan: {n}_" for n in notes] + [""]

    exc = content.get("exceptions") or {}
    out += ["## Exceptions", "", "### Risiko stockout 7 hari (top 10)", ""]
    rows = exc.get("stockout_risk") or []
    if rows:
        out += ["| Gudang | SKU | Produk | Status | Proyeksi 7h | Safety stock | Shortfall |", "|---|---|---|---|---|---|---|"]
        out += ["| " + " | ".join(_md(x) for x in (r["warehouse_id"], r["sku_id"], r["sku_name"], r["risk_status"],
                                                   fmt_int(r["projected_available_7d"]), fmt_int(r["safety_stock_units"]),
                                                   fmt_int(r["shortfall_vs_safety"]))) + " |" for r in rows]
    else:
        out.append("Tidak ada SKU berisiko untuk filter ini.")
    out += ["", "### Pengiriman terlambat (top 10)", ""]
    rows = exc.get("late_shipments") or []
    if rows:
        out += ["| Shipment | Gudang asal | Tujuan | Carrier | Janji kirim | Status | Hari terlambat |",
                "|---|---|---|---|---|---|---|"]
        out += ["| " + " | ".join(_md(x) for x in (r["shipment_id"], r["warehouse_id"], r["destination_city"],
                                                   r["carrier_name"], fmt_date(r["promised_delivery_date"]),
                                                   r["status"], fmt_int(r["delay_days"]))) + " |" for r in rows]
    else:
        out.append("Tidak ada pengiriman terlambat pada periode ini.")
    out += ["", "### Supplier band POOR", ""]
    rows = exc.get("poor_suppliers") or []
    if rows:
        out += ["| Supplier | Nama | Baris layak | OTD | In-full |", "|---|---|---|---|---|"]
        out += ["| " + " | ".join(_md(x) for x in (r["supplier_id"], r["supplier_name"], fmt_int(r["eligible_lines"]),
                                                   fmt_pct(r["otd_pct"]), fmt_pct(r["in_full_pct"]))) + " |" for r in rows]
    else:
        out.append("Tidak ada supplier band POOR.")
    out += ["", "## Hipotesis penyebab", ""]
    hyps = content.get("hypotheses") or []
    out += [f"- {h.get('text', h) if isinstance(h, dict) else h}" for h in hyps] if hyps else [
        "Tidak ada hipotesis otomatis; laporan ini hanya memuat fakta deterministik."]
    out += ["", "## Tindak lanjut", "", *[f"- [ ] {x}" for x in content.get("follow_ups", [])], "",
            "---", "", f"_{content['disclaimer']}_", ""]
    return "\n".join(out)


def _csv_cell(value: Any) -> Any:
    if value is None:
        return NA
    if isinstance(value, str) and value[:1] in ("=", "+", "@", "\t", "\r") or (
        isinstance(value, str) and value[:1] == "-" and not value[1:2].isdigit()
    ):
        return "'" + value  # neutralise spreadsheet formulas
    return value


def to_csv(content: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)

    def row(section: str, key: Any, label: Any, **kw: Any) -> None:
        values = {"section": section, "key": key, "label": label, **kw}
        w.writerow([_csv_cell(values.get(c)) if c in values else "" for c in CSV_COLUMNS])

    row("disclaimer", "disclaimer", content["disclaimer"])
    row("report", "title", content["title"])
    p, cp = content.get("period") or {}, content.get("comparison_period")
    row("report", "period", f"{p.get('date_from')}..{p.get('date_to')}")
    row("report", "comparison_period", f"{cp['date_from']}..{cp['date_to']}" if cp else None)
    row("report", "filters", _filters_text(content.get("filters") or {}))
    row("report", "as_of_date", content.get("as_of_date"))
    row("report", "generated_at", content.get("generated_at"))
    for k in content.get("kpis", []):
        row("kpi", k["key"], k["label"], unit=k["unit"], current=k.get("current"), previous=k.get("previous"),
            abs_change=k.get("abs_change"), rel_change_pct=k.get("rel_change"), numerator=k.get("numerator"),
            denominator=k.get("denominator"), status=k["status"], note=k.get("note") or "")
    for i, b in enumerate(content.get("summary_bullets", []), 1):
        row("summary", i, b)
    exc = content.get("exceptions") or {}
    for r in exc.get("stockout_risk") or []:
        row("exception_stockout", f"{r['warehouse_id']}/{r['sku_id']}", r["sku_name"], unit="count",
            current=r["shortfall_vs_safety"], status=r["risk_status"], note="shortfall_vs_safety")
    for r in exc.get("late_shipments") or []:
        row("exception_late_shipment", r["shipment_id"], r["carrier_name"], unit="days", current=r["delay_days"],
            status=r["status"], note="delay_days")
    for r in exc.get("poor_suppliers") or []:
        row("exception_poor_supplier", r["supplier_id"], r["supplier_name"], unit="%", current=r["otd_pct"],
            status=r["score_band"], note="otd_pct")
    for i, x in enumerate(content.get("follow_ups", []), 1):
        row("follow_up", i, x)
    row("disclaimer", "disclaimer", content["disclaimer"])
    return buf.getvalue()
