"""Corporate visual design system for Portal SGI Office/PDF exports.

Palette: Executive Petrol Blue & Slate Gray.
Provides consistent covers, headers/footers with document code and revision,
styled tables, callout boxes, bullet synthesis and separated technical appendices
for hashes/SHA-256/traceability IDs.
"""
from __future__ import annotations
from datetime import datetime
import re
from xml.sax.saxutils import escape

from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor as DocxRGB

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from pptx.dml.color import RGBColor as PptxRGB

from reportlab.lib import colors as rl_colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle


# Corporate Palette (Petrol Blue / Executive Gray)
PRIMARY = "0F4C5C"
PRIMARY_DARK = "0A313D"
ACCENT = "1B7F79"
TEXT_MAIN = "1F2933"
TEXT_MUTED = "52606D"
BG_LIGHT = "F4F7F9"
BG_CALLOUT = "E8F3F5"
BG_WARNING = "FFF8E7"
BORDER = "CBD2D9"
WHITE = "FFFFFF"
SUCCESS = "1E7E34"
SUCCESS_BG = "E6F4EA"
DANGER = "B91C1C"
DANGER_BG = "FDECEC"
WARNING_BORDER = "D97706"

# PPTX RGB colors
PPT_PRIMARY = PptxRGB(0x0F, 0x4C, 0x5C)
PPT_DARK = PptxRGB(0x0A, 0x31, 0x3D)
PPT_ACCENT = PptxRGB(0x1B, 0x7F, 0x79)
PPT_TEXT = PptxRGB(0x1F, 0x29, 0x33)
PPT_MUTED = PptxRGB(0x52, 0x60, 0x6D)
PPT_BG_LIGHT = PptxRGB(0xF4, 0xF7, 0xF9)
PPT_CALLOUT = PptxRGB(0xE8, 0xF3, 0xF5)
PPT_WHITE = PptxRGB(0xFF, 0xFF, 0xFF)
PPT_LIGHT_TEXT = PptxRGB(0xDC, 0xEC, 0xF1)

# XLSX Number Formats (PT-BR friendly standard Excel format codes)
FMT_NUMBER_BR = "#,##0.00"
FMT_INT_BR = "#,##0"
FMT_PCT_NUM = '0.00"%"'
FMT_CURRENCY_BR = '"R$ "#,##0.00'


# ---------------------------------------------------------------------------
# Lineage & Text Helpers
# ---------------------------------------------------------------------------

def strip_inline_lineage(text: str) -> tuple[str, list[str]]:
    """Remove inline candidate source/hash lines from executive body, returning (clean_text, lineage_notes)."""
    clean_lines: list[str] = []
    lineage: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if re.match(r"^(?:Fontes candidatas|Trechos de refer[êe]ncia)\s*:", stripped, re.I):
            lineage.append(stripped)
        else:
            clean_lines.append(line)
    return "\n".join(clean_lines).strip(), lineage


def summarize_to_bullets(text: str, *, max_bullets: int = 5, max_chars: int = 125) -> list[str]:
    """Synthesize prose into concise slide-ready bullets instead of raw sliced paragraphs."""
    clean, _ = strip_inline_lineage(text or "")
    raw_candidates: list[str] = []
    for line in clean.splitlines():
        line = line.strip()
        if not line:
            continue
        if re.match(r"^Plano de tempo\s*:", line, re.I):
            continue
        if re.match(r"^(?:Objetivos da unidade|Estudo de caso|Exerc[ií]cio pr[aá]tico|Crit[eé]rios de corre[çc][ãa]o|S[ií]ntese da unidade)\s*:", line, re.I):
            continue
        if line.startswith(("-", "•", "*")):
            item = line.lstrip("-•* ").strip()
            if len(item) >= 10:
                raw_candidates.append(item)
        else:
            sentences = re.split(r"(?<=[.!?])\s+", line)
            for s in sentences:
                s = s.strip()
                if len(s) >= 18:
                    raw_candidates.append(s)

    bullets: list[str] = []
    seen: set[str] = set()
    for cand in raw_candidates:
        norm = cand.casefold()
        if norm in seen:
            continue
        seen.add(norm)
        if len(cand) > max_chars:
            cut = cand[:max_chars].rsplit(" ", 1)[0].rstrip(",;:")
            cand = cut + "…"
        bullets.append(cand)
        if len(bullets) >= max_bullets:
            break
    return bullets or ["Conteúdo técnico a validar pelo instrutor."]


# ---------------------------------------------------------------------------
# DOCX Helpers
# ---------------------------------------------------------------------------

def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag.endswith("shd"):
            tc_pr.remove(child)
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def _set_cell_margins(cell, *, top: int = 90, bottom: int = 90, left: int = 130, right: int = 130) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_cell_borders(cell, *, top=None, bottom=None, left=None, right=None) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    for side, spec in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if spec is None:
            continue
        val, sz, color = spec
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        tc_borders.append(el)
    tc_pr.append(tc_borders)


def _set_table_borders(table, color: str = BORDER) -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{PRIMARY}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_row_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))


def _prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def _append_page_field(paragraph) -> None:
    run = paragraph.add_run("Página ")
    run.font.size = Pt(8.5)
    run.font.color.rgb = DocxRGB.from_string(TEXT_MUTED)
    fld_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
    fld_sep = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fld_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    r = paragraph.add_run()
    r.font.size = Pt(8.5)
    r.font.color.rgb = DocxRGB.from_string(TEXT_MUTED)
    r._r.append(fld_begin)
    r._r.append(instr)
    r._r.append(fld_sep)
    r._r.append(fld_end)


def configure_docx(
    doc,
    *,
    doc_code: str,
    revision: str,
    company_name: str,
    classification: str = "Rascunho técnico • Revisão profissional obrigatória",
    different_first_page: bool = True,
    profile=None,
) -> None:
    """Apply corporate or adaptive typography, margins, headers and footers with document code/revision."""
    p_primary = getattr(profile, "primary", PRIMARY) if profile else PRIMARY
    p_dark = getattr(profile, "primary_dark", PRIMARY_DARK) if profile else PRIMARY_DARK
    p_accent = getattr(profile, "accent", ACCENT) if profile else ACCENT
    p_text = getattr(profile, "text_main", TEXT_MAIN) if profile else TEXT_MAIN
    p_muted = getattr(profile, "text_muted", TEXT_MUTED) if profile else TEXT_MUTED
    font_name = getattr(profile, "font_docx", "Calibri") if profile else "Calibri"
    body_pt = getattr(profile, "body_pt", 10.5) if profile else 10.5

    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(body_pt)
    normal.font.color.rgb = DocxRGB.from_string(p_text)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.18

    for style_name, size, color_hex in (
        ("Title", 22, p_dark),
        ("Heading 1", 15, p_primary),
        ("Heading 2", 12.5, p_accent),
        ("Heading 3", 11, p_dark),
    ):
        if style_name in doc.styles:
            st = doc.styles[style_name]
            st.font.name = font_name
            st.font.size = Pt(size)
            st.font.bold = True
            st.font.color.rgb = DocxRGB.from_string(color_hex)

    section = doc.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.different_first_page_header_footer = different_first_page

    # Main header (pages 2+ when cover is used, or all pages)
    hdr = section.header
    hp = hdr.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r_left = hp.add_run(f"PORTAL SGI  |  {company_name}")
    r_left.font.name = font_name
    r_left.font.size = Pt(8.5)
    r_left.font.bold = True
    r_left.font.color.rgb = DocxRGB.from_string(p_primary)
    r_right = hp.add_run(f"    •    Código: {doc_code}  |  Rev. {revision}")
    r_right.font.name = font_name
    r_right.font.size = Pt(8.5)
    r_right.font.color.rgb = DocxRGB.from_string(p_muted)

    # Main footer
    ftr = section.footer
    fp = ftr.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    rf = fp.add_run(f"{classification}    |    ")
    rf.font.name = font_name
    rf.font.size = Pt(8.5)
    rf.font.color.rgb = DocxRGB.from_string(p_muted)
    _append_page_field(fp)


def add_docx_cover(
    doc,
    *,
    doc_type: str,
    title: str,
    subtitle: str,
    company_name: str,
    doc_code: str,
    revision: str,
    metadata_rows: list[tuple[str, str]],
    notice: str = "Documento gerado pelo Portal SGI para revisão técnica e validação profissional antes de uso oficial.",
) -> None:
    """Create a structured executive cover page followed by a clean page break."""
    p_title = doc.add_heading(title, 0)
    p_title.paragraph_format.space_before = Pt(4)
    p_title.paragraph_format.space_after = Pt(4)

    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.space_after = Pt(8)
    r_type = p_meta.add_run(f"{doc_type}  |  {company_name}")
    r_type.font.name = "Calibri"
    r_type.font.size = Pt(11.5)
    r_type.font.bold = True
    r_type.font.color.rgb = DocxRGB.from_string(ACCENT)
    if subtitle:
        p_sub = doc.add_paragraph()
        p_sub.paragraph_format.space_after = Pt(10)
        r_sub = p_sub.add_run(subtitle)
        r_sub.font.name = "Calibri"
        r_sub.font.size = Pt(10.5)
        r_sub.font.color.rgb = DocxRGB.from_string(TEXT_MUTED)

    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = banner.cell(0, 0)
    _set_cell_shading(cell, PRIMARY_DARK)
    _set_cell_margins(cell, top=140, bottom=140, left=180, right=180)
    _set_cell_borders(cell, bottom=("single", 18, ACCENT))

    p_tag = cell.paragraphs[0]
    p_tag.paragraph_format.space_after = Pt(2)
    rt = p_tag.add_run(f"{doc_type.upper()}  •  {doc_code}  •  REV. {revision}")
    rt.font.name = "Calibri"
    rt.font.size = Pt(10)
    rt.font.bold = True
    rt.font.color.rgb = DocxRGB.from_string("8FD3CE")

    p_btitle = cell.add_paragraph()
    p_btitle.paragraph_format.space_after = Pt(0)
    r_btitle = p_btitle.add_run(f"{title} — {company_name}")
    r_btitle.font.name = "Calibri"
    r_btitle.font.size = Pt(13)
    r_btitle.font.bold = True
    r_btitle.font.color.rgb = DocxRGB.from_string(WHITE)

    doc.add_paragraph()

    today_str = datetime.now().strftime("%d/%m/%Y")
    rows = [
        ("Organização", company_name),
        ("Código Documental", doc_code),
        ("Revisão", revision),
        ("Data de Emissão", today_str),
    ] + list(metadata_rows)

    add_styled_table(doc, ["Controle Documental", "Especificação"], [[k, v] for k, v in rows], col_widths_cm=[5.2, 11.8])
    doc.add_paragraph()
    add_callout_box(doc, "Aviso de Governança e Revisão", notice, kind="warning")
    doc.add_page_break()


def add_styled_table(
    doc,
    headers: list[str],
    rows: list[list[str]],
    *,
    col_widths_cm: list[float] | None = None,
):
    """Add a corporate styled table with petrol header, zebra striping and repeating header row."""
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    hdr_row = table.rows[0]
    _set_row_header(hdr_row)
    _prevent_row_split(hdr_row)
    for idx, text in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, PRIMARY)
        _set_cell_margins(cell, top=95, bottom=95, left=110, right=110)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(text))
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.bold = True
        r.font.color.rgb = DocxRGB.from_string(WHITE)
        if col_widths_cm and idx < len(col_widths_cm):
            cell.width = Cm(col_widths_cm[idx])

    for r_idx, row_data in enumerate(rows):
        row = table.add_row()
        _prevent_row_split(row)
        bg = BG_LIGHT if r_idx % 2 == 1 else WHITE
        for c_idx in range(len(headers)):
            val = row_data[c_idx] if c_idx < len(row_data) else ""
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_shading(cell, bg)
            _set_cell_margins(cell, top=75, bottom=75, left=110, right=110)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run("" if val is None else str(val))
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.color.rgb = DocxRGB.from_string(TEXT_MAIN)
            if col_widths_cm and c_idx < len(col_widths_cm):
                cell.width = Cm(col_widths_cm[c_idx])
    return table


def add_callout_box(doc, title: str, body: str, *, kind: str = "info") -> None:
    """Add a highlighted callout box with left accent bar."""
    bg = BG_WARNING if kind == "warning" else BG_CALLOUT
    accent = WARNING_BORDER if kind == "warning" else ACCENT
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    _set_cell_shading(cell, bg)
    _set_cell_margins(cell, top=110, bottom=110, left=160, right=140)
    _set_cell_borders(
        cell,
        top=("single", 4, BORDER),
        bottom=("single", 4, BORDER),
        right=("single", 4, BORDER),
        left=("single", 24, accent),
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(3)
    rt = p.add_run(title)
    rt.font.name = "Calibri"
    rt.font.size = Pt(10)
    rt.font.bold = True
    rt.font.color.rgb = DocxRGB.from_string(PRIMARY_DARK)

    for line in (body or "").splitlines():
        if line.strip():
            pb = cell.add_paragraph()
            pb.paragraph_format.space_after = Pt(2)
            rb = pb.add_run(line.strip())
            rb.font.name = "Calibri"
            rb.font.size = Pt(9.5)
            rb.font.color.rgb = DocxRGB.from_string(TEXT_MAIN)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_technical_appendix(
    doc,
    *,
    references: str = "",
    sources: list[dict] | None = None,
    extra_rows: list[tuple[str, str]] | None = None,
) -> None:
    """Append a dedicated Technical Appendix separating hashes, SHA-256 and traceability IDs."""
    doc.add_page_break()
    doc.add_heading("Apêndice Técnico — Rastreabilidade e Linhagem", 1)
    p = doc.add_paragraph(
        "As informações abaixo registram a origem documental, identificadores de trecho e hashes SHA-256 "
        "utilizados na geração deste documento, preservando a leitura limpa do corpo executivo."
    )
    p.runs[0].font.color.rgb = DocxRGB.from_string(TEXT_MUTED)

    if sources:
        rows = []
        for s in sources:
            rows.append([
                f"#{s.get('id', '-')}",
                str(s.get("title", "-")),
                str(s.get("location", "-")),
                str(s.get("edition", "-")),
                str(s.get("sha256", "-"))[:32],
            ])
        add_styled_table(
            doc,
            ["ID", "Documento / Fonte", "Localização", "Edição", "SHA-256 (prefixo)"],
            rows,
            col_widths_cm=[1.5, 5.2, 3.8, 2.0, 4.5],
        )
        doc.add_paragraph()

    if references:
        ref_lines = [line.strip() for line in references.splitlines() if line.strip()]
        if ref_lines:
            rows = [[str(i), line] for i, line in enumerate(ref_lines, 1)]
            add_styled_table(doc, ["Ref.", "Registro Técnico / Fonte"], rows, col_widths_cm=[1.4, 15.6])
            doc.add_paragraph()

    if extra_rows:
        add_styled_table(doc, ["Item Técnico", "Valor / Registro"], [[k, v] for k, v in extra_rows], col_widths_cm=[5.0, 12.0])


# ---------------------------------------------------------------------------
# PDF (ReportLab) Helpers
# ---------------------------------------------------------------------------

def pdf_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "CoverTag": ParagraphStyle(
            "SGICoverTag",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=12,
            textColor=rl_colors.HexColor("#8FD3CE"),
            spaceAfter=4,
        ),
        "CoverTitle": ParagraphStyle(
            "SGICoverTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=21,
            leading=26,
            textColor=rl_colors.white,
            alignment=TA_LEFT,
            spaceAfter=6,
        ),
        "CoverSub": ParagraphStyle(
            "SGICoverSub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=15,
            textColor=rl_colors.HexColor("#DCECF1"),
        ),
        "H1": ParagraphStyle(
            "SGIH1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=18,
            textColor=rl_colors.HexColor(f"#{PRIMARY}"),
            spaceBefore=12,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "H2": ParagraphStyle(
            "SGIH2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11.5,
            leading=15,
            textColor=rl_colors.HexColor(f"#{ACCENT}"),
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "Body": ParagraphStyle(
            "SGIBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=14,
            textColor=rl_colors.HexColor(f"#{TEXT_MAIN}"),
            spaceAfter=5,
        ),
        "Bullet": ParagraphStyle(
            "SGIBullet",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=13.5,
            leftIndent=12,
            firstLineIndent=-8,
            textColor=rl_colors.HexColor(f"#{TEXT_MAIN}"),
            spaceAfter=3,
        ),
        "Muted": ParagraphStyle(
            "SGIMuted",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=12,
            textColor=rl_colors.HexColor(f"#{TEXT_MUTED}"),
            spaceAfter=4,
        ),
        "TableHeader": ParagraphStyle(
            "SGITableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.8,
            leading=11,
            textColor=rl_colors.white,
        ),
        "TableCell": ParagraphStyle(
            "SGITableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.6,
            leading=11.5,
            textColor=rl_colors.HexColor(f"#{TEXT_MAIN}"),
        ),
        "CalloutTitle": ParagraphStyle(
            "SGICalloutTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=12.5,
            textColor=rl_colors.HexColor(f"#{PRIMARY_DARK}"),
            spaceAfter=3,
        ),
    }


def make_pdf_canvas_callbacks(
    company_name: str,
    doc_code: str,
    revision: str,
    *,
    skip_first_page: bool = True,
    footer_note: str = "Portal SGI • Revisão profissional obrigatória",
):
    """Return (onFirstPage, onLaterPages) callbacks with corporate header/footer and page number."""
    def _draw_chrome(canvas_obj, doc_obj):
        canvas_obj.saveState()
        w, h = doc_obj.pagesize
        # Header
        canvas_obj.setStrokeColor(rl_colors.HexColor(f"#{PRIMARY}"))
        canvas_obj.setLineWidth(1.2)
        canvas_obj.line(doc_obj.leftMargin, h - 36, w - doc_obj.rightMargin, h - 36)
        canvas_obj.setFont("Helvetica-Bold", 8)
        canvas_obj.setFillColor(rl_colors.HexColor(f"#{PRIMARY}"))
        canvas_obj.drawString(doc_obj.leftMargin, h - 30, f"PORTAL SGI  |  {company_name[:55]}")
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.setFillColor(rl_colors.HexColor(f"#{TEXT_MUTED}"))
        canvas_obj.drawRightString(w - doc_obj.rightMargin, h - 30, f"{doc_code}  •  Rev. {revision}")
        # Footer
        canvas_obj.setStrokeColor(rl_colors.HexColor(f"#{BORDER}"))
        canvas_obj.setLineWidth(0.6)
        canvas_obj.line(doc_obj.leftMargin, 34, w - doc_obj.rightMargin, 34)
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.setFillColor(rl_colors.HexColor(f"#{TEXT_MUTED}"))
        canvas_obj.drawString(doc_obj.leftMargin, 22, footer_note)
        canvas_obj.drawRightString(w - doc_obj.rightMargin, 22, f"Página {canvas_obj.getPageNumber()}")
        canvas_obj.restoreState()

    def on_first(canvas_obj, doc_obj):
        if not skip_first_page:
            _draw_chrome(canvas_obj, doc_obj)

    return on_first, _draw_chrome


def pdf_banner(tag: str, title: str, subtitle: str = "", *, width: float = 485.0):
    st = pdf_styles()
    content = [Paragraph(escape(tag.upper()), st["CoverTag"]), Paragraph(escape(title), st["CoverTitle"])]
    if subtitle:
        content.append(Paragraph(escape(subtitle), st["CoverSub"]))
    tbl = Table([[content]], colWidths=[width])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), rl_colors.HexColor(f"#{PRIMARY_DARK}")),
        ("LINEBELOW", (0, 0), (-1, -1), 3, rl_colors.HexColor(f"#{ACCENT}")),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 16),
        ("TOPPADDING", (0, 0), (-1, -1), 16),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
    ]))
    return tbl


def pdf_table(headers: list[str], rows: list[list[str]], *, col_widths: list[float] | None = None):
    st = pdf_styles()
    data = [[Paragraph(escape(str(h)), st["TableHeader"]) for h in headers]]
    for row in rows:
        data.append([Paragraph(escape("" if v is None else str(v)).replace("\n", "<br/>"), st["TableCell"]) for v in row])
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), rl_colors.HexColor(f"#{PRIMARY}")),
        ("GRID", (0, 0), (-1, -1), 0.4, rl_colors.HexColor(f"#{BORDER}")),
        ("LINEBELOW", (0, -1), (-1, -1), 1.0, rl_colors.HexColor(f"#{PRIMARY}")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for idx in range(1, len(data)):
        if idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, idx), (-1, idx), rl_colors.HexColor(f"#{BG_LIGHT}")))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def pdf_callout(title: str, body: str, *, kind: str = "info", width: float = 485.0):
    st = pdf_styles()
    bg = BG_WARNING if kind == "warning" else BG_CALLOUT
    bar = WARNING_BORDER if kind == "warning" else ACCENT
    items = [Paragraph(escape(title), st["CalloutTitle"])]
    for line in (body or "").splitlines():
        if line.strip():
            items.append(Paragraph(escape(line.strip()), st["Body"]))
    tbl = Table([[items]], colWidths=[width])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), rl_colors.HexColor(f"#{bg}")),
        ("LINEBEFORE", (0, 0), (0, -1), 4, rl_colors.HexColor(f"#{bar}")),
        ("BOX", (0, 0), (-1, -1), 0.4, rl_colors.HexColor(f"#{BORDER}")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return KeepTogether([tbl, Spacer(1, 8)])


# ---------------------------------------------------------------------------
# XLSX (OpenPyXL) Helpers
# ---------------------------------------------------------------------------

def safe_excel_value(val):
    """Prevent Excel formula injection on string cells while preserving numbers."""
    if val is None:
        return ""
    if isinstance(val, (int, float)):
        return val
    if isinstance(val, (dict, list)):
        text = str(val)
    else:
        text = str(val)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def xlsx_styles(profile=None) -> dict[str, object]:
    p_primary = getattr(profile, "primary", PRIMARY) if profile else PRIMARY
    p_dark = getattr(profile, "primary_dark", PRIMARY_DARK) if profile else PRIMARY_DARK
    p_text = getattr(profile, "text_main", TEXT_MAIN) if profile else TEXT_MAIN
    p_muted = getattr(profile, "text_muted", TEXT_MUTED) if profile else TEXT_MUTED
    p_bg = getattr(profile, "bg_surface", BG_LIGHT) if profile else BG_LIGHT
    p_callout = getattr(profile, "bg_callout", BG_CALLOUT) if profile else BG_CALLOUT
    p_border = getattr(profile, "border", BORDER) if profile else BORDER
    thin = Side(border_style="thin", color=p_border)
    bottom_primary = Side(border_style="medium", color=p_primary)
    return {
        "title_font": Font(name="Calibri", size=14, bold=True, color=p_dark),
        "subtitle_font": Font(name="Calibri", size=10, italic=True, color=p_muted),
        "header_fill": PatternFill("solid", fgColor=p_primary),
        "header_font": Font(name="Calibri", size=10, bold=True, color=WHITE),
        "zebra_fill": PatternFill("solid", fgColor=p_bg),
        "accent_fill": PatternFill("solid", fgColor=p_callout),
        "body_font": Font(name="Calibri", size=10, color=p_text),
        "bold_font": Font(name="Calibri", size=10, bold=True, color=p_text),
        "success_fill": PatternFill("solid", fgColor=SUCCESS_BG),
        "success_font": Font(name="Calibri", size=10, bold=True, color=SUCCESS),
        "danger_fill": PatternFill("solid", fgColor=DANGER_BG),
        "danger_font": Font(name="Calibri", size=10, bold=True, color=DANGER),
        "border": Border(left=thin, right=thin, top=thin, bottom=thin),
        "header_border": Border(left=thin, right=thin, top=thin, bottom=bottom_primary),
    }


def autofit_columns(ws, *, min_width: int = 12, max_width: int = 48) -> None:
    for col_idx in range(1, ws.max_column + 1):
        letter = get_column_letter(col_idx)
        max_len = 0
        for row_idx in range(1, min(ws.max_row + 1, 250)):
            val = ws.cell(row_idx, col_idx).value
            if val is not None:
                first_line = str(val).splitlines()[0] if str(val) else ""
                max_len = max(max_len, len(first_line))
        ws.column_dimensions[letter].width = min(max_width, max(min_width, max_len + 4))
