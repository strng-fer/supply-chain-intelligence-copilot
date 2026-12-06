"""APP-001..005 and cancel rules for the simulated approval workflow (CONTRACTS §7)."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.db

NOTICE = "Disetujui dalam workflow demo — tidak ada tindakan ke sistem eksternal."
OPS_TABLES = ("warehouses", "products", "suppliers", "customers", "inventory_snapshots", "purchase_orders",
              "purchase_order_lines", "sales_orders", "sales_order_lines", "shipments", "shipment_lines",
              "shipment_events", "demand_forecasts")


def _ops_fingerprint(db):
    return {t: db.execute(f"SELECT count(*) AS n, md5(string_agg(x::text, '|' ORDER BY x::text)) AS h "
                          f"FROM ops.{t} x").fetchone() for t in OPS_TABLES}


def _target(db):
    r = db.execute("SELECT warehouse_id, sku_id FROM analytics.v_inventory_risk_7d "
                   "WHERE risk_status = 'CRITICAL' ORDER BY warehouse_id, sku_id LIMIT 1").fetchone()
    return {"warehouse_id": r["warehouse_id"], "sku_id": r["sku_id"]}


def _create(client, auth, db, user="analyst", **extra):
    body = {"type": "REORDER_SUGGESTION", "title": "Reorder critical SKU", "rationale": "Projected < 0",
            "target": _target(db), "evidence_refs": [{"kind": "analytics", "id": "A1"}], **extra}
    r = client.post("/api/v1/recommendations", headers=auth(user), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _audit_count(db, rec_id):
    return db.execute("SELECT count(*) AS n FROM audit.events WHERE resource = %s",
                      (f"recommendation:{rec_id}",)).fetchone()["n"]


def test_app_001_draft_changes_no_ops_rows(client, auth, db):
    before = _ops_fingerprint(db)
    rec = _create(client, auth, db)
    assert rec["status"] == "DRAFT" and rec["version"] == 1
    assert rec["simulated"] is True and rec["notice"] == NOTICE
    assert rec["events"][0]["action"] == "CREATE" and rec["events"][0]["to_status"] == "DRAFT"
    assert "SUBMIT" in rec["available_actions"]
    assert _audit_count(db, rec["id"]) == 1
    assert _ops_fingerprint(db) == before


def test_app_002_manager_approves_writes_events(client, auth, db):
    before = _ops_fingerprint(db)
    rec = _create(client, auth, db)
    sub = client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"), json={"version": 1})
    assert sub.status_code == 200 and sub.json()["status"] == "PENDING_REVIEW"
    r = client.post(f"/api/v1/recommendations/{rec['id']}/decision", headers=auth("manager"),
                    json={"decision": "APPROVE", "comment": "ok"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "APPROVED" and body["version"] == 3
    assert body["simulated"] is True and body["notice"] == NOTICE
    assert [e["action"] for e in body["events"]] == ["CREATE", "SUBMIT", "APPROVE"]
    ev = db.execute("SELECT * FROM app.approval_events WHERE recommendation_id = %s AND action = 'APPROVE'",
                    (rec["id"],)).fetchone()
    assert ev["from_status"] == "PENDING_REVIEW" and ev["to_status"] == "APPROVED"
    audit = db.execute("SELECT * FROM audit.events WHERE resource = %s AND action = 'APPROVE'",
                       (f"recommendation:{rec['id']}",)).fetchone()
    assert audit["username"] == "manager" and audit["details"]["to_status"] == "APPROVED"
    assert _audit_count(db, rec["id"]) == 3
    assert _ops_fingerprint(db) == before


def test_app_003_viewer_and_analyst_cannot_decide(client, auth, db):
    rec = _create(client, auth, db)
    client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"))
    for user in ("viewer", "analyst"):
        r = client.post(f"/api/v1/recommendations/{rec['id']}/decision", headers=auth(user),
                        json={"decision": "APPROVE"})
        assert r.status_code == 403
    assert client.get(f"/api/v1/recommendations/{rec['id']}", headers=auth("viewer")).json()["status"] == "PENDING_REVIEW"


@pytest.mark.parametrize("decision", ["REJECT", "REQUEST_REVISION"])
def test_app_004_comment_required(client, auth, db, decision):
    rec = _create(client, auth, db)
    client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"))
    url = f"/api/v1/recommendations/{rec['id']}/decision"
    for bad in ({"decision": decision}, {"decision": decision, "comment": "   "}):
        r = client.post(url, headers=auth("manager"), json=bad)
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post(url, headers=auth("manager"), json={"decision": decision, "comment": "Stok fisik belum dicek"})
    assert r.status_code == 200
    expected = "REJECTED" if decision == "REJECT" else "DRAFT"
    assert r.json()["status"] == expected
    assert r.json()["events"][-1]["comment"] == "Stok fisik belum dicek"


def test_request_revision_then_resubmit(client, auth, db):
    rec = _create(client, auth, db)
    client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"))
    client.post(f"/api/v1/recommendations/{rec['id']}/decision", headers=auth("manager"),
                json={"decision": "REQUEST_REVISION", "comment": "add evidence"})
    r = client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"))
    assert r.status_code == 200 and r.json()["status"] == "PENDING_REVIEW"


def test_app_005_duplicate_submit_and_decision_409(client, auth, db):
    rec = _create(client, auth, db)
    url = f"/api/v1/recommendations/{rec['id']}"
    assert client.post(f"{url}/submit", headers=auth("analyst")).status_code == 200
    dup = client.post(f"{url}/submit", headers=auth("analyst"))
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "INVALID_TRANSITION"
    assert client.post(f"{url}/decision", headers=auth("manager"), json={"decision": "APPROVE"}).status_code == 200
    for body in ({"decision": "APPROVE"}, {"decision": "REJECT", "comment": "late"}):
        r = client.post(f"{url}/decision", headers=auth("manager"), json=body)
        assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_TRANSITION"
    assert client.post(f"{url}/cancel", headers=auth("admin")).status_code == 409
    events = db.execute("SELECT count(*) AS n FROM app.approval_events WHERE recommendation_id = %s",
                        (rec["id"],)).fetchone()["n"]
    assert events == 3


def test_stale_version_409(client, auth, db):
    rec = _create(client, auth, db)
    r = client.post(f"/api/v1/recommendations/{rec['id']}/submit", headers=auth("analyst"), json={"version": 7})
    assert r.status_code == 409
    assert client.get(f"/api/v1/recommendations/{rec['id']}", headers=auth("viewer")).json()["status"] == "DRAFT"


def test_decision_on_draft_is_409(client, auth, db):
    rec = _create(client, auth, db)
    r = client.post(f"/api/v1/recommendations/{rec['id']}/decision", headers=auth("manager"),
                    json={"decision": "APPROVE"})
    assert r.status_code == 409


def test_cancel_rules(client, auth, db):
    rec = _create(client, auth, db)  # created by analyst
    url = f"/api/v1/recommendations/{rec['id']}/cancel"
    r = client.post(url, headers=auth("manager"))
    assert r.status_code == 403  # not creator, not ADMIN
    assert client.post(url, headers=auth("analyst")).json()["status"] == "CANCELLED"

    other = _create(client, auth, db)
    client.post(f"/api/v1/recommendations/{other['id']}/submit", headers=auth("analyst"))
    r = client.post(f"/api/v1/recommendations/{other['id']}/cancel", headers=auth("admin"), json={"comment": "dup"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert client.post(f"/api/v1/recommendations/{other['id']}/cancel", headers=auth("admin")).status_code == 409


@pytest.mark.parametrize("patch,field", [
    ({"target": {"warehouse_id": "WH-NOPE"}}, "target.warehouse_id"),
    ({"target": {"sku_id": "SKU-NOPE"}}, "target.sku_id"),
    ({"target": {"supplier_id": "SUP-NOPE"}}, "target.supplier_id"),
    ({"target": {"shipment_id": "SHP-NOPE"}}, "target.shipment_id"),
])
def test_invalid_target_422(client, auth, patch, field):
    body = {"type": "SUPPLIER_ESCALATION", "title": "x", **patch}
    r = client.post("/api/v1/recommendations", headers=auth("analyst"), json=body)
    assert r.status_code == 422
    assert any(d.get("field") == field for d in r.json()["error"]["details"])


@pytest.mark.parametrize("body", [
    {"type": "DELETE_EVERYTHING", "title": "x"},
    {"type": "REORDER_SUGGESTION", "title": ""},
    {"type": "REORDER_SUGGESTION", "title": "x", "target": {"customer_id": "C1"}},
    {"type": "REORDER_SUGGESTION", "title": "x", "status": "APPROVED"},
])
def test_invalid_body_422(client, auth, body):
    assert client.post("/api/v1/recommendations", headers=auth("analyst"), json=body).status_code == 422


def test_list_and_filter(client, auth, db):
    rec = _create(client, auth, db)
    h = auth("viewer")
    body = client.get("/api/v1/recommendations", headers=h, params={"status": "DRAFT", "page_size": 200}).json()
    assert any(i["id"] == rec["id"] for i in body["items"])
    assert all(i["status"] == "DRAFT" for i in body["items"])
    assert all(i["available_actions"] == [] for i in body["items"])  # viewer can act on nothing
    assert client.get("/api/v1/recommendations/00000000-0000-0000-0000-000000000000", headers=h).status_code == 404
