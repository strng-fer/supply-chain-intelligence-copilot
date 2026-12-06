"""Index markdown SOPs into ``knowledge.documents`` / ``knowledge.chunks``.

Per source path:
- active document with the same content hash -> skipped (embeddings back-filled
  if they are missing and an embedder is given; access_roles updated if passed);
- otherwise the old active document and its chunks are marked inactive and the
  new version is inserted (or an older identical version is re-activated).

Embeddings: ``embedder=None`` stores NULL embeddings (lexical retrieval only).
``ModelUnavailable`` from the embedder also gives NULL embeddings plus a note.

CLI (runtime role scic_app, which may write ``knowledge``):
    python -m app.knowledge.index [--include-test-fixtures] [--no-embeddings]
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection

from app.ai.providers.base import EMBEDDING_DIM, EmbeddingModel, ModelUnavailable
from app.core.config import REPO_ROOT
from app.knowledge.parser import chunk_document, content_hash, normalize_text, parse_markdown, version_of

KNOWLEDGE_DIR = REPO_ROOT / "data" / "knowledge_base"
TEST_FIXTURE_DIR = REPO_ROOT / "data" / "test_fixtures"
TEST_FIXTURE_GLOB = "sop_*.md"
DEFAULT_ACCESS_ROLES = ("ANALYST", "MANAGER", "ADMIN")
VALID_ROLES = frozenset({"VIEWER", "ANALYST", "MANAGER", "ADMIN"})


@dataclass
class IndexSummary:
    indexed: list[str] = field(default_factory=list)  # source paths with a new active version
    skipped: list[str] = field(default_factory=list)  # unchanged
    reactivated: list[str] = field(default_factory=list)  # reverted to an earlier indexed version
    embedded: list[str] = field(default_factory=list)  # unchanged docs whose missing embeddings were filled
    deactivated_documents: int = 0
    chunks_written: int = 0
    embeddings_written: int = 0
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def source_path_for(path: Path) -> str:
    """Repo-relative POSIX path when inside the repo (stable across machines), else absolute."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def vector_literal(vec: Sequence[float]) -> str:
    """pgvector text form, bound as a parameter and cast with CAST(:v AS vector)."""
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


def _embed(embedder: EmbeddingModel | None, texts: list[str], label: str,
           summary: IndexSummary) -> list[str | None]:
    if embedder is None or not texts:
        return [None] * len(texts)
    try:
        vectors = embedder.embed(texts)
        if len(vectors) != len(texts) or any(len(v) != EMBEDDING_DIM for v in vectors):
            raise ModelUnavailable("embedder returned wrong shape", reason="bad_response")
    except ModelUnavailable as exc:
        summary.notes.append(f"{label}: embeddings unavailable ({exc.reason}); stored NULL embeddings")
        return [None] * len(texts)
    return [vector_literal(v) for v in vectors]


def _roles(access_roles: Iterable[str] | None) -> list[str] | None:
    if access_roles is None:
        return None
    roles = [r.strip().upper() for r in access_roles]
    bad = [r for r in roles if r not in VALID_ROLES]
    if bad or not roles:
        raise ValueError(f"invalid access_roles: {bad or roles}")
    return sorted(set(roles))


def _chunk_texts(conn: Connection, document_id: str) -> list[tuple[str, str, str]]:
    rows = conn.execute(text(
        "SELECT id::text, coalesce(section, ''), content FROM knowledge.chunks "
        "WHERE document_id = CAST(:d AS uuid) AND embedding IS NULL ORDER BY chunk_index"
    ), {"d": document_id}).all()
    return [(r[0], r[1], r[2]) for r in rows]


def embedding_text(title: str, section: str, content: str) -> str:
    """What gets embedded for a chunk (title + section give the vector topical context)."""
    return f"{title}\n{section}\n{content}"


def _write_embeddings(conn: Connection, ids: list[str], vectors: list[str | None]) -> int:
    n = 0
    for chunk_id, vec in zip(ids, vectors):
        if vec is not None:
            conn.execute(text("UPDATE knowledge.chunks SET embedding = CAST(:v AS vector) "
                              "WHERE id = CAST(:i AS uuid)"), {"v": vec, "i": chunk_id})
            n += 1
    return n


def _index_one(conn: Connection, path: Path, *, embedder: EmbeddingModel | None,
               roles: list[str] | None, summary: IndexSummary) -> None:
    raw = normalize_text(path.read_text(encoding="utf-8"))
    src = source_path_for(path)
    digest = content_hash(raw)
    version = version_of(digest)
    doc = parse_markdown(raw, fallback_title=path.stem)

    active = conn.execute(text(
        "SELECT id::text, content_hash, title FROM knowledge.documents "
        "WHERE source_path = :p AND is_active ORDER BY indexed_at DESC"
    ), {"p": src}).all()
    if active and active[0][1] == digest and len(active) == 1:
        doc_id = active[0][0]
        if roles is not None:
            conn.execute(text("UPDATE knowledge.documents SET access_roles = CAST(:r AS text[]) "
                              "WHERE id = CAST(:d AS uuid)"), {"r": roles, "d": doc_id})
        missing = _chunk_texts(conn, doc_id) if embedder is not None else []
        if missing:
            vecs = _embed(embedder, [embedding_text(doc.title, s, c) for _, s, c in missing], src, summary)
            written = _write_embeddings(conn, [m[0] for m in missing], vecs)
            summary.embeddings_written += written
            if written:
                summary.embedded.append(src)
        summary.skipped.append(src)
        return

    # Content changed (or first index): retire every active version of this source.
    res = conn.execute(text("UPDATE knowledge.documents SET is_active = false "
                            "WHERE source_path = :p AND is_active RETURNING id"), {"p": src})
    retired = [r[0] for r in res.all()]
    if retired:
        conn.execute(text("UPDATE knowledge.chunks SET is_active = false WHERE document_id = ANY(:ids)"),
                     {"ids": retired})
        summary.deactivated_documents += len(retired)

    previous = conn.execute(text(
        "SELECT id::text FROM knowledge.documents WHERE source_path = :p AND version = :v"
    ), {"p": src, "v": version}).first()
    if previous is not None:  # reverted to content that was indexed before
        doc_id = previous[0]
        conn.execute(text("UPDATE knowledge.documents SET is_active = true, indexed_at = now(), "
                          "access_roles = coalesce(CAST(:r AS text[]), access_roles) WHERE id = CAST(:d AS uuid)"),
                     {"r": roles, "d": doc_id})
        conn.execute(text("UPDATE knowledge.chunks SET is_active = true WHERE document_id = CAST(:d AS uuid)"),
                     {"d": doc_id})
        summary.reactivated.append(src)
        missing = _chunk_texts(conn, doc_id) if embedder is not None else []
        if missing:
            vecs = _embed(embedder, [embedding_text(doc.title, s, c) for _, s, c in missing], src, summary)
            summary.embeddings_written += _write_embeddings(conn, [m[0] for m in missing], vecs)
        return

    doc_id = conn.execute(text(
        "INSERT INTO knowledge.documents (source_path, title, version, content_hash, access_roles) "
        "VALUES (:p, :t, :v, :h, coalesce(CAST(:r AS text[]), ARRAY['ANALYST', 'MANAGER', 'ADMIN']::text[])) "
        "RETURNING id::text"
    ), {"p": src, "t": doc.title, "v": version, "h": digest, "r": roles}).scalar_one()

    chunks = chunk_document(doc)
    vectors = _embed(embedder, [embedding_text(doc.title, c.section, c.content) for c in chunks], src, summary)
    for chunk, vec in zip(chunks, vectors):
        conn.execute(text(
            "INSERT INTO knowledge.chunks (document_id, chunk_index, section, content, embedding, token_count, "
            "version) VALUES (CAST(:d AS uuid), :i, :s, :c, CAST(:e AS vector), :n, :v)"
        ), {"d": doc_id, "i": chunk.index, "s": chunk.section, "c": chunk.content, "e": vec,
            "n": chunk.token_count, "v": version})
        summary.embeddings_written += vec is not None
    summary.chunks_written += len(chunks)
    summary.indexed.append(src)


def index_sources(engine_or_conn: Engine | Connection, paths: Iterable[Path | str], *,
                  embedder: EmbeddingModel | None = None,
                  access_roles: Iterable[str] | None = None) -> IndexSummary:
    """Index markdown files. With an Engine: one committed transaction. With a Connection: caller commits.

    ``access_roles=None`` keeps the DB default (ANALYST, MANAGER, ADMIN) for new
    documents and leaves existing documents' roles unchanged.
    """
    roles = _roles(access_roles)
    files = [Path(p) for p in paths]
    for f in files:
        if f.suffix.lower() != ".md" or not f.is_file():
            raise ValueError(f"not a markdown file: {f}")
    summary = IndexSummary()

    def run(conn: Connection) -> None:
        for f in files:
            _index_one(conn, f, embedder=embedder, roles=roles, summary=summary)

    if isinstance(engine_or_conn, Engine):
        with engine_or_conn.begin() as conn:
            run(conn)
    else:
        run(engine_or_conn)
    return summary


def default_paths(*, include_test_fixtures: bool = False) -> list[Path]:
    paths = sorted(KNOWLEDGE_DIR.glob("*.md"))
    if include_test_fixtures:
        paths += sorted(TEST_FIXTURE_DIR.glob(TEST_FIXTURE_GLOB))
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Index SOP markdown into knowledge.* (scic_app role)")
    parser.add_argument("--include-test-fixtures", action="store_true",
                        help="also index data/test_fixtures/sop_*.md (injection/conflict test SOPs)")
    parser.add_argument("--no-embeddings", action="store_true", help="store NULL embeddings (lexical only)")
    args = parser.parse_args(argv)

    from app.ai.providers import get_embedding_model
    from app.db.session import get_app_engine

    embedder = None if args.no_embeddings else get_embedding_model()
    paths = default_paths(include_test_fixtures=args.include_test_fixtures)
    summary = index_sources(get_app_engine(), paths, embedder=embedder)
    print(f"indexed={len(summary.indexed)} skipped={len(summary.skipped)} reactivated={len(summary.reactivated)} "
          f"chunks={summary.chunks_written} embeddings={summary.embeddings_written} "
          f"deactivated_documents={summary.deactivated_documents}")
    for p in summary.indexed:
        print(f"  indexed  {p}")
    for p in summary.skipped:
        print(f"  skipped  {p}")
    for note in summary.notes:
        print(f"  note: {note}")
    if embedder is None and not args.no_embeddings:
        print("  note: embedding model not configured; stored NULL embeddings (lexical retrieval only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
