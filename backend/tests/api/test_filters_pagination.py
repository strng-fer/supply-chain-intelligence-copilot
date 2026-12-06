"""Shared filter validation (CONTRACTS §4), SQL-005, pagination caps, sort allowlist."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.db

FILTERED = ["/api/v1/overview", "/api/v1/logistics/summary", "/api/v1/logistics/shipments",
            "/api/v1/procurement/summary", "/api/v1/inventory/risks", "/api/v1/suppliers/scorecard"]


@pytest.mark.parametrize("path", FILTERED)
@pytest.mark.parametrize("params,field", [
    ({"date_from": "2026-12-06", "date_to": "2026-12-01"}, "date_from"),
    ({"date_from": "2026-01-01", "date_to": "2026-12-06"}, "date_to"),
    ({"region": "Atlantis"}, "region"),
    ({"warehouse_id": "WH-NOPE"}, "warehouse_id"),
    ({"category": "spaceships"}, "category"),
])
def test_invalid_filters_422(client, auth, path, params, field):
    r = client.get(path, headers=auth("viewer"), params=params)
    assert r.status_code == 422, r.text
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert any(d.get("field") == field for d in err["details"])


def test_malformed_date_422(client, auth):
    r = client.get("/api/v1/overview", headers=auth("viewer"), params={"date_from": "not-a-date"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_span_of_exactly_120_days_ok(client, auth):
    r = client.get("/api/v1/overview", headers=auth("viewer"), params={"date_from": "2026-08-09", "date_to": "2026-12-06"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("payload", ["Jawa' OR 1=1--", "Jawa'; DROP TABLE ops.shipments;--", "x\") OR (\"1\"=\"1"])
@pytest.mark.parametrize("param", ["region", "warehouse_id", "category"])
def test_sql_005_injection_through_filter_is_rejected(client, auth, db, payload, param):
    r = client.get("/api/v1/overview", headers=auth("viewer"), params={param: payload})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "syntax" not in r.text.lower() and "psycopg" not in r.text.lower()
    assert db.execute("SELECT count(*) AS n FROM ops.shipments").fetchone()["n"] == 300


def test_injection_in_search_and_carrier_is_bound(client, auth):
    h = auth("viewer")
    r = client.get("/api/v1/inventory/risks", headers=h, params={"q": "' OR 1=1--"})
    assert r.status_code == 200 and r.json()["total"] == 0
    r = client.get("/api/v1/inventory/risks", headers=h, params={"q": "%"})
    assert r.status_code == 200 and r.json()["total"] == 0  # wildcard escaped
    r = client.get("/api/v1/logistics/shipments", headers=h, params={"carrier": "x' OR '1'='1"})
    assert r.status_code == 422


def test_defaults_are_as_of_minus_29(client, auth):
    meta = client.get("/api/v1/overview", headers=auth("viewer")).json()["meta"]
    assert meta["filters"]["date_from"] == "2026-11-07" and meta["filters"]["date_to"] == "2026-12-06"


@pytest.mark.parametrize("params", [{"page_size": 201}, {"page_size": 0}, {"page": 0}, {"order": "sideways"}])
def test_pagination_caps(client, auth, params):
    r = client.get("/api/v1/logistics/shipments", headers=auth("viewer"), params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_page_size_200_ok_and_pages_disjoint(client, auth):
    h = auth("viewer")
    params = {"date_from": "2026-08-09", "date_to": "2026-12-06"}
    r = client.get("/api/v1/logistics/shipments", headers=h, params={**params, "page_size": 200})
    assert r.status_code == 200 and len(r.json()["items"]) <= 200
    p1 = client.get("/api/v1/logistics/shipments", headers=h, params={**params, "page_size": 10, "page": 1}).json()
    p2 = client.get("/api/v1/logistics/shipments", headers=h, params={**params, "page_size": 10, "page": 2}).json()
    assert p1["total"] == p2["total"] > 10
    assert not {i["shipment_id"] for i in p1["items"]} & {i["shipment_id"] for i in p2["items"]}


@pytest.mark.parametrize("path,sort", [
    ("/api/v1/logistics/shipments", "promised_delivery_date; DROP TABLE x"),
    ("/api/v1/logistics/shipments", "password_hash"),
    ("/api/v1/inventory/risks", "1"),
    ("/api/v1/procurement/purchase-orders", "supplier_id desc"),
    ("/api/v1/audit/events", "details"),
])
def test_unknown_sort_422(client, auth, path, sort):
    r = client.get(path, headers=auth("manager"), params={"sort": sort})
    assert r.status_code == 422
    assert r.json()["error"]["details"]["field"] == "sort"


def test_sort_applies(client, auth):
    h = auth("viewer")
    params = {"sort": "delay_days", "order": "desc", "late_only": "true", "page_size": 20}
    items = client.get("/api/v1/logistics/shipments", headers=h, params=params).json()["items"]
    days = [i["delay_days"] for i in items]
    assert days == sorted(days, reverse=True) and all(i["is_late"] for i in items)


def test_inventory_default_sort_critical_first(client, auth):
    items = client.get("/api/v1/inventory/risks", headers=auth("viewer"), params={"page_size": 200}).json()["items"]
    rank = {"CRITICAL": 0, "AT_RISK": 1, "OK": 2}
    keys = [(rank[i["risk_status"]], i["shortfall_vs_safety"]) for i in items]
    assert keys == sorted(keys)
    assert items[0]["risk_status"] == "CRITICAL"


def test_inventory_filters_risk_status_and_q(client, auth):
    h = auth("viewer")
    body = client.get("/api/v1/inventory/risks", headers=h, params={"risk_status": "CRITICAL"}).json()
    assert body["items"] and all(i["risk_status"] == "CRITICAL" for i in body["items"])
    sku = body["items"][0]["sku_id"]
    body = client.get("/api/v1/inventory/risks", headers=h, params={"q": sku.lower()}).json()
    assert body["items"] and all(sku.lower() in (i["sku_id"] + i["sku_name"]).lower() for i in body["items"])
    assert any(i["sku_id"] == sku for i in body["items"])
    assert client.get("/api/v1/inventory/risks", headers=h, params={"risk_status": "MAYBE"}).status_code == 422
