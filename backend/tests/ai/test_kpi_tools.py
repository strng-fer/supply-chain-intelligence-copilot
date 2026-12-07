"""Deterministic KPI templates: evidence completeness, dashboard parity, N/A handling."""
from __future__ import annotations

import json
from datetime import date

import pytest

from app.ai.evidence import TemplateResult
from app.ai.tools.kpi_tools import (
    ASSOCIATION,
    TEMPLATES,
    fmt_date,
    fmt_idr,
    fmt_int,
    fmt_pct,
    kpi_summary,
    late_breakdown,
    otif_trend,
    supplier_performance,
)
from app.analytics.filters import resolve_filters
from app.analytics.kpis import OVERVIEW_KPI_KEYS, overview_kpis, supplier_kpis
from app.core.errors import ApiError

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("ai_env")]


@pytest.fixture()
def default_filters(app_conn):
    return resolve_filters(app_conn)


@pytest.fixture()
def narrow_filters(app_conn, db):
    row = db.execute("SELECT w.region, p.category FROM analytics.v_shipment_performance sp "
                     "JOIN ops.warehouses w ON w.warehouse_id = sp.warehouse_id "
                     "JOIN ops.products p ON p.category = ANY(sp.categories) "
                     "GROUP BY 1, 2 ORDER BY count(*) DESC LIMIT 1").fetchone()
    return resolve_filters(app_conn, region=row["region"], category=row["category"], default_days=60)


@pytest.fixture()
def empty_filters(app_conn):
    return resolve_filters(app_conn, date_from=date(2020, 1, 1), date_to=date(2020, 1, 7))


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_every_template_runs_with_full_evidence(app_conn, default_filters, name):
    tpl = TEMPLATES[name]
    assert tpl.description and tpl.name == name
    r = tpl(app_conn, default_filters, evidence_id="A3")
    assert isinstance(r, TemplateResult)
    e = r.evidence
    assert e.evidence_id == "A3" and e.query_id == f"tpl.{name}" and e.title
    assert "analytics." in e.sql and "ops." not in e.sql
    if name not in ("stockout_top", "inventory_health"):  # inventory risk/health is point-in-time at AS_OF (no date window)
        assert ":date_from" in e.sql
    assert e.filters == default_filters.as_dict()
    assert e.params["date_from"] == default_filters.date_from.isoformat()
    assert e.row_count >= len(e.rows) and len(e.rows) <= 50 and e.columns
    assert r.facts and r.facts[0].startswith("Cakupan filter:")
    json.dumps(r.model_dump())


@pytest.mark.parametrize("which", ["default_filters", "narrow_filters"])
def test_kpi_summary_equals_overview_kpis(app_conn, request, which):
    f = request.getfixturevalue(which)
    r = kpi_summary(app_conn, f, evidence_id="A1")
    by_key = {row["key"]: row for row in r.evidence.rows}
    expected = overview_kpis(app_conn, f)
    for key in OVERVIEW_KPI_KEYS:
        exp = {k: v for k, v in expected[key].items() if k != "definition"}
        assert by_key[key] == exp, key
    assert by_key["supplier_in_full"] == {k: v for k, v in supplier_kpis(app_conn, f)["supplier_in_full"].items()
                                          if k != "definition"}
    otif = expected["otif"]
    assert (f"OTIF {fmt_pct(otif['value'])} ({fmt_int(otif['numerator'])} dari {fmt_int(otif['denominator'])} shipment due) untuk "
            f"periode {fmt_date(f.date_from)}–{fmt_date(f.date_to)}.") in r.facts
    inv = expected["inventory_value_idr"]["value"]
    assert any(fmt_idr(inv) in fact for fact in r.facts)


@pytest.mark.parametrize("field", ["region", "warehouse_id", "category"])
def test_filter_injection_rejected_before_any_template(app_conn, field, monkeypatch):
    for name, tpl in TEMPLATES.items():
        monkeypatch.setitem(TEMPLATES, name, lambda *a, **k: pytest.fail("template must not run"))
    with pytest.raises(ApiError) as info:
        resolve_filters(app_conn, **{field: "Jawa' OR 1=1--"})
    assert info.value.status_code == 422 and info.value.code == "VALIDATION_ERROR"


def test_zero_denominator_gives_na_facts(app_conn, empty_filters):
    s = kpi_summary(app_conn, empty_filters, evidence_id="A1")
    rows = {r["key"]: r for r in s.evidence.rows}
    assert rows["otif"]["value"] is None and rows["otif"]["status"] == "na"
    assert rows["supplier_otd"]["status"] == "na"
    assert any(f.startswith("OTIF N/A") for f in s.facts)
    assert any(f.startswith("Delay rate N/A") for f in s.facts)
    assert any("Supplier OTD dan in-full N/A" in f for f in s.facts)
    assert not any(" 0,0%" in f for f in s.facts)
    for fn in (late_breakdown, otif_trend, supplier_performance):
        facts = fn(app_conn, empty_filters, evidence_id="A2").facts
        assert any("N/A" in f for f in facts), fn.__name__


def test_late_breakdown_labels_patterns_as_association(app_conn, default_filters):
    r = late_breakdown(app_conn, default_filters, evidence_id="A2")
    dims = {row["dimension"] for row in r.evidence.rows}
    assert {"overall", "carrier", "origin_warehouse", "destination_region", "delay_reason_code"} <= dims
    overall = next(row for row in r.evidence.rows if row["dimension"] == "overall")
    kpis = overview_kpis(app_conn, default_filters)
    assert overall["base_count"] == kpis["delay_rate"]["denominator"]
    assert overall["count"] == kpis["delayed_shipments"]["value"]
    carriers = [row for row in r.evidence.rows if row["dimension"] == "carrier"]
    assert sum(row["base_count"] for row in carriers) == overall["base_count"]
    pattern_facts = [f for f in r.facts if f.startswith(("Late rate tertinggi", "Kode alasan"))]
    assert pattern_facts and all(ASSOCIATION in f for f in pattern_facts)
    assert any("scan gap" in f and "data gap" in f for f in r.facts)


def test_supplier_performance_matches_supplier_kpis(app_conn, default_filters):
    r = supplier_performance(app_conn, default_filters, evidence_id="A4")
    k = supplier_kpis(app_conn, default_filters)
    rows = r.evidence.rows
    assert sum(x["eligible_lines"] for x in rows) == k["supplier_otd"]["denominator"]
    assert sum(x["on_time_lines"] for x in rows) == k["supplier_otd"]["numerator"]
    assert sum(x["in_full_lines"] for x in rows) == k["supplier_in_full"]["numerator"]
    otd = [x["otd_pct"] for x in rows]
    assert otd == sorted(otd)  # worst first
    assert any(f.startswith("Supplier OTD") and "line PO eligible" in f for f in r.facts)
    assert any(f.startswith("Supplier in-full") for f in r.facts)


def test_stockout_top_matches_inventory_risk(app_conn, default_filters):
    from app.ai.tools.kpi_tools import stockout_top
    from app.analytics.kpis import inventory_kpis

    r = stockout_top(app_conn, default_filters, evidence_id="A5")
    at_risk = inventory_kpis(app_conn, default_filters)["stockout_risk_count"]
    rows = r.evidence.rows
    assert len(rows) == min(10, at_risk["value"])
    assert r.evidence.truncated == (at_risk["value"] > 10)
    assert {"warehouse_id", "sku_id", "available_units", "confirmed_inbound_7d", "forecast_7d",
            "projected_available_7d", "safety_stock_units", "risk_status"} <= set(r.evidence.columns)
    shortfalls = [x["shortfall_vs_safety"] for x in rows]
    assert shortfalls == sorted(shortfalls)
    assert all(x["risk_status"] in ("AT_RISK", "CRITICAL") for x in rows)
    for x in rows:
        assert x["projected_available_7d"] == x["available_units"] + x["confirmed_inbound_7d"] - x["forecast_7d"]
    assert any(f"{at_risk['value']} dari {at_risk['denominator']} SKU-lokasi" in f for f in r.facts)


def test_po_overdue_partial_rows(app_conn, default_filters):
    from app.ai.tools.kpi_tools import po_overdue_partial

    r = po_overdue_partial(app_conn, default_filters, evidence_id="A6")
    rows = r.evidence.rows
    assert rows, "dataset has overdue/partial PO lines in the default window"
    for x in rows:
        assert x["is_overdue"] or x["line_status"] == "PARTIAL"
        assert x["outstanding_qty"] == max(x["ordered_qty"] - x["received_qty"], 0)
        assert "po_status" in x and "line_status" in x
    flags = [x["is_overdue"] for x in rows]
    assert flags == sorted(flags, reverse=True)  # overdue first
    assert any("line PO overdue" in f for f in r.facts)
    assert any("Status header PO dan status line" in f for f in r.facts)


def test_otif_trend_daily_rows_sum_to_kpi(app_conn, default_filters):
    r = otif_trend(app_conn, default_filters, evidence_id="A7")
    rows = r.evidence.rows
    assert len(rows) == default_filters.span_days == 30
    otif = overview_kpis(app_conn, default_filters)["otif"]
    assert sum(x["due"] for x in rows) == otif["denominator"]
    assert sum(x["otif"] for x in rows) == otif["numerator"]
    assert all(x["otif_pct"] is None for x in rows if x["due"] == 0)


def test_otif_trend_long_window_caps_evidence_rows(app_conn):
    f = resolve_filters(app_conn, default_days=90)
    r = otif_trend(app_conn, f, evidence_id="A8")
    assert r.evidence.row_count == 90 and len(r.evidence.rows) == 50 and r.evidence.truncated


def test_formatting_helpers():
    assert fmt_pct(26.04) == "26,0%" and fmt_pct(None) == "N/A"
    assert fmt_idr(12500000) == "Rp 12.500.000"
    assert fmt_date(date(2026, 12, 6)) == "06 Des 2026" and fmt_date("2026-08-01") == "01 Agu 2026"


def test_inventory_health_returns_categories_and_safest_skus(app_conn, default_filters):
    from app.ai.tools.kpi_tools import inventory_health

    r = inventory_health(app_conn, default_filters, evidence_id="A9")
    rows = r.evidence.rows
    cats = [x for x in rows if x["row_kind"] == "category"]
    safest = [x for x in rows if x["row_kind"] == "safest_sku"]
    assert cats, "expected category health rows"
    assert safest, "expected at least one OK SKU"
    assert all(x["risk_status"] == "OK" for x in safest)
    assert any("berstatus aman (OK" in f for f in r.facts)
