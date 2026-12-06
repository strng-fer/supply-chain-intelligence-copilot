"""Markdown parsing/chunking and versioned re-indexing (ACCEPTANCE RAG-006)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.ai.providers.fake import FailingEmbeddingModel
from app.ai.tools.rag_tool import retrieve
from app.core.config import REPO_ROOT
from app.db.session import get_app_engine
from app.knowledge.index import default_paths, index_sources, source_path_for
from app.knowledge.parser import CHUNK_SIZE, chunk_document, content_hash, parse_markdown, version_of

INVENTORY = REPO_ROOT / "data" / "knowledge_base" / "sop_inventory_replenishment.md"


def test_parser_title_and_sections():
    doc = parse_markdown(INVENTORY.read_text(encoding="utf-8"))
    assert doc.title == "SOP Demo: Inventory Monitoring and Replenishment"
    paths = [s.path for s in doc.sections]
    assert "2. Stock cover and risk" in paths and "1. Daily inventory review" in paths
    assert paths[0] == "Pendahuluan"  # the disclaimer blockquote before the first H2


def test_parser_nested_headings_and_code_fences():
    md = "# T\n\n## 1. A\n\ntext a\n\n### Detail\n\ntext d\n\n```\n# not a heading\n```\n\n## 2. B\n\ntext b\n"
    doc = parse_markdown(md)
    assert [s.path for s in doc.sections] == ["1. A", "1. A > Detail", "2. B"]
    assert "# not a heading" in doc.sections[1].text


def test_chunks_bounded_with_overlap_and_never_cross_sections():
    para = " ".join(f"kalimat nomor {i} tentang stok gudang." for i in range(60))
    md = f"# T\n\n## 1. Panjang\n\n{para}\n\n{para}\n\n## 2. Pendek\n\nsingkat.\n"
    chunks = chunk_document(parse_markdown(md))
    long = [c for c in chunks if c.section == "1. Panjang"]
    assert len(long) >= 3 and all(len(c.content) <= CHUNK_SIZE + 130 for c in chunks)
    head = long[1].content.split("\n\n")[0]
    assert long[0].content.endswith(head) and 0 < len(head) <= 120  # ~120 char overlap carried over
    assert [c.content for c in chunks if c.section == "2. Pendek"] == ["singkat."]
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_hash_ignores_line_endings_and_version_is_12_hex():
    h = content_hash("a\r\nb")
    assert h == content_hash("a\nb") and len(h) == 64
    assert version_of(h) == h[:12]


def test_default_paths_exclude_test_fixtures_unless_asked():
    assert all("test_fixtures" not in str(p) for p in default_paths())
    with_fx = {p.name for p in default_paths(include_test_fixtures=True)}
    assert {"sop_injection_test.md", "sop_conflict_a.md", "sop_conflict_b.md"} <= with_fx
    assert not any(n.startswith("kpi_") for n in with_fx)


V1 = "# SOP Uji Reindex\n\n## 1. Ambang\n\nAmbang reorder gudang flamingo adalah 10 unit.\n"
V2 = "# SOP Uji Reindex\n\n## 1. Ambang\n\nAmbang reorder gudang flamingo adalah 25 unit.\n"


def _docs(db, src):
    return db.execute("SELECT id, version, is_active, content_hash FROM knowledge.documents WHERE source_path = %s "
                      "ORDER BY indexed_at", (src,)).fetchall()


def _chunks(db, doc_id):
    return db.execute("SELECT is_active, version, embedding IS NOT NULL AS has_emb FROM knowledge.chunks "
                      "WHERE document_id = %s", (doc_id,)).fetchall()


@pytest.mark.db
def test_rag_006_reindex_versions_and_skip(ai_env, db, tmp_path: Path, fake_embedder):
    f = tmp_path / "sop_reindex.md"
    f.write_text(V1, encoding="utf-8")
    src = source_path_for(f)
    engine = get_app_engine()

    s1 = index_sources(engine, [f], embedder=fake_embedder)
    assert s1.indexed == [src] and s1.chunks_written == 1 and s1.embeddings_written == 1
    s2 = index_sources(engine, [f], embedder=fake_embedder)  # unchanged file -> skipped
    assert s2.skipped == [src] and s2.indexed == [] and s2.chunks_written == 0
    [old] = _docs(db, src)

    f.write_text(V2, encoding="utf-8")
    s3 = index_sources(engine, [f], embedder=fake_embedder)
    assert s3.indexed == [src] and s3.deactivated_documents == 1
    docs = _docs(db, src)
    assert [d["is_active"] for d in docs] == [False, True]
    new = docs[1]
    assert new["version"] != old["version"] and new["version"] == new["content_hash"][:12]
    assert all(not c["is_active"] for c in _chunks(db, old["id"]))
    assert all(c["is_active"] and c["version"] == new["version"] for c in _chunks(db, new["id"]))

    # Citations resolve to the active version only.
    with engine.connect() as conn:
        hits = retrieve(conn, "ambang reorder gudang flamingo", user_role="ANALYST", embedder=fake_embedder)
    mine = [h for h in hits if h.source_path == src]
    assert mine and all(h.version == new["version"] and "25 unit" in h.content for h in mine)

    # Reverting the content re-activates the earlier version instead of duplicating it.
    f.write_text(V1, encoding="utf-8")
    s4 = index_sources(engine, [f])
    assert s4.reactivated == [src]
    assert {d["version"]: d["is_active"] for d in _docs(db, src)} == {old["version"]: True, new["version"]: False}


@pytest.mark.db
def test_index_without_embeddings_then_backfill(ai_env, db, tmp_path: Path, fake_embedder):
    f = tmp_path / "sop_backfill.md"
    f.write_text("# SOP Backfill\n\n## 1. Bagian\n\nIsi bagian burung kakaktua.\n", encoding="utf-8")
    src = source_path_for(f)
    s1 = index_sources(get_app_engine(), [f], embedder=FailingEmbeddingModel())
    assert s1.indexed == [src] and s1.embeddings_written == 0 and "embeddings unavailable" in s1.notes[0]
    [doc] = _docs(db, src)
    assert not any(c["has_emb"] for c in _chunks(db, doc["id"]))
    s2 = index_sources(get_app_engine(), [f], embedder=fake_embedder)
    assert s2.skipped == [src] and s2.embedded == [src] and s2.embeddings_written == 1
    assert all(c["has_emb"] for c in _chunks(db, doc["id"]))


@pytest.mark.db
def test_index_access_roles_validated(ai_env, tmp_path: Path):
    f = tmp_path / "sop_roles.md"
    f.write_text("# X\n\n## 1. Y\n\nz\n", encoding="utf-8")
    with pytest.raises(ValueError):
        index_sources(get_app_engine(), [f], access_roles=["ROOT"])
    with pytest.raises(ValueError):
        index_sources(get_app_engine(), [tmp_path / "missing.md"])


@pytest.mark.db
def test_seeded_index_has_all_sources(db):
    rows = db.execute("SELECT source_path, access_roles FROM knowledge.documents WHERE is_active").fetchall()
    paths = {r["source_path"] for r in rows}
    assert {f"data/knowledge_base/{p.name}" for p in default_paths()} <= paths
    assert "data/test_fixtures/sop_injection_test.md" in paths
    default = [r for r in rows if r["source_path"].startswith("data/")]
    assert all(r["access_roles"] == ["ANALYST", "MANAGER", "ADMIN"] for r in default)
