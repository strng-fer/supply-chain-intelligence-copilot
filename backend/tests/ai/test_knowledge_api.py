"""Knowledge API (CONTRACTS §6): role-visible sources + ADMIN-only reindex. scic_test_ai."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("ai_env")]

ADMIN_ONLY_TITLE = "SOP Rahasia: Kalibrasi Timbangan Gudang"
INVENTORY_TITLE = "SOP Demo: Inventory Monitoring and Replenishment"


def test_sources_requires_analyst(ai_client, ai_auth):
    assert ai_client.get("/api/v1/knowledge/sources", headers=ai_auth("viewer")).status_code == 403
    assert ai_client.get("/api/v1/knowledge/sources").status_code == 401


def test_analyst_sees_only_role_visible_sources(ai_client, ai_auth):
    body = ai_client.get("/api/v1/knowledge/sources", headers=ai_auth("analyst")).json()
    titles = {s["title"] for s in body["items"]}
    assert INVENTORY_TITLE in titles
    assert ADMIN_ONLY_TITLE not in titles
    sample = next(s for s in body["items"] if s["title"] == INVENTORY_TITLE)
    assert set(sample) == {"document_id", "title", "source_path", "version", "chunk_count",
                           "embedded_chunks", "indexed_at", "is_active"}
    assert sample["chunk_count"] >= 1 and sample["is_active"] is True
    assert not sample["source_path"].startswith("/") and not sample["source_path"].startswith("C:")


def test_admin_sees_admin_only_source(ai_client, ai_auth):
    body = ai_client.get("/api/v1/knowledge/sources", headers=ai_auth("admin")).json()
    assert ADMIN_ONLY_TITLE in {s["title"] for s in body["items"]}


def test_reindex_forbidden_for_analyst_ok_for_admin(ai_client, ai_auth, db):
    assert ai_client.post("/api/v1/knowledge/reindex", headers=ai_auth("analyst")).status_code == 403
    r = ai_client.post("/api/v1/knowledge/reindex", headers=ai_auth("admin"))
    assert r.status_code == 200, r.text
    summary = r.json()
    # knowledge_base is already indexed, so re-indexing leaves active versions unchanged (all skipped).
    assert "skipped" in summary and "indexed" in summary and "embeddings_enabled" in summary
    assert summary["deactivated_documents"] == 0
    audited = db.execute("SELECT count(*) AS n FROM audit.events WHERE event_type = 'knowledge.reindex'"
                         ).fetchone()["n"]
    assert audited >= 1
