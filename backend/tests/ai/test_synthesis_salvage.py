"""Truncated model replies (token limit hit) keep only fully written fields."""
from app.ai.graph.nodes import _looks_truncated, _salvage_truncated


def test_complete_json_is_not_truncated():
    assert not _looks_truncated('{"summary": "ok"}')
    assert not _looks_truncated("not json at all")


def test_truncated_reply_keeps_complete_items_only():
    raw = (
        '{"summary": "Ringkasan \\"lengkap\\".",\n'
        ' "sop_references": [{"text": "Aturan A", "citation_ids": ["D1"]}, {"text": "Aturan B", "citation_ids": ["D2"]}],\n'
        ' "hypotheses": [{"text": "kemungkinan terkait X", "confidence": "low", "evidence_ids": ["A1"]}, {"text": "kemungk'
    )
    assert _looks_truncated(raw)
    out = _salvage_truncated(raw)
    assert out is not None
    assert out.summary == 'Ringkasan "lengkap".'
    assert [s.citation_ids for s in out.sop_references] == [["D1"], ["D2"]]
    assert len(out.hypotheses) == 1
    assert out.recommendations == []


def test_truncated_inside_summary_cannot_be_salvaged():
    assert _salvage_truncated('{"summary": "kalimat yang terpot') is None
