#!/usr/bin/env python3
"""Validate referential integrity and basic business rules of generated demo CSVs."""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def unique_values(rows: list[dict[str, str]], field: str) -> set[str]:
    values = [row[field] for row in rows]
    if len(values) != len(set(values)):
        raise ValueError(f"Duplicate values found for primary key '{field}'")
    return set(values)


def require_fk(rows: list[dict[str, str]], field: str, valid: set[str], label: str) -> None:
    missing = [row[field] for row in rows if row[field] not in valid]
    if missing:
        raise ValueError(f"{label}: {len(missing)} orphan foreign keys in '{field}', examples={missing[:5]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate generated synthetic supply-chain CSVs")
    parser.add_argument("--input", default="data/generated", help="Directory containing generated CSV files")
    args = parser.parse_args()
    root = Path(args.input)

    names = [
        "warehouses", "products", "suppliers", "customers", "inventory_snapshots",
        "purchase_orders", "purchase_order_lines", "sales_orders", "sales_order_lines",
        "shipments", "shipment_lines", "shipment_events", "demand_forecasts",
    ]
    tables = {name: load_csv(root / f"{name}.csv") for name in names}

    keys = {
        "warehouses": unique_values(tables["warehouses"], "warehouse_id"),
        "products": unique_values(tables["products"], "sku_id"),
        "suppliers": unique_values(tables["suppliers"], "supplier_id"),
        "customers": unique_values(tables["customers"], "customer_id"),
        "purchase_orders": unique_values(tables["purchase_orders"], "po_id"),
        "purchase_order_lines": unique_values(tables["purchase_order_lines"], "po_line_id"),
        "sales_orders": unique_values(tables["sales_orders"], "sales_order_id"),
        "sales_order_lines": unique_values(tables["sales_order_lines"], "order_line_id"),
        "shipments": unique_values(tables["shipments"], "shipment_id"),
        "shipment_lines": unique_values(tables["shipment_lines"], "shipment_line_id"),
        "shipment_events": unique_values(tables["shipment_events"], "event_id"),
        "inventory_snapshots": unique_values(tables["inventory_snapshots"], "snapshot_id"),
        "demand_forecasts": unique_values(tables["demand_forecasts"], "forecast_id"),
    }

    require_fk(tables["inventory_snapshots"], "warehouse_id", keys["warehouses"], "inventory snapshots")
    require_fk(tables["inventory_snapshots"], "sku_id", keys["products"], "inventory snapshots")
    require_fk(tables["purchase_orders"], "supplier_id", keys["suppliers"], "purchase orders")
    require_fk(tables["purchase_orders"], "warehouse_id", keys["warehouses"], "purchase orders")
    require_fk(tables["purchase_order_lines"], "po_id", keys["purchase_orders"], "PO lines")
    require_fk(tables["purchase_order_lines"], "sku_id", keys["products"], "PO lines")
    require_fk(tables["sales_orders"], "customer_id", keys["customers"], "sales orders")
    require_fk(tables["sales_orders"], "warehouse_id", keys["warehouses"], "sales orders")
    require_fk(tables["sales_order_lines"], "sales_order_id", keys["sales_orders"], "sales order lines")
    require_fk(tables["sales_order_lines"], "sku_id", keys["products"], "sales order lines")
    require_fk(tables["shipments"], "sales_order_id", keys["sales_orders"], "shipments")
    require_fk(tables["shipments"], "warehouse_id", keys["warehouses"], "shipments")
    require_fk(tables["shipment_lines"], "shipment_id", keys["shipments"], "shipment lines")
    require_fk(tables["shipment_lines"], "order_line_id", keys["sales_order_lines"], "shipment lines")
    require_fk(tables["shipment_lines"], "sku_id", keys["products"], "shipment lines")
    require_fk(tables["shipment_events"], "shipment_id", keys["shipments"], "shipment events")
    require_fk(tables["demand_forecasts"], "warehouse_id", keys["warehouses"], "demand forecasts")
    require_fk(tables["demand_forecasts"], "sku_id", keys["products"], "demand forecasts")

    for row in tables["inventory_snapshots"]:
        expected = max(int(row["on_hand_units"]) - int(row["reserved_units"]), 0)
        if int(row["available_units"]) != expected:
            raise ValueError(f"Invalid available_units in snapshot {row['snapshot_id']}")
        if int(row["reserved_units"]) > int(row["on_hand_units"]):
            raise ValueError(f"Reserved units exceed on-hand in snapshot {row['snapshot_id']}")

    order_line_by_id = {row["order_line_id"]: row for row in tables["sales_order_lines"]}
    for row in tables["shipment_lines"]:
        ordered, shipped, delivered = int(row["ordered_qty"]), int(row["shipped_qty"]), int(row["delivered_qty"])
        if not (0 <= delivered <= shipped <= ordered):
            raise ValueError(f"Invalid shipment quantity hierarchy in {row['shipment_line_id']}")
        source = order_line_by_id[row["order_line_id"]]
        if row["sku_id"] != source["sku_id"] or ordered != int(source["ordered_qty"]):
            raise ValueError(f"Shipment line does not match its sales order line: {row['shipment_line_id']}")

    events_by_shipment: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in tables["shipment_events"]:
        events_by_shipment[row["shipment_id"]].append(row)
    for shipment in tables["shipments"]:
        events = sorted(events_by_shipment[shipment["shipment_id"]], key=lambda x: x["event_timestamp"])
        if shipment["status"] == "DELIVERED":
            if not shipment["actual_delivery_date"]:
                raise ValueError(f"Delivered shipment lacks actual_delivery_date: {shipment['shipment_id']}")
            if not any(e["event_type"] == "DELIVERED" for e in events):
                raise ValueError(f"Delivered shipment lacks DELIVERED event: {shipment['shipment_id']}")
        elif shipment["actual_delivery_date"]:
            raise ValueError(f"Non-delivered shipment has actual_delivery_date: {shipment['shipment_id']}")
        timestamps = [e["event_timestamp"] for e in events]
        if timestamps != sorted(timestamps):
            raise ValueError(f"Shipment events are not chronological: {shipment['shipment_id']}")

    for row in tables["purchase_order_lines"]:
        ordered, received = int(row["ordered_qty"]), int(row["received_qty"])
        if not (0 <= received <= ordered):
            raise ValueError(f"PO line received_qty must be within 0..ordered_qty: {row['po_line_id']}")

    forecast_dates = [row["forecast_date"] for row in tables["demand_forecasts"]]
    if not forecast_dates:
        raise ValueError("No demand forecasts generated")

    # DATA-005: every forecast date must be strictly after the dataset as_of_date.
    metadata_path = root / "metadata.json"
    if not metadata_path.is_file():
        raise ValueError(f"metadata.json not found in {root}")
    as_of = date.fromisoformat(json.loads(metadata_path.read_text(encoding="utf-8-sig"))["as_of_date"])
    not_future = [row["forecast_id"] for row in tables["demand_forecasts"]
                  if date.fromisoformat(row["forecast_date"]) <= as_of]
    if not_future:
        raise ValueError(f"{len(not_future)} forecasts dated on/before as_of_date {as_of}, examples={not_future[:5]}")

    print("PASS — synthetic data validation")
    for name in names:
        print(f"  {name:<24} {len(tables[name]):>8,} rows")
    print("  All tested primary keys, foreign keys, quantity rules, and shipment states are valid.")
    print(f"  All forecast dates are after as_of_date {as_of}; PO received_qty <= ordered_qty.")


if __name__ == "__main__":
    main()
