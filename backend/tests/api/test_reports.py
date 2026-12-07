"""REP-001..004: weekly report generation, comparison, N/A handling, exports."""
from __future__ import annotations

import csv
import io
import uuid

import pytest
from pypdf import PdfReader

pytestmark = pytest.mark.db


def _pdf_text(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    return " ".join(" ".join((p.extract_text() or "") for p in reader.pages).split())


def _create(client, auth, body):
    r = client.post("/api/v1/reports/weekly", headers=auth("analyst"), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_rep_001_default_period_and_selected_filters(client, auth, db):
    rep = _create(client, auth, {})
    c = rep["content"]
    assert c["period"] == {"date_from": "2026-11-30", "date_to": "2026-12-06", "days": 7}
    assert c["as_of_date"] == "2026-12-06" and c["synthetic"] is True
    assert 3 <= len(c["summary_bullets"]) <= 5 and c["hypotheses"] == []
    assert c["follow_ups"] and "sintetis" in c["disclaimer"].lower()

    sel = _create(client, auth, {"filters": {"date_from": "2026-11-01", "date_to": "2026-11-14", "region": "Jawa"}})
    c = sel["content"]
    assert c["period"] == {"date_from": "2026-11-01", "date_to": "2026-11-14", "days": 14}
    assert c["filters"]["region"] == "Jawa"
    assert sel["period_from"] == "2026-11-01" and sel["period_to"] == "2026-11-14"
    otif = next(k for k in c["kpis"] if k["key"] == "otif")
    n = db.execute("""SELECT count(*) FILTER (WHERE is_otif) o, count(*) FILTER (WHERE is_due) d
        FROM analytics.v_shipment_performance
        WHERE promised_delivery_date BETWEEN '2026-11-01' AND '2026-11-14' AND region = 'Jawa'""").fetchone()
    assert (otif["numerator"], otif["denominator"]) == (n["o"], n["d"])
    assert all(r["region"] == "Jawa" for r in c["exceptions"]["late_shipments"])
    stored = db.execute("SELECT content FROM app.reports WHERE id = %s", (sel["id"],)).fetchone()["content"]
    assert stored["kpis"] == c["kpis"]


def test_rep_002_comparison_period_explicit_and_deterministic(client, auth, db):
    body = {"filters": {"date_from": "2026-11-23", "date_to": "2026-12-06"}, "compare": True}
    a, b = _create(client, auth, body)["content"], _create(client, auth, body)["content"]
    assert a["comparison_period"] == {"date_from": "2026-11-09", "date_to": "2026-11-22", "days": 14}
    assert a["kpis"] == b["kpis"] and a["summary_bullets"] == b["summary_bullets"]
    otif = next(k for k in a["kpis"] if k["key"] == "otif")
    prev = db.execute("""SELECT count(*) FILTER (WHERE is_otif) o, count(*) FILTER (WHERE is_due) d
        FROM analytics.v_shipment_performance
        WHERE promised_delivery_date BETWEEN '2026-11-09' AND '2026-11-22'""").fetchone()
    expected_prev = round(100.0 * prev["o"] / prev["d"], 2) if prev["d"] else None
    assert otif["previous"] == expected_prev
    if otif["current"] is not None and expected_prev is not None:
        assert otif["abs_change"] == round(otif["current"] - expected_prev, 2)
    stock = next(k for k in a["kpis"] if k["key"] == "stockout_risk_count")
    assert stock["previous"] is None and stock["note"]
    no_cmp = _create(client, auth, {"compare": False})["content"]
    assert no_cmp["comparison_period"] is None and all(k["previous"] is None for k in no_cmp["kpis"])


def test_rep_003_missing_kpi_is_na_not_zero(client, auth):
    rep = _create(client, auth, {"filters": {"date_from": "2026-12-10", "date_to": "2026-12-16"}})
    c = rep["content"]
    otif = next(k for k in c["kpis"] if k["key"] == "otif")
    assert otif["current"] is None and otif["status"] == "na"
    assert any("N/A" in b for b in c["summary_bullets"])
    md = client.get(f"/api/v1/reports/{rep['id']}/export", headers=auth("analyst"), params={"format": "md"}).text
    otif_line = next(line for line in md.splitlines() if line.startswith("| OTIF |"))
    cells = [c.strip() for c in otif_line.strip("|").split("|")]
    assert cells[1] == "N/A"  # current value, not an invented 0
    rows = list(csv.DictReader(io.StringIO(
        client.get(f"/api/v1/reports/{rep['id']}/export", headers=auth("analyst"), params={"format": "csv"}).text)))
    otif_row = next(r for r in rows if r["section"] == "kpi" and r["key"] == "otif")
    assert otif_row["current"] == "N/A"

    pdf_resp = client.get(f"/api/v1/reports/{rep['id']}/export", headers=auth("analyst"), params={"format": "pdf"})
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    pdf_text = _pdf_text(pdf_resp.content)
    assert "OTIF N/A" in pdf_text and "Delay Rate N/A" in pdf_text and "OTIF 0,00%" not in pdf_text


def test_rep_004_exports_match_stored_content(client, auth, db):
    rep = _create(client, auth, {"filters": {"region": "Jawa"}})
    h = auth("analyst")
    stored = db.execute("SELECT content FROM app.reports WHERE id = %s", (rep["id"],)).fetchone()["content"]

    r = client.get(f"/api/v1/reports/{rep['id']}/export", headers=h, params={"format": "md"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert "attachment" in r.headers["content-disposition"] and ".md" in r.headers["content-disposition"]
    md = r.text
    assert stored["title"] in md and stored["disclaimer"] in md
    for bullet in stored["summary_bullets"]:
        assert bullet in md
    for s in stored["exceptions"]["late_shipments"]:
        assert s["shipment_id"] in md

    r = client.get(f"/api/v1/reports/{rep['id']}/export", headers=h, params={"format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert any(row["section"] == "disclaimer" and row["label"] == stored["disclaimer"] for row in rows)
    kpi_rows = {row["key"]: row for row in rows if row["section"] == "kpi"}
    for k in stored["kpis"]:
        row = kpi_rows[k["key"]]
        for col, key in (("current", "current"), ("previous", "previous"), ("numerator", "numerator"),
                         ("denominator", "denominator")):
            assert row[col] == ("N/A" if k[key] is None else str(k[key])), (k["key"], col)

    r = client.get(f"/api/v1/reports/{rep['id']}/export", headers=h, params={"format": "pdf"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert "attachment" in r.headers["content-disposition"] and ".pdf" in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF-")
    pdf_text = _pdf_text(r.content)
    assert " ".join(stored["title"].split()) in pdf_text
    assert " ".join(stored["disclaimer"].split()) in pdf_text
    for bullet in stored["summary_bullets"]:
        assert " ".join(bullet.split()) in pdf_text
    for s in stored["exceptions"]["late_shipments"]:
        assert s["shipment_id"] in pdf_text

    assert client.get(f"/api/v1/reports/{rep['id']}/export", headers=h, params={"format": "xlsx"}).status_code == 422


def test_rep_005_create_weekly_report_direct_pdf(client, auth, db):
    h = auth("analyst")
    r = client.post("/api/v1/reports/weekly/pdf", headers=h, json={"filters": {"region": "Jawa"}, "compare": True})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    assert "attachment" in r.headers["content-disposition"] and ".pdf" in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF-")

    report_id = r.headers.get("x-report-id")
    assert report_id
    uuid.UUID(report_id)

    row = db.execute("SELECT content FROM app.reports WHERE id = %s", (report_id,)).fetchone()
    assert row is not None
    stored = row["content"]

    got = client.get(f"/api/v1/reports/{report_id}", headers=h)
    assert got.status_code == 200
    assert got.json()["content"]["filters"]["region"] == "Jawa"

    pdf_text = _pdf_text(r.content)
    assert " ".join(stored["title"].split()) in pdf_text
    assert " ".join(stored["disclaimer"].split()) in pdf_text
    for bullet in stored["summary_bullets"]:
        assert " ".join(bullet.split()) in pdf_text

    events = db.execute(
        "SELECT event_type, details FROM audit.events WHERE resource = %s ORDER BY id",
        (f"report:{report_id}",),
    ).fetchall()
    event_types = {ev["event_type"]: ev["details"] for ev in events}
    assert "report.generate" in event_types
    assert event_types.get("report.export", {}).get("format") == "pdf"

    invalid = client.post(
        "/api/v1/reports/weekly/pdf",
        headers=h,
        json={"filters": {"region": "Jawa' OR 1=1--"}},
    )
    assert invalid.status_code == 422


def test_report_list_get_and_404(client, auth):
    rep = _create(client, auth, {})
    h = auth("analyst")
    listing = client.get("/api/v1/reports", headers=h, params={"page_size": 5}).json()
    assert listing["total"] >= 1 and listing["items"][0]["id"]
    assert "content" not in listing["items"][0]
    got = client.get(f"/api/v1/reports/{rep['id']}", headers=h).json()
    assert got["content"] == rep["content"]
    assert client.get("/api/v1/reports/00000000-0000-0000-0000-000000000000", headers=h).status_code == 404
    assert client.get("/api/v1/reports/not-a-uuid", headers=h).status_code == 422


def test_report_invalid_filters_422(client, auth):
    r = client.post("/api/v1/reports/weekly", headers=auth("analyst"),
                    json={"filters": {"region": "Jawa' OR 1=1--"}})
    assert r.status_code == 422
    r = client.post("/api/v1/reports/weekly", headers=auth("analyst"), json={"filters": {"bogus": 1}})
    assert r.status_code == 422
