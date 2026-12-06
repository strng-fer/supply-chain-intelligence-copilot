"""DATA-001 determinism, DATA-005 validator, DATA-006 seed counts, DATA-007 atomic failure."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from app.core.config import REPO_ROOT
from app.db.migrate import apply_migrations
from app.db.seed import TABLES, SeedError, seed
from app.db.urls import to_libpq_dsn

GENERATOR = REPO_ROOT / "scripts" / "generate_demo_data.py"
VALIDATOR = REPO_ROOT / "scripts" / "validate_demo_data.py"
GENERATED = REPO_ROOT / "data" / "generated"
PK = {
    "warehouses": "warehouse_id", "products": "sku_id", "suppliers": "supplier_id", "customers": "customer_id",
    "inventory_snapshots": "snapshot_id", "purchase_orders": "po_id", "purchase_order_lines": "po_line_id",
    "sales_orders": "sales_order_id", "sales_order_lines": "order_line_id", "shipments": "shipment_id",
    "shipment_lines": "shipment_line_id", "shipment_events": "event_id", "demand_forecasts": "forecast_id",
}


def _generate(out: Path) -> None:
    subprocess.run(
        [sys.executable, str(GENERATOR), "--output", str(out), "--as-of", "2026-12-06", "--seed", "42"],
        check=True, capture_output=True, cwd=REPO_ROOT,
    )


def _files(d: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(d.iterdir()) if p.is_file()}


def test_data_001_generator_is_deterministic(tmp_path):
    _generate(tmp_path / "a")
    _generate(tmp_path / "b")
    a, b = _files(tmp_path / "a"), _files(tmp_path / "b")
    assert len(a) == 14 and a == b
    # The committed dataset is the same output (compared without line-ending differences).
    committed = _files(GENERATED)
    assert set(committed) == set(a)
    for name, content in a.items():
        assert content.replace(b"\r\n", b"\n") == committed[name].replace(b"\r\n", b"\n"), name


def _run_validator(input_dir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # validator prints non-ASCII; Windows default is cp1252
    return subprocess.run([sys.executable, str(VALIDATOR), "--input", str(input_dir)],
                          capture_output=True, text=True, encoding="utf-8", cwd=REPO_ROOT, env=env)


def test_data_005_validator_passes_on_generated_data():
    res = _run_validator(GENERATED)
    assert res.returncode == 0, res.stderr
    assert "PASS" in res.stdout


def test_data_005_validator_rejects_forecast_on_as_of(tmp_path):
    shutil.copytree(GENERATED, tmp_path / "d")
    meta_path = tmp_path / "d" / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["as_of_date"] = "2026-12-07"  # first forecast date is 2026-12-07
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    res = _run_validator(tmp_path / "d")
    assert res.returncode != 0 and "as_of_date" in res.stderr


def _counts(url: str) -> dict[str, int]:
    with psycopg.connect(to_libpq_dsn(url)) as conn:
        return {
            t: conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("ops", t))).fetchone()[0]
            for t in [*TABLES, "dataset_metadata"]
        }


@pytest.mark.db
def test_data_006_seed_real_dataset_into_demo_db(admin_url):
    apply_migrations(admin_url, verbose=False)
    meta = json.loads((GENERATED / "metadata.json").read_text(encoding="utf-8"))
    for _ in range(2):  # idempotent re-run
        loaded = seed(admin_url, GENERATED)
        assert loaded == meta["row_counts"]
    assert {k: v for k, v in _counts(admin_url).items() if k != "dataset_metadata"} == meta["row_counts"]
    with psycopg.connect(to_libpq_dsn(admin_url)) as conn:
        for table, pk in PK.items():
            q = sql.SQL("SELECT count(*) - count(DISTINCT {}) FROM {}").format(
                sql.Identifier(pk), sql.Identifier("ops", table))
            assert conn.execute(q).fetchone()[0] == 0, table
        users = dict(conn.execute("SELECT username, role FROM app.users").fetchall())
        assert users == {"admin": "ADMIN", "manager": "MANAGER", "analyst": "ANALYST", "viewer": "VIEWER"}
        as_of = conn.execute("SELECT analytics.as_of_date()").fetchone()[0]
        assert as_of.isoformat() == "2026-12-06"


def _fixture_copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


@pytest.mark.db
def test_data_007_missing_file_errors_and_changes_nothing(kpi_db, kpi_fixture_dir, tmp_path):
    before = _counts(kpi_db)
    d = _fixture_copy(kpi_fixture_dir, tmp_path / "fx")
    (d / "kpi_shipments.csv").unlink()
    with pytest.raises(SeedError, match="missing file: kpi_shipments.csv"):
        seed(kpi_db, d, prefix="kpi_", seed_users=False)
    assert _counts(kpi_db) == before


@pytest.mark.db
def test_data_007_header_mismatch_errors_and_changes_nothing(kpi_db, kpi_fixture_dir, tmp_path):
    before = _counts(kpi_db)
    d = _fixture_copy(kpi_fixture_dir, tmp_path / "fx")
    p = d / "kpi_products.csv"
    p.write_text(p.read_text(encoding="utf-8").replace("unit_cost_idr", "unit_cost", 1), encoding="utf-8")
    with pytest.raises(SeedError, match="header mismatch in kpi_products.csv"):
        seed(kpi_db, d, prefix="kpi_", seed_users=False)
    assert _counts(kpi_db) == before


@pytest.mark.db
def test_data_007_failure_after_truncate_rolls_back(kpi_db, kpi_fixture_dir, tmp_path):
    """A bad row in a late table (FK violation) must roll back the TRUNCATE and earlier loads."""
    before = _counts(kpi_db)
    d = _fixture_copy(kpi_fixture_dir, tmp_path / "fx")
    p = d / "kpi_demand_forecasts.csv"
    p.write_text(p.read_text(encoding="utf-8").replace("WH-B,SKU-3", "WH-ZZ,SKU-3", 1), encoding="utf-8")
    with pytest.raises(SeedError, match="kpi_demand_forecasts.csv"):
        seed(kpi_db, d, prefix="kpi_", seed_users=False)
    assert _counts(kpi_db) == before


@pytest.mark.db
def test_data_007_row_count_mismatch_rolls_back(kpi_db, kpi_fixture_dir, tmp_path):
    before = _counts(kpi_db)
    d = _fixture_copy(kpi_fixture_dir, tmp_path / "fx")
    meta_path = d / "kpi_metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["row_counts"]["shipments"] = 9
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(SeedError, match="shipments: loaded 8 != metadata 9"):
        seed(kpi_db, d, prefix="kpi_", seed_users=False)
    assert _counts(kpi_db) == before
