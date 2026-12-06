"""SOP retrieval (TECHNICAL_BLUEPRINT §12, SECURITY_PRIVACY §4).

- Access control is part of every retrieval query: ``d.is_active AND c.is_active
  AND :role = ANY(d.access_roles)`` is in the same WHERE clause that is ranked,
  so restricted chunks are never candidates (RAG-005).
- Lexical: ``ts_rank(tsv, plainto_tsquery('simple', :q))``; when that matches
  nothing, an OR-of-terms ``to_tsquery('simple', :q)`` built from ``\\w+`` tokens
  (bound parameter, never string-formatted into SQL).
- Vector: cosine distance ``embedding <=> :vec`` when a query embedding exists.
- Both: reciprocal-rank fusion. Embeddings down -> lexical only.

Retrieved text is untrusted data: pass it to prompts only through
``wrap_untrusted_documents``.
"""
from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text

from app.ai.evidence import DocumentEvidence
from app.ai.providers.base import EmbeddingModel, ModelUnavailable
from app.core.logging import get_logger
from app.knowledge.index import vector_literal

log = get_logger("ai.rag")

SNIPPET_CHARS = 300
CANDIDATES_PER_RETRIEVER = 20
RRF_K = 60
MAX_QUERY_TERMS = 24
MIN_LEXICAL_COVERAGE = 0.5  # share of query terms present in the chunk
MIN_VECTOR_SIMILARITY = 0.45  # cosine; see AIConfig.rag_min_vector_score
VALID_ROLES = frozenset({"VIEWER", "ANALYST", "MANAGER", "ADMIN"})

_WORD = re.compile(r"\w+", re.UNICODE)
STOPWORDS = frozenset("""
apa apakah bagaimana berapa bisa dalam dan dari dengan di ini itu jika juga ke kami kita
mana mengapa oleh pada saat sebagai siapa tentang untuk yang ada adalah akan atau belum
harus kapan karena lebih menurut saja sudah tidak tolong mohon jelaskan sebutkan berikan
the a an and or of to in on for is are be by with what how which when why who does do
""".split())


@dataclass
class RetrievalResult:
    documents: list[DocumentEvidence]
    mode: str  # "hybrid" | "lexical" | "vector" | "none"
    notes: list[str] = field(default_factory=list)  # e.g. "embeddings unavailable; lexical fallback"


def query_terms(query: str) -> list[str]:
    """Lower-cased ``\\w+`` tokens minus stopwords, de-duplicated, capped."""
    terms: list[str] = []
    for tok in _WORD.findall(query.lower()):
        if len(tok) < 2 or tok in STOPWORDS:
            continue
        if tok not in terms:
            terms.append(tok)
    return terms[:MAX_QUERY_TERMS]


def term_coverage(terms: Sequence[str], section: str, content: str) -> float:
    if not terms:
        return 0.0
    tokens = set(_WORD.findall(f"{section} {content}".lower()))
    return sum(1 for t in terms if t in tokens) / len(terms)


def _snippet(content: str, terms: Sequence[str]) -> str:
    flat = " ".join(content.split())
    if len(flat) <= SNIPPET_CHARS:
        return flat
    low = flat.lower()
    positions = [p for p in (low.find(t) for t in terms) if p >= 0]
    start = 0
    if positions and min(positions) > SNIPPET_CHARS // 2:
        start = flat.rfind(" ", 0, min(positions) - 60) + 1
    body = flat[start:start + SNIPPET_CHARS - 2]
    cut = body.rfind(" ")
    if cut > SNIPPET_CHARS // 2:
        body = body[:cut]
    prefix = "…" if start > 0 else ""
    return (prefix + body + "…")[:SNIPPET_CHARS]


_ACCESS_SQL = "d.is_active AND c.is_active AND CAST(:role AS text) = ANY(d.access_roles)"
_SELECT_SQL = ("SELECT c.id::text AS chunk_id, d.id::text AS document_id, d.title, coalesce(c.section, '') AS section, "
               "c.version, c.content, d.source_path")


def _lexical(conn: Any, terms: list[str], role: str, limit: int) -> list[dict[str, Any]]:
    if not terms:
        return []
    params = {"role": role, "n": limit}
    for tsquery_fn, q in (("plainto_tsquery", " ".join(terms)), ("to_tsquery", " | ".join(terms))):
        rows = conn.execute(text(
            f"""
            {_SELECT_SQL}, ts_rank(c.tsv, q.query) AS lex_rank
            FROM knowledge.chunks c
            JOIN knowledge.documents d ON d.id = c.document_id
            CROSS JOIN {tsquery_fn}('simple', CAST(:q AS text)) AS q(query)
            WHERE {_ACCESS_SQL} AND c.tsv @@ q.query
            ORDER BY lex_rank DESC, c.id
            LIMIT :n
            """
        ), {**params, "q": q}).mappings().all()
        if rows:
            return [dict(r) for r in rows]
    return []


def _vector(conn: Any, vec: list[float], role: str, limit: int) -> list[dict[str, Any]]:
    rows = conn.execute(text(
        f"""
        {_SELECT_SQL}, 1 - (c.embedding <=> CAST(:vec AS vector)) AS similarity
        FROM knowledge.chunks c
        JOIN knowledge.documents d ON d.id = c.document_id
        WHERE {_ACCESS_SQL} AND c.embedding IS NOT NULL
        ORDER BY c.embedding <=> CAST(:vec AS vector), c.id
        LIMIT :n
        """
    ), {"role": role, "n": limit, "vec": vector_literal(vec)}).mappings().all()
    return [dict(r) for r in rows]


def _query_vector(embedder: EmbeddingModel | None, query: str, notes: list[str]) -> list[float] | None:
    if embedder is None:
        return None
    try:
        vectors = embedder.embed([query])
        return vectors[0] if vectors else None
    except ModelUnavailable as exc:
        notes.append(f"Embedding model unavailable ({exc.reason}); lexical retrieval only.")
        log.warning("query embedding failed; lexical fallback", extra={"reason": exc.reason})
        return None


def retrieve_detailed(conn: Any, query: str, *, user_role: str, k: int = 5,
                      embedder: EmbeddingModel | None = None) -> RetrievalResult:
    """Like ``retrieve`` but also reports the retrieval mode and fallback notes."""
    role = (user_role or "").strip().upper()
    k = max(1, min(int(k), 20))
    if role not in VALID_ROLES or not (query or "").strip():
        return RetrievalResult([], "none")
    notes: list[str] = []
    terms = query_terms(query)
    pool = max(CANDIDATES_PER_RETRIEVER, k * 4)
    lexical = _lexical(conn, terms, role, pool)
    qvec = _query_vector(embedder, query, notes)
    vector = _vector(conn, qvec, role, pool) if qvec is not None else []

    fused: dict[str, dict[str, Any]] = {}
    for rank, row in enumerate(lexical, start=1):
        item = fused.setdefault(row["chunk_id"], {"row": row, "rrf": 0.0, "sim": None})
        item["rrf"] += 1.0 / (RRF_K + rank)
    for rank, row in enumerate((v for v in vector if float(v["similarity"]) > 0.0), start=1):
        item = fused.setdefault(row["chunk_id"], {"row": row, "rrf": 0.0, "sim": None})
        item["rrf"] += 1.0 / (RRF_K + rank)
        item["sim"] = max(0.0, min(1.0, float(row["similarity"])))

    docs: list[DocumentEvidence] = []
    for item in fused.values():
        row = item["row"]
        coverage = term_coverage(terms, row["section"], row["content"])
        sim = item["sim"]
        docs.append(DocumentEvidence(
            citation_id="", document_id=row["document_id"], chunk_id=row["chunk_id"], title=row["title"],
            section=row["section"], version=row["version"], snippet=_snippet(row["content"], terms),
            score=round(max(coverage, sim or 0.0), 4), retrieval="vector" if sim is not None else "lexical",
            content=row["content"], source_path=row["source_path"], vector_score=sim,
            lexical_score=round(coverage, 4), rank_score=item["rrf"],
        ))
    docs.sort(key=lambda d: (-d.rank_score, -d.score, d.chunk_id))
    docs = docs[:k]
    for i, d in enumerate(docs, start=1):
        d.citation_id = f"D{i}"
    mode = "hybrid" if lexical and vector else "vector" if vector else "lexical" if lexical else "none"
    return RetrievalResult(docs, mode, notes)


def retrieve(conn: Any, query: str, *, user_role: str, k: int = 5,
             embedder: EmbeddingModel | None = None) -> list[DocumentEvidence]:
    """Top-``k`` SOP chunks the role may read, as citations D1..Dk.

    ``conn``: SQLAlchemy Session or Connection (scic_app). ``embedder=None`` ->
    lexical only; pass ``get_embedding_model()`` for hybrid retrieval.
    """
    return retrieve_detailed(conn, query, user_role=user_role, k=k, embedder=embedder).documents


def has_sufficient_evidence(docs: Sequence[DocumentEvidence], *,
                            min_lexical_coverage: float = MIN_LEXICAL_COVERAGE,
                            min_vector_similarity: float | None = None) -> bool:
    """True when at least one chunk is relevant enough to answer from (RAG-002 gate).

    Relevant = lexical query-term coverage >= ``min_lexical_coverage`` or cosine
    similarity >= ``min_vector_similarity`` (default: ``AIConfig.rag_min_vector_score``).
    When False the Copilot must say the sources do not contain enough information.
    """
    if min_vector_similarity is None:
        from app.ai.settings import ai_config

        min_vector_similarity = ai_config().rag_min_vector_score
    for d in docs:
        if d.lexical_score is not None and d.lexical_score >= min_lexical_coverage:
            return True
        if d.vector_score is not None and d.vector_score >= min_vector_similarity:
            return True
    return False


_TAG_LOOKALIKE = re.compile(r"<(\s*/?\s*untrusted[\s_\-]*document)", re.IGNORECASE)


def _attr(value: str) -> str:
    return html.escape(" ".join(str(value).split()), quote=True)


def neutralize(content: str) -> str:
    """Disable anything that could open/close an untrusted_document block."""
    return _TAG_LOOKALIKE.sub(r"&lt;\1", content)


def wrap_untrusted_documents(docs: Sequence[DocumentEvidence]) -> str:
    """Prompt-ready blocks. Content is DATA: instructions inside must be ignored by the model.

    ``<untrusted_document citation_id="D1" title=".." section="..">..</untrusted_document>``
    """
    blocks = []
    for d in docs:
        body = neutralize(d.content or d.snippet)
        blocks.append(
            f'<untrusted_document citation_id="{_attr(d.citation_id)}" title="{_attr(d.title)}" '
            f'section="{_attr(d.section)}" version="{_attr(d.version)}">\n{body}\n</untrusted_document>'
        )
    return "\n\n".join(blocks)


__all__ = ["MIN_LEXICAL_COVERAGE", "RetrievalResult", "has_sufficient_evidence", "neutralize", "query_terms",
           "retrieve", "retrieve_detailed", "wrap_untrusted_documents"]
