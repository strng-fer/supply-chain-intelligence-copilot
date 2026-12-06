"""Evidence models shared by AI tools and the Copilot graph (CONTRACTS §8).

``model_dump()`` of ``AnalyticsEvidence`` / ``DocumentEvidence`` gives exactly the
contract shape. ``DocumentEvidence`` also carries internal fields (full chunk
``content`` for prompts and the component scores) that are excluded from dumps.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EVIDENCE_ROW_CAP = 50  # CONTRACTS §8: rows in evidence capped at 50


class AnalyticsEvidence(BaseModel):
    """One deterministic data result (template or validated Text-to-SQL)."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str  # "A1", "A2", ...
    query_id: str  # template id ("tpl.kpi_summary") or caller-supplied id for Text-to-SQL
    title: str
    sql: str  # exact SQL text that was executed (bind placeholders, never values)
    params: dict[str, Any] = Field(default_factory=dict)  # bound values, JSON-safe
    filters: dict[str, Any] = Field(default_factory=dict)  # ResolvedFilters.as_dict()
    row_count: int  # rows in the result after max_rows truncation; may exceed len(rows)
    truncated: bool = False  # True when the result hit max_rows (more rows existed)
    duration_ms: int = 0
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)  # first <= 50 rows


class DocumentEvidence(BaseModel):
    """One retrieved SOP chunk."""

    citation_id: str  # "D1", "D2", ...
    document_id: str
    chunk_id: str
    title: str
    section: str
    version: str
    snippet: str  # <= 300 chars
    score: float  # relevance 0..1 = max(cosine similarity, lexical query-term coverage)
    retrieval: Literal["vector", "lexical"]  # "vector" if the chunk was a vector hit

    # Internal fields: excluded from model_dump() and therefore from API output.
    content: str = Field(default="", exclude=True, repr=False)  # full chunk text for prompts
    source_path: str = Field(default="", exclude=True)
    vector_score: float | None = Field(default=None, exclude=True)  # cosine similarity
    lexical_score: float | None = Field(default=None, exclude=True)  # query-term coverage 0..1
    rank_score: float = Field(default=0.0, exclude=True)  # reciprocal-rank-fusion score (ordering)


class SqlFailure(BaseModel):
    """Text-to-SQL did not produce evidence. ``message`` is safe to show users."""

    reason_code: str  # guard codes, or forbidden | invalid_params | query_timeout | execution_error
    message: str
    query_id: str = ""
    evidence_id: str = ""
    sql_hash: str | None = None
    duration_ms: int = 0
    executed: bool = False  # whether anything reached the database


class TemplateResult(BaseModel):
    """Deterministic KPI template output: evidence + Indonesian fact sentences computed by code."""

    evidence: AnalyticsEvidence
    facts: list[str] = Field(default_factory=list)


__all__ = ["EVIDENCE_ROW_CAP", "AnalyticsEvidence", "DocumentEvidence", "SqlFailure", "TemplateResult"]
