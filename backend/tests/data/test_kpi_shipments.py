"""KPI-001..005 on analytics.v_shipment_performance / v_daily_kpi_trend.

Fixture (data/test_fixtures/kpi_*), AS_OF = 2026-12-06:
  SHP-1 on time, full            -> OTIF
  SHP-2 late (+2d), full         -> due, late, not OTIF        (KPI-002)
  SHP-3 on time, 8/10 delivered  -> due, not late, not OTIF    (KPI-003)
  SHP-4 cancelled                -> excluded                   (KPI-004)
  SHP-5 promised 12-03, open     -> due, late 3d, not OTIF     (KPI-005)
  SHP-6 promised 12-10, open     -> not due
  SHP-7 early, 2 lines full      -> OTIF
  SHP-8 promised = AS_OF, open   -> not due (promised < AS_OF is false)
"""
from __future__ import annotations

import datetime as dt

import pytest

pytestmark = pytest.mark.db


def _rows(conn) -> dict[str, dict]:
    rows = conn.execute("SELECT * FROM analytics.v_shipment_performance ORDER BY shipment_id").fetchall()
    return {r["shipment_id"]: r for r in rows}


def test_as_of_date_comes_from_metadata(kpi_conn):
    assert kpi_conn.execute("SELECT analytics.as_of_date() AS d").fetchone()["d"] == dt.date(2026, 12, 6)


def test_view_columns_match_contract(kpi_conn):
    cols = [d.name for d in kpi_conn.execute("SELECT * FROM analytics.v_shipment_performance LIMIT 0").description]
    assert cols == [
        "shipment_id", "sales_order_id", "customer_id", "warehouse_id", "warehouse_name", "region",
        "destination_city", "destination_region", "carrier_name", "transport_mode", "dispatch_date",
        "promised_delivery_date", "actual_delivery_date", "status", "delay_reason_code", "ordered_qty",
        "shipped_qty", "delivered_qty", "categories", "is_cancelled", "is_due", "is_on_time", "is_in_full",
        "is_otif", "is_late", "delay_days", "event_count", "has_scan_gap",
    ]


def test_kpi_001_otif_numerator_and_denominator(kpi_conn):
    r = kpi_conn.execute(
        "SELECT count(*) FILTER (WHERE is_otif) AS num, count(*) FILTER (WHERE is_due) AS den "
        "FROM analytics.v_shipment_performance"
    ).fetchone()
    assert (r["num"], r["den"]) == (2, 5)
    rows = _rows(kpi_conn)
    assert {k for k, v in rows.items() if v["is_otif"]} == {"SHP-1", "SHP-7"}
    assert {k for k, v in rows.items() if v["is_due"]} == {"SHP-1", "SHP-2", "SHP-3", "SHP-5", "SHP-7"}


def test_kpi_002_late_but_in_full_is_not_otif(kpi_conn):
    r = _rows(kpi_conn)["SHP-2"]
    assert r["is_due"] and r["is_in_full"] and not r["is_on_time"]
    assert r["is_late"] and not r["is_otif"]
    assert r["delay_days"] == 2


def test_kpi_003_on_time_but_short_is_not_otif(kpi_conn):
    r = _rows(kpi_conn)["SHP-3"]
    assert r["is_due"] and r["is_on_time"] and not r["is_in_full"]
    assert not r["is_otif"] and not r["is_late"]
    assert (r["ordered_qty"], r["delivered_qty"]) == (10, 8)
    assert r["delay_days"] == 0


def test_kpi_004_cancelled_excluded(kpi_conn):
    r = _rows(kpi_conn)["SHP-4"]
    assert r["is_cancelled"]
    assert not r["is_due"] and not r["is_otif"] and not r["is_late"]


def test_kpi_005_overdue_undelivered_is_failure(kpi_conn):
    r = _rows(kpi_conn)["SHP-5"]
    assert r["actual_delivery_date"] is None
    assert r["is_due"] and r["is_late"] and not r["is_otif"]
    assert r["delay_days"] == 3  # AS_OF 12-06 - promised 12-03


def test_future_and_as_of_day_open_shipments_not_due(kpi_conn):
    rows = _rows(kpi_conn)
    for sid in ("SHP-6", "SHP-8"):
        assert not rows[sid]["is_due"] and not rows[sid]["is_late"] and rows[sid]["delay_days"] == 0


def test_delay_rate_and_late_count(kpi_conn):
    r = kpi_conn.execute(
        "SELECT count(*) FILTER (WHERE is_late) AS late, count(*) FILTER (WHERE is_due) AS due "
        "FROM analytics.v_shipment_performance"
    ).fetchone()
    assert (r["late"], r["due"]) == (2, 5)


def test_fill_rate_inputs_exclude_cancelled(kpi_conn):
    r = kpi_conn.execute(
        "SELECT sum(delivered_qty) AS d, sum(ordered_qty) AS o FROM analytics.v_shipment_performance "
        "WHERE NOT is_cancelled AND promised_delivery_date BETWEEN DATE '2026-11-07' AND DATE '2026-12-06'"
    ).fetchone()
    # SHP-1 10/10, SHP-2 20/20, SHP-3 8/10, SHP-5 0/7, SHP-7 9/9, SHP-8 0/2 (SHP-6 out of range)
    assert (r["d"], r["o"]) == (47, 58)


def test_categories_and_origin_region(kpi_conn):
    rows = _rows(kpi_conn)
    assert rows["SHP-7"]["categories"] == ["beverages", "household"]
    assert rows["SHP-1"]["region"] == "Jawa" and rows["SHP-6"]["region"] == "Sumatra"
    assert rows["SHP-1"]["customer_id"] == "CUS-1"


def test_scan_gap_and_event_count(kpi_conn):
    rows = _rows(kpi_conn)
    gaps = {k for k, v in rows.items() if v["has_scan_gap"]}
    # SHP-2 delivered w/o OUT_FOR_DELIVERY; SHP-5 delayed and SHP-8 in transit w/o DISPATCHED.
    assert gaps == {"SHP-2", "SHP-5", "SHP-8"}
    assert rows["SHP-1"]["event_count"] == 4 and rows["SHP-8"]["event_count"] == 0


def test_daily_kpi_trend(kpi_conn):
    rows = kpi_conn.execute(
        "SELECT * FROM analytics.v_daily_kpi_trend ORDER BY day, warehouse_id"
    ).fetchall()
    cols = list(rows[0].keys())
    assert cols == ["day", "warehouse_id", "region", "due_count", "otif_count", "late_count",
                    "ordered_qty", "delivered_qty"]
    by_key = {(r["day"], r["warehouse_id"]): r for r in rows}
    d1 = by_key[(dt.date(2026, 12, 1), "WH-A")]  # SHP-1, SHP-2 (SHP-4 cancelled excluded)
    assert (d1["due_count"], d1["otif_count"], d1["late_count"]) == (2, 1, 1)
    assert (d1["ordered_qty"], d1["delivered_qty"]) == (30, 30)
    assert sum(r["due_count"] for r in rows) == 5
    assert sum(r["otif_count"] for r in rows) == 2
