"""Load the synthetic CSV dataset into ops.* and seed demo users.

Usage (from backend/):
    python -m app.db.seed [--data-dir ../data/generated] [--database-url URL]

Everything runs in ONE transaction (DATA-007): file/header validation happens
before any write, and a row-count mismatch against metadata.json rolls back
the whole load. Re-running replaces ops data with the same rows (idempotent).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from app.core.config import REPO_ROOT, get_settings
from app.db.passwords import hash_password, verify_password
from app.db.urls import to_libpq_dsn

DEFAULT_DATA_DIR = REPO_ROOT / "data" / "generated"

# FK load order. Column lists are the CSV headers (DATA_DICTIONARY §3).
TABLES: dict[str, tuple[str, ...]] = {
    "warehouses": ("warehouse_id", "warehouse_name", "city", "province", "region", "warehouse_type",
                   "capacity_units", "is_active"),
    "products": ("sku_id", "sku_name", "brand_name", "category", "subcategory", "uom", "unit_cost_idr",
                 "unit_price_idr", "shelf_life_days", "default_lead_time_days", "safety_stock_units"),
    "suppliers": ("supplier_id", "supplier_name", "origin_city", "origin_province", "region",
                  "supplier_category", "payment_terms_days", "is_active"),
    "customers": ("customer_id", "customer_name", "customer_type", "city", "province", "region",
                  "service_tier"),
    "inventory_snapshots": ("snapshot_id", "snapshot_date", "warehouse_id", "sku_id", "on_hand_units",
                            "reserved_units", "available_units", "inbound_open_units", "stock_value_idr",
                            "snapshot_source"),
    "purchase_orders": ("po_id", "supplier_id", "warehouse_id", "created_date", "requested_receipt_date",
                        "status", "currency", "created_by"),
    "purchase_order_lines": ("po_line_id", "po_id", "line_number", "sku_id", "ordered_qty", "received_qty",
                             "unit_cost_idr", "promised_receipt_date", "actual_receipt_date", "line_status"),
    "sales_orders": ("sales_order_id", "customer_id", "warehouse_id", "order_date", "requested_delivery_date",
                     "order_status", "channel"),
    "sales_order_lines": ("order_line_id", "sales_order_id", "line_number", "sku_id", "ordered_qty",
                          "unit_price_idr"),
    "shipments": ("shipment_id", "sales_order_id", "warehouse_id", "carrier_name", "transport_mode",
                  "dispatch_date", "promised_delivery_date", "actual_delivery_date", "status",
                  "delay_reason_code", "destination_city", "destination_province", "destination_region"),
    "shipment_lines": ("shipment_line_id", "shipment_id", "order_line_id", "sku_id", "ordered_qty",
                       "shipped_qty", "delivered_qty"),
    "shipment_events": ("event_id", "shipment_id", "event_type", "event_timestamp", "event_location",
                        "event_note"),
    "demand_forecasts": ("forecast_id", "forecast_date", "warehouse_id", "sku_id", "forecast_qty",
                         "forecast_method", "generated_at"),
}

# Development-only demo accounts (CONTRACTS §6).
DEMO_USERS: tuple[tuple[str, str, str, str], ...] = (
    ("admin", "Admin Demo", "ADMIN", "admin-demo"),
    ("manager", "Manager Demo", "MANAGER", "manager-demo"),
    ("analyst", "Analyst Demo", "ANALYST", "analyst-demo"),
    ("viewer", "Viewer Demo", "VIEWER", "viewer-demo"),
)


class SeedError(RuntimeError):
    pass


@dataclass(frozen=True)
class DatasetFiles:
    data_dir: Path
    prefix: str = ""

    def csv_path(self, table: str) -> Path:
        return self.data_dir / f"{self.prefix}{table}.csv"

    @property
    def metadata_path(self) -> Path:
        return self.data_dir / f"{self.prefix}metadata.json"


def validate_files(files: DatasetFiles) -> dict:
    """Check every file exists and every header matches. Returns parsed metadata."""
    if not files.data_dir.is_dir():
        raise SeedError(f"Data directory not found: {files.data_dir}")
    problems: list[str] = []
    if not files.metadata_path.is_file():
        problems.append(f"missing file: {files.metadata_path.name}")
    for table, expected in TABLES.items():
        path = files.csv_path(table)
        if not path.is_file():
            problems.append(f"missing file: {path.name}")
            continue
        with path.open("r", newline="", encoding="utf-8-sig") as f:
            header = next(csv.reader(f), [])
        if tuple(header) != expected:
            problems.append(f"header mismatch in {path.name}: expected {list(expected)}, got {header}")
    if problems:
        raise SeedError("Dataset validation failed; nothing loaded:\n  - " + "\n  - ".join(problems))

    try:
        metadata = json.loads(files.metadata_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SeedError(f"{files.metadata_path.name} is not valid JSON: {exc}") from exc
    row_counts = metadata.get("row_counts")
    if not isinstance(row_counts, dict) or set(row_counts) != set(TABLES):
        raise SeedError(f"{files.metadata_path.name}: row_counts must list exactly {sorted(TABLES)}")
    if "as_of_date" not in metadata:
        raise SeedError(f"{files.metadata_path.name}: as_of_date is required")
    return metadata


def _rows(path: Path) -> Iterator[list[str | None]]:
    """CSV rows with empty strings converted to NULL (DATA_DICTIONARY §1)."""
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if row:
                yield [value if value != "" else None for value in row]


def _copy_table(cur: psycopg.Cursor, table: str, columns: tuple[str, ...], path: Path) -> None:
    stmt = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier("ops", table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    with cur.copy(stmt) as copy:
        for row in _rows(path):
            if len(row) != len(columns):
                raise SeedError(f"{path.name}: row has {len(row)} fields, expected {len(columns)}: {row[:3]}")
            copy.write_row(row)


def _seed_users(cur: psycopg.Cursor) -> None:
    """Upsert demo users. An existing hash is kept if it still matches the demo password."""
    for username, display_name, role, password in DEMO_USERS:
        row = cur.execute("SELECT password_hash FROM app.users WHERE username = %s", (username,)).fetchone()
        if row is None:
            cur.execute(
                "INSERT INTO app.users (username, display_name, role, password_hash, is_active) "
                "VALUES (%s, %s, %s, %s, true)",
                (username, display_name, role, hash_password(password)),
            )
            continue
        password_hash = row[0] if verify_password(password, row[0]) else hash_password(password)
        cur.execute(
            "UPDATE app.users SET display_name = %s, role = %s, password_hash = %s, is_active = true "
            "WHERE username = %s",
            (display_name, role, password_hash, username),
        )


def load_dataset(conn: psycopg.Connection, files: DatasetFiles, *, seed_users: bool = True) -> dict[str, int]:
    """Validate, then truncate+load ops.* in one transaction on ``conn``. Returns loaded counts."""
    metadata = validate_files(files)
    expected = {k: int(v) for k, v in metadata["row_counts"].items()}

    with conn.transaction(), conn.cursor() as cur:
        targets = [sql.Identifier("ops", t) for t in [*TABLES, "dataset_metadata"]]
        cur.execute(sql.SQL("TRUNCATE {}").format(sql.SQL(", ").join(targets)))
        for table, columns in TABLES.items():
            try:
                _copy_table(cur, table, columns, files.csv_path(table))
            except psycopg.Error as exc:
                raise SeedError(f"Loading {files.csv_path(table).name} failed: {exc}") from exc
        for key, value in metadata.items():
            cur.execute("INSERT INTO ops.dataset_metadata (key, value) VALUES (%s, %s)", (key, Jsonb(value)))

        loaded: dict[str, int] = {}
        for table in TABLES:
            count = cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("ops", table))).fetchone()
            loaded[table] = int(count[0])
        mismatches = {t: (loaded[t], expected[t]) for t in TABLES if loaded[t] != expected[t]}
        if mismatches:
            detail = ", ".join(f"{t}: loaded {a} != metadata {b}" for t, (a, b) in mismatches.items())
            raise SeedError(f"Row counts differ from {files.metadata_path.name}; rolled back. {detail}")

        if seed_users:
            _seed_users(cur)
    return loaded


def seed(database_url: str, data_dir: Path = DEFAULT_DATA_DIR, *, prefix: str = "", seed_users: bool = True) -> dict[str, int]:
    files = DatasetFiles(Path(data_dir), prefix)
    validate_files(files)  # fail before connecting if inputs are wrong
    with psycopg.connect(to_libpq_dsn(database_url), autocommit=True, connect_timeout=10) as conn:
        return load_dataset(conn, files, seed_users=seed_users)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load synthetic CSVs into ops.* and seed demo users (admin role).")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--database-url", default=None, help="Defaults to DATABASE_ADMIN_URL")
    parser.add_argument("--skip-users", action="store_true", help="Do not upsert demo users")
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_admin_url
    try:
        counts = seed(url, args.data_dir, seed_users=not args.skip_users)
    except (SeedError, psycopg.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Loaded {args.data_dir.resolve()} (counts match metadata.json)")
    for table, count in counts.items():
        print(f"  ops.{table:<24} {count:>8,}")
    if not args.skip_users:
        print("  demo users: " + ", ".join(u[0] for u in DEMO_USERS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
