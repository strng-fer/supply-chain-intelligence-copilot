"""API numbers equal direct SQL over analytics views; KPI-008 cross-endpoint consistency."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.db

AS_OF = "2026-12-06"
SCENARIOS = [
    {},
    {"region": "Jawa"},
    {"warehouse_id": "WH-MDN-01", "date_from": "2026-10-01", "date_to": "2026-12-06"},
    {"category": None},  # filled with a real category in the test
    {"date_from": "2026-12-01", "date_to": "2026-12-20"},  # includes days after AS_OF
]


def _scenario(db, raw):
    p = dict(raw)
    if "category" in p:
        p["category"] = db.execute("SELECT min(category) AS c FROM ops.products").fetchone()["c"]
    return p


def _pct(n, d):
    return None if d == 0 else round(100.0 * n / d, 2)


def _ship_where(p):
    c = ["promised_delivery_date BETWEEN %(date_from)s AND %(date_to)s"]
    if p.get("region"):
        c.append("region = %(region)s")
    if p.get("warehouse_id"):
        c.append("warehouse_id = %(warehouse_id)s")
    if p.get("category"):
        c.append("%(category)s = ANY(categories)")
    return " AND ".join(c)


def _po_where(p):
    c = ["is_eligible", "promised_receipt_date BETWEEN %(date_from)s AND %(date_to)s"]
    for k in ("region", "warehouse_id", "category"):
        if p.get(k):
            c.append(f"{k} = %({k})s")
    return " AND ".join(c)


def _inv_where(p):
    c = ["true"]
    for k in ("region", "warehouse_id", "category"):
        if p.get(k):
            c.append(f"{k} = %({k})s")
    return " AND ".join(c)


@pytest.mark.parametrize("raw", SCENARIOS)
def test_overview_kpis_equal_direct_sql(client, auth, db, raw):
    p = _scenario(db, raw)
    body = client.get("/api/v1/overview", headers=auth("viewer"), params=p).json()
    q = {"date_from": p.get("date_from", "2026-11-07"), "date_to": p.get("date_to", AS_OF), **p}
    s = db.execute(f"""
        SELECT count(*) FILTER (WHERE is_due) due, count(*) FILTER (WHERE is_otif) otif,
               count(*) FILTER (WHERE is_late) late,
               coalesce(sum(ordered_qty) FILTER (WHERE NOT is_cancelled), 0) oq,
               coalesce(sum(delivered_qty) FILTER (WHERE NOT is_cancelled), 0) dq
        FROM analytics.v_shipment_performance WHERE {_ship_where(p)}""", q).fetchone()
    sup = db.execute(f"""
        SELECT count(*) n, count(*) FILTER (WHERE is_on_time) ot
        FROM analytics.v_po_line_performance WHERE {_po_where(p)}""", q).fetchone()
    inv = db.execute(f"""
        SELECT count(*) FILTER (WHERE risk_status IN ('AT_RISK','CRITICAL')) risk
        FROM analytics.v_inventory_risk_7d WHERE {_inv_where(p)}""", q).fetchone()
    val = db.execute(f"SELECT coalesce(sum(inventory_value_idr),0) v FROM analytics.v_inventory_latest "
                     f"WHERE {_inv_where(p)}", q).fetchone()
    k = body["kpis"]
    assert (k["otif"]["numerator"], k["otif"]["denominator"]) == (s["otif"], s["due"])
    assert k["otif"]["value"] == _pct(s["otif"], s["due"])
    assert k["delay_rate"]["value"] == _pct(s["late"], s["due"])
    assert k["delayed_shipments"]["value"] == (s["late"] if s["due"] else None)
    assert k["fill_rate"]["value"] == _pct(int(s["dq"]), int(s["oq"]))
    assert k["supplier_otd"]["value"] == _pct(sup["ot"], sup["n"])
    assert k["stockout_risk_count"]["value"] == inv["risk"]
    assert k["inventory_value_idr"]["value"] == int(val["v"])
    for obj in k.values():
        assert obj["status"] == ("na" if obj["value"] is None else "ok")
        assert set(obj) == {"key", "label", "value", "unit", "numerator", "denominator", "status", "definition"}

    trend = body["otif_trend"]
    assert len(trend) == (len({t["day"] for t in trend}))
    assert sum(t["due"] for t in trend) == s["due"] and sum(t["late"] for t in trend) == s["late"]
    assert sum(w["due"] for w in body["by_warehouse"]) == s["due"]
    assert sum(c["at_risk_count"] for c in body["category_mix"]) == inv["risk"]
    assert sum(c["inventory_value_idr"] for c in body["category_mix"]) == int(val["v"])


def test_top_lists(client, auth, db):
    body = client.get("/api/v1/overview", headers=auth("viewer")).json()
    worst = db.execute("""SELECT warehouse_id, sku_id FROM analytics.v_inventory_risk_7d
        WHERE risk_status IN ('AT_RISK','CRITICAL') ORDER BY shortfall_vs_safety, warehouse_id, sku_id LIMIT 5""").fetchall()
    assert [(r["warehouse_id"], r["sku_id"]) for r in body["top_stockout"]] == [(w["warehouse_id"], w["sku_id"]) for w in worst]
    delays = [r["delay_days"] for r in body["top_delayed"]]
    assert len(delays) <= 5 and delays == sorted(delays, reverse=True)


def test_zero_denominator_is_na_not_zero(client, auth):
    # Window entirely after AS_OF: nothing due, no eligible PO lines.
    body = client.get("/api/v1/overview", headers=auth("viewer"),
                      params={"date_from": "2026-12-10", "date_to": "2026-12-20"}).json()
    for key in ("otif", "delay_rate", "supplier_otd", "delayed_shipments"):
        assert body["kpis"][key]["value"] is None and body["kpis"][key]["status"] == "na", key
    assert all(t["otif_pct"] is None for t in body["otif_trend"])


@pytest.mark.parametrize("p", [{"region": "Jawa"}, {"warehouse_id": "WH-SBY-01", "date_from": "2026-11-20", "date_to": "2026-12-06"}])
def test_kpi_008_same_filter_same_numbers_everywhere(client, auth, p):
    h = auth("analyst")
    ov = client.get("/api/v1/overview", headers=h, params=p).json()["kpis"]
    lg = client.get("/api/v1/logistics/summary", headers=h, params=p).json()["kpis"]
    pr = client.get("/api/v1/procurement/summary", headers=h, params=p).json()["kpis"]
    inv = client.get("/api/v1/inventory/risks", headers=h, params=p).json()["summary"]
    filters = {"date_from": p.get("date_from", "2026-11-07"), "date_to": p.get("date_to", AS_OF), **p}
    rep = client.post("/api/v1/reports/weekly", headers=h, json={"filters": filters, "compare": True})
    assert rep.status_code == 201, rep.text
    rk = {k["key"]: k for k in rep.json()["content"]["kpis"]}
    for key in ("otif", "delay_rate", "delayed_shipments", "fill_rate"):
        assert ov[key]["value"] == lg[key]["value"] == rk[key]["current"], key
        assert ov[key]["numerator"] == lg[key]["numerator"] == rk[key]["numerator"], key
    assert ov["supplier_otd"]["value"] == pr["supplier_otd"]["value"] == rk["supplier_otd"]["current"]
    assert ov["stockout_risk_count"]["value"] == inv["stockout_risk_count"]["value"] == rk["stockout_risk_count"]["current"]
    assert ov["inventory_value_idr"]["value"] == inv["inventory_value_idr"]["value"] == rk["inventory_value_idr"]["current"]


def test_shipment_list_total_matches_filter_semantics(client, auth, db):
    cat = db.execute("SELECT min(category) AS c FROM ops.products").fetchone()["c"]
    p = {"region": "Jawa", "category": cat}
    body = client.get("/api/v1/logistics/shipments", headers=auth("viewer"), params=p).json()
    n = db.execute(f"SELECT count(*) n FROM analytics.v_shipment_performance WHERE {_ship_where(p)}",
                   {"date_from": "2026-11-07", "date_to": AS_OF, **p}).fetchone()["n"]
    assert body["total"] == n
    assert all(cat in i["categories"] and i["region"] == "Jawa" for i in body["items"])
    late = client.get("/api/v1/logistics/shipments", headers=auth("viewer"), params={**p, "late_only": "true"}).json()
    assert all(i["is_late"] for i in late["items"])


def test_logistics_summary_charts(client, auth):
    body = client.get("/api/v1/logistics/summary", headers=auth("viewer")).json()
    k, c = body["kpis"], body["charts"]
    assert {"due_shipments", "delivered_shipments", "in_transit_shipments", "delayed_shipments", "otif",
            "delay_rate"} <= set(k)
    assert sum(r["due"] for r in c["delay_by_origin_warehouse"]) == k["due_shipments"]["value"]
    assert sum(r["late"] for r in c["delay_by_destination_region"]) == k["delayed_shipments"]["value"]
    assert c["lead_time_by_carrier"] and c["by_status"]


def test_procurement_summary_and_po_list(client, auth, db):
    h = auth("viewer")
    params = {"date_from": "2026-08-09", "date_to": AS_OF}
    k = client.get("/api/v1/procurement/summary", headers=h, params=params).json()["kpis"]
    assert {"open_pos", "overdue_pos", "in_transit_pos", "received_pos", "short_received_lines",
            "avg_lead_time_variance_days", "supplier_otd"} <= set(k)
    over = client.get("/api/v1/procurement/purchase-orders", headers=h,
                      params={**params, "overdue_only": "true", "page_size": 200}).json()
    assert over["total"] == k["overdue_pos"]["value"]
    assert all(i["is_overdue"] for i in over["items"])
    sup = db.execute("SELECT supplier_id FROM ops.suppliers ORDER BY supplier_id LIMIT 1").fetchone()["supplier_id"]
    by_sup = client.get("/api/v1/procurement/purchase-orders", headers=h, params={**params, "supplier_id": sup}).json()
    assert all(i["supplier_id"] == sup for i in by_sup["items"])
    assert client.get("/api/v1/procurement/purchase-orders", headers=h,
                      params={"supplier_id": "SUP-NOPE"}).status_code == 422


def test_scorecard_matches_view_predicates(client, auth, db):
    p = {"date_from": "2026-08-09", "date_to": AS_OF, "region": "Jawa"}
    body = client.get("/api/v1/suppliers/scorecard", headers=auth("viewer"), params=p).json()
    rows = db.execute("""
        SELECT supplier_id, count(*) n, count(*) FILTER (WHERE is_on_time) ot, count(*) FILTER (WHERE is_in_full) inf
        FROM analytics.v_po_line_performance
        WHERE is_eligible AND promised_receipt_date BETWEEN %(date_from)s AND %(date_to)s AND region = %(region)s
        GROUP BY supplier_id""", p).fetchall()
    expected = {r["supplier_id"]: r for r in rows}
    assert body["population"]["eligible_lines"] == sum(r["n"] for r in rows)
    assert body["thresholds"]["GOOD"] == {"otd_pct_min": 90, "in_full_pct_min": 95}
    for item in body["items"]:
        e = expected.get(item["supplier_id"])
        if e is None:
            assert item["eligible_lines"] == 0 and item["score_band"] == "NA" and item["otd_pct"] is None
            continue
        assert item["eligible_lines"] == e["n"]
        assert item["otd_pct"] == _pct(e["ot"], e["n"])
        band = db.execute("SELECT analytics.score_band(100.0*%s/%s, 100.0*%s/%s, %s) b",
                          (e["ot"], e["n"], e["inf"], e["n"], e["n"])).fetchone()["b"]
        assert item["score_band"] == band
