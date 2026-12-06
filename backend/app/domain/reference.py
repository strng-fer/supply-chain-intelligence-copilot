"""Reference data for filter pickers (/meta)."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analytics.query import fetch_all

SYNTHETIC_DISCLAIMER_ID = (
    "Data sintetis untuk demo — bukan kinerja perusahaan nyata maupun benchmark industri."
)


def dataset_metadata(session: Session) -> dict[str, Any]:
    rows = fetch_all(session, "SELECT key, value FROM ops.dataset_metadata")
    return {r["key"]: r["value"] for r in rows}


def disclaimer_text(metadata: dict[str, Any]) -> str:
    extra = metadata.get("disclaimer")
    return f"{SYNTHETIC_DISCLAIMER_ID} {extra}" if extra else SYNTHETIC_DISCLAIMER_ID


def reference_data(session: Session) -> dict[str, Any]:
    return {
        "regions": [r["region"] for r in fetch_all(session, "SELECT DISTINCT region FROM ops.warehouses ORDER BY region")],
        "warehouses": fetch_all(
            session,
            "SELECT warehouse_id AS id, warehouse_name AS name, city, region FROM ops.warehouses ORDER BY warehouse_id",
        ),
        "categories": [r["category"] for r in fetch_all(session, "SELECT DISTINCT category FROM ops.products ORDER BY category")],
        "carriers": [r["carrier_name"] for r in fetch_all(session, "SELECT DISTINCT carrier_name FROM ops.shipments ORDER BY carrier_name")],
        "suppliers": fetch_all(session, "SELECT supplier_id AS id, supplier_name AS name FROM ops.suppliers ORDER BY supplier_id"),
    }
