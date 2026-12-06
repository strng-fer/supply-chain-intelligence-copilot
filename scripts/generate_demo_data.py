#!/usr/bin/env python3
"""Generate deterministic, fictional Indonesian FMCG supply-chain demo data.

Uses only the Python standard library. No network calls or real business data.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TZ = timezone(timedelta(hours=7))

WAREHOUSES = [
    ("WH-JKT-01", "NDP DC Jakarta", "Jakarta", "DKI Jakarta", "Jawa", "REGIONAL_DC", 65000),
    ("WH-BDG-01", "NDP Hub Bandung", "Bandung", "Jawa Barat", "Jawa", "DISTRIBUTION_HUB", 28000),
    ("WH-SMG-01", "NDP Hub Semarang", "Semarang", "Jawa Tengah", "Jawa", "DISTRIBUTION_HUB", 30000),
    ("WH-SBY-01", "NDP DC Surabaya", "Surabaya", "Jawa Timur", "Jawa", "REGIONAL_DC", 52000),
    ("WH-BDL-01", "NDP Hub Lampung", "Bandar Lampung", "Lampung", "Sumatra", "DISTRIBUTION_HUB", 22000),
    ("WH-MDN-01", "NDP DC Medan", "Medan", "Sumatera Utara", "Sumatra", "REGIONAL_DC", 36000),
    ("WH-MKS-01", "NDP Hub Makassar", "Makassar", "Sulawesi Selatan", "Sulawesi", "DISTRIBUTION_HUB", 24000),
]

PRODUCTS = [
    ("SKU-BVG-001", "Air Mineral 600 ml", "TirtaKita", "beverages", "bottled_water", "carton", 31000, 39000, 365, 5, 220),
    ("SKU-BVG-002", "Teh Melati 350 ml", "RasaRaya", "beverages", "ready_to_drink_tea", "carton", 42000, 52000, 270, 7, 180),
    ("SKU-BVG-003", "Minuman Jeruk 250 ml", "SegarSari", "beverages", "juice_drink", "carton", 36000, 46000, 180, 7, 160),
    ("SKU-IFS-001", "Mi Goreng Original", "DapurKita", "instant_food", "instant_noodles", "box", 78000, 96000, 240, 6, 260),
    ("SKU-IFS-002", "Mi Kuah Ayam Bawang", "DapurKita", "instant_food", "instant_noodles", "box", 76000, 94000, 240, 6, 240),
    ("SKU-IFS-003", "Bubur Instan Ayam", "PawonPraktis", "instant_food", "instant_meal", "box", 54000, 68000, 180, 8, 100),
    ("SKU-CKG-001", "Minyak Goreng 1 L", "SawitSejahtera", "cooking_ingredients", "cooking_oil", "carton", 168000, 187000, 365, 10, 150),
    ("SKU-CKG-002", "Gula Kristal 1 kg", "ManisNusa", "cooking_ingredients", "sugar", "bag", 14200, 17500, 730, 8, 180),
    ("SKU-CKG-003", "Tepung Serbaguna 1 kg", "BumiTepung", "cooking_ingredients", "flour", "bag", 11200, 14500, 365, 7, 140),
    ("SKU-DAI-001", "Susu UHT Cokelat 1 L", "SusuLoka", "dairy", "uht_milk", "carton", 118000, 139000, 180, 8, 100),
    ("SKU-DAI-002", "Susu UHT Plain 250 ml", "SusuLoka", "dairy", "uht_milk", "carton", 69000, 83000, 180, 8, 130),
    ("SKU-DAI-003", "Keju Olahan 170 g", "DeliRasa", "dairy", "processed_cheese", "pack", 19500, 24500, 120, 10, 70),
    ("SKU-PC-001", "Sabun Mandi 100 g", "BersihBersama", "personal_care", "bar_soap", "box", 52000, 67000, 1095, 6, 150),
    ("SKU-PC-002", "Sampo Harian 170 ml", "RambutSehat", "personal_care", "shampoo", "carton", 96000, 119000, 1095, 8, 110),
    ("SKU-PC-003", "Pasta Gigi 120 g", "SenyumTerang", "personal_care", "toothpaste", "box", 63000, 79000, 1095, 6, 120),
    ("SKU-HH-001", "Detergen Bubuk 800 g", "RumahWangi", "household", "detergent", "bag", 17800, 22500, 1095, 7, 170),
    ("SKU-HH-002", "Pembersih Lantai 800 ml", "RumahWangi", "household", "floor_cleaner", "bottle", 12800, 16900, 730, 6, 90),
    ("SKU-HH-003", "Tisu Wajah 200 sheets", "LembutAlami", "household", "tissue", "pack", 9200, 12500, 1095, 5, 130),
    ("SKU-IFS-004", "Biskuit Kelapa 250 g", "RenyahNusa", "instant_food", "biscuits", "box", 38500, 49000, 240, 5, 100),
    ("SKU-CKG-004", "Kecap Manis 600 ml", "RasaRaya", "cooking_ingredients", "condiment", "carton", 84000, 103000, 365, 8, 90),
]

SUPPLIERS = [
    ("SUP-001", "PT Sumber Pangan Fiktif", "Jakarta", "DKI Jakarta", "Jawa", "instant_food", 30),
    ("SUP-002", "CV Minuman Segar Nusantara", "Bandung", "Jawa Barat", "Jawa", "beverages", 21),
    ("SUP-003", "PT Agro Bahan Pangan Demo", "Lampung", "Lampung", "Sumatra", "cooking_ingredients", 30),
    ("SUP-004", "PT Susu Sejahtera Contoh", "Malang", "Jawa Timur", "Jawa", "dairy", 21),
    ("SUP-005", "CV Kebutuhan Rumah Fiktif", "Semarang", "Jawa Tengah", "Jawa", "household", 14),
    ("SUP-006", "PT Perawatan Harian Demo", "Tangerang", "Banten", "Jawa", "personal_care", 30),
    ("SUP-007", "UD Pangan Makmur Contoh", "Medan", "Sumatera Utara", "Sumatra", "instant_food", 21),
    ("SUP-008", "PT Distribusi Timur Fiktif", "Makassar", "Sulawesi Selatan", "Sulawesi", "beverages", 30),
    ("SUP-009", "CV Bahan Pokok Bersama", "Surabaya", "Jawa Timur", "Jawa", "cooking_ingredients", 14),
    ("SUP-010", "PT Produk Konsumen Demo", "Yogyakarta", "DI Yogyakarta", "Jawa", "personal_care", 30),
]

CUSTOMER_CITIES = [
    ("Jakarta", "DKI Jakarta", "Jawa"), ("Bekasi", "Jawa Barat", "Jawa"),
    ("Bandung", "Jawa Barat", "Jawa"), ("Cirebon", "Jawa Barat", "Jawa"),
    ("Semarang", "Jawa Tengah", "Jawa"), ("Solo", "Jawa Tengah", "Jawa"),
    ("Surabaya", "Jawa Timur", "Jawa"), ("Malang", "Jawa Timur", "Jawa"),
    ("Bandar Lampung", "Lampung", "Sumatra"), ("Palembang", "Sumatera Selatan", "Sumatra"),
    ("Medan", "Sumatera Utara", "Sumatra"), ("Pekanbaru", "Riau", "Sumatra"),
    ("Makassar", "Sulawesi Selatan", "Sulawesi"), ("Parepare", "Sulawesi Selatan", "Sulawesi"),
]

CARRIERS = ["LintasRaya Logistics", "NusaKargo Express", "Cakra Distribusi", "AngkutPrima", "JalurKita Transport"]
CUSTOMER_PREFIXES = ["Toko", "Grosir", "Ritel", "Mart", "Sentra"]
CUSTOMER_NAMES = ["Maju Jaya", "Sumber Rezeki", "Berkah Utama", "Mitra Niaga", "Cahaya Baru", "Karya Mandiri", "Pangan Sejahtera", "Harapan Kita"]


def iso_ts(d: date, hour: int = 9, minute: int = 0) -> str:
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=TZ).isoformat()


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate fictional Indonesian FMCG supply-chain CSV data")
    parser.add_argument("--output", default="data/generated", help="Output directory")
    parser.add_argument("--as-of", default=date.today().isoformat(), help="Anchor date YYYY-MM-DD")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--scale", choices=["small", "medium", "large"], default="medium")
    args = parser.parse_args()

    as_of = date.fromisoformat(args.as_of)
    rng = random.Random(args.seed)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    scale_cfg = {
        "small": {"orders": 90, "customers": 18, "suppliers": 6, "products": 12, "inv_days": 14, "forecast_days": 7},
        "medium": {"orders": 300, "customers": 36, "suppliers": 10, "products": 20, "inv_days": 30, "forecast_days": 14},
        "large": {"orders": 1200, "customers": 120, "suppliers": 10, "products": 20, "inv_days": 60, "forecast_days": 30},
    }[args.scale]

    warehouse_rows = [
        {"warehouse_id": w[0], "warehouse_name": w[1], "city": w[2], "province": w[3], "region": w[4],
         "warehouse_type": w[5], "capacity_units": w[6], "is_active": True}
        for w in WAREHOUSES
    ]
    product_source = PRODUCTS[:scale_cfg["products"]]
    product_rows = [
        {"sku_id": p[0], "sku_name": p[1], "brand_name": p[2], "category": p[3], "subcategory": p[4],
         "uom": p[5], "unit_cost_idr": p[6], "unit_price_idr": p[7], "shelf_life_days": p[8],
         "default_lead_time_days": p[9], "safety_stock_units": p[10]}
        for p in product_source
    ]
    supplier_source = SUPPLIERS[:scale_cfg["suppliers"]]
    supplier_rows = [
        {"supplier_id": s[0], "supplier_name": s[1], "origin_city": s[2], "origin_province": s[3],
         "region": s[4], "supplier_category": s[5], "payment_terms_days": s[6], "is_active": True}
        for s in supplier_source
    ]

    region_wh: dict[str, list[str]] = defaultdict(list)
    for w in WAREHOUSES:
        region_wh[w[4]].append(w[0])
    wh_by_id = {w[0]: w for w in WAREHOUSES}
    product_by_id = {p[0]: p for p in product_source}
    supplier_by_id = {s[0]: s for s in supplier_source}
    warehouse_ids = [w[0] for w in WAREHOUSES]
    product_ids = [p[0] for p in product_source]
    supplier_ids = [s[0] for s in supplier_source]

    customer_rows = []
    for i in range(scale_cfg["customers"]):
        city, province, region = rng.choice(CUSTOMER_CITIES)
        ctype = rng.choices(["MODERN_TRADE", "MINIMARKET", "WHOLESALER", "TRADITIONAL_RETAIL"], [15, 35, 25, 25])[0]
        customer_rows.append({
            "customer_id": f"CUS-{i+1:04d}",
            "customer_name": f"{rng.choice(CUSTOMER_PREFIXES)} {rng.choice(CUSTOMER_NAMES)} {i+1:02d}",
            "customer_type": ctype, "city": city, "province": province, "region": region,
            "service_tier": rng.choices(["A", "B", "C"], [20, 45, 35])[0],
        })
    customer_by_id = {c["customer_id"]: c for c in customer_rows}

    # Generate purchase order headers and lines first, so inventory inbound can be derived.
    po_rows: list[dict[str, Any]] = []
    po_line_rows: list[dict[str, Any]] = []
    po_line_counter = 0
    po_count = max(45, int(scale_cfg["orders"] * 0.42))
    for i in range(po_count):
        po_id = f"PO-{as_of:%Y%m}-{i+1:05d}"
        supplier_id = rng.choice(supplier_ids)
        warehouse_id = rng.choice(warehouse_ids)
        created_date = as_of - timedelta(days=rng.randint(3, 65))
        header_requested = created_date + timedelta(days=rng.randint(5, 18))
        line_statuses = []
        line_count = rng.randint(1, 3)
        for line_no in range(1, line_count + 1):
            sku_id = rng.choice(product_ids)
            product = product_by_id[sku_id]
            supplier = supplier_by_id[supplier_id]
            base_lead = int(product[9])
            region_penalty = 2 if supplier[4] != wh_by_id[warehouse_id][4] else 0
            promised = created_date + timedelta(days=max(3, base_lead + region_penalty + rng.randint(-1, 4)))
            ordered_qty = rng.randint(50, 420)
            r = rng.random()
            if promised <= as_of:
                if r < 0.68:
                    line_status = "RECEIVED"
                    received_qty = ordered_qty
                    actual_date = promised + timedelta(days=rng.choices([-3, -1, 0, 1, 2, 4, 7], [5, 10, 20, 20, 20, 18, 7])[0])
                    actual_date = min(actual_date, as_of)
                elif r < 0.80:
                    line_status = "PARTIAL"
                    received_qty = int(ordered_qty * rng.uniform(0.45, 0.88))
                    actual_date = min(promised + timedelta(days=rng.randint(0, 5)), as_of)
                else:
                    line_status = "OVERDUE"
                    received_qty = 0
                    actual_date = None
            else:
                if r < 0.08:
                    line_status = "CANCELLED"
                    received_qty = 0
                    actual_date = None
                elif r < 0.52:
                    line_status = "IN_TRANSIT"
                    received_qty = 0
                    actual_date = None
                else:
                    line_status = "OPEN"
                    received_qty = 0
                    actual_date = None
            po_line_counter += 1
            po_line_rows.append({
                "po_line_id": f"POL-{po_line_counter:06d}", "po_id": po_id, "line_number": line_no,
                "sku_id": sku_id, "ordered_qty": ordered_qty, "received_qty": received_qty,
                "unit_cost_idr": int(product[6]), "promised_receipt_date": promised.isoformat(),
                "actual_receipt_date": actual_date.isoformat() if actual_date else "", "line_status": line_status,
            })
            line_statuses.append(line_status)
        if all(s == "CANCELLED" for s in line_statuses):
            po_status = "CANCELLED"
        elif all(s == "RECEIVED" for s in line_statuses):
            po_status = "RECEIVED"
        elif "OVERDUE" in line_statuses:
            po_status = "OVERDUE"
        elif "PARTIAL" in line_statuses:
            po_status = "PARTIALLY_RECEIVED"
        elif "IN_TRANSIT" in line_statuses:
            po_status = "IN_TRANSIT"
        else:
            po_status = "APPROVED"
        po_rows.append({
            "po_id": po_id, "supplier_id": supplier_id, "warehouse_id": warehouse_id,
            "created_date": created_date.isoformat(), "requested_receipt_date": header_requested.isoformat(),
            "status": po_status, "currency": "IDR", "created_by": "demo.procurement",
        })

    # Build customers, orders, shipment headers/lines/events.
    sales_order_rows: list[dict[str, Any]] = []
    sales_order_line_rows: list[dict[str, Any]] = []
    shipment_rows: list[dict[str, Any]] = []
    shipment_line_rows: list[dict[str, Any]] = []
    shipment_event_rows: list[dict[str, Any]] = []
    order_line_counter = 0
    shipment_line_counter = 0
    event_counter = 0
    for i in range(scale_cfg["orders"]):
        so_id = f"SO-{as_of:%Y%m}-{i+1:06d}"
        customer = rng.choice(customer_rows)
        possible_wh = region_wh.get(customer["region"], warehouse_ids)
        warehouse_id = rng.choice(possible_wh)
        order_date = as_of - timedelta(days=rng.randint(0, 48))
        route_days = rng.randint(1, 6) + (1 if customer["region"] != wh_by_id[warehouse_id][4] else 0)
        promised = order_date + timedelta(days=route_days)
        order_lines = []
        for line_no in range(1, rng.randint(2, 4)):
            sku_id = rng.choice(product_ids)
            product = product_by_id[sku_id]
            ordered_qty = rng.randint(12, 160)
            order_line_counter += 1
            line = {
                "order_line_id": f"SOL-{order_line_counter:07d}", "sales_order_id": so_id,
                "line_number": line_no, "sku_id": sku_id, "ordered_qty": ordered_qty,
                "unit_price_idr": int(product[7]),
            }
            order_lines.append(line)
            sales_order_line_rows.append(line)

        # Set shipment status based on due date and a deliberately imperfect service pattern.
        if promised < as_of:
            status_roll = rng.random()
            if status_roll < 0.79:
                ship_status = "DELIVERED"
            elif status_roll < 0.92:
                ship_status = "DELAYED"
            elif status_roll < 0.98:
                ship_status = "IN_TRANSIT"
            else:
                ship_status = "PENDING"
        else:
            ship_status = "IN_TRANSIT" if rng.random() < 0.65 else "PENDING"

        dispatch_date = min(order_date + timedelta(days=rng.randint(1, 2)), as_of) if ship_status != "PENDING" else None
        if ship_status == "DELIVERED":
            delta = rng.choices([-2, -1, 0, 1, 2, 4, 6], [7, 13, 28, 20, 16, 12, 4])[0]
            proposed_delivery = min(promised + timedelta(days=delta), as_of)
            actual_delivery = max(dispatch_date or order_date, proposed_delivery)
        else:
            actual_delivery = None

        shipment_id = f"SHP-{as_of:%Y%m}-{i+1:06d}"
        carrier = rng.choice(CARRIERS)
        delay_code = "" if (actual_delivery is None or actual_delivery <= promised) else rng.choice(["HUB_BACKLOG", "WEATHER_DEMO", "CAPACITY_CONSTRAINT", "DELIVERY_ATTEMPT_RETRY"])
        if ship_status == "DELAYED":
            delay_code = rng.choice(["HUB_BACKLOG", "CAPACITY_CONSTRAINT", "DELIVERY_ATTEMPT_RETRY", "SCAN_GAP"])
        shipment_rows.append({
            "shipment_id": shipment_id, "sales_order_id": so_id, "warehouse_id": warehouse_id,
            "carrier_name": carrier, "transport_mode": rng.choice(["TRUCK", "VAN", "THIRD_PARTY"]),
            "dispatch_date": dispatch_date.isoformat() if dispatch_date else "",
            "promised_delivery_date": promised.isoformat(),
            "actual_delivery_date": actual_delivery.isoformat() if actual_delivery else "",
            "status": ship_status, "delay_reason_code": delay_code,
            "destination_city": customer["city"], "destination_province": customer["province"],
            "destination_region": customer["region"],
        })

        for line in order_lines:
            shipped_qty = line["ordered_qty"] if ship_status != "PENDING" else 0
            if ship_status == "DELIVERED":
                delivered_qty = int(shipped_qty * rng.uniform(0.82, 1.0)) if rng.random() < 0.08 else shipped_qty
            else:
                delivered_qty = 0
            shipment_line_counter += 1
            shipment_line_rows.append({
                "shipment_line_id": f"SHPL-{shipment_line_counter:07d}", "shipment_id": shipment_id,
                "order_line_id": line["order_line_id"], "sku_id": line["sku_id"],
                "ordered_qty": line["ordered_qty"], "shipped_qty": shipped_qty, "delivered_qty": delivered_qty,
            })

        # Shipment lifecycle events are chronological. Missing scans are intentionally represented.
        milestones = [("ORDER_RELEASED", order_date, "Order released to warehouse")]
        if ship_status != "PENDING":
            picked_day = min(order_date + timedelta(days=1), dispatch_date or as_of)
            milestones.append(("PICKED", picked_day, "Items picked and packed"))
            if dispatch_date:
                milestones.append(("DISPATCHED", dispatch_date, "Shipment dispatched from origin warehouse"))
            if ship_status in ("IN_TRANSIT", "DELAYED", "DELIVERED"):
                terminal_day = actual_delivery if ship_status == "DELIVERED" else as_of
                arrival_day = min((dispatch_date or order_date) + timedelta(days=1), terminal_day or as_of)
                if rng.random() > 0.16:
                    milestones.append(("ARRIVED_HUB", arrival_day, "Arrived at transit hub"))
                if ship_status == "DELIVERED":
                    out_day = max(arrival_day, (actual_delivery or as_of) - timedelta(days=1))
                    if rng.random() > 0.10 and out_day <= (actual_delivery or as_of):
                        milestones.append(("OUT_FOR_DELIVERY", out_day, "Out for delivery"))
                    milestones.append(("DELIVERED", actual_delivery or as_of, "Delivered to customer"))
                elif ship_status == "DELAYED":
                    milestones.append(("DELIVERY_EXCEPTION", as_of, f"Open delivery exception: {delay_code}"))
        rank = {"ORDER_RELEASED": 0, "PICKED": 1, "DISPATCHED": 2, "ARRIVED_HUB": 3,
                "OUT_FOR_DELIVERY": 4, "DELIVERY_EXCEPTION": 4, "DELIVERED": 5}
        milestones = [(typ, min(day, as_of), note) for typ, day, note in milestones if day <= as_of]
        milestones.sort(key=lambda x: (x[1], rank.get(x[0], 99)))
        for event_idx, (typ, day, note) in enumerate(milestones):
            event_counter += 1
            shipment_event_rows.append({
                "event_id": f"EVT-{event_counter:08d}", "shipment_id": shipment_id,
                "event_type": typ, "event_timestamp": iso_ts(day, min(8 + event_idx, 22), 15),
                "event_location": wh_by_id[warehouse_id][2] if typ in ("ORDER_RELEASED", "PICKED", "DISPATCHED") else customer["city"],
                "event_note": note,
            })

        if ship_status == "DELIVERED":
            order_status = "DELIVERED" if all(x["delivered_qty"] == x["ordered_qty"] for x in shipment_line_rows[-len(order_lines):]) else "PARTIALLY_DELIVERED"
        elif ship_status == "PENDING":
            order_status = "OPEN"
        else:
            order_status = "SHIPPED"
        sales_order_rows.append({
            "sales_order_id": so_id, "customer_id": customer["customer_id"], "warehouse_id": warehouse_id,
            "order_date": order_date.isoformat(), "requested_delivery_date": promised.isoformat(),
            "order_status": order_status, "channel": rng.choice(["MODERN_TRADE", "GENERAL_TRADE", "WHOLESALER", "E_COMMERCE"]),
        })

    # Inventory history; latest snapshot deliberately includes a few risk cases.
    inbound_by_day: dict[tuple[str, str, date], int] = defaultdict(int)
    for line in po_line_rows:
        if line["line_status"] in ("CANCELLED", "RECEIVED"):
            continue
        promised_day = date.fromisoformat(line["promised_receipt_date"])
        po_head = next((p for p in po_rows if p["po_id"] == line["po_id"]), None)
        if not po_head:
            continue
        po_created = date.fromisoformat(po_head["created_date"])
        po_warehouse_id = po_head["warehouse_id"]
        outstanding = max(0, int(line["ordered_qty"]) - int(line["received_qty"]))
        for day_offset in range(0, scale_cfg["inv_days"]):
            snap_day = as_of - timedelta(days=day_offset)
            if po_created <= snap_day < promised_day:
                inbound_by_day[(po_warehouse_id, line["sku_id"], snap_day)] += outstanding

    inventory_rows = []
    snapshot_counter = 0
    final_stock_map: dict[tuple[str, str], int] = {}
    risk_pairs = set()
    for wi, warehouse_id in enumerate(warehouse_ids):
        for pi, sku_id in enumerate(product_ids):
            product = product_by_id[sku_id]
            safety = int(product[10])
            daily_demand = max(2, int((pi % 5 + 3) * (1.0 + wi * 0.04)))
            base_stock = safety + daily_demand * rng.randint(5, 15)
            if (wi + pi) % 13 == 0:
                risk_pairs.add((warehouse_id, sku_id))
            for day_offset in reversed(range(scale_cfg["inv_days"])):
                snap_day = as_of - timedelta(days=day_offset)
                noise = rng.randint(-daily_demand * 2, daily_demand * 2)
                trend = -day_offset * max(0, daily_demand // 12)
                on_hand = max(0, base_stock + noise + trend)
                if snap_day == as_of and (warehouse_id, sku_id) in risk_pairs:
                    on_hand = max(0, int(safety * rng.uniform(0.25, 0.72)))
                reserved = min(on_hand, int(on_hand * rng.uniform(0.03, 0.24)))
                available = max(on_hand - reserved, 0)
                inbound = inbound_by_day[(warehouse_id, sku_id, snap_day)]
                snapshot_counter += 1
                inventory_rows.append({
                    "snapshot_id": f"INV-{snapshot_counter:08d}", "snapshot_date": snap_day.isoformat(),
                    "warehouse_id": warehouse_id, "sku_id": sku_id, "on_hand_units": on_hand,
                    "reserved_units": reserved, "available_units": available,
                    "inbound_open_units": inbound, "stock_value_idr": on_hand * int(product[6]),
                    "snapshot_source": "SYNTHETIC_GENERATOR",
                })
                if snap_day == as_of:
                    final_stock_map[(warehouse_id, sku_id)] = available

    # Forecast rows: all SKU/warehouse combinations for the requested horizon.
    forecast_rows = []
    forecast_counter = 0
    for warehouse_id in warehouse_ids:
        for sku_id in product_ids:
            product = product_by_id[sku_id]
            base_daily = max(2, int((product_ids.index(sku_id) % 5 + 3) * (1 + warehouse_ids.index(warehouse_id) * 0.04)))
            for offset in range(1, scale_cfg["forecast_days"] + 1):
                forecast_day = as_of + timedelta(days=offset)
                seasonal = 1.35 if forecast_day.weekday() in (4, 5) else 1.0
                promo_spike = 1.55 if (product_ids.index(sku_id) + offset) % 37 == 0 else 1.0
                qty = max(1, int(base_daily * seasonal * promo_spike * rng.uniform(0.75, 1.28)))
                forecast_counter += 1
                forecast_rows.append({
                    "forecast_id": f"FC-{forecast_counter:08d}", "forecast_date": forecast_day.isoformat(),
                    "warehouse_id": warehouse_id, "sku_id": sku_id, "forecast_qty": qty,
                    "forecast_method": "SYNTHETIC_BASELINE", "generated_at": iso_ts(as_of, 6, 0),
                })

    # Ensure the output includes all expected columns and consistent ordering.
    tables = {
        "warehouses.csv": warehouse_rows,
        "products.csv": product_rows,
        "suppliers.csv": supplier_rows,
        "customers.csv": customer_rows,
        "inventory_snapshots.csv": inventory_rows,
        "purchase_orders.csv": po_rows,
        "purchase_order_lines.csv": po_line_rows,
        "sales_orders.csv": sales_order_rows,
        "sales_order_lines.csv": sales_order_line_rows,
        "shipments.csv": shipment_rows,
        "shipment_lines.csv": shipment_line_rows,
        "shipment_events.csv": shipment_event_rows,
        "demand_forecasts.csv": forecast_rows,
    }
    for filename, rows in tables.items():
        write_csv(out / filename, rows)

    metadata = {
        "dataset_name": "Nusantara Distribusi Pangan Synthetic Supply Chain Demo",
        "synthetic": True,
        "disclaimer": "All entities and transactions are fictional synthetic demo data. Not actual company performance or an industry benchmark.",
        "as_of_date": as_of.isoformat(),
        "generated_at": iso_ts(as_of, 6, 0),
        "seed": args.seed,
        "scale": args.scale,
        "currency": "IDR",
        "timezone": "Asia/Jakarta",
        "warehouse_count": len(warehouse_rows),
        "product_count": len(product_rows),
        "supplier_count": len(supplier_rows),
        "customer_count": len(customer_rows),
        "row_counts": {name.removesuffix(".csv"): len(rows) for name, rows in tables.items()},
        "risk_pairs_seeded": len(risk_pairs),
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Generated synthetic demo data in: {out.resolve()}")
    print(f"As-of date: {as_of.isoformat()} | Scale: {args.scale} | Seed: {args.seed}")
    for name, rows in tables.items():
        print(f"  {name:<30} {len(rows):>7,} rows")
    print("  metadata.json")


if __name__ == "__main__":
    main()
