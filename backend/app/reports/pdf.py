"""Deterministic PDF renderer from stored weekly report content (REP-004).

Renders strictly from the stored report ``content`` dictionary without querying
the database or recomputing KPI values. Missing values render as ``N/A`` and
every page includes the synthetic-data footer and page count.
"""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.reports.format import (
    NA,
    filters_text,
    fmt_change,
    fmt_date,
    fmt_decimal,
    fmt_int,
    fmt_pct,
    fmt_value,
    period_text,
)

# Color tokens aligned with docs/PRODUCT_DESIGN.md §9
_INK = colors.HexColor("#172033")
_MUTED = colors.HexColor("#667085")
_ACCENT = colors.HexColor("#315EFB")
_SURFACE = colors.HexColor("#F6F7F9")
_HEADER_BG = colors.HexColor("#F1F5F9")
_ZEBRA_BG = colors.HexColor("#F9FAFB")
_LINE = colors.HexColor("#E5E7EB")
_SUCCESS = colors.HexColor("#18845B")
_WARNING_TEXT = colors.HexColor("#8A5A10")
_WARNING_BADGE = colors.HexColor("#B7791F")
_WARNING_BG = colors.HexColor("#FEF7E6")
_WARNING_BORDER = colors.HexColor("#F3D58D")
_CRITICAL = colors.HexColor("#C43131")

_MARGIN_X = 16 * mm
_MARGIN_TOP = 16 * mm
_MARGIN_BOTTOM = 18 * mm
_CONTENT_WIDTH = A4[0] - (2 * _MARGIN_X)  # 178 mm exact on A4 portrait

_NON_CP1252_REPLACEMENTS = str.maketrans({
    "\u2192": "->",
    "\u2190": "<-",
    "\u2194": "<->",
    "\u2713": "OK",
    "\u2714": "OK",
    "\u2265": ">=",
    "\u2264": "<=",
    "\u2260": "!=",
    "\u2212": "-",
    "\u00a0": " ",
})


def _cp1252_safe(value: Any) -> str:
    """Normalize text for built-in Helvetica WinAnsiEncoding (cp1252)."""
    if value is None:
        return NA
    text = str(value).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = text.translate(_NON_CP1252_REPLACEMENTS)
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _p_text(value: Any) -> str:
    """Escape text safely for ReportLab Paragraph XML."""
    return escape(_cp1252_safe(value))


def _build_styles() -> dict[str, ParagraphStyle]:
    base = StyleSheet1()
    styles: dict[str, ParagraphStyle] = {
        "eyebrow": ParagraphStyle(
            "scic_eyebrow",
            parent=base["Normal"] if "Normal" in base else None,
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=_ACCENT,
            spaceAfter=2,
        ),
        "title": ParagraphStyle(
            "scic_title",
            fontName="Helvetica-Bold",
            fontSize=14.5,
            leading=18.5,
            textColor=_INK,
            spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "scic_section",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=_INK,
            spaceBefore=8,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "subsection": ParagraphStyle(
            "scic_subsection",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=_INK,
            spaceBefore=6,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "scic_body",
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=_INK,
        ),
        "muted": ParagraphStyle(
            "scic_muted",
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            textColor=_MUTED,
        ),
        "note": ParagraphStyle(
            "scic_note",
            fontName="Helvetica-Oblique",
            fontSize=7.5,
            leading=10,
            textColor=_MUTED,
        ),
        "disclaimer": ParagraphStyle(
            "scic_disclaimer",
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            textColor=_WARNING_TEXT,
        ),
        "meta_label": ParagraphStyle(
            "scic_meta_label",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=_MUTED,
        ),
        "meta_val": ParagraphStyle(
            "scic_meta_val",
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=_INK,
        ),
        "th_left": ParagraphStyle(
            "scic_th_left",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=_INK,
            alignment=TA_LEFT,
        ),
        "th_right": ParagraphStyle(
            "scic_th_right",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=_INK,
            alignment=TA_RIGHT,
        ),
        "th_center": ParagraphStyle(
            "scic_th_center",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=_INK,
            alignment=TA_CENTER,
        ),
        "td_left": ParagraphStyle(
            "scic_td_left",
            fontName="Helvetica",
            fontSize=7.8,
            leading=10,
            textColor=_INK,
            alignment=TA_LEFT,
        ),
        "td_right": ParagraphStyle(
            "scic_td_right",
            fontName="Helvetica",
            fontSize=7.8,
            leading=10,
            textColor=_INK,
            alignment=TA_RIGHT,
        ),
        "td_center": ParagraphStyle(
            "scic_td_center",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=_INK,
            alignment=TA_CENTER,
        ),
        "bullet": ParagraphStyle(
            "scic_bullet",
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=_INK,
            leftIndent=10,
            firstLineIndent=-8,
            spaceAfter=2.5,
        ),
    }
    return styles


class _NumberedCanvas(canvas.Canvas):
    """Canvas wrapper that stamps consistent footers with 'Halaman X dari Y'."""

    def __init__(self, *args: Any, footer_left: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._footer_left = _cp1252_safe(footer_left)

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int) -> None:
        self.saveState()
        self.setStrokeColor(_LINE)
        self.setLineWidth(0.5)
        self.line(_MARGIN_X, 13 * mm, A4[0] - _MARGIN_X, 13 * mm)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(_MUTED)
        self.drawString(_MARGIN_X, 8.5 * mm, self._footer_left)
        self.drawRightString(A4[0] - _MARGIN_X, 8.5 * mm, f"Halaman {self._pageNumber} dari {total_pages}")
        self.restoreState()


def _section_heading(text: str, styles: dict[str, ParagraphStyle]) -> list[Any]:
    return [
        Paragraph(_p_text(text), styles["section"]),
        HRFlowable(width="100%", thickness=0.5, color=_LINE, spaceBefore=0, spaceAfter=5),
    ]


def _status_paragraph(label: str, styles: dict[str, ParagraphStyle], tone_hex: str | None = None) -> Paragraph:
    safe_label = _p_text(label)
    if tone_hex:
        return Paragraph(f'<font color="{tone_hex}">{safe_label}</font>', styles["td_center"])
    return Paragraph(safe_label, styles["td_center"])


def _build_data_table(
    headers: list[tuple[str, str]],
    rows: list[list[Any]],
    col_widths: list[float],
    styles: dict[str, ParagraphStyle],
) -> Table:
    """Create a uniformly styled report table with repeating headers and zebra rows."""
    header_cells = [Paragraph(_p_text(label), styles[f"th_{align}"]) for label, align in headers]
    table_data: list[list[Any]] = [header_cells]
    for row in rows:
        rendered_row: list[Any] = []
        for idx, cell in enumerate(row):
            if isinstance(cell, Paragraph):
                rendered_row.append(cell)
            else:
                align = headers[idx][1]
                rendered_row.append(Paragraph(_p_text(cell), styles[f"td_{align}"]))
        table_data.append(rendered_row)

    style_cmds: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
        ("LINEABOVE", (0, 0), (-1, 0), 0.75, _LINE),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, _LINE),
        ("LINEBELOW", (0, -1), (-1, -1), 0.75, _LINE),
        ("INNERGRID", (0, 1), (-1, -1), 0.35, _LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    for r_idx in range(1, len(table_data)):
        if r_idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), _ZEBRA_BG))

    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle(style_cmds))
    return table


def _kpi_status_color(status: str) -> str:
    upper = status.upper()
    if upper == "OK":
        return "#18845B"
    return "#667085"


def _risk_status_color(status: Any) -> str | None:
    upper = str(status or "").upper()
    if upper == "CRITICAL":
        return "#C43131"
    if upper == "WARNING":
        return "#B7791F"
    return None


def _build_header_and_meta(content: dict[str, Any], styles: dict[str, ParagraphStyle]) -> list[Any]:
    fresh = content.get("data_freshness") or {}
    meta_rows = [
        [
            Paragraph("Periode", styles["meta_label"]),
            Paragraph(_p_text(period_text(content.get("period"))), styles["meta_val"]),
            Paragraph("Periode pembanding", styles["meta_label"]),
            Paragraph(_p_text(period_text(content.get("comparison_period"))), styles["meta_val"]),
        ],
        [
            Paragraph("As-of data", styles["meta_label"]),
            Paragraph(_p_text(fmt_date(content.get("as_of_date"))), styles["meta_val"]),
            Paragraph("Snapshot stok", styles["meta_label"]),
            Paragraph(_p_text(fmt_date(fresh.get("latest_inventory_snapshot"))), styles["meta_val"]),
        ],
        [
            Paragraph("Dibuat", styles["meta_label"]),
            Paragraph(_p_text(content.get("generated_at")), styles["meta_val"]),
            Paragraph("Tipe", styles["meta_label"]),
            Paragraph("Weekly Report", styles["meta_val"]),
        ],
        [
            Paragraph("Filter", styles["meta_label"]),
            Paragraph(_p_text(filters_text(content.get("filters") or {})), styles["meta_val"]),
            "",
            "",
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[32 * mm, 57 * mm, 34 * mm, 55 * mm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _SURFACE),
        ("BOX", (0, 0), (-1, -1), 0.5, _LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, _LINE),
        ("SPAN", (1, 3), (3, 3)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))

    disclaimer = Table([[Paragraph(_p_text(content.get("disclaimer")), styles["disclaimer"])]], colWidths=[_CONTENT_WIDTH])
    disclaimer.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _WARNING_BG),
        ("BOX", (0, 0), (-1, -1), 0.75, _WARNING_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))

    return [
        HRFlowable(width="100%", thickness=2, color=_ACCENT, spaceBefore=0, spaceAfter=5),
        Paragraph("SUPPLY CHAIN INTELLIGENCE COPILOT", styles["eyebrow"]),
        Paragraph(_p_text(content.get("title", "Laporan Mingguan")), styles["title"]),
        meta_table,
        Spacer(1, 5),
        disclaimer,
    ]


def _build_kpi_section(content: dict[str, Any], styles: dict[str, ParagraphStyle]) -> list[Any]:
    story = _section_heading("Ringkasan KPI", styles)
    headers = [
        ("KPI", "left"),
        ("Saat ini", "right"),
        ("Pembanding", "right"),
        ("Perubahan", "right"),
        ("Relatif", "right"),
        ("Rasio", "right"),
        ("Status", "center"),
    ]
    col_widths = [43 * mm, 25 * mm, 25 * mm, 24 * mm, 19 * mm, 27 * mm, 15 * mm]
    rows: list[list[Any]] = []
    for k in content.get("kpis") or []:
        rel = NA if k.get("rel_change") is None else fmt_decimal(k["rel_change"]) + "%"
        num = fmt_int(k["numerator"]) if k.get("numerator") is not None else NA
        den = fmt_int(k["denominator"]) if k.get("denominator") is not None else NA
        status_str = str(k.get("status") or "na").upper()
        cur_val = NA if status_str == "NA" else fmt_value(k.get("current"), k.get("unit", ""))
        rows.append([
            k.get("label"),
            cur_val,
            fmt_value(k.get("previous"), k.get("unit", "")),
            fmt_change(k.get("abs_change"), k.get("unit", "")),
            rel,
            f"{num} / {den}",
            _status_paragraph(status_str, styles, _kpi_status_color(status_str)),
        ])

    if rows:
        story.append(_build_data_table(headers, rows, col_widths, styles))
    else:
        story.append(Paragraph("Tidak ada data KPI.", styles["muted"]))

    notes = sorted({str(k["note"]) for k in (content.get("kpis") or []) if k.get("note")})
    if notes:
        story.append(Spacer(1, 3))
        for note in notes:
            story.append(Paragraph(f"Catatan: {_p_text(note)}", styles["note"]))
    return story


def _build_exceptions_section(content: dict[str, Any], styles: dict[str, ParagraphStyle]) -> list[Any]:
    story = _section_heading("Exception Utama", styles)
    exc = content.get("exceptions") or {}

    stockout_rows = exc.get("stockout_risk") or []
    sub_stock = Paragraph("Risiko Stockout 7 Hari (Top 10)", styles["subsection"])
    if stockout_rows:
        story.append(sub_stock)
        story.append(_build_data_table(
            [
                ("Gudang", "left"),
                ("SKU", "left"),
                ("Produk", "left"),
                ("Status", "center"),
                ("Proyeksi 7h", "right"),
                ("Safety Stock", "right"),
                ("Shortfall", "right"),
            ],
            [
                [
                    r.get("warehouse_id"),
                    r.get("sku_id"),
                    r.get("sku_name"),
                    _status_paragraph(str(r.get("risk_status") or NA), styles, _risk_status_color(r.get("risk_status"))),
                    fmt_int(r.get("projected_available_7d")),
                    fmt_int(r.get("safety_stock_units")),
                    fmt_int(r.get("shortfall_vs_safety")),
                ]
                for r in stockout_rows
            ],
            [21 * mm, 24 * mm, 51 * mm, 20 * mm, 20 * mm, 21 * mm, 21 * mm],
            styles,
        ))
    else:
        story.append(KeepTogether([sub_stock, Paragraph("Tidak ada SKU berisiko untuk filter ini.", styles["muted"])]))

    late_rows = exc.get("late_shipments") or []
    sub_late = Paragraph("Pengiriman Terlambat (Top 10)", styles["subsection"])
    if late_rows:
        story.append(sub_late)
        story.append(_build_data_table(
            [
                ("Shipment", "left"),
                ("Gudang", "left"),
                ("Tujuan", "left"),
                ("Carrier", "left"),
                ("Janji Kirim", "left"),
                ("Status", "center"),
                ("Terlambat", "right"),
            ],
            [
                [
                    r.get("shipment_id"),
                    r.get("warehouse_id"),
                    r.get("destination_city"),
                    r.get("carrier_name"),
                    fmt_date(r.get("promised_delivery_date")),
                    _status_paragraph(str(r.get("status") or NA), styles),
                    f"{fmt_int(r['delay_days'])} hari" if r.get("delay_days") is not None else NA,
                ]
                for r in late_rows
            ],
            [34 * mm, 21 * mm, 26 * mm, 30 * mm, 23 * mm, 24 * mm, 20 * mm],
            styles,
        ))
    else:
        story.append(KeepTogether([sub_late, Paragraph("Tidak ada pengiriman terlambat pada periode ini.", styles["muted"])]))

    poor_rows = exc.get("poor_suppliers") or []
    sub_poor = Paragraph("Supplier Band POOR", styles["subsection"])
    if poor_rows:
        story.append(sub_poor)
        story.append(_build_data_table(
            [
                ("Supplier", "left"),
                ("Nama", "left"),
                ("Baris Layak", "right"),
                ("OTD", "right"),
                ("In-Full", "right"),
            ],
            [
                [
                    r.get("supplier_id"),
                    r.get("supplier_name"),
                    fmt_int(r.get("eligible_lines")),
                    fmt_pct(r.get("otd_pct")),
                    fmt_pct(r.get("in_full_pct")),
                ]
                for r in poor_rows
            ],
            [22 * mm, 78 * mm, 24 * mm, 27 * mm, 27 * mm],
            styles,
        ))
    else:
        story.append(KeepTogether([sub_poor, Paragraph("Tidak ada supplier band POOR.", styles["muted"])]))

    return story


def to_pdf(content: dict[str, Any]) -> bytes:
    """Render stored weekly report content into a deterministic A4 PDF document."""
    styles = _build_styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=_MARGIN_X,
        rightMargin=_MARGIN_X,
        topMargin=_MARGIN_TOP,
        bottomMargin=_MARGIN_BOTTOM,
        title=_cp1252_safe(content.get("title", "Laporan Mingguan")),
        author="Supply Chain Intelligence Copilot",
        subject="Weekly Supply Chain Performance Report",
    )

    story: list[Any] = []
    story.extend(_build_header_and_meta(content, styles))

    story.extend(_section_heading("Ringkasan Eksekutif", styles))
    bullets = content.get("summary_bullets") or []
    if bullets:
        for bullet in bullets:
            story.append(Paragraph(f"&bull; {_p_text(bullet)}", styles["bullet"]))
    else:
        story.append(Paragraph("Tidak ada ringkasan.", styles["muted"]))

    story.extend(_build_kpi_section(content, styles))
    story.extend(_build_exceptions_section(content, styles))

    story.extend(_section_heading("Hipotesis Penyebab", styles))
    hyps = content.get("hypotheses") or []
    if hyps:
        for hyp in hyps:
            text = hyp.get("text", hyp) if isinstance(hyp, dict) else hyp
            story.append(Paragraph(f"&bull; {_p_text(text)}", styles["bullet"]))
    else:
        story.append(Paragraph("Tidak ada hipotesis otomatis; laporan ini hanya memuat fakta deterministik.", styles["muted"]))

    story.extend(_section_heading("Tindak Lanjut yang Disarankan", styles))
    follow_ups = content.get("follow_ups") or []
    if follow_ups:
        for idx, item in enumerate(follow_ups, 1):
            story.append(Paragraph(f"{idx}. {_p_text(item)}", styles["bullet"]))
    else:
        story.append(Paragraph("Tidak ada tindak lanjut tambahan.", styles["muted"]))

    footer_left = f"Data demo sintetis | As-of {fmt_date(content.get('as_of_date'))}"
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, footer_left=footer_left, **kwargs),
    )
    return buf.getvalue()
