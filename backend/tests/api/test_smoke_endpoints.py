"""Every VIEWER-readable endpoint answers 200 with the contract envelope."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.db

LIST_ENDPOINTS = [
    "/api/v1/inventory/risks",
    "/api/v1/logistics/shipments",
    "/api/v1/procurement/purchase-orders",
    "/api/v1/recommendations",
]
META_ENDPOINTS = [
    "/api/v1/meta",
    "/api/v1/overview",
    "/api/v1/inventory/risks",
    "/api/v1/logistics/summary",
    "/api/v1/logistics/shipments",
    "/api/v1/procurement/summary",
    "/api/v1/procurement/purchase-orders",
    "/api/v1/suppliers/scorecard",
]


@pytest.mark.parametrize("path", META_ENDPOINTS)
def test_analytics_endpoints_have_meta(client, auth, path):
    r = client.get(path, headers=auth("viewer"))
    assert r.status_code == 200, r.text
    meta = r.json()["meta"]
    assert meta["synthetic"] is True
    assert meta["as_of_date"] == "2026-12-06"
    assert "generated_at" in meta and "filters" in meta


@pytest.mark.parametrize("path", LIST_ENDPOINTS)
def test_list_envelope(client, auth, path):
    body = client.get(path, headers=auth("viewer")).json()
    assert {"items", "total", "page", "page_size"} <= set(body)
    assert body["page"] == 1 and body["page_size"] == 50


def test_meta_reference_lists(client, auth):
    body = client.get("/api/v1/meta", headers=auth("viewer")).json()
    assert "Jawa" in body["regions"]
    assert {"id", "name", "city", "region"} == set(body["warehouses"][0])
    assert body["categories"] and body["carriers"]
    assert {"id", "name"} == set(body["suppliers"][0])
    assert "sintetis" in body["disclaimer"].lower()
    assert body["default_filters"] == {"date_from": "2026-11-07", "date_to": "2026-12-06", "max_span_days": 120}


def test_detail_endpoints(client, auth, db):
    h = auth("viewer")
    risk = client.get("/api/v1/inventory/risks", headers=h).json()["items"][0]
    r = client.get(f"/api/v1/inventory/{risk['warehouse_id']}/{risk['sku_id']}", headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["position"]["sku_id"] == risk["sku_id"]
    assert 1 <= len(d["history"]) <= 30
    assert all("2026-11-07" <= p["snapshot_date"] <= "2026-12-06" for p in d["history"])
    assert len(d["forecast"]) <= 14 and all(p["forecast_date"] > "2026-12-06" for p in d["forecast"])

    ship = db.execute("SELECT shipment_id FROM analytics.v_shipment_performance WHERE is_late LIMIT 1").fetchone()
    r = client.get(f"/api/v1/logistics/shipments/{ship['shipment_id']}", headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["lines"] and d["lines"][0]["sku_name"]
    ts = [e["event_timestamp"] for e in d["events"]]
    assert ts == sorted(ts)
    assert d["scan_gap"]["note"].startswith("observed data gap, not a proven cause")
    assert d["order_reference"]["customer_id"] == d["shipment"]["customer_id"]

    po = db.execute("SELECT po_id FROM ops.purchase_orders ORDER BY po_id LIMIT 1").fetchone()["po_id"]
    r = client.get(f"/api/v1/procurement/purchase-orders/{po}", headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["purchase_order"]["po_id"] == po
    assert all("outstanding_qty" in line and "lead_time_variance_days" in line for line in d["lines"])


@pytest.mark.parametrize("path", [
    "/api/v1/inventory/WH-NOPE/SKU-NOPE",
    "/api/v1/logistics/shipments/SHP-NOPE",
    "/api/v1/procurement/purchase-orders/PO-NOPE",
])
def test_detail_not_found(client, auth, path):
    r = client.get(path, headers=auth("viewer"))
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
