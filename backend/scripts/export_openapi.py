"""Write the OpenAPI schema to docs/openapi.json (pretty, sorted keys).

Usage (from backend/):  .venv\\Scripts\\python scripts/export_openapi.py [--output PATH]
Does not connect to the database.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import REPO_ROOT  # noqa: E402
from app.main import create_app  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "docs" / "openapi.json")
    args = parser.parse_args(argv)
    schema = create_app().openapi()
    args.output.write_text(json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {args.output} ({len(schema.get('paths', {}))} paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
