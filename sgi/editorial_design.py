"""Adaptive Editorial Design System for Portal SGI deliverables.

Provides WCAG 2.2 AA contrast-verified adaptive palettes, typography scales,
and multi-layout renderers for:
- Executive & technical reports (PDF with numbered pages & distinct cover archetypes)
- Professional training handbooks / apostilas (PDF with vector charts & exercise blocks)
- Presentation-grade widescreen 16:9 slide decks (PPTX with 4 distinct layouts + speaker notes)
- Operational fillable/printable forms (PDF & DOCX with checkboxes & signature blocks)
- Responsive offline executive dashboards (standalone HTML + inline SVG charts)
- Crisp geometric process / SIPOC / BPMN diagrams (SVG with auto-wrapped nodes)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from html import escape as html_escape
from io import BytesIO
import re
import textwrap
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.shared import Cm, Pt as DocxPt, RGBColor as DocxRGB
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt as PptxPt
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors as rl_colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .evidence import normalize


# ---------------------------------------------------------------------------
# WCAG 2.2 AA Contrast & Color Math
# ---------------------------------------------------------------------------

def _clean_hex(value: str, fallback: str = '0F4C5C') -> str:
    raw = (value or '').strip().lstrip('#')
    if re.fullmatch(r'[0-9A-Fa-f]{6}', raw):
        return raw.upper()
    return fallback.upper()


def hex_to_rgb_tuple(hex_color: str) -> tuple[int, int, int]:
    h = _clean_hex(hex_color)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_tuple_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f'{r:02X}{g:02X}{b:02X}'


def relative_luminance(hex_color: str) -> float:
    r, g, b = (c / 255.0 for c in hex_to_rgb_tuple(hex_color))

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _mix_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    ra, ga, ba = hex_to_rgb_tuple(hex_a)
    rb, gb, bb = hex_to_rgb_tuple(hex_b)
    w = max(0.0, min(1.0, weight_b))
    return rgb_tuple_to_hex((
        ra * (1 - w) + rb * w,
        ga * (1 - w) + gb * w,
        ba * (1 - w) + bb * w,
    ))


def ensure_wcag_contrast(fg_hex: str, bg_hex: str, *, min_ratio: float = 4.5) -> str:
    """Darken or lighten fg_hex progressively until it meets WCAG AA against bg_hex."""
    fg = _clean_hex(fg_hex)
    bg = _clean_hex(bg_hex)
    if contrast_ratio(fg, bg) >= min_ratio:
        return fg
    target = '0B1319' if relative_luminance(bg) > 0.5 else 'FFFFFF'
    for step in range(1, 21):
        cand = _mix_hex(fg, target, step / 20.0)
        if contrast_ratio(cand, bg) >= min_ratio:
            return cand
    return target


# ---------------------------------------------------------------------------
# Adaptive Editorial Profiles (Sector x Purpose x Audience)
# ---------------------------------------------------------------------------

SECTOR_PALETTES: dict[str, dict[str, str]] = {
    'saude_farma': {
        'id': 'saude_farma',
        'name': 'Clínico & Farmacêutico',
        'primary': '0B3954',
        'primary_dark': '072638',
        'accent': '087E8B',
        'text_main': '182430',
        'text_muted': '4A5A6A',
        'bg_surface': 'F1F7F9',
        'bg_callout': 'E4F2F5',
        'bg_warning': 'FFF8E6',
        'border': 'C6D8E0',
        'on_dark_soft': 'CDE6EC',
        'cover_style': 'editorial_split',
    },
    'industria_manufatura': {
        'id': 'industria_manufatura',
        'name': 'Industrial & Engenharia',
        'primary': '1E3A5F',
        'primary_dark': '13243B',
        'accent': 'B45309',
        'text_main': '1E293B',
        'text_muted': '475569',
        'bg_surface': 'F6F5F2',
        'bg_callout': 'FEF3E2',
        'bg_warning': 'FFF7E0',
        'border': 'CBD5E1',
        'on_dark_soft': 'F3DEC0',
        'cover_style': 'technical_grid',
    },
    'sst_seguranca': {
        'id': 'sst_seguranca',
        'name': 'Segurança & Conformidade NR',
        'primary': '1C2E3A',
        'primary_dark': '111D25',
        'accent': '9A5B0A',
        'text_main': '1D2730',
        'text_muted': '4B5966',
        'bg_surface': 'FBF9F4',
        'bg_callout': 'FBF0D9',
        'bg_warning': 'FFF3CD',
        'border': 'D4CFC2',
        'on_dark_soft': 'F5DFB0',
        'cover_style': 'safety_banner',
    },
    'alimentos_agro': {
        'id': 'alimentos_agro',
        'name': 'Alimentos, Agro & Ambiental',
        'primary': '16423C',
        'primary_dark': '0E2C28',
        'accent': '2E7D6F',
        'text_main': '1C2B27',
        'text_muted': '4A5E58',
        'bg_surface': 'F3F8F6',
        'bg_callout': 'E5F2EE',
        'bg_warning': 'FFF7E5',
        'border': 'C4D8D2',
        'on_dark_soft': 'CBE7DE',
        'cover_style': 'editorial_split',
    },
    'corporativo_sgi': {
        'id': 'corporativo_sgi',
        'name': 'Executivo SGI & Governança',
        'primary': '0F4C5C',
        'primary_dark': '0A313D',
        'accent': '1B7F79',
        'text_main': '1F2933',
        'text_muted': '4B5B69',
        'bg_surface': 'F4F7F9',
        'bg_callout': 'E8F3F5',
        'bg_warning': 'FFF8E7',
        'border': 'CBD2D9',
        'on_dark_soft': 'DCECF1',
        'cover_style': 'executive_band',
    },
}

AUDIENCE_LABELS: dict[str, str] = {
    'diretoria': 'Diretoria',
    'auditoria': 'Auditoria',
    'operacional': 'Operacional',
    'tecnico': 'Técnico',
}


def _audience_label(audience: str) -> str:
    return AUDIENCE_LABELS.get(audience, audience.capitalize())


AUDIENCE_TYPOGRAPHY: dict[str, dict[str, Any]] = {
    'diretoria': {
        'body_pt': 10.0,
        'leading_pt': 14.5,
        'h1_pt': 15.0,
        'h2_pt': 12.0,
        'slide_body_pt': 16,
        'max_slide_bullets': 4,
        'bullet_max_chars': 105,
        'tone': 'Síntese decisória orientada a risco, metas e impacto.',
    },
    'auditoria': {
        'body_pt': 9.6,
        'leading_pt': 13.8,
        'h1_pt': 14.0,
        'h2_pt': 11.5,
        'slide_body_pt': 15,
        'max_slide_bullets': 5,
        'bullet_max_chars': 115,
        'tone': 'Rastreável por critério, evidência e situação de conformidade.',
    },
    'operacional': {
        'body_pt': 10.8,
        'leading_pt': 15.8,
        'h1_pt': 15.5,
        'h2_pt': 12.5,
        'slide_body_pt': 18,
        'max_slide_bullets': 4,
        'bullet_max_chars': 92,
        'tone': 'Passo a passo direto, visual e de leitura rápida em campo.',
    },
    'tecnico': {
        'body_pt': 10.0,
        'leading_pt': 14.2,
        'h1_pt': 14.5,
        'h2_pt': 11.8,
        'slide_body_pt': 16,
        'max_slide_bullets': 5,
        'bullet_max_chars': 110,
        'tone': 'Precisão metodológica com separação entre texto e anexos.',
    },
}


@dataclass(frozen=True)
class EditorialProfile:
    sector_key: str
    palette_name: str
    purpose: str
    audience: str
    cover_style: str
    primary: str
    primary_dark: str
    accent: str
    text_main: str
    text_muted: str
    bg_surface: str
    bg_callout: str
    bg_warning: str
    border: str
    on_dark_soft: str
    white: str = 'FFFFFF'
    success: str = '166534'
    success_bg: str = 'E6F4EA'
    danger: str = 'B91C1C'
    danger_bg: str = 'FDECEC'
    warning_border: str = 'B45309'
    font_docx: str = 'Segoe UI'
    font_pdf: str = 'Helvetica'
    font_pdf_bold: str = 'Helvetica-Bold'
    body_pt: float = 10.0
    leading_pt: float = 14.5
    h1_pt: float = 14.5
    h2_pt: float = 12.0
    slide_body_pt: int = 16
    max_slide_bullets: int = 5
    bullet_max_chars: int = 110
    tone_note: str = ''
    wcag_checks: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            'sector_key': self.sector_key,
            'palette_name': self.palette_name,
            'purpose': self.purpose,
            'audience': self.audience,
            'cover_style': self.cover_style,
            'primary': f'#{self.primary}',
            'primary_dark': f'#{self.primary_dark}',
            'accent': f'#{self.accent}',
            'text_main': f'#{self.text_main}',
            'text_muted': f'#{self.text_muted}',
            'bg_surface': f'#{self.bg_surface}',
            'wcag_checks': dict(self.wcag_checks),
        }


def _infer_sector_key(company: Any, purpose: str = '') -> str:
    if purpose == 'sst_normativo':
        return 'sst_seguranca'
    bits = []
    if isinstance(company, dict):
        bits.extend(str(company.get(k) or '') for k in ('name', 'sector', 'description', 'cnae_principal'))
    elif company is not None:
        bits.extend(str(getattr(company, k, '') or '') for k in ('name', 'sector', 'description', 'cnae_principal'))
    hay = normalize(' '.join(bits))
    if any(tok in hay for tok in ('farma', 'saude', 'hospital', 'medic', 'clinica', 'laboratorio', 'vacina', 'cadeia de frio', 'frigorific')):
        return 'saude_farma'
    if any(tok in hay for tok in ('aliment', 'bebida', 'agro', 'frigor', 'laticin', 'panific', 'ambiental', 'recicl')):
        return 'alimentos_agro'
    if any(tok in hay for tok in ('seguranca do trabalho', 'sst', 'construcao', 'mineracao', 'energia', 'eletrica', 'altura')):
        return 'sst_seguranca'
    if any(tok in hay for tok in ('industr', 'manufat', 'metalurg', 'usinag', 'fabrica', 'automotiv', 'solda', 'plastico', 'ventilador', 'quimic')):
        return 'industria_manufatura'
    return 'corporativo_sgi'


def _infer_audience(audience_hint: str, purpose: str) -> str:
    hay = normalize(audience_hint or '')
    if any(tok in hay for tok in ('diretor', 'executivo', 'gestor', 'gerencia', 'alta direcao', 'lideranca')):
        return 'diretoria'
    if any(tok in hay for tok in ('auditor', 'certific', 'iso', 'conformidade', 'compliance')):
        return 'auditoria'
    if any(tok in hay for tok in ('operador', 'chao de fabrica', 'colaborador', 'equipe operacional', 'campo', 'motorista', 'tecnico de campo')):
        return 'operacional'
    if purpose == 'relatorio_executivo':
        return 'diretoria'
    if purpose in ('formulario_operacional', 'apostila_treinamento'):
        return 'operacional'
    return 'tecnico'


def resolve_editorial_profile(
    company: Any = None,
    *,
    purpose: str = 'relatorio_executivo',
    audience: str = '',
    brand_hex: str | None = None,
) -> EditorialProfile:
    """Resolve an adaptive, WCAG 2.2 AA contrast-verified editorial profile."""
    sector_key = _infer_sector_key(company, purpose=purpose)
    base = dict(SECTOR_PALETTES[sector_key])

    custom_hex = brand_hex
    if not custom_hex and isinstance(company, dict):
        custom_hex = company.get('brand_color')
    if custom_hex:
        primary_clean = _clean_hex(custom_hex, base['primary'])
        base['primary'] = ensure_wcag_contrast(primary_clean, 'FFFFFF', min_ratio=4.5)
        base['primary_dark'] = _mix_hex(base['primary'], '09131A', 0.38)
        base['bg_surface'] = _mix_hex(base['primary'], 'FFFFFF', 0.94)
        base['bg_callout'] = _mix_hex(base['primary'], 'FFFFFF', 0.88)

    # Guarantee WCAG 2.2 AA contrast on every pair
    primary = ensure_wcag_contrast(base['primary'], 'FFFFFF', min_ratio=4.5)
    primary_dark = ensure_wcag_contrast(base['primary_dark'], 'FFFFFF', min_ratio=7.0)
    accent = ensure_wcag_contrast(base['accent'], 'FFFFFF', min_ratio=4.5)
    text_main = ensure_wcag_contrast(base['text_main'], 'FFFFFF', min_ratio=7.0)
    text_muted = ensure_wcag_contrast(base['text_muted'], 'FFFFFF', min_ratio=4.6)
    on_dark_soft = ensure_wcag_contrast(base['on_dark_soft'], primary_dark, min_ratio=4.6)

    # Purpose-specific cover archetype override so different deliverables feel intentionally designed
    cover_style = base['cover_style']
    if purpose == 'documento_tecnico_pop':
        cover_style = 'technical_grid'
    elif purpose == 'apostila_treinamento':
        cover_style = 'editorial_split'
    elif purpose == 'formulario_operacional':
        cover_style = 'compact_header'
    elif purpose == 'relatorio_executivo' and cover_style == 'technical_grid':
        cover_style = 'executive_band'

    aud_key = _infer_audience(audience, purpose)
    typo = AUDIENCE_TYPOGRAPHY[aud_key]

    checks = {
        'text_on_white': contrast_ratio(text_main, 'FFFFFF'),
        'muted_on_white': contrast_ratio(text_muted, 'FFFFFF'),
        'primary_on_white': contrast_ratio(primary, 'FFFFFF'),
        'white_on_primary': contrast_ratio('FFFFFF', primary),
        'white_on_primary_dark': contrast_ratio('FFFFFF', primary_dark),
        'soft_on_primary_dark': contrast_ratio(on_dark_soft, primary_dark),
        'text_on_callout': contrast_ratio(text_main, base['bg_callout']),
    }

    return EditorialProfile(
        sector_key=sector_key,
        palette_name=base['name'],
        purpose=purpose,
        audience=aud_key,
        cover_style=cover_style,
        primary=primary,
        primary_dark=primary_dark,
        accent=accent,
        text_main=text_main,
        text_muted=text_muted,
        bg_surface=base['bg_surface'],
        bg_callout=base['bg_callout'],
        bg_warning=base['bg_warning'],
        border=base['border'],
        on_dark_soft=on_dark_soft,
        body_pt=typo['body_pt'],
        leading_pt=typo['leading_pt'],
        h1_pt=typo['h1_pt'],
        h2_pt=typo['h2_pt'],
        slide_body_pt=typo['slide_body_pt'],
        max_slide_bullets=typo['max_slide_bullets'],
        bullet_max_chars=typo['bullet_max_chars'],
        tone_note=typo['tone'],
        wcag_checks=checks,
    )


# ---------------------------------------------------------------------------
# Numbered PDF Canvas ("Página X de Y") with Adaptive Chrome
# ---------------------------------------------------------------------------

def _make_numbered_canvas(
    profile: EditorialProfile,
    company_name: str,
    doc_code: str,
    revision: str,
    *,
    skip_first_page: bool = True,
    footer_note: str = 'Portal SGI • Revisão profissional obrigatória',
):
    class _NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict[str, Any]] = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_chrome(total_pages)
                super().showPage()
            super().save()

        def _draw_chrome(self, total_pages: int):
            page_num = self._pageNumber
            if skip_first_page and page_num == 1:
                return
            self.saveState()
            w, h = self._pagesize
            left = 48
            right = w - 48
            # Header
            self.setStrokeColor(rl_colors.HexColor(f'#{profile.primary}'))
            self.setLineWidth(1.1)
            self.line(left, h - 38, right, h - 38)
            self.setFont(profile.font_pdf_bold, 8)
            self.setFillColor(rl_colors.HexColor(f'#{profile.primary}'))
            self.drawString(left, h - 31, f'PORTAL SGI  |  {company_name[:52]}')
            self.setFont(profile.font_pdf, 8)
            self.setFillColor(rl_colors.HexColor(f'#{profile.text_muted}'))
            self.drawRightString(right, h - 31, f'{doc_code}  •  Rev. {revision}')
            # Footer
            self.setStrokeColor(rl_colors.HexColor(f'#{profile.border}'))
            self.setLineWidth(0.6)
            self.line(left, 34, right, 34)
            self.setFont(profile.font_pdf, 8)
            self.setFillColor(rl_colors.HexColor(f'#{profile.text_muted}'))
            self.drawString(left, 22, footer_note[:72])
            self.drawRightString(right, 22, f'Página {page_num} de {total_pages}')
            self.restoreState()

    return _NumberedCanvas


def _editorial_pdf_styles(profile: EditorialProfile) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        'CoverTag': ParagraphStyle(
            'EdCoverTag', parent=base['Normal'], fontName=profile.font_pdf_bold,
            fontSize=9, leading=12, textColor=rl_colors.HexColor(f'#{profile.on_dark_soft}'), spaceAfter=6,
        ),
        'CoverTagLight': ParagraphStyle(
            'EdCoverTagLight', parent=base['Normal'], fontName=profile.font_pdf_bold,
            fontSize=9, leading=12, textColor=rl_colors.HexColor(f'#{profile.accent}'), spaceAfter=6,
        ),
        'CoverTitle': ParagraphStyle(
            'EdCoverTitle', parent=base['Title'], fontName=profile.font_pdf_bold,
            fontSize=21, leading=26, textColor=rl_colors.white, alignment=TA_LEFT, spaceAfter=8,
        ),
        'CoverTitleDark': ParagraphStyle(
            'EdCoverTitleDark', parent=base['Title'], fontName=profile.font_pdf_bold,
            fontSize=22, leading=27, textColor=rl_colors.HexColor(f'#{profile.primary_dark}'),
            alignment=TA_LEFT, spaceAfter=8,
        ),
        'CoverSub': ParagraphStyle(
            'EdCoverSub', parent=base['Normal'], fontName=profile.font_pdf,
            fontSize=10.5, leading=15, textColor=rl_colors.HexColor(f'#{profile.on_dark_soft}'),
        ),
        'CoverSubDark': ParagraphStyle(
            'EdCoverSubDark', parent=base['Normal'], fontName=profile.font_pdf,
            fontSize=10.5, leading=15, textColor=rl_colors.HexColor(f'#{profile.text_muted}'),
        ),
        'H1': ParagraphStyle(
            'EdH1', parent=base['Heading1'], fontName=profile.font_pdf_bold,
            fontSize=profile.h1_pt, leading=profile.h1_pt + 4,
            textColor=rl_colors.HexColor(f'#{profile.primary}'),
            spaceBefore=14, spaceAfter=6, keepWithNext=True,
        ),
        'H2': ParagraphStyle(
            'EdH2', parent=base['Heading2'], fontName=profile.font_pdf_bold,
            fontSize=profile.h2_pt, leading=profile.h2_pt + 3.5,
            textColor=rl_colors.HexColor(f'#{profile.accent}'),
            spaceBefore=10, spaceAfter=4, keepWithNext=True,
        ),
        'Body': ParagraphStyle(
            'EdBody', parent=base['BodyText'], fontName=profile.font_pdf,
            fontSize=profile.body_pt, leading=profile.leading_pt,
            textColor=rl_colors.HexColor(f'#{profile.text_main}'), spaceAfter=6,
        ),
        'Bullet': ParagraphStyle(
            'EdBullet', parent=base['BodyText'], fontName=profile.font_pdf,
            fontSize=profile.body_pt - 0.2, leading=profile.leading_pt - 0.3,
            leftIndent=14, firstLineIndent=-9,
            textColor=rl_colors.HexColor(f'#{profile.text_main}'), spaceAfter=3.5,
        ),
        'Muted': ParagraphStyle(
            'EdMuted', parent=base['Normal'], fontName=profile.font_pdf,
            fontSize=8.5, leading=12, textColor=rl_colors.HexColor(f'#{profile.text_muted}'), spaceAfter=4,
        ),
        'KpiVal': ParagraphStyle(
            'EdKpiVal', parent=base['Normal'], fontName=profile.font_pdf_bold,
            fontSize=16, leading=20, textColor=rl_colors.HexColor(f'#{profile.primary}'), alignment=TA_LEFT,
        ),
        'KpiLbl': ParagraphStyle(
            'EdKpiLbl', parent=base['Normal'], fontName=profile.font_pdf,
            fontSize=8.2, leading=11, textColor=rl_colors.HexColor(f'#{profile.text_muted}'), alignment=TA_LEFT,
        ),
        'TableHeader': ParagraphStyle(
            'EdTH', parent=base['Normal'], fontName=profile.font_pdf_bold,
            fontSize=8.8, leading=11.5, textColor=rl_colors.white,
        ),
        'TableCell': ParagraphStyle(
            'EdTD', parent=base['Normal'], fontName=profile.font_pdf,
            fontSize=8.6, leading=11.8, textColor=rl_colors.HexColor(f'#{profile.text_main}'),
        ),
        'CalloutTitle': ParagraphStyle(
            'EdCT', parent=base['Normal'], fontName=profile.font_pdf_bold,
            fontSize=9.6, leading=13, textColor=rl_colors.HexColor(f'#{profile.primary_dark}'), spaceAfter=3,
        ),
    }


def _pdf_cover_block(
    profile: EditorialProfile,
    st: dict[str, ParagraphStyle],
    *,
    doc_type: str,
    title: str,
    subtitle: str,
    company_name: str,
    doc_code: str,
    revision: str,
    width: float = 499.0,
) -> list[Any]:
    """Render one of three genuinely distinct cover archetypes adapted to purpose & sector."""
    if profile.cover_style == 'editorial_split':
        # Left solid vertical identity column + clean white editorial typography right column
        left_col = [
            Paragraph(xml_escape(doc_code), st['CoverTag']),
            Spacer(1, 12),
            Paragraph(xml_escape(f'Rev. {revision}'), st['CoverSub']),
            Spacer(1, 6),
            Paragraph(xml_escape(profile.palette_name), st['CoverSub']),
        ]
        right_col = [
            Paragraph(xml_escape(doc_type.upper()), st['CoverTagLight']),
            Paragraph(xml_escape(title), st['CoverTitleDark']),
            Paragraph(xml_escape(subtitle or company_name), st['CoverSubDark']),
        ]
        tbl = Table([[left_col, right_col]], colWidths=[125, width - 125])
        tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), rl_colors.HexColor(f'#{profile.primary_dark}')),
            ('BACKGROUND', (1, 0), (1, 0), rl_colors.HexColor(f'#{profile.bg_surface}')),
            ('LINEAFTER', (0, 0), (0, 0), 4, rl_colors.HexColor(f'#{profile.accent}')),
            ('BOX', (0, 0), (-1, -1), 0.6, rl_colors.HexColor(f'#{profile.border}')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 16),
            ('RIGHTPADDING', (0, 0), (-1, -1), 16),
            ('TOPPADDING', (0, 0), (-1, -1), 22),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 22),
        ]))
        return [tbl, Spacer(1, 14)]

    if profile.cover_style == 'technical_grid':
        # Formal engineering / ISO technical document control header block
        hdr_tbl = Table(
            [
                [
                    Paragraph(xml_escape(company_name.upper()), st['TableHeader']),
                    Paragraph(xml_escape(f'{doc_code} • REV. {revision}'), st['TableHeader']),
                ],
                [
                    [
                        Paragraph(xml_escape(doc_type.upper()), st['CoverTagLight']),
                        Paragraph(xml_escape(title), st['CoverTitleDark']),
                        Paragraph(xml_escape(subtitle), st['CoverSubDark']) if subtitle else Spacer(1, 2),
                    ],
                    [
                        Paragraph(f'<b>Emissão:</b> {datetime.now().strftime("%d/%m/%Y")}', st['TableCell']),
                        Spacer(1, 4),
                        Paragraph(f'<b>Público:</b> {_audience_label(profile.audience)}', st['TableCell']),
                        Spacer(1, 4),
                        Paragraph('<b>Status:</b> Em revisão', st['TableCell']),
                    ],
                ],
            ],
            colWidths=[width * 0.72, width * 0.28],
        )
        hdr_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), rl_colors.HexColor(f'#{profile.primary_dark}')),
            ('BACKGROUND', (0, 1), (0, 1), rl_colors.white),
            ('BACKGROUND', (1, 1), (1, 1), rl_colors.HexColor(f'#{profile.bg_surface}')),
            ('GRID', (0, 0), (-1, -1), 0.7, rl_colors.HexColor(f'#{profile.border}')),
            ('LINEBELOW', (0, 1), (-1, 1), 2.5, rl_colors.HexColor(f'#{profile.accent}')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        return [hdr_tbl, Spacer(1, 14)]

    # Default / executive_band / safety_banner
    content = [
        Paragraph(xml_escape(f'{doc_type.upper()}  •  {doc_code}  •  REV. {revision}'), st['CoverTag']),
        Paragraph(xml_escape(title), st['CoverTitle']),
    ]
    if subtitle:
        content.append(Paragraph(xml_escape(subtitle), st['CoverSub']))
    tbl = Table([[content]], colWidths=[width])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor(f'#{profile.primary_dark}')),
        ('LINEBELOW', (0, 0), (-1, -1), 4, rl_colors.HexColor(f'#{profile.accent}')),
        ('LEFTPADDING', (0, 0), (-1, -1), 18),
        ('RIGHTPADDING', (0, 0), (-1, -1), 18),
        ('TOPPADDING', (0, 0), (-1, -1), 20),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 20),
    ]))
    return [tbl, Spacer(1, 14)]


def _pdf_kpi_strip(profile: EditorialProfile, st: dict[str, ParagraphStyle], kpis: list[dict[str, str]], width: float = 499.0):
    items = kpis[:4]
    if not items:
        return None
    col_w = width / len(items)
    cells = []
    for item in items:
        cells.append([
            Paragraph(xml_escape(str(item.get('value', '-'))), st['KpiVal']),
            Paragraph(xml_escape(str(item.get('label', ''))), st['KpiLbl']),
        ])
    tbl = Table([cells], colWidths=[col_w] * len(items))
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor(f'#{profile.bg_surface}')),
        ('BOX', (0, 0), (-1, -1), 0.6, rl_colors.HexColor(f'#{profile.border}')),
        ('INNERGRID', (0, 0), (-1, -1), 0.6, rl_colors.HexColor(f'#{profile.border}')),
        ('LINEABOVE', (0, 0), (-1, 0), 2.5, rl_colors.HexColor(f'#{profile.accent}')),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 9),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    return KeepTogether([tbl, Spacer(1, 12)])


def _pdf_styled_table(
    profile: EditorialProfile,
    st: dict[str, ParagraphStyle],
    headers: list[str],
    rows: list[list[Any]],
    *,
    width: float = 499.0,
    col_ratios: list[float] | None = None,
):
    ncols = max(1, len(headers))
    if col_ratios and len(col_ratios) == ncols:
        total = sum(col_ratios) or 1.0
        col_widths = [width * (r / total) for r in col_ratios]
    else:
        col_widths = [width / ncols] * ncols
    data = [[Paragraph(xml_escape(str(h)), st['TableHeader']) for h in headers]]
    for r in rows:
        data.append([
            Paragraph(xml_escape('' if v is None else str(v)).replace('\n', '<br/>'), st['TableCell'])
            for v in (list(r) + [''] * ncols)[:ncols]
        ])
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), rl_colors.HexColor(f'#{profile.primary}')),
        ('GRID', (0, 0), (-1, -1), 0.4, rl_colors.HexColor(f'#{profile.border}')),
        ('LINEBELOW', (0, -1), (-1, -1), 1.2, rl_colors.HexColor(f'#{profile.primary}')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            cmds.append(('BACKGROUND', (0, i), (-1, i), rl_colors.HexColor(f'#{profile.bg_surface}')))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def _pdf_callout_box(profile: EditorialProfile, st: dict[str, ParagraphStyle], title: str, body: str, *, kind: str = 'info', width: float = 499.0):
    bg = profile.bg_warning if kind == 'warning' else profile.bg_callout
    border_accent = profile.warning_border if kind == 'warning' else profile.accent
    items = [Paragraph(xml_escape(title), st['CalloutTitle'])]
    for ln in (body or '').splitlines():
        if ln.strip():
            items.append(Paragraph(xml_escape(ln.strip()), st['Body']))
    tbl = Table([[items]], colWidths=[width])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor(f'#{bg}')),
        ('BOX', (0, 0), (-1, -1), 0.6, rl_colors.HexColor(f'#{border_accent}')),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 9),
    ]))
    return KeepTogether([tbl, Spacer(1, 10)])


def _vector_bar_chart_drawing(
    profile: EditorialProfile,
    title: str,
    labels: list[str],
    values: list[float],
    *,
    width: float = 490.0,
    height: float = 175.0,
) -> Drawing:
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, fillColor=rl_colors.HexColor(f'#{profile.bg_surface}'), strokeColor=rl_colors.HexColor(f'#{profile.border}'), strokeWidth=0.6))
    d.add(String(14, height - 20, title[:74], fontName=profile.font_pdf_bold, fontSize=10, fillColor=rl_colors.HexColor(f'#{profile.primary_dark}')))
    clean_vals = [float(v) for v in values[:8]] or [0.0]
    clean_lbls = [str(l)[:18] for l in labels[:len(clean_vals)]]
    bc = VerticalBarChart()
    bc.x = 46
    bc.y = 32
    bc.height = height - 66
    bc.width = width - 72
    bc.data = [clean_vals]
    bc.categoryAxis.categoryNames = clean_lbls
    bc.categoryAxis.labels.fontName = profile.font_pdf
    bc.categoryAxis.labels.fontSize = 8
    bc.categoryAxis.labels.fillColor = rl_colors.HexColor(f'#{profile.text_muted}')
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = max(clean_vals) * 1.18 if max(clean_vals) > 0 else 10
    bc.valueAxis.labels.fontName = profile.font_pdf
    bc.valueAxis.labels.fontSize = 8
    bc.valueAxis.labels.fillColor = rl_colors.HexColor(f'#{profile.text_muted}')
    bc.bars[0].fillColor = rl_colors.HexColor(f'#{profile.primary}')
    bc.bars[0].strokeColor = rl_colors.HexColor(f'#{profile.primary_dark}')
    bc.barSpacing = 4
    d.add(bc)
    return d


# ---------------------------------------------------------------------------
# 1. Adaptive Executive / Technical Report PDF
# ---------------------------------------------------------------------------

def render_editorial_report_pdf(
    *,
    company: Any,
    title: str,
    subtitle: str = '',
    doc_type: str = 'Relatório Técnico SGI',
    doc_code: str = 'SGI-REL-001',
    revision: str = '01',
    purpose: str = 'relatorio_executivo',
    audience: str = 'diretoria',
    brand_hex: str | None = None,
    kpis: list[dict[str, str]] | None = None,
    executive_summary: str = '',
    sections: list[dict[str, Any]] | None = None,
    chart_spec: dict[str, Any] | None = None,
    embedded_images: list[tuple[str, bytes]] | None = None,
    traceability_rows: list[list[str]] | None = None,
) -> tuple[bytes, EditorialProfile]:
    """Generate a publication-grade adaptive PDF report with cover, KPIs, vector charts and pagination."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    profile = resolve_editorial_profile(company, purpose=purpose, audience=audience, brand_hex=brand_hex)
    st = _editorial_pdf_styles(profile)
    story: list[Any] = []

    story.extend(_pdf_cover_block(
        profile, st,
        doc_type=doc_type, title=title, subtitle=subtitle,
        company_name=company_name, doc_code=doc_code, revision=revision,
    ))

    meta_rows = [
        ['Organização', company_name],
        ['Código e Revisão', f'{doc_code} — Rev. {revision}'],
        ['Identidade Editorial', f'{profile.palette_name} · Público: {profile.audience.capitalize()}'],
        ['Data de Emissão', datetime.now().strftime('%d/%m/%Y')],
    ]
    story.append(_pdf_styled_table(profile, st, ['Controle Documental', 'Especificação'], meta_rows, col_ratios=[0.32, 0.68]))
    story.append(Spacer(1, 12))

    if kpis:
        strip = _pdf_kpi_strip(profile, st, kpis)
        if strip:
            story.append(strip)

    if executive_summary:
        story.append(_pdf_callout_box(profile, st, 'Síntese Executiva', executive_summary, kind='info'))

    story.append(_pdf_callout_box(
        profile, st,
        'Governança e Validação Profissional',
        'Material estruturado automaticamente pelo Portal SGI a partir de evidências verificadas. Valide responsáveis, prazos e enquadramentos antes da emissão oficial.',
        kind='warning',
    ))
    story.append(PageBreak())

    for idx, sec in enumerate(sections or [], 1):
        sec_title = str(sec.get('title') or f'Seção {idx}')
        sec_blocks: list[Any] = [Paragraph(xml_escape(f'{idx}. {sec_title}'), st['H1'])]
        for para in (sec.get('paragraphs') or []):
            if str(para).strip():
                sec_blocks.append(Paragraph(xml_escape(str(para).strip()), st['Body']))
        for bul in (sec.get('bullets') or []):
            if str(bul).strip():
                sec_blocks.append(Paragraph(f'• {xml_escape(str(bul).strip())}', st['Bullet']))
        if sec.get('callout'):
            c = sec['callout']
            sec_blocks.append(_pdf_callout_box(profile, st, str(c.get('title', 'Observação')), str(c.get('body', '')), kind=str(c.get('kind', 'info'))))
        if sec.get('table') and sec['table'].get('headers'):
            tbl = sec['table']
            sec_blocks.append(Spacer(1, 4))
            sec_blocks.append(_pdf_styled_table(profile, st, tbl['headers'], tbl.get('rows') or [], col_ratios=tbl.get('col_ratios')))
            sec_blocks.append(Spacer(1, 8))
        # Keep heading + first content together to prevent orphaned section titles
        if len(sec_blocks) >= 2:
            story.append(KeepTogether(sec_blocks[:2]))
            story.extend(sec_blocks[2:])
        else:
            story.extend(sec_blocks)

    if chart_spec and chart_spec.get('values'):
        story.append(Spacer(1, 8))
        story.append(KeepTogether([
            Paragraph('Indicadores Visuais', st['H1']),
            _vector_bar_chart_drawing(
                profile,
                str(chart_spec.get('title', 'Distribuição de Indicadores')),
                list(chart_spec.get('labels') or []),
                list(chart_spec.get('values') or []),
            ),
            Spacer(1, 10),
        ]))

    for img_title, img_bytes in (embedded_images or []):
        if not img_bytes:
            continue
        rl_img = RLImage(BytesIO(img_bytes), width=470, height=235, kind='proportional')
        story.append(KeepTogether([
            Paragraph(xml_escape(img_title), st['H2']),
            rl_img,
            Spacer(1, 10),
        ]))

    if traceability_rows:
        story.append(PageBreak())
        story.append(Paragraph('Apêndice Técnico — Rastreabilidade de Fontes', st['H1']))
        story.append(Paragraph(
            'Origens documentais e registros vinculados a este relatório, mantidos em apêndice para preservar a legibilidade executiva.',
            st['Muted'],
        ))
        story.append(_pdf_styled_table(
            profile, st,
            ['Referência', 'Documento / Fonte', 'Observação'],
            traceability_rows,
            col_ratios=[0.18, 0.42, 0.40],
        ))

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=48, rightMargin=48, topMargin=52, bottomMargin=48,
        title=title, author=f'Portal SGI — {company_name}',
    )
    canvas_cls = _make_numbered_canvas(profile, company_name, doc_code, revision, skip_first_page=True)
    doc.build(story, canvasmaker=canvas_cls)
    return buf.getvalue(), profile


# ---------------------------------------------------------------------------
# 2. Adaptive Training Handbook (Apostila Profissional) PDF
# ---------------------------------------------------------------------------

def render_editorial_handbook_pdf(
    *,
    company: Any,
    course: dict[str, Any],
    doc_code: str = 'SGI-APO-001',
    revision: str = '01',
    brand_hex: str | None = None,
) -> tuple[bytes, EditorialProfile]:
    """Generate a professionally typeset training handbook (apostila) with adaptive layout and vector workload chart."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    title = str(course.get('title') or 'Capacitação Profissional')
    audience = str(course.get('audience') or 'Equipe operacional')
    duration = float(course.get('duration_hours') or 2.0)
    modules = list(course.get('modules') or [])
    questions = list(course.get('questions') or [])

    profile = resolve_editorial_profile(company, purpose='apostila_treinamento', audience=audience, brand_hex=brand_hex)
    st = _editorial_pdf_styles(profile)
    story: list[Any] = []

    story.extend(_pdf_cover_block(
        profile, st,
        doc_type='Apostila do Participante',
        title=title,
        subtitle=f'{company_name}  •  Público: {audience}  •  Carga horária: {duration:g}h',
        company_name=company_name, doc_code=doc_code, revision=revision,
    ))

    kpis = [
        {'value': f'{duration:g}h', 'label': 'Carga horária'},
        {'value': str(len(modules)), 'label': 'Módulos'},
        {'value': str(len(questions)), 'label': 'Questões de verificação'},
        {'value': profile.audience.capitalize(), 'label': 'Perfil de leitura'},
    ]
    strip = _pdf_kpi_strip(profile, st, kpis)
    if strip:
        story.append(strip)

    if course.get('objectives'):
        story.append(_pdf_callout_box(profile, st, 'Objetivos de Aprendizagem', str(course['objectives']), kind='info'))

    if modules:
        mod_labels = [f"M{i}: {str(m.get('title') or '')[:12]}" for i, m in enumerate(modules, 1)]
        mod_mins = [float(m.get('minutes') or round((duration * 60) / max(1, len(modules)))) for m in modules]
        story.append(_vector_bar_chart_drawing(profile, 'Distribuição de Carga Horária por Módulo (min)', mod_labels, mod_mins, height=160))
        story.append(Spacer(1, 10))

    story.append(PageBreak())

    for idx, mod in enumerate(modules, 1):
        m_title = str(mod.get('title') or f'Módulo {idx}')
        m_min = mod.get('minutes') or round((duration * 60) / max(1, len(modules)))
        header_tbl = Table(
            [[
                Paragraph(xml_escape(f'MÓDULO {idx:02d}  •  {m_min} MIN'), st['CoverTag']),
                Paragraph(xml_escape(m_title), st['TableHeader']),
            ]],
            colWidths=[130, 369],
        )
        header_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), rl_colors.HexColor(f'#{profile.primary_dark}')),
            ('BACKGROUND', (1, 0), (1, 0), rl_colors.HexColor(f'#{profile.primary}')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        body_items: list[Any] = [header_tbl, Spacer(1, 8)]
        content = str(mod.get('content') or '')
        for line in content.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith(('-', '•', '*')):
                body_items.append(Paragraph(f'• {xml_escape(s.lstrip("-•* ").strip())}', st['Bullet']))
            else:
                body_items.append(Paragraph(xml_escape(s), st['Body']))
        if mod.get('exercise') or mod.get('practical_activity'):
            body_items.append(_pdf_callout_box(
                profile, st,
                'Atividade Prática Aplicada',
                str(mod.get('exercise') or mod.get('practical_activity')),
                kind='info',
            ))
        story.append(KeepTogether(body_items[:3]))
        story.extend(body_items[3:])
        story.append(Spacer(1, 10))

    if questions:
        story.append(PageBreak())
        story.append(Paragraph('Verificação de Aprendizagem', st['H1']))
        for qi, q in enumerate(questions, 1):
            q_blocks: list[Any] = [Paragraph(xml_escape(f'{qi}. {q.get("question", "")}'), st['H2'])]
            for oi, opt in enumerate(q.get('options') or []):
                letter = chr(65 + oi)
                q_blocks.append(Paragraph(f'{letter}) {xml_escape(str(opt))}', st['Bullet']))
            story.append(KeepTogether(q_blocks))
            story.append(Spacer(1, 4))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=52, bottomMargin=48, title=title)
    canvas_cls = _make_numbered_canvas(profile, company_name, doc_code, revision, skip_first_page=True, footer_note=f'Apostila • {title[:45]}')
    doc.build(story, canvasmaker=canvas_cls)
    return buf.getvalue(), profile


# ---------------------------------------------------------------------------
# 3. Presentation-Grade Adaptive 16:9 Slides (PPTX)
# ---------------------------------------------------------------------------

def _ppt_rgb(hex_color: str) -> PptxRGB:
    r, g, b = hex_to_rgb_tuple(hex_color)
    return PptxRGB(r, g, b)


def _add_slide_footer(slide, profile: EditorialProfile, company_name: str, slide_num: int, total_slides: int) -> None:
    # Subtle rule
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(7.02), Inches(12.13), Inches(0.02))
    bar.fill.solid()
    bar.fill.fore_color.rgb = _ppt_rgb(profile.border)
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(7.08), Inches(9.5), Inches(0.32))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = f'Portal SGI  ·  {company_name}'
    p.font.name = 'Segoe UI'
    p.font.size = PptxPt(9.5)
    p.font.color.rgb = _ppt_rgb(profile.text_muted)

    nb = slide.shapes.add_textbox(Inches(11.0), Inches(7.08), Inches(1.73), Inches(0.32))
    ntf = nb.text_frame
    ntf.margin_left = ntf.margin_top = ntf.margin_right = ntf.margin_bottom = 0
    np = ntf.paragraphs[0]
    np.alignment = PP_ALIGN.RIGHT
    np.text = f'{slide_num} / {total_slides}'
    np.font.name = 'Segoe UI'
    np.font.size = PptxPt(9.5)
    np.font.bold = True
    np.font.color.rgb = _ppt_rgb(profile.primary)


def _trim_slide_bullet(text: str, max_chars: int) -> str:
    clean = re.sub(r'\s+', ' ', str(text or '')).strip().lstrip('-•* ')
    if len(clean) <= max_chars:
        return clean
    cut = clean[:max_chars].rsplit(' ', 1)[0].rstrip(',;:')
    return cut + '…'


def render_editorial_slides_pptx(
    *,
    company: Any,
    title: str,
    subtitle: str = '',
    audience: str = 'operacional',
    brand_hex: str | None = None,
    slides_data: list[dict[str, Any]],
) -> tuple[bytes, EditorialProfile]:
    """Generate a widescreen 16:9 PPTX with 4 distinct visual slide layouts, zero text walls & speaker notes."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    profile = resolve_editorial_profile(company, purpose='apresentacao_slides', audience=audience, brand_hex=brand_hex)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    content_slides = list(slides_data or [])
    # Total slides: 1 Cover + 1 Agenda (if >=2 topics) + content slides + 1 Closing/Action slide
    include_agenda = len(content_slides) >= 2
    total_slides = 1 + (1 if include_agenda else 0) + len(content_slides) + 1
    current_num = 1

    # --- Slide 1: Cover (Distinct geometric split layout) ---
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = _ppt_rgb(profile.primary_dark)
    bg.line.fill.background()

    accent_panel = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.42), Inches(7.5))
    accent_panel.fill.solid()
    accent_panel.fill.fore_color.rgb = _ppt_rgb(profile.accent)
    accent_panel.line.fill.background()

    right_card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.35), Inches(1.2), Inches(3.35), Inches(5.1))
    right_card.fill.solid()
    right_card.fill.fore_color.rgb = _ppt_rgb(profile.primary)
    right_card.line.color.rgb = _ppt_rgb(profile.accent)
    rc_tf = right_card.text_frame
    rc_tf.word_wrap = True
    rc_tf.margin_left = Inches(0.28)
    rc_tf.margin_right = Inches(0.28)
    rc_tf.margin_top = Inches(0.35)
    p0 = rc_tf.paragraphs[0]
    p0.alignment = PP_ALIGN.LEFT
    p0.text = 'ORGANIZAÇÃO'
    p0.font.name = 'Segoe UI'
    p0.font.size = PptxPt(10)
    p0.font.bold = True
    p0.font.color.rgb = _ppt_rgb(profile.on_dark_soft)
    for lbl, val in (
        ('', company_name),
        ('PÚBLICO', _audience_label(profile.audience)),
        ('IDENTIDADE', profile.palette_name),
        ('DATA', datetime.now().strftime('%d/%m/%Y')),
    ):
        if lbl:
            pl = rc_tf.add_paragraph()
            pl.alignment = PP_ALIGN.LEFT
            pl.space_before = PptxPt(16)
            pl.text = lbl
            pl.font.name = 'Segoe UI'
            pl.font.size = PptxPt(9.5)
            pl.font.bold = True
            pl.font.color.rgb = _ppt_rgb(profile.on_dark_soft)
        pv = rc_tf.add_paragraph()
        pv.alignment = PP_ALIGN.LEFT
        pv.space_before = PptxPt(4)
        pv.text = str(val)[:42]
        pv.font.name = 'Segoe UI'
        pv.font.size = PptxPt(14 if not lbl else 13)
        pv.font.bold = not bool(lbl)
        pv.font.color.rgb = _ppt_rgb(profile.white)

    tb_title = s1.shapes.add_textbox(Inches(0.95), Inches(1.6), Inches(7.9), Inches(2.6))
    tf = tb_title.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = _trim_slide_bullet(title, 84)
    p.font.name = 'Segoe UI'
    p.font.size = PptxPt(34)
    p.font.bold = True
    p.font.color.rgb = _ppt_rgb(profile.white)

    if subtitle:
        p_sub = tf.add_paragraph()
        p_sub.space_before = PptxPt(18)
        p_sub.text = _trim_slide_bullet(subtitle, 130)
        p_sub.font.name = 'Segoe UI'
        p_sub.font.size = PptxPt(16)
        p_sub.font.color.rgb = _ppt_rgb(profile.on_dark_soft)

    s1.notes_slide.notes_text_frame.text = f'Capa da apresentação: {title}. Apresentar objetivos e contexto da empresa {company_name}.'
    current_num += 1

    # --- Slide 2: Agenda / Roadmap Grid ---
    if include_agenda:
        sa = prs.slides.add_slide(blank)
        bg_a = sa.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
        bg_a.fill.solid()
        bg_a.fill.fore_color.rgb = _ppt_rgb(profile.white)
        bg_a.line.fill.background()

        hdr = sa.shapes.add_textbox(Inches(0.65), Inches(0.55), Inches(11.8), Inches(0.8))
        hp = hdr.text_frame.paragraphs[0]
        hp.text = 'Roteiro da Apresentação'
        hp.font.name = 'Segoe UI'
        hp.font.size = PptxPt(26)
        hp.font.bold = True
        hp.font.color.rgb = _ppt_rgb(profile.primary_dark)

        topics = content_slides[:6]
        cols = 2
        card_w = Inches(5.85)
        card_h = Inches(1.55)
        for idx, item in enumerate(topics):
            r = idx // cols
            c = idx % cols
            left = Inches(0.65) + c * Inches(6.2)
            top = Inches(1.65) + r * Inches(1.75)
            card = sa.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, card_w, card_h)
            card.fill.solid()
            card.fill.fore_color.rgb = _ppt_rgb(profile.bg_surface)
            card.line.color.rgb = _ppt_rgb(profile.border)
            ctf = card.text_frame
            ctf.word_wrap = True
            ctf.margin_left = Inches(0.25)
            ctf.margin_right = Inches(0.22)
            ctf.margin_top = Inches(0.2)
            p_num = ctf.paragraphs[0]
            p_num.alignment = PP_ALIGN.LEFT
            p_num.text = f'{idx + 1:02d}'
            p_num.font.name = 'Segoe UI'
            p_num.font.size = PptxPt(13)
            p_num.font.bold = True
            p_num.font.color.rgb = _ppt_rgb(profile.accent)
            p_t = ctf.add_paragraph()
            p_t.alignment = PP_ALIGN.LEFT
            p_t.space_before = PptxPt(4)
            p_t.text = _trim_slide_bullet(item.get('title', f'Tópico {idx + 1}'), 64)
            p_t.font.name = 'Segoe UI'
            p_t.font.size = PptxPt(15)
            p_t.font.bold = True
            p_t.font.color.rgb = _ppt_rgb(profile.text_main)
        _add_slide_footer(sa, profile, company_name, current_num, total_slides)
        sa.notes_slide.notes_text_frame.text = 'Apresente rapidamente os blocos que serão cobertos nesta sessão.'
        current_num += 1

    # --- Content Slides (Alternating Two-Column Visual + Highlight Box layouts) ---
    for idx, item in enumerate(content_slides, 1):
        sl = prs.slides.add_slide(blank)
        sbg = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
        sbg.fill.solid()
        sbg.fill.fore_color.rgb = _ppt_rgb(profile.white)
        sbg.line.fill.background()

        top_band = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.14))
        top_band.fill.solid()
        top_band.fill.fore_color.rgb = _ppt_rgb(profile.primary)
        top_band.line.fill.background()

        h_box = sl.shapes.add_textbox(Inches(0.65), Inches(0.45), Inches(11.9), Inches(0.95))
        htf = h_box.text_frame
        htf.word_wrap = True
        hp = htf.paragraphs[0]
        hp.text = _trim_slide_bullet(item.get('title', f'Tema {idx}'), 70)
        hp.font.name = 'Segoe UI'
        hp.font.size = PptxPt(24)
        hp.font.bold = True
        hp.font.color.rgb = _ppt_rgb(profile.primary_dark)

        bullets = [
            _trim_slide_bullet(b, profile.bullet_max_chars)
            for b in (item.get('bullets') or [])[:profile.max_slide_bullets]
            if str(b).strip()
        ] or ['Validar pontos técnicos principais com a equipe responsável.']

        takeaway = _trim_slide_bullet(item.get('takeaway') or item.get('highlight') or '', 155)
        has_side_panel = bool(takeaway or item.get('kpi_value'))

        body_w = Inches(7.65) if has_side_panel else Inches(11.9)
        body_box = sl.shapes.add_textbox(Inches(0.65), Inches(1.55), body_w, Inches(5.15))
        btf = body_box.text_frame
        btf.word_wrap = True
        for bi, btxt in enumerate(bullets):
            p = btf.paragraphs[0] if bi == 0 else btf.add_paragraph()
            p.space_after = PptxPt(14)
            p.text = f'▸  {btxt}'
            p.font.name = 'Segoe UI'
            p.font.size = PptxPt(profile.slide_body_pt)
            p.font.color.rgb = _ppt_rgb(profile.text_main)

        if has_side_panel:
            panel = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.65), Inches(1.6), Inches(4.05), Inches(4.85))
            panel.fill.solid()
            panel.fill.fore_color.rgb = _ppt_rgb(profile.bg_callout)
            panel.line.color.rgb = _ppt_rgb(profile.accent)
            ptf = panel.text_frame
            ptf.word_wrap = True
            ptf.margin_left = Inches(0.28)
            ptf.margin_right = Inches(0.28)
            ptf.margin_top = Inches(0.32)
            p_head = ptf.paragraphs[0]
            p_head.alignment = PP_ALIGN.LEFT
            p_head.text = 'PONTO-CHAVE'
            p_head.font.name = 'Segoe UI'
            p_head.font.size = PptxPt(11)
            p_head.font.bold = True
            p_head.font.color.rgb = _ppt_rgb(profile.accent)
            if item.get('kpi_value'):
                pk = ptf.add_paragraph()
                pk.alignment = PP_ALIGN.LEFT
                pk.space_before = PptxPt(14)
                pk.text = str(item['kpi_value'])
                pk.font.name = 'Segoe UI'
                pk.font.size = PptxPt(32)
                pk.font.bold = True
                pk.font.color.rgb = _ppt_rgb(profile.primary_dark)
            if takeaway:
                pt = ptf.add_paragraph()
                pt.alignment = PP_ALIGN.LEFT
                pt.space_before = PptxPt(12)
                pt.text = takeaway
                pt.font.name = 'Segoe UI'
                pt.font.size = PptxPt(14.5)
                pt.font.color.rgb = _ppt_rgb(profile.text_main)

        _add_slide_footer(sl, profile, company_name, current_num, total_slides)
        sl.notes_slide.notes_text_frame.text = str(item.get('notes') or f'Aprofunde os pontos de {item.get("title", "")} com exemplos reais da unidade.')
        current_num += 1

    # --- Final Slide: Closing & Next Actions ---
    sf = prs.slides.add_slide(blank)
    fbg = sf.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    fbg.fill.solid()
    fbg.fill.fore_color.rgb = _ppt_rgb(profile.primary_dark)
    fbg.line.fill.background()

    ftb = sf.shapes.add_textbox(Inches(0.95), Inches(2.2), Inches(11.3), Inches(2.6))
    ftf = ftb.text_frame
    ftf.word_wrap = True
    fp1 = ftf.paragraphs[0]
    fp1.text = 'Próximos Passos e Validação'
    fp1.font.name = 'Segoe UI'
    fp1.font.size = PptxPt(32)
    fp1.font.bold = True
    fp1.font.color.rgb = _ppt_rgb(profile.white)

    fp2 = ftf.add_paragraph()
    fp2.space_before = PptxPt(16)
    fp2.text = f'Validar registros, responsabilidades e evidências junto à equipe da {company_name}.'
    fp2.font.name = 'Segoe UI'
    fp2.font.size = PptxPt(17)
    fp2.font.color.rgb = _ppt_rgb(profile.on_dark_soft)

    sf.notes_slide.notes_text_frame.text = 'Encerramento: confirmar lista de presença, responsáveis e prazos combinados.'

    out = BytesIO()
    prs.save(out)
    return out.getvalue(), profile


def render_pptx_preview_html(pptx_bytes: bytes) -> list[str]:
    """Project each 16:9 slide of a PPTX into faithful standalone HTML for visual QA rendering."""
    prs = Presentation(BytesIO(pptx_bytes))
    sw_in = prs.slide_width / 914400.0
    sh_in = prs.slide_height / 914400.0
    scale = 96.0  # 1280 x 720 px at 13.333 x 7.5 in
    w_px = int(round(sw_in * scale))
    h_px = int(round(sh_in * scale))

    pages: list[str] = []
    for slide in prs.slides:
        parts: list[str] = []
        for shape in slide.shapes:
            left = shape.left / 914400.0 * scale
            top = shape.top / 914400.0 * scale
            width = shape.width / 914400.0 * scale
            height = shape.height / 914400.0 * scale
            bg_css = 'transparent'
            try:
                if shape.fill and shape.fill.type == 1 and shape.fill.fore_color and shape.fill.fore_color.rgb:
                    bg_css = f'#{shape.fill.fore_color.rgb}'
            except Exception:
                pass
            border_css = 'none'
            try:
                if shape.line and shape.line.fill and shape.line.fill.type == 1 and shape.line.color and shape.line.color.rgb:
                    border_css = f'1.5px solid #{shape.line.color.rgb}'
            except Exception:
                pass
            radius_css = '0'
            try:
                if shape.auto_shape_type == MSO_SHAPE.ROUNDED_RECTANGLE:
                    radius_css = '10px'
            except Exception:
                pass
            text_html = ''
            if shape.has_text_frame:
                tf = shape.text_frame
                pad_l = (tf.margin_left or 0) / 914400.0 * scale
                pad_r = (tf.margin_right or 0) / 914400.0 * scale
                pad_t = (tf.margin_top or 0) / 914400.0 * scale
                p_bits = []
                for p in tf.paragraphs:
                    txt = (p.text or '').strip()
                    if not txt:
                        continue
                    fsize = (p.font.size.pt * 1.333) if p.font.size else 16
                    fweight = '700' if p.font.bold else '400'
                    fcolor = f'#{p.font.color.rgb}' if (p.font.color and p.font.color.type == 1 and p.font.color.rgb) else '#1F2933'
                    align = 'right' if p.alignment == PP_ALIGN.RIGHT else ('center' if p.alignment == PP_ALIGN.CENTER else 'left')
                    sb = (p.space_before.pt * 1.2) if p.space_before else 0
                    sa = (p.space_after.pt * 1.2) if p.space_after else 4
                    p_bits.append(
                        f'<div style="font-size:{fsize:.1f}px;font-weight:{fweight};color:{fcolor};'
                        f'text-align:{align};margin-top:{sb:.1f}px;margin-bottom:{sa:.1f}px;line-height:1.28;">'
                        f'{html_escape(txt)}</div>'
                    )
                text_html = f'<div style="padding:{pad_t:.1f}px {pad_r:.1f}px 4px {pad_l:.1f}px;">{"".join(p_bits)}</div>'
            parts.append(
                f'<div style="position:absolute;left:{left:.1f}px;top:{top:.1f}px;width:{width:.1f}px;height:{height:.1f}px;'
                f'background:{bg_css};border:{border_css};border-radius:{radius_css};box-sizing:border-box;overflow:hidden;">'
                f'{text_html}</div>'
            )
        html = (
            f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
            f'<style>body{{margin:0;padding:0;background:#fff;font-family:"Segoe UI",Arial,sans-serif;}}</style></head>'
            f'<body><div style="position:relative;width:{w_px}px;height:{h_px}px;overflow:hidden;background:#fff;">'
            f'{"".join(parts)}</div></body></html>'
        )
        pages.append(html)
    return pages


# ---------------------------------------------------------------------------
# 4. Operational Fillable / Printable Form (PDF & DOCX)
# ---------------------------------------------------------------------------

def render_editorial_form_pdf(
    *,
    company: Any,
    title: str,
    doc_code: str = 'FQ-SGI-001',
    revision: str = '01',
    fields: list[str],
    checklist_items: list[str],
    instructions: str = '',
    brand_hex: str | None = None,
) -> tuple[bytes, EditorialProfile]:
    """Generate a crisp, printable operational inspection/record form with checkboxes and sign-off block."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    profile = resolve_editorial_profile(company, purpose='formulario_operacional', audience='operacional', brand_hex=brand_hex)
    st = _editorial_pdf_styles(profile)
    story: list[Any] = []

    hdr = Table(
        [[
            Paragraph(xml_escape(company_name.upper()), st['TableHeader']),
            Paragraph(xml_escape(title), st['TableHeader']),
            Paragraph(xml_escape(f'{doc_code} • Rev. {revision}'), st['TableHeader']),
        ]],
        colWidths=[135, 254, 110],
    )
    hdr.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), rl_colors.HexColor(f'#{profile.primary_dark}')),
        ('LINEBELOW', (0, 0), (-1, -1), 2.5, rl_colors.HexColor(f'#{profile.accent}')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 9),
        ('RIGHTPADDING', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 10))

    if instructions:
        story.append(_pdf_callout_box(profile, st, 'Instruções de Preenchimento', instructions, kind='info'))

    # Two-column fillable header fields
    field_rows = []
    clean_fields = list(fields or ['Data', 'Unidade / Setor', 'Responsável', 'Turno / Lote'])
    for i in range(0, len(clean_fields), 2):
        left_f = clean_fields[i]
        right_f = clean_fields[i + 1] if i + 1 < len(clean_fields) else ''
        field_rows.append([f'{left_f}: __________________________', f'{right_f}: __________________________' if right_f else ''])
    story.append(_pdf_styled_table(profile, st, ['Identificação do Registro', 'Complemento'], field_rows, col_ratios=[0.5, 0.5]))
    story.append(Spacer(1, 12))

    # Inspection checklist grid
    chk_rows = []
    for idx, item in enumerate(checklist_items or ['Verificar conformidade operacional do posto'], 1):
        chk_rows.append([f'{idx:02d}', str(item), '[  ] C    [  ] NC    [  ] N/A', ''])
    story.append(Paragraph('Itens de Verificação e Evidência', st['H2']))
    story.append(_pdf_styled_table(
        profile, st,
        ['#', 'Critério / Item a Verificar', 'Situação', 'Observações / Valor Medido'],
        chk_rows,
        col_ratios=[0.07, 0.43, 0.24, 0.26],
    ))
    story.append(Spacer(1, 16))

    # Sign-off table
    sig_rows = [
        ['Responsável pela Execução', 'Nome / Assinatura: ___________________________', 'Data: ___/___/_____'],
        ['Validação Técnica / Qualidade', 'Nome / Assinatura: ___________________________', 'Data: ___/___/_____'],
    ]
    story.append(KeepTogether([
        Paragraph('Aprovação e Encerramento', st['H2']),
        _pdf_styled_table(profile, st, ['Papel', 'Identificação e Assinatura', 'Data'], sig_rows, col_ratios=[0.28, 0.52, 0.20]),
    ]))

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=44, bottomMargin=46, title=title)
    canvas_cls = _make_numbered_canvas(profile, company_name, doc_code, revision, skip_first_page=False, footer_note=f'Formulário controlado • {doc_code}')
    doc.build(story, canvasmaker=canvas_cls)
    return buf.getvalue(), profile


# ---------------------------------------------------------------------------
# 5. Responsive Standalone HTML + SVG Executive Dashboard
# ---------------------------------------------------------------------------

def render_adaptive_dashboard_html(
    *,
    company: Any,
    title: str,
    period_label: str = '',
    kpis: list[dict[str, Any]],
    series: list[dict[str, Any]],
    alerts: list[str] | None = None,
    brand_hex: str | None = None,
) -> tuple[str, EditorialProfile]:
    """Generate a self-contained, accessible, print-ready executive dashboard with inline SVG charts."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    profile = resolve_editorial_profile(company, purpose='dashboard_indicadores', audience='diretoria', brand_hex=brand_hex)

    # Build inline SVG chart for first numeric series
    chart_svg = ''
    if series:
        pts = list(series[0].get('points') or [])
        s_name = str(series[0].get('name') or 'Tendência Principal')
        target_val = series[0].get('target')
        if pts:
            w, h = 760, 250
            pad_l, pad_r, pad_t, pad_b = 58, 28, 36, 42
            vals = [float(p.get('value', 0)) for p in pts]
            vmax = max(vals + ([float(target_val)] if target_val is not None else [])) * 1.15 or 100.0
            vmin = min(0.0, min(vals))
            span = max(1e-6, vmax - vmin)
            pw = w - pad_l - pad_r
            ph = h - pad_t - pad_b
            bar_w = min(56, max(20, (pw / max(1, len(pts))) * 0.56))
            svg_items = [
                f'<rect x="0" y="0" width="{w}" height="{h}" rx="10" fill="#{profile.bg_surface}" stroke="#{profile.border}"/>',
                f'<text x="20" y="24" font-size="13" font-weight="700" fill="#{profile.primary_dark}">{html_escape(s_name)}</text>',
            ]
            for g in range(5):
                gy = pad_t + ph * (g / 4.0)
                gv = vmax - span * (g / 4.0)
                svg_items.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#{profile.border}" stroke-dasharray="3,3"/>')
                svg_items.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" font-size="10" text-anchor="end" fill="#{profile.text_muted}">{gv:.1f}</text>')
            if target_val is not None:
                ty = pad_t + ph * (1 - (float(target_val) - vmin) / span)
                svg_items.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{w - pad_r}" y2="{ty:.1f}" stroke="#{profile.accent}" stroke-width="2" stroke-dasharray="6,4"/>')
                svg_items.append(f'<text x="{w - pad_r}" y="24" font-size="11" font-weight="700" text-anchor="end" fill="#{profile.accent}">— — Linha de Meta: {target_val}</text>')
            for idx, pt in enumerate(pts):
                v = float(pt.get('value', 0))
                cx = pad_l + (idx + 0.5) * (pw / len(pts))
                bh = max(2.0, ((v - vmin) / span) * ph)
                by = pad_t + ph - bh
                is_below = target_val is not None and v < float(target_val)
                fill = profile.danger if is_below else profile.primary
                svg_items.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="#{fill}"/>')
                svg_items.append(f'<text x="{cx:.1f}" y="{by - 6:.1f}" font-size="10.5" font-weight="700" text-anchor="middle" fill="#{profile.text_main}">{v:g}</text>')
                svg_items.append(f'<text x="{cx:.1f}" y="{h - 14}" font-size="10" text-anchor="middle" fill="#{profile.text_muted}">{html_escape(str(pt.get("label", ""))[:12])}</text>')
            chart_svg = f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{html_escape(s_name)}">{"".join(svg_items)}</svg>'

    kpi_cards = []
    for k in kpis[:4]:
        status = str(k.get('status') or 'ok')
        badge_bg = profile.danger_bg if status == 'alert' else (profile.bg_warning if status == 'warn' else profile.success_bg)
        badge_fg = profile.danger if status == 'alert' else (profile.warning_border if status == 'warn' else profile.success)
        badge_txt = str(k.get('status_label') or ('Atenção' if status != 'ok' else 'Na meta'))
        kpi_cards.append(
            f'<div class="kpi">'
            f'<div class="kpi-lbl">{html_escape(str(k.get("label", "")))}</div>'
            f'<div class="kpi-val">{html_escape(str(k.get("value", "-")))}</div>'
            f'<span class="pill" style="background:#{badge_bg};color:#{badge_fg};">{html_escape(badge_txt)}</span>'
            f'</div>'
        )

    alert_html = ''
    if alerts:
        li = ''.join(f'<li>{html_escape(str(a))}</li>' for a in alerts)
        alert_html = f'<section class="card alert"><h2>Pontos de Atenção</h2><ul>{li}</ul></section>'

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html_escape(title)} — {html_escape(company_name)}</title>
<style>
  :root {{
    --primary: #{profile.primary};
    --primary-dark: #{profile.primary_dark};
    --accent: #{profile.accent};
    --text: #{profile.text_main};
    --muted: #{profile.text_muted};
    --bg: #{profile.bg_surface};
    --border: #{profile.border};
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; color: var(--text); background: var(--bg); line-height: 1.45; }}
  .wrap {{ max-width: 1060px; margin: 0 auto; padding: 28px 24px 40px; }}
  header {{ background: var(--primary-dark); color: #fff; padding: 24px 28px; border-radius: 14px; border-bottom: 4px solid var(--accent); margin-bottom: 20px; }}
  header h1 {{ margin: 0 0 6px; font-size: 24px; line-height: 1.25; }}
  header p {{ margin: 0; color: #{profile.on_dark_soft}; font-size: 13.5px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: #fff; border: 1px solid var(--border); border-top: 3px solid var(--accent); border-radius: 12px; padding: 16px 18px; }}
  .kpi-lbl {{ font-size: 12.5px; color: var(--muted); margin-bottom: 6px; }}
  .kpi-val {{ font-size: 26px; font-weight: 700; color: var(--primary-dark); margin-bottom: 8px; }}
  .pill {{ display: inline-block; font-size: 11.5px; font-weight: 700; padding: 3px 9px; border-radius: 999px; }}
  .card {{ background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 20px 22px; margin-bottom: 18px; }}
  .card h2 {{ margin: 0 0 12px; font-size: 16.5px; color: var(--primary); }}
  .alert {{ background: #{profile.bg_warning}; border-color: #{profile.warning_border}; }}
  ul {{ margin: 0; padding-left: 18px; }}
  li {{ margin-bottom: 6px; }}
  footer {{ text-align: center; font-size: 12px; color: var(--muted); margin-top: 20px; }}
  @media print {{ body {{ background: #fff; }} .wrap {{ padding: 0; }} }}
</style>
</head>
<body>
<main class="wrap">
  <header>
    <h1>{html_escape(title)}</h1>
    <p>{html_escape(company_name)}{('  ·  ' + html_escape(period_label)) if period_label else ''}  ·  Identidade: {html_escape(profile.palette_name)}</p>
  </header>
  <section class="kpis" aria-label="Indicadores principais">{''.join(kpi_cards)}</section>
  <section class="card" aria-label="Gráfico de evolução"><h2>Evolução e Tendência</h2>{chart_svg}</section>
  {alert_html}
  <footer>Portal SGI · Painel offline acessível (WCAG 2.2 AA) · Gerado em {datetime.now().strftime('%d/%m/%Y')}</footer>
</main>
</body>
</html>"""
    return html, profile


# ---------------------------------------------------------------------------
# 6. Geometric Process / SIPOC / BPMN Flow Diagram (SVG)
# ---------------------------------------------------------------------------

def render_process_diagram_svg(
    *,
    company: Any,
    process_title: str,
    steps: list[dict[str, str]],
    brand_hex: str | None = None,
) -> tuple[str, EditorialProfile]:
    """Render a crisp, zero-clipping geometric process flow SVG diagram using adaptive colors."""
    company_name = company.get('name', 'Organização') if isinstance(company, dict) else getattr(company, 'name', 'Organização')
    profile = resolve_editorial_profile(company, purpose='diagrama_processo', audience='operacional', brand_hex=brand_hex)

    clean_steps = list(steps or [{'name': 'Entrada', 'owner': 'Operação'}, {'name': 'Execução', 'owner': 'Qualidade'}, {'name': 'Liberação', 'owner': 'Garantia'}])[:6]
    box_w, box_h, gap = 172, 92, 34
    margin_x = 46
    total_w = max(820, margin_x * 2 + len(clean_steps) * box_w + (len(clean_steps) - 1) * gap)
    total_h = 260
    y_box = 104

    elems = [
        f'<defs><marker id="arrow" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">'
        f'<polygon points="0 0, 10 3.5, 0 7" fill="#{profile.primary}"/></marker></defs>',
        f'<rect x="0" y="0" width="{total_w}" height="{total_h}" rx="12" fill="#{profile.bg_surface}" stroke="#{profile.border}"/>',
        f'<rect x="0" y="0" width="{total_w}" height="52" rx="12" fill="#{profile.primary_dark}"/>',
        f'<rect x="0" y="40" width="{total_w}" height="12" fill="#{profile.primary_dark}"/>',
        f'<text x="24" y="32" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="700" fill="#FFFFFF">{html_escape(process_title[:70])} — {html_escape(company_name[:35])}</text>',
    ]

    for idx, st_item in enumerate(clean_steps):
        x = margin_x + idx * (box_w + gap)
        name = str(st_item.get('name') or f'Etapa {idx + 1}')
        owner = str(st_item.get('owner') or 'Responsável')[:22]
        wrapped = textwrap.wrap(name, width=20)[:3]
        elems.append(f'<rect x="{x}" y="{y_box}" width="{box_w}" height="{box_h}" rx="10" fill="#FFFFFF" stroke="#{profile.primary}" stroke-width="1.6"/>')
        elems.append(f'<rect x="{x}" y="{y_box}" width="{box_w}" height="24" rx="10" fill="#{profile.accent}"/>')
        elems.append(f'<rect x="{x}" y="{y_box + 14}" width="{box_w}" height="10" fill="#{profile.accent}"/>')
        elems.append(f'<text x="{x + 10}" y="{y_box + 16}" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#FFFFFF">ETAPA {idx + 1:02d} · {html_escape(owner)}</text>')
        for li, ln in enumerate(wrapped):
            elems.append(f'<text x="{x + box_w / 2:.1f}" y="{y_box + 46 + li * 16}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600" fill="#{profile.text_main}">{html_escape(ln)}</text>')
        if idx < len(clean_steps) - 1:
            x1 = x + box_w
            x2 = x + box_w + gap - 4
            ym = y_box + box_h / 2
            elems.append(f'<line x1="{x1}" y1="{ym:.1f}" x2="{x2}" y2="{ym:.1f}" stroke="#{profile.primary}" stroke-width="2" marker-end="url(#arrow)"/>')

    elems.append(f'<text x="24" y="{total_h - 14}" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#{profile.text_muted}">Portal SGI · Fluxo operacional padronizado · Identidade: {html_escape(profile.palette_name)}</text>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" width="{total_w}" height="{total_h}">{"".join(elems)}</svg>'
    return svg, profile
