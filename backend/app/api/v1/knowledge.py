"""Knowledge-base API (CONTRACTS §6).

``GET /knowledge/sources`` (ANALYST+) lists only SOP documents whose
``access_roles`` include the caller's role. ``POST /knowledge/reindex`` (ADMIN)
re-indexes ``data/knowledge_base`` with the configured embedder (lexical only
when embeddings are unavailable) and is audited.
"""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.ai.providers import get_embedding_model
from app.api.deps import AdminUser, AnalystUser, DbSession
from app.audit import record_event
from app.core.logging import get_logger
from app.knowledge.index import default_paths, index_sources
from app.schemas.common import ERROR_RESPONSES
from app.schemas.knowledge import KnowledgeSource, KnowledgeSourcesResponse, ReindexResponse

log = get_logger("api.knowledge")

router = APIRouter(prefix="/knowledge", tags=["knowledge"], responses=ERROR_RESPONSES)


@router.get("/sources", response_model=KnowledgeSourcesResponse, summary="List role-visible SOP sources")
def list_sources(session: DbSession, user: AnalystUser) -> dict:
    rows = session.execute(
        text("""
            SELECT d.id::text AS document_id, d.title, d.source_path, d.version, d.is_active, d.indexed_at,
                   count(c.id)                                    AS chunk_count,
                   count(c.id) FILTER (WHERE c.embedding IS NOT NULL) AS embedded_chunks
            FROM knowledge.documents d
            LEFT JOIN knowledge.chunks c ON c.document_id = d.id AND c.is_active
            WHERE d.is_active AND CAST(:role AS text) = ANY(d.access_roles)
            GROUP BY d.id, d.title, d.source_path, d.version, d.is_active, d.indexed_at
            ORDER BY d.title, d.source_path
        """),
        {"role": user.role},
    ).mappings().all()
    items = [
        KnowledgeSource(
            document_id=r["document_id"], title=r["title"], source_path=r["source_path"], version=r["version"],
            chunk_count=int(r["chunk_count"] or 0), embedded_chunks=int(r["embedded_chunks"] or 0),
            indexed_at=r["indexed_at"].isoformat() if hasattr(r["indexed_at"], "isoformat") else str(r["indexed_at"]),
            is_active=bool(r["is_active"]),
        )
        for r in rows
    ]
    return {"items": items, "total": len(items)}


@router.post("/reindex", response_model=ReindexResponse, summary="Re-index data/knowledge_base (ADMIN)")
def reindex(session: DbSession, user: AdminUser) -> dict:
    embedder = get_embedding_model()
    summary = index_sources(session.connection(), default_paths(), embedder=embedder)
    record_event(session, event_type="knowledge.reindex", user=user, resource="knowledge", action="reindex",
                 details={"indexed": summary.indexed, "skipped": summary.skipped,
                          "reactivated": summary.reactivated, "chunks_written": summary.chunks_written,
                          "embeddings_written": summary.embeddings_written,
                          "deactivated_documents": summary.deactivated_documents,
                          "embeddings_enabled": embedder is not None})
    return {**summary.as_dict(), "embeddings_enabled": embedder is not None}


__all__ = ["router"]
