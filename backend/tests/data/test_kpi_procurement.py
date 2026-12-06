"""Supplier OTD eligibility, scorecard and score bands (DEC-004), PO open risk."""
from __future__ import annotations

from decimal import Decimal

import pytest

pytestmark = pytest.mark.db

PO_LINE_COLS = [
    "po_line_id", "po_id", "supplier_id", "supplier_name", "warehouse_id", "region", "sku_id", "category",
    "ordered_qty", "received_qty", "outstanding_qty", "promised_receipt_date", "actual_receipt_date",
    "line_status", "po_status", "is_cancelled", "is_eligible", "is_on_time", "is_in_full",
    "lead_time_variance_days",
]
SCORECARD_COLS = [
    "supplier_id", "supplier_name", "supplier_category", "region", "po_count", "eligible_lines",
    "on_time_lines", "in_full_lines", "otd_pct", "in_full_pct", "avg_lead_time_variance_days",
    "avg_delay_days", "short_receipt_qty", "score_band",
]


def _lines(conn) -> dict[str, dict]:
    rows = conn.execute("SELECT * FROM analytics.v_po_line_performance").fetchall()
    return {r["po_line_id"]: r for r in rows}


def _scorecard(conn) -> dict[str, dict]:
    rows = conn.execute("SELECT * FROM analytics.v_supplier_scorecard").fetchall()
    return {r["supplier_id"]: r for r in rows}


def test_columns_match_contract(kpi_conn):
    for view, expected in (
        ("v_po_line_performance", PO_LINE_COLS),
        ("v_supplier_scorecard", SCORECARD_COLS),
        ("v_po_open_risk", PO_LINE_COLS + ["is_overdue"]),
    ):
        desc = kpi_conn.execute(f"SELECT * FROM analytics.{view} LIMIT 0").description
        assert [d.name for d in desc] == expected


def test_eligibility_excludes_future_open_and_cancelled_lines(kpi_conn):
    lines = _lines(kpi_conn)
    eligible = {k for k, v in lines.items() if v["is_eligible"]}
    assert eligible == {
        "POL-A1", "POL-A4",
        "POL-B1", "POL-B2", "POL-B3", "POL-B4",
        "POL-C1", "POL-C2", "POL-C6",
    }
    # Future open lines, a line promised exactly on AS_OF, and cancelled lines are out.
    for k in ("POL-A2", "POL-C3", "POL-C4", "POL-C5", "POL-D2", "POL-A3", "POL-D1"):
        assert not lines[k]["is_eligible"], k
    assert lines["POL-A3"]["is_cancelled"] and lines["POL-A3"]["outstanding_qty"] == 0


def test_line_flags_and_variance(kpi_conn):
    lines = _lines(kpi_conn)
    assert lines["POL-A1"]["lead_time_variance_days"] == -1
    assert lines["POL-B4"]["lead_time_variance_days"] == 4 and not lines["POL-B4"]["is_on_time"]
    assert lines["POL-C1"]["is_on_time"] is False and lines["POL-C1"]["is_in_full"] is False
    assert lines["POL-C2"]["lead_time_variance_days"] is None
    assert lines["POL-C6"]["is_on_time"] and not lines["POL-C6"]["is_in_full"]
    assert lines["POL-C1"]["outstanding_qty"] == 40


def test_supplier_scorecard_values(kpi_conn):
    sc = _scorecard(kpi_conn)
    a, b, c, d = sc["SUP-A"], sc["SUP-B"], sc["SUP-C"], sc["SUP-D"]

    assert (a["eligible_lines"], a["on_time_lines"], a["in_full_lines"]) == (2, 2, 2)
    assert (a["otd_pct"], a["in_full_pct"], a["score_band"]) == (Decimal("100.00"), Decimal("100.00"), "GOOD")
    assert a["avg_lead_time_variance_days"] == Decimal("-3.00") and a["avg_delay_days"] == 0
    assert a["po_count"] == 1 and a["short_receipt_qty"] == 0

    assert (b["eligible_lines"], b["on_time_lines"], b["in_full_lines"]) == (4, 3, 4)
    assert (b["otd_pct"], b["in_full_pct"], b["score_band"]) == (Decimal("75.00"), Decimal("100.00"), "WATCH")
    assert b["avg_lead_time_variance_days"] == Decimal("0.75") and b["avg_delay_days"] == Decimal("1.00")

    assert (c["eligible_lines"], c["on_time_lines"], c["in_full_lines"]) == (3, 1, 0)
    assert (c["otd_pct"], c["in_full_pct"], c["score_band"]) == (Decimal("33.33"), Decimal("0.00"), "POOR")
    assert c["short_receipt_qty"] == 40 + 80 + 40
    assert c["avg_delay_days"] == Decimal("2.00")  # (1 + 5 + 0) / 3
    assert c["avg_lead_time_variance_days"] == Decimal("-1.00")  # (1 + -3) / 2

    assert d["eligible_lines"] == 0 and d["po_count"] == 0
    assert d["otd_pct"] is None and d["in_full_pct"] is None and d["score_band"] == "NA"


@pytest.mark.parametrize(
    ("otd", "in_full", "eligible", "band"),
    [
        ("90", "95", 1, "GOOD"),
        ("100", "100", 5, "GOOD"),
        ("89.999", "100", 5, "WATCH"),
        ("90", "94.999", 5, "WATCH"),
        ("75", "85", 5, "WATCH"),
        ("74.999", "100", 5, "POOR"),
        ("100", "84.999", 5, "POOR"),
        ("0", "0", 5, "POOR"),
        (None, None, 0, "NA"),
    ],
)
def test_score_band_thresholds(kpi_conn, otd, in_full, eligible, band):
    r = kpi_conn.execute(
        "SELECT analytics.score_band(%s::numeric, %s::numeric, %s::bigint) AS b", (otd, in_full, eligible)
    ).fetchone()
    assert r["b"] == band


def test_po_open_risk(kpi_conn):
    rows = kpi_conn.execute("SELECT * FROM analytics.v_po_open_risk").fetchall()
    by_id = {r["po_line_id"]: r for r in rows}
    assert set(by_id) == {"POL-A2", "POL-C1", "POL-C2", "POL-C3", "POL-C4", "POL-C5", "POL-C6", "POL-D2"}
    assert {k for k, v in by_id.items() if v["is_overdue"]} == {"POL-C1", "POL-C2"}
