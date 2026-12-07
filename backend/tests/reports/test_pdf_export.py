"""Unit tests for deterministic weekly report PDF rendering."""
from __future__ import annotations

import io
from typing import Any

from pypdf import PdfReader

from app.reports.pdf import to_pdf


def _sample_content(*, rows_each: int = 2) -> dict[str, Any]:
    return {
        "report_id": "12345678-1234-1234-1234-1234567890ab",
        "type": "weekly",
        "title": "Laporan Kinerja Mingguan 30 Nov 2026 – 06 Des 2026 — Jawa",
        "period": {"date_from": "2026-11-30", "date_to": "2026-12-06", "days": 7},
        "comparison_period": {"date_from": "2026-11-23", "date_to": "2026-11-29", "days": 7},
        "filters": {"region": "Jawa", "warehouse_id": None, "category": "dairy"},
        "generated_at": "2026-12-07T07:00:00+00:00",
        "as_of_date": "2026-12-06",
        "data_freshness": {
            "as_of_date": "2026-12-06",
            "latest_inventory_snapshot": "2026-12-06",
        },
        "kpis": [
            {
                "key": "otif",
                "label": "OTIF",
                "unit": "%",
                "current": 78.5,
                "previous": 75.0,
                "abs_change": 3.5,
                "rel_change": 4.67,
                "numerator": 157,
                "denominator": 200,
                "status": "ok",
                "note": None,
            },
            {
                "key": "stockout_risk_count",
                "label": "Risiko Stockout",
                "unit": "count",
                "current": 4,
                "previous": None,
                "abs_change": None,
                "rel_change": None,
                "numerator": 4,
                "denominator": 120,
                "status": "ok",
                "note": "Posisi per AS_OF (7 hari ke depan); tidak dibandingkan antar periode.",
            },
        ],
        "exceptions": {
            "stockout_risk": [
                {
                    "warehouse_id": "WH-JKT",
                    "sku_id": f"SKU-{i:03d}",
                    "sku_name": f"Produk Susu UHT Kemasan Panjang {i} Liter & Ekstra",
                    "risk_status": "CRITICAL" if i % 2 == 1 else "WARNING",
                    "projected_available_7d": 12 + i,
                    "safety_stock_units": 50,
                    "shortfall_vs_safety": 38 - i,
                }
                for i in range(1, rows_each + 1)
            ],
            "late_shipments": [
                {
                    "shipment_id": f"SHP-{1000 + i}",
                    "warehouse_id": "WH-JKT",
                    "destination_city": "Surabaya Timur",
                    "carrier_name": "PT Logistik Cepat Nusantara",
                    "promised_delivery_date": "2026-12-03",
                    "status": "DELAYED",
                    "delay_days": 2 + i,
                }
                for i in range(1, rows_each + 1)
            ],
            "poor_suppliers": [
                {
                    "supplier_id": f"SUP-{i:02d}",
                    "supplier_name": f"PT Pemasok Bahan Pangan Sejahtera {i}",
                    "eligible_lines": 18,
                    "otd_pct": 54.5,
                    "in_full_pct": 62.0,
                }
                for i in range(1, rows_each + 1)
            ],
        },
        "summary_bullets": [
            "OTIF 78,50% (157 dari 200 pengiriman jatuh tempo), naik 3,50 poin persentase.",
            "4 kombinasi SKU-gudang berisiko stockout dalam 7 hari per 06 Des 2026.",
        ],
        "hypotheses": [],
        "follow_ups": [
            "Tinjau pengiriman terlambat teratas sesuai SOP eskalasi.",
            "Verifikasi stok fisik dan PO masuk untuk SKU kritis.",
        ],
        "disclaimer": "Data demo sintetis untuk demonstrasi Supply Chain Intelligence Copilot.",
        "synthetic": True,
    }


def _extract_text(pdf_bytes: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return [page.extract_text() or "" for page in reader.pages]


def test_pdf_contains_all_sections_and_footer():
    content = _sample_content(rows_each=1)
    pdf_bytes = to_pdf(content)
    assert pdf_bytes.startswith(b"%PDF-")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")

    pages = _extract_text(pdf_bytes)
    assert len(pages) == 1
    text = " ".join(pages[0].split())

    assert "Laporan Kinerja Mingguan 30 Nov 2026" in text
    assert "30 Nov 2026 s.d. 06 Des 2026 (7 hari)" in text
    assert "23 Nov 2026 s.d. 29 Nov 2026 (7 hari)" in text
    assert "Region: Jawa; Gudang: Semua; Kategori: dairy" in text
    assert content["disclaimer"] in text
    assert "OTIF 78,50%" in text
    assert "78,50%" in text
    assert "SKU-001" in text
    assert "SHP-1001" in text
    assert "PT Pemasok Bahan Pangan Sejahtera 1" in text
    assert "Tinjau pengiriman terlambat teratas sesuai SOP eskalasi." in text
    assert "Halaman 1 dari 1" in text


def test_pdf_missing_kpi_renders_na_and_empty_exceptions():
    content = _sample_content(rows_each=0)
    content["kpis"] = [
        {
            "key": "otif",
            "label": "OTIF",
            "unit": "%",
            "current": None,
            "previous": None,
            "abs_change": None,
            "rel_change": None,
            "numerator": 0,
            "denominator": 0,
            "status": "na",
            "note": None,
        }
    ]
    pdf_bytes = to_pdf(content)
    text = " ".join(" ".join(_extract_text(pdf_bytes)).split())

    assert "OTIF N/A N/A N/A N/A 0 / 0 NA" in text
    assert "0,00%" not in text
    assert "Tidak ada SKU berisiko untuk filter ini." in text
    assert "Tidak ada pengiriman terlambat pada periode ini." in text
    assert "Tidak ada supplier band POOR." in text


def test_pdf_escapes_xml_and_normalizes_non_cp1252_text():
    content = _sample_content(rows_each=1)
    content["title"] = "Laporan <script>alert(1)</script> -> PT Maju & Jaya > 100"
    content["summary_bullets"] = ["Status ✓ aman → lanjutkan pemantauan 🚀 untuk <SKU-A & B>."]
    content["exceptions"]["poor_suppliers"][0]["supplier_name"] = "PT Maju & Jaya > 100 <Test>"

    pdf_bytes = to_pdf(content)
    assert pdf_bytes.startswith(b"%PDF-")
    text = " ".join(" ".join(_extract_text(pdf_bytes)).split())

    assert "<script>alert(1)</script>" in text
    assert "PT Maju & Jaya > 100" in text
    assert "Status OK aman -> lanjutkan pemantauan" in text
    assert "<SKU-A & B>" in text


def test_pdf_multipage_pagination_footer():
    content = _sample_content(rows_each=10)
    content["follow_ups"] = [
        f"Langkah tindak lanjut operasional nomor {i} untuk evaluasi gudang dan pengiriman regional."
        for i in range(1, 15)
    ]
    pdf_bytes = to_pdf(content)
    pages = _extract_text(pdf_bytes)
    assert len(pages) >= 2
    total = len(pages)
    assert f"Halaman 1 dari {total}" in " ".join(pages[0].split())
    assert f"Halaman 2 dari {total}" in " ".join(pages[1].split())
