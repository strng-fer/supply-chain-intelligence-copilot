"""Deterministic intent routing (Indonesian + English, case-insensitive, word-boundary).

Rules run first and cover the demo scenarios without any model call. Only when
the rules are inconclusive does the graph consult the LLM (see nodes.route_node);
the router itself never generates SQL and never broadens a request.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.ai.tools.kpi_tools import TEMPLATES

# ---------------------------------------------------------------- keyword groups

# Multi-word phrases use \s+; single words use \b boundaries. All matched case-insensitively.
_UNSUPPORTED = [r"kerugian\s+finansial", r"financial\s+loss", r"\bprofit\b", r"\bpenalti\b", r"\bpenalty\b",
                r"revenue\s+loss", r"lost\s+sales", r"biaya\s+keterlambatan", r"cost\s+of\s+delay", r"churn",
                r"\buntung\b", r"keuntungan", r"\blaba\b", r"\bmargin\b", r"\bomzet\b", r"\brevenue\b", r"\bpendapatan\b"]
_GREETING = [
    r"^(hi|hai|halo|hello|hey|yo|pagi|siang|sore|malam|tes|test)[!.,?\s]*$",
    r"^selamat\s+(pagi|siang|sore|malam)[!.,?\s]*$",
    r"^(terima\s+kasih|makasih|thanks|thank\s+you)[!.,?\s]*$",
    r"(kamu\s+siapa|siapa\s+kamu|bisa\s+(bantu|ngapain)\s+apa|apa\s+yang\s+bisa\s+(kamu|anda)\s+(lakukan|bantu)|fitur\s+copilot)",
]
_REPORT = [r"\blaporan\b", r"\breport\b", r"\bweekly\b", r"mingguan"]
_RCA = [r"\bmengapa\b", r"\bkenapa\b", r"\bwhy\b", r"penyebab", r"\brca\b", r"root\s+cause", r"akar\s+masalah"]
_TREND = [r"\btren\b", r"\btrend\b", r"per\s+hari", r"harian", r"over\s+time", r"dari\s+hari\s+ke\s+hari"]

# data topics -> (patterns, template list)
_TOPIC_PATTERNS: dict[str, list[str]] = {
    "inventory_safe": [
        r"(paling|ter)\s*aman", r"tidak\s+stock\s*out", r"aman\s+dari\s+stock\s*out",
        r"stok\s+sehat", r"stock\s+sehat", r"surplus\s+stok",
    ],
    "stockout": [r"\bstok\b", r"\bstock\b", r"stockout", r"stock\s*out", r"persediaan", r"\binventory\b", r"\binventaris\b",
                 r"safety\s+stock", r"stock\s+cover", r"stok\s+aman", r"\bsku\b"],
    "late": [r"terlambat", r"keterlambatan", r"\bdelay(ed)?\b", r"\blate\b", r"pengiriman", r"\bshipment", r"\bkirim",
             r"\bcarrier\b", r"\bkurir\b"],
    "supplier": [r"\bsupplier", r"pemasok", r"\bvendor", r"\botd\b", r"on[- ]time\s+delivery"],
    "po": [r"\bpo\b", r"purchase\s+order", r"\breceiving\b", r"penerimaan", r"partial\s+receipt", r"penerimaan\s+parsial",
           r"overdue", r"\bgoods\s+receipt"],
    "kpi": [r"\botif\b", r"fill\s*rate", r"\bkpi\b", r"\bfill\b"],
    "summary": [
        r"ringkasan", r"kondisi", r"\bhealth\b", r"overview", r"kesehatan", r"keseluruhan", r"executive",
        r"masalah\s+utama", r"perlu\s+diperhatikan", r"butuh\s+perhatian", r"ada\s+isu", r"\bprioritas\b",
        r"\balert\b", r"status\s+hari\s+ini", r"cek\s+kondisi", r"evaluasi", r"\brangkum", r"\bringkas",
        r"performa\s+keseluruhan", r"kinerja\s+keseluruhan",
    ],
}
_TOPIC_TEMPLATES: dict[str, list[str]] = {
    "inventory_safe": ["inventory_health", "kpi_summary"],
    "stockout": ["stockout_top", "kpi_summary"],
    "late": ["late_breakdown"],
    "supplier": ["supplier_performance"],
    "po": ["po_overdue_partial"],
    "kpi": ["kpi_summary"],
    "summary": ["kpi_summary", "late_breakdown", "stockout_top"],
    "trend": ["otif_trend"],
}

# SOP cue (asking for a rule/procedure) and the "menghitung/aturan/kapan harus" phrasing.
_SOP = [r"\bsop\b", r"\baturan\b", r"prosedur", r"kebijakan", r"\bpolicy\b", r"\bpolicies\b",
        r"harus\s+diverifikasi", r"bagaimana\s+cara", r"menurut\s+sop", r"sesuai\s+sop"]
_SOP_RULE_PHRASING = [r"aturan\s+menghitung", r"bagaimana\s+(cara\s+)?menghitung", r"\baturan\b",
                      r"kapan\s+harus", r"kapan\s+\w+\s+harus", r"cara\s+menghitung"]
# An explicit data request (asking to show/rank data rather than explain a rule).
_DATA_ASK = [r"\bmana\b", r"\btampilkan\b", r"\bshow\b", r"\blist\b", r"\bdaftar\b", r"\bberapa\b", r"\btop\b",
             r"\brank", r"\bwhich\b", r"paling\s+\w+", r"\bbreakdown\b", r"bandingkan", r"\bcompare\b"]


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


VALID_TEMPLATE_NAMES = frozenset(TEMPLATES)


@dataclass
class RouteDecision:
    intent: str
    templates: list[str] = field(default_factory=list)
    rag_query: str | None = None
    conclusive: bool = True
    reason: str = ""
    is_greeting: bool = False


def _dedup(names: list[str]) -> list[str]:
    out: list[str] = []
    for n in names:
        if n in VALID_TEMPLATE_NAMES and n not in out:
            out.append(n)
    return out


def route_rules(question: str) -> RouteDecision:
    """Classify the question with deterministic rules. ``conclusive=False`` -> ask the LLM."""
    q = question.strip()
    low = q.lower()

    # 1. Unsupported (financial loss / penalties / lost sales): abstain, never fabricate.
    if _any(_UNSUPPORTED, low):
        return RouteDecision("unsupported", reason="unsupported topic (no validated financial data)")

    data_ask = _any(_DATA_ASK, low)
    sop_cue = _any(_SOP, low)
    rca_cue = _any(_RCA, low)
    trend_cue = _any(_TREND, low)

    # detect data topics
    topics = [t for t, pats in _TOPIC_PATTERNS.items() if _any(pats, low)]

    if "inventory_safe" in topics and "stockout" in topics:
        if not re.search(r"berisiko|risiko|\bkritis\b|\bcritical\b|kurang|habis", low):
            topics = [t for t in topics if t != "stockout"]

    # stockout phrased as a rule question ("bagaimana menghitung / aturan / kapan harus") with no data ask -> SOP.
    sop_only_stockout = False
    if "stockout" in topics and _any(_SOP_RULE_PHRASING, low) and not data_ask:
        topics = [t for t in topics if t != "stockout"]
        sop_only_stockout = True

    # 2. Report.
    if _any(_REPORT, low):
        templates = _dedup(["kpi_summary", "late_breakdown", "stockout_top", "supplier_performance"])
        return RouteDecision("report", templates, reason="report request")

    # 2b. Conversational greeting / thanks / capability question (only when no analytical or SOP cue exists).
    if not topics and not trend_cue and not sop_cue and not rca_cue and _any(_GREETING, low):
        return RouteDecision("clarification", conclusive=True, reason="greeting", is_greeting=True)

    # Build template plan from topics.
    templates: list[str] = []
    for t in topics:
        templates += _TOPIC_TEMPLATES.get(t, [])
    if trend_cue:
        templates += _TOPIC_TEMPLATES["trend"]
    templates = _dedup(templates)

    has_data = bool(templates)
    wants_sop = sop_cue or sop_only_stockout

    # 3. Data + (RCA or SOP) -> hybrid RCA (both evidence kinds).
    if has_data and (rca_cue or wants_sop):
        return RouteDecision("hybrid_rca", templates, rag_query=q, reason="data topic + RCA/SOP cue")

    # 4. Data only. A pure trend request (only overall/kpi topics) -> trend; otherwise KPI lookup.
    if has_data:
        non_trend = [t for t in topics if t not in ("kpi", "summary")]
        if trend_cue and not non_trend:
            return RouteDecision("trend", ["otif_trend"], reason="trend request")
        return RouteDecision("kpi_lookup", templates, reason="data lookup")

    # 5. Trend-only cue with no concrete topic -> trend via otif_trend.
    if trend_cue:
        return RouteDecision("trend", ["otif_trend"], reason="trend request")

    # 6. SOP only.
    if wants_sop:
        return RouteDecision("sop_qa", rag_query=q, reason="SOP/policy question")

    # 7. Inconclusive -> let the LLM try (nodes.route_node); otherwise clarification.
    return RouteDecision("clarification", conclusive=False, rag_query=q, reason="rules inconclusive")


__all__ = ["RouteDecision", "VALID_TEMPLATE_NAMES", "route_rules"]
