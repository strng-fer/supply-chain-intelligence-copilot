"""KPI-006/007 and confirmed-inbound rules on v_inventory_latest / v_inventory_risk_7d.

AS_OF = 2026-12-06. inventory_snapshots.inbound_open_units is 9999 in every
fixture row that matters, so any use of it would blow up the projections.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

pytestmark = pytest.mark.db

LATEST_COLS = [
    "warehouse_id", "warehouse_name", "region", "sku_id", "sku_name", "category", "uom", "snapshot_date",
    "on_hand_units", "reserved_units", "available_units", "safety_stock_units", "unit_cost_idr",
    "inventory_value_idr",
]
RISK_COLS = LATEST_COLS + [
    "confirmed_inbound_7d", "forecast_7d", "avg_daily_forecast", "stock_cover_days",
    "projected_available_7d", "shortfall_vs_safety", "risk_status",
]


def _risk(conn) -> dict[tuple[str, str], dict]:
    rows = conn.execute("SELECT * FROM analytics.v_inventory_risk_7d").fetchall()
    return {(r["warehouse_id"], r["sku_id"]): r for r in rows}


def test_columns_match_contract(kpi_conn):
    for view, expected in (("v_inventory_latest", LATEST_COLS), ("v_inventory_risk_7d", RISK_COLS)):
        desc = kpi_conn.execute(f"SELECT * FROM analytics.{view} LIMIT 0").description
        assert [d.name for d in desc] == expected


def test_kpi_007_inventory_value_uses_latest_snapshot_only(kpi_conn):
    rows = kpi_conn.execute("SELECT * FROM analytics.v_inventory_latest").fetchall()
    latest = {(r["warehouse_id"], r["sku_id"]): r for r in rows}
    a1 = latest[("WH-A", "SKU-1")]
    # 12-07 snapshot is after AS_OF and ignored; 12-05 is older.
    assert a1["snapshot_date"] == dt.date(2026, 12, 6)
    assert (a1["on_hand_units"], a1["available_units"], a1["inventory_value_idr"]) == (100, 90, 100_000)
    b1 = latest[("WH-B", "SKU-1")]
    assert b1["snapshot_date"] == dt.date(2026, 12, 4) and b1["inventory_value_idr"] == 40_000
    total = kpi_conn.execute("SELECT sum(inventory_value_idr) AS v FROM analytics.v_inventory_latest").fetchone()
    assert total["v"] == 240_000
    assert len(rows) == 5


def test_kpi_006_zero_forecast_gives_null_stock_cover(kpi_conn):
    risk = _risk(kpi_conn)
    for key in (("WH-A", "SKU-2"), ("WH-B", "SKU-3")):  # no rows / all-zero rows
        r = risk[key]
        assert r["forecast_7d"] == 0 and r["avg_daily_forecast"] == 0
        assert r["stock_cover_days"] is None


def test_forecast_window_is_as_of_plus_1_to_7(kpi_conn):
    r = _risk(kpi_conn)[("WH-A", "SKU-1")]
    # 1000 on AS_OF and 1000 on AS_OF+8 are outside the window.
    assert r["forecast_7d"] == 70
    assert r["avg_daily_forecast"] == Decimal("10.00")
    assert r["stock_cover_days"] == Decimal("9.00")  # 90 / 10


def test_confirmed_inbound_excludes_inbound_open_units_and_out_of_window(kpi_conn):
    risk = _risk(kpi_conn)
    # WH-A/SKU-1: POL-A2 OPEN 12-10 (50). POL-A4 RECEIVED in window excluded.
    assert risk[("WH-A", "SKU-1")]["confirmed_inbound_7d"] == 50
    # WH-B/SKU-1: POL-C4 IN_TRANSIT 12-13 = AS_OF+7 (25) + POL-C6 PARTIAL 12-08 (60-20=40).
    # POL-C5 at AS_OF+8 and past-due POL-C1/POL-C2 excluded.
    assert risk[("WH-B", "SKU-1")]["confirmed_inbound_7d"] == 65
    # WH-B/SKU-2: POL-D2 OPEN (15); cancelled POL-D1 excluded.
    assert risk[("WH-B", "SKU-2")]["confirmed_inbound_7d"] == 15
    # WH-B/SKU-3: POL-C3 promised exactly AS_OF -> window is (AS_OF, AS_OF+7].
    assert risk[("WH-B", "SKU-3")]["confirmed_inbound_7d"] == 0
    assert risk[("WH-A", "SKU-2")]["confirmed_inbound_7d"] == 0


def test_projection_shortfall_and_risk_status(kpi_conn):
    risk = _risk(kpi_conn)
    expected = {
        # key: (projected, shortfall, status)
        ("WH-A", "SKU-1"): (90 + 50 - 70, 70 - 50, "OK"),
        ("WH-A", "SKU-2"): (25, 25 - 20, "OK"),
        ("WH-B", "SKU-1"): (40 + 65 - 140, -35 - 50, "CRITICAL"),
        ("WH-B", "SKU-2"): (20 + 15 - 21, 14 - 20, "AT_RISK"),
        ("WH-B", "SKU-3"): (0, -10, "AT_RISK"),
    }
    actual = {k: (r["projected_available_7d"], r["shortfall_vs_safety"], r["risk_status"]) for k, r in risk.items()}
    assert actual == expected
    stockout = sum(1 for r in risk.values() if r["risk_status"] in ("AT_RISK", "CRITICAL"))
    assert stockout == 3
