"""Missão 16B — Estúdio visual, apresentações, infográficos e diagramas.

Valida produção de apresentações PowerPoint editáveis, infográficos PNG,
gráficos e diagramas SVG (não apenas slides de texto ou imagens chapadas),
compartilhados com o estúdio editorial (16A).
"""

from __future__ import annotations

from io import BytesIO

import pytest

from sgi.course_visuals import (
    render_course_flyer_png,
    render_learning_graph_png,
    render_slide_frame_png,
    render_workload_chart_png,
)
from sgi.course_pedagogy import resolve_course_branding
from sgi.editorial_design import render_process_diagram_svg, render_editorial_slides_pptx


_PALETTE = resolve_course_branding(
    {'name': 'Acme Indústria Ltda', 'sector': 'indústria', 'description': 'manufatura de peças'},
    'operacional',
)


# ---------------------------------------------------------------------------
# Infográficos PNG
# ---------------------------------------------------------------------------

def test_render_learning_graph_png():
    graph = {
        'prerequisites': ['NR-10', 'Leitura de desenho técnico'],
        'modules': [
            {'order': 1, 'title': 'Elétrica de Baixa Tensão', 'minutes': 240, 'bloom_level': 'Aplicar'},
            {'order': 2, 'title': 'NR-10 e NR-12', 'minutes': 240, 'bloom_level': 'Analisar'},
        ],
        'practices': ['Lockout/tagout', 'Uso de EPI'],
        'objectives': ['Operar com segurança', 'Identificar riscos elétricos'],
    }
    png = render_learning_graph_png(
        graph, 'Segurança Elétrica NR-10', 'Acme Indústria Ltda', _PALETTE,
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    assert len(png) > 2000


def test_render_workload_chart_png():
    course_data = {
        'title': 'Curso de Segurança',
        'duration_hours': 8.0,
        'modules': [
            {'title': 'M1', 'content': 'Conteúdo teórico da unidade 1 com prática supervisionada.'},
            {'title': 'M2', 'content': 'Estudo de caso aplicado.'},
            {'title': 'M3', 'content': 'Síntese e verificação de aprendizagem.'},
        ],
    }
    png = render_workload_chart_png(
        course_data, 'Acme Indústria Ltda', _PALETTE,
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


def test_render_course_flyer_png():
    course_data = {
        'title': 'Treinamento NR-10 — Segurança Elétrica',
        'duration_hours': 8.0,
        'modules': [
            {'title': 'Normas regulamentadoras'},
            {'title': 'EPI e bloqueio'},
            {'title': 'Primeiros socorros'},
        ],
    }
    png = render_course_flyer_png(
        course_data, 'Acme Indústria Ltda', _PALETTE,
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


def test_render_slide_frame_png():
    png = render_slide_frame_png(
        'SEGURANÇA ELÉTRICA',
        'Módulo 1 — Baixa Tensão',
        ['Conceitos fundamentais', 'Riscos de arco elétrico'],
        'Acme Indústria Ltda • Revisão do instrutor obrigatória',
        _PALETTE,
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


def test_render_slide_frame_png_cover():
    png = render_slide_frame_png(
        'TREINAMENTO NR-10',
        'Segurança em Instalações Elétricas',
        [],
        'Acme Indústria Ltda',
        _PALETTE,
        is_cover=True,
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


# ---------------------------------------------------------------------------
# Diagramas SVG
# ---------------------------------------------------------------------------

def test_render_process_diagram_svg():
    svg, profile = render_process_diagram_svg(
        company={'name': 'Acme Indústria Ltda'},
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
# Apresentação PPTX editável (não imagem chapada) com múltiplos layouts
# ---------------------------------------------------------------------------

def test_render_editorial_pptx_multi_layout():
    pptx_bytes, profile = render_editorial_slides_pptx(
        company={'name': 'Acme Indústria Ltda'},
        title='Treinamento NR-10',
        subtitle='Segurança em Instalações e Serviços em Eletricidade',
        slides_data=[
            {
                'title': 'Objetivos',
                'bullets': ['Conhecer a NR-10', 'Identificar riscos elétricos', 'Aplicar bloqueio/tagout'],
                'takeaway': 'Segurança primeiro.',
            },
            {
                'title': 'Prática',
                'bullets': ['Uso correto de EPI', 'Procedimento de desenergização'],
                'kpi_value': '100%',
                'notes': 'Validar com o instrutor antes da aplicação.',
            },
        ],
    )
    assert pptx_bytes.startswith(b'PK')
    from pptx import Presentation
    prs = Presentation(BytesIO(pptx_bytes))
    assert len(prs.slides) >= 3  # cover + agenda (2 slides) + 2 content + closing
    # Cada slide deve conter formas de texto (não imagem chapada)
    text_shapes = 0
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                text_shapes += 1
    assert text_shapes >= 4
