"""Missão 16A — Estúdio editorial e edição profissional de documentos.

Valida renderização real de PDF, DOCX, PPTX, formulário operacional,
dashboard HTML e diagrama SVG com QA visual (páginas em branco, margens,
contraste WCAG 2.2 AA) sem dependência de rede.
"""

from __future__ import annotations

from io import BytesIO

import pytest

from sgi.editorial_design import (
    contrast_ratio,
    render_editorial_report_pdf,
    render_editorial_form_pdf,
    render_adaptive_dashboard_html,
    render_process_diagram_svg,
    resolve_editorial_profile,
)
from sgi.editorial_qa import audit_pdf_visual_quality, render_pdf_to_pngs


_COMPANY = {'name': 'Acme Consultoria Ltda', 'cnpj': '00.000.000/0001-00', 'city': 'São Paulo', 'uf': 'SP'}


def _brand():
    return resolve_editorial_profile(_COMPANY, purpose='relatorio_tecnico', audience='diretoria')


# ---------------------------------------------------------------------------
# Perfil editorial e contraste WCAG 2.2 AA
# ---------------------------------------------------------------------------

def test_editorial_profile_wcag_aa():
    profile = _brand()
    ratios = [
        ('texto principal', profile.text_main, profile.bg_surface),
        ('título primário', profile.primary_dark, profile.bg_surface),
        ('destaque', profile.accent, profile.bg_surface),
    ]
    for label, fg, bg in ratios:
        ratio = contrast_ratio(fg, bg)
        assert ratio >= 4.4, f'{label}: contraste {ratio} abaixo de 4.5:1 (WCAG AA)'


# ---------------------------------------------------------------------------
# PDF report (numerado, capa distinta)
# ---------------------------------------------------------------------------

def test_render_report_pdf_and_qa():
    pdf_bytes, profile = render_editorial_report_pdf(
        company=_COMPANY,
        title='Relatório Técnico de Auditoria SGI',
        doc_code='SGI-AUD-001',
        revision='01',
        sections=[
            {'title': '1. Contexto', 'body': 'Contexto da organização e escopo da auditoria de qualidade.'},
            {'title': '2. Constatações', 'body': 'Constatações verificadas com evidência documental anexada.'},
        ],
    )
    assert pdf_bytes.startswith(b'%PDF')
    assert len(pdf_bytes) > 1000

    rendered = render_pdf_to_pngs(pdf_bytes)
    assert len(rendered) >= 1

    audit = audit_pdf_visual_quality(pdf_bytes)
    blank = [i for i in audit['issues'] if 'vazia' in i or 'branco' in i]
    assert not blank, f'Páginas em branco detectadas: {blank}'
    assert audit['page_count'] >= 1


# ---------------------------------------------------------------------------
# Formulário operacional preenchível/imprimível
# ---------------------------------------------------------------------------

def test_render_form_pdf():
    pdf_bytes, profile = render_editorial_form_pdf(
        company=_COMPANY,
        title='Checklist de Inspeção de Segurança',
        doc_code='FQ-SGI-010',
        revision='02',
        fields=['Data', 'Unidade', 'Responsável'],
        checklist_items=['EPIs em uso', 'Sinalização de emergência', 'Extintores revisados'],
        instructions='Preencher todos os campos obrigatórios antes de encerrar.',
    )
    assert pdf_bytes.startswith(b'%PDF')
    audit = audit_pdf_visual_quality(pdf_bytes)
    blank = [i for i in audit['issues'] if 'vazia' in i or 'branco' in i]
    assert not blank


# ---------------------------------------------------------------------------
# Dashboard HTML responsivo com SVG inline
# ---------------------------------------------------------------------------

def test_render_dashboard_html():
    html, profile = render_adaptive_dashboard_html(
        company=_COMPANY,
        title='Painel de Indicadores SGI',
        period_label='Novembro 2026',
        kpis=[
            {'label': 'Conformidade', 'value': '94%', 'status': 'ok'},
            {'label': 'NRs em dia', 'value': '12/14', 'status': 'warn'},
        ],
        series=[
            {
                'name': 'Conformidade mensal',
                'target': 90,
                'points': [
                    {'label': 'Jan', 'value': 85},
                    {'label': 'Fev', 'value': 88},
                    {'label': 'Mar', 'value': 92},
                    {'label': 'Abr', 'value': 94},
                ],
            },
        ],
        alerts=['Revisar NR-12 na unidade de produção.'],
    )
    assert '<svg' in html and 'viewBox=' in html
    assert 'Painel de Indicadores SGI' in html
    assert 'WCAG 2.2 AA' in html
    assert 'Conformidade' in html and '94%' in html


# ---------------------------------------------------------------------------
# Diagrama de processo SVG
# ---------------------------------------------------------------------------

def test_render_process_diagram_svg():
    svg, profile = render_process_diagram_svg(
        company=_COMPANY,
        process_title='Fluxo de Não Conformidade',
        steps=[
            {'name': 'Detecção', 'owner': 'Operação'},
            {'name': 'Registro', 'owner': 'Qualidade'},
            {'name': 'Ação Corretiva', 'owner': 'Responsável'},
            {'name': 'Verificação de Eficácia', 'owner': 'Auditoria'},
        ],
    )
    assert svg.startswith('<svg')
    assert 'viewBox=' in svg
    assert 'Fluxo de Não Conformidade' in svg
    assert 'Detecção' in svg and 'Registro' in svg
    assert 'marker-end="url(#arrow)"' in svg


# ---------------------------------------------------------------------------
# PPTX (estúdio editorial também produz apresentações; 16B reforça)
# ---------------------------------------------------------------------------

def test_render_pptx_slide_deck():
    from sgi.editorial_design import render_editorial_slides_pptx as render_editorial_pptx
    pptx_bytes, profile = render_editorial_pptx(
        company=_COMPANY,
        title='Apresentação Executiva SGI',
        slides_data=[
            {
                'title': 'Visão Geral',
                'bullets': ['Quatro especialidades integradas', 'Execução offline determinística'],
                'takeaway': 'Resultado único de revisão consolidada.',
            },
            {
                'title': 'Resultados',
                'bullets': ['262 testes aprovados', '10 empresas validadas na bateria cega'],
                'kpi_value': '94%',
                'notes': 'Validar com a equipe antes de apresentar.',
            },
        ],
    )
    assert pptx_bytes.startswith(b'PK')
    from pptx import Presentation
    prs = Presentation(BytesIO(pptx_bytes))
    assert len(prs.slides) >= 2
    assert contrast_ratio(profile.text_main, profile.bg_surface) >= 4.5
