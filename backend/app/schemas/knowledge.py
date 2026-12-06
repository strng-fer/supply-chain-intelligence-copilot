"""Knowledge-base API models (CONTRACTS §6: /knowledge/sources, /knowledge/reindex)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class KnowledgeSource(BaseModel):
    document_id: str
    title: str
    source_path: str  # repo-relative POSIX path
    version: str
    chunk_count: int = 0
    embedded_chunks: int = 0
    indexed_at: str
    is_active: bool = True


class KnowledgeSourcesResponse(BaseModel):
    items: list[KnowledgeSource] = Field(default_factory=list)
    total: int = 0


class ReindexResponse(BaseModel):
    indexed: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    reactivated: list[str] = Field(default_factory=list)
    embedded: list[str] = Field(default_factory=list)
    deactivated_documents: int = 0
    chunks_written: int = 0
    embeddings_written: int = 0
    notes: list[str] = Field(default_factory=list)
    embeddings_enabled: bool = False


__all__ = ["KnowledgeSource", "KnowledgeSourcesResponse", "ReindexResponse"]
