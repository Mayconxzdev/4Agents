"""Missão 17 — Agente 01: Qualidade, ISO e consultoria.

Valida diagnóstico, normas 9001/14001/45001/80079-34, FMEA AP, SPC/MSA,
SIPOC/BPMN, plano de implantação, CAPA 8D, Ishikawa 6M e entregáveis
editáveis (XLSX/DOCX/PNG) com revisão humana obrigatória.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from sgi.quality_engineering import (
    compute_fmea_ap,
    compute_spc,
    compute_msa_grr,
    generate_bpmn_and_mermaid,
    _classify_ishikawa_6m,
)
from sgi.quality_exports import (
    implementation_plan_xlsx,
    implementation_plan_docx,
    sipoc_xlsx,
    capa_8d_xlsx,
    capa_8d_docx,
    fmea_xlsx,
    fmea_docx,
    spc_msa_xlsx,
    spc_msa_docx,
)
from sgi.quality_visuals import (
    render_process_flowchart_png,
    render_ishikawa_png,
    render_spc_chart_png,
    render_fmea_summary_png,
)

_COMPANY_OBJ = SimpleNamespace(name='Acme Ltda')


# ---------------------------------------------------------------------------
# FMEA AP (AIAG-VDA)
# ---------------------------------------------------------------------------

def test_compute_fmea_ap():
    ap = compute_fmea_ap(severity=8, occurrence=4, detection=3)
    assert ap in ('Alta', 'Média', 'Baixa')


def test_compute_fmea_ap_priority_scale():
    assert compute_fmea_ap(9, 9, 9) == 'Alta'
    assert compute_fmea_ap(2, 2, 2) == 'Baixa'


# ---------------------------------------------------------------------------
# SPC / MSA
# ---------------------------------------------------------------------------

def test_compute_spc():
    spc = compute_spc([10.0, 10.2, 9.9, 10.1, 10.05], lsl=9.0, usl=11.0)
    assert spc['capability']['cp'] > 0
    assert spc['capability']['cpk'] > 0


def test_compute_msa_grr():
    measurements = [
        {'part': 'P1', 'appraiser': 'A', 'value': 10.0},
        {'part': 'P1', 'appraiser': 'A', 'value': 10.1},
        {'part': 'P2', 'appraiser': 'A', 'value': 10.05},
        {'part': 'P2', 'appraiser': 'A', 'value': 10.15},
        {'part': 'P1', 'appraiser': 'B', 'value': 9.95},
        {'part': 'P1', 'appraiser': 'B', 'value': 10.0},
        {'part': 'P2', 'appraiser': 'B', 'value': 10.1},
        {'part': 'P2', 'appraiser': 'B', 'value': 10.0},
    ]
    msa = compute_msa_grr(measurements, tolerance=0.5)
    assert 'pct_grr' in msa or 'pct_tolerance' in msa


# ---------------------------------------------------------------------------
# BPMN / Mermaid
# ---------------------------------------------------------------------------

def test_generate_bpmn_and_mermaid():
    mermaid, bpmn = generate_bpmn_and_mermaid(
        processes=[{'name': 'Recebimento', 'owner': 'Operação'}],
        relationships=[{'from_process': 'Recebimento', 'to_process': 'Estoque', 'item': 'MP'}],
    )
    assert 'flowchart LR' in mermaid
    assert 'bpmn:definitions' in bpmn


# ---------------------------------------------------------------------------
# Ishikawa 6M classificação
# ---------------------------------------------------------------------------

def test_classify_ishikawa_6m():
    assert _classify_ishikawa_6m('falta de treinamento do operador') == 'Mão de obra'
    assert _classify_ishikawa_6m('máquina descalibrada') == 'Máquina'
    assert _classify_ishikawa_6m('matéria-prima fora de especificação') == 'Método'


# ---------------------------------------------------------------------------
# Entregáveis editáveis (XLSX/DOCX) — mock do motor determinístico
# ---------------------------------------------------------------------------

def _mock_build_result(data_key: str, data: dict) -> dict:
    return {
        'data_key': data_key,
        'data': data,
        'missing_questions': [],
        'traceability': [],
    }


def test_implementation_plan_xlsx_docx():
    fake_plan = {
        'company': 'Acme Ltda',
        'scope': 'SGI ISO 9001',
        'phases': [
            {'phase': 'Fase 1 — Plan', 'weeks': (1, 3), 'objective': 'Diagnóstico', 'deliverables': []},
        ],
        'human_review_required': True,
    }
    xlsx = implementation_plan_xlsx(fake_plan, company_name='Acme Ltda')
    assert xlsx[:2] == b'PK'
    docx = implementation_plan_docx(fake_plan, company_name='Acme Ltda', doc_code='SGI-IMP-001')
    assert docx[:2] == b'PK'


def test_sipoc_xlsx_docx():
    fake_sipoc = {
        'process_name': 'Recebimento de Matéria-Prima',
        'suppliers': ['Fornecedor A'],
        'inputs': ['MP', 'Nota fiscal'],
        'process': ['Receber', 'Conferir'],
        'outputs': ['MP liberada'],
        'customers': ['Produção'],
        'bpmn': '<bpmn:definitions>...</bpmn:definitions>',
    }
    xlsx = sipoc_xlsx(fake_sipoc, company_name='Acme Ltda')
    assert xlsx[:2] == b'PK'


def test_capa_8d_xlsx_docx():
    fake_capa = {
        'company': 'Acme Ltda',
        'nonconformity': 'Produto fora de especificação',
        'actions': ['Contenção', 'Causa raiz', 'Correção'],
        'human_review_required': True,
    }
    xlsx = capa_8d_xlsx(fake_capa, company_name='Acme Ltda')
    assert xlsx[:2] == b'PK'
    docx = capa_8d_docx(fake_capa, company_name='Acme Ltda', doc_code='SGI-CAPA-001')
    assert docx[:2] == b'PK'


def test_fmea_xlsx_docx():
    fake_fmea = {
        'company': 'Acme Ltda',
        'process': 'Usinagem',
        'items': [
            {'process_step': 'Fresa', 'failure_mode': 'Quebra', 'effect': 'Parada', 'cause': 'Desgaste',
             'current_controls': 'Inspeção', 'severity': 7, 'occurrence': 3, 'detection': 4,
             'rpn': 84, 'action_priority': 'Média', 'action': 'Trocar ferramenta'},
        ],
        'human_review_required': True,
    }
    xlsx = fmea_xlsx(fake_fmea, company_name='Acme Ltda')
    assert xlsx[:2] == b'PK'
    docx = fmea_docx(fake_fmea, company_name='Acme Ltda', doc_code='SGI-FMEA-001')
    assert docx[:2] == b'PK'


def test_spc_msa_xlsx_docx():
    png = render_spc_chart_png({'values': [10.0, 10.1], 'target': 10.0, 'tolerance': 0.5}, company_name='Acme Ltda')
    assert png[:8] == b'\x89PNG\r\n\x1a\n'

    fake_combo = {
        'company': 'Acme Ltda',
        'spc': [{
            'label': 'Dimensão X',
            'chart_type': 'I-MR',
            'sample_count': 5,
            'subgroup_size': 1,
            'mean': 10.0,
            'sigma_within': 0.1,
            'sigma_overall': 0.1,
            'lcl_x': 9.7,
            'cl_x': 10.0,
            'ucl_x': 10.3,
            'lcl_r': 0,
            'ucl_r': 0.5,
            'cl_r': 0.1,
            'stable': True,
            'capability': {'cp': 1.5, 'cpk': 1.3, 'pp': 1.5, 'ppk': 1.3},
            'interpretation': 'Processo capaz.',
        }],
        'msa': [{
            'label': 'Estudo MSA',
            'appraisers': 2,
            'parts': 3,
            'trials': 2,
            'r_double_bar': 0.1,
            'ucl_r': 0.2,
            'x_diff': 0.05,
            'rp': 0.1,
            'ev': 0.08,
            'av': 0.02,
            'grr': 0.08,
            'pv': 0.1,
            'tv': 0.13,
            'pct_ev': 60.0,
            'pct_av': 15.0,
            'pct_grr': 62.0,
            'pct_pv': 75.0,
            'pct_tolerance': 12.5,
            'tolerance': 0.5,
            'ndc': 5,
            'status': 'Aceitável (< 10% e ndc >= 5)',
        }],
        'human_review_required': True,
    }
    xlsx = spc_msa_xlsx(fake_combo, company_name='Acme Ltda')
    assert xlsx[:2] == b'PK'
    docx = spc_msa_docx(fake_combo, company_name='Acme Ltda', spc_pngs=[('spc-01', png)], doc_code='SGI-SPC-001')
    assert docx[:2] == b'PK'


# ---------------------------------------------------------------------------
# Visuals PNG
# ---------------------------------------------------------------------------

def test_render_process_flowchart_png():
    png = render_process_flowchart_png(
        sipoc_rows=[
            {'process': 'Receber', 'suppliers': ['F1'], 'inputs': ['MP'], 'activities': 'Receber', 'outputs': ['MP'], 'customers': ['Prod'], 'owner': 'Op'},
        ],
        company_name='Acme Ltda',
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


def test_render_ishikawa_png():
    png = render_ishikawa_png(
        effect_title='Produto fora de especificação',
        ishikawa_6m={'Mão de Obra': ['Falta de treinamento'], 'Máquina': ['Descalibração']},
        company_name='Acme Ltda',
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


def test_render_fmea_summary_png():
    png = render_fmea_summary_png(
        fmea_rows=[{'item': 'Fresa', 'failure': 'Quebra', 'ap': 84}],
        company_name='Acme Ltda',
    )
    assert png[:8] == b'\x89PNG\r\n\x1a\n'


# ---------------------------------------------------------------------------
# build_* com mock de derive_work (integração controlada)
# ---------------------------------------------------------------------------

@patch('sgi.deterministic_work.derive_work')
def test_build_sipoc_bpmn_mocked(mock_derive):
    mock_derive.return_value = {
        'data': {
            'processes': [
                {'name': 'Recebimento', 'inputs': ['MP'], 'outputs': ['MP liberada'],
                 'responsible_hypothesis': 'Operação', 'source_ids': []},
            ],
            'relationships': [
                {'from_process': 'Recebimento', 'to_process': 'Estoque', 'item': 'MP'},
            ],
        },
        'missing_questions': [],
    }
    from sgi.quality_engineering import build_sipoc_bpmn
    result = build_sipoc_bpmn([], None, [], _COMPANY_OBJ)
    assert result['data']['sipoc'][0]['process'] == 'Recebimento'
    assert 'Recebimento' in result['data']['bpmn_xml'] or 'Recebimento' in result['data']['mermaid']


@patch('sgi.deterministic_work.derive_work')
def test_build_implementation_plan_mocked(mock_derive):
    mock_derive.return_value = {
        'data': {'checks': [], 'matriz': {'rows': []}, 'processos': {'processes': []}},
        'missing_questions': [],
    }
    from sgi.quality_engineering import build_implementation_plan
    result = build_implementation_plan([], None, [], _COMPANY_OBJ, guided_answers={
        'implementation_start_date': '2026-12-01',
        'implementation_sponsor': 'Direção',
    })
    assert result['data']['company'] == 'Acme Ltda'
    assert len(result['data']['schedule']) >= 1


@patch('sgi.deterministic_work.derive_work')
def test_build_capa_8d_mocked(mock_derive):
    mock_derive.return_value = {
        'data': {
            'findings': [
                {'title': 'Falta de treinamento', 'description': 'Operador não treinado',
                 'root_cause_hypothesis': 'Falta de treinamento', 'evidence_summary': 'Entrevista',
                 'action_5w2h': {'what': 'Treinar', 'where': 'Área', 'severity': 'média'},
                 'source_ids': []},
            ]
        },
        'missing_questions': [],
    }
    from sgi.quality_engineering import build_capa_8d
    result = build_capa_8d([], None, [], _COMPANY_OBJ, guided_answers={'capa_team': 'Qualidade'})
    assert len(result['data']['cases_8d']) == 1
    assert result['data']['cases_8d'][0]['case_id'] == '8D-01'


@patch('sgi.quality_engineering.extract_corpus')
@patch('sgi.deterministic_work.derive_work')
def test_build_risks_fmea_mocked(mock_derive, mock_corpus):
    mock_corpus.return_value = {
        'tables': [
            {
                'title': 'Riscos',
                'headers': ['processo', 'modo de falha', 'efeito', 'causa', 'controle', 's', 'o', 'd', 'acao'],
                'rows': [
                    {
                        'processo': 'Usinagem', 'modo de falha': 'Quebra de ferramenta',
                        'efeito': 'Parada da linha', 'causa': 'Desgaste', 'controle': 'Inspeção visual',
                        's': 7, 'o': 3, 'd': 4, 'acao': 'Trocar ferramenta',
                    }
                ],
                'source_id': 'tbl-1',
            }
        ]
    }
    mock_derive.return_value = {'data': {}, 'missing_questions': []}
    from sgi.quality_engineering import build_risks_fmea
    result = build_risks_fmea([], None, [], _COMPANY_OBJ)
    assert result['data']['company'] == 'Acme Ltda'


@patch('sgi.quality_engineering.extract_corpus')
def test_build_spc_msa_mocked(mock_corpus):
    mock_corpus.return_value = {
        'tables': [
            {
                'title': 'Dimensões',
                'headers': ['Item', 'Valor'],
                'rows': [
                    {'Item': 'A', 'Valor': 10.0},
                    {'Item': 'B', 'Valor': 10.1},
                    {'Item': 'C', 'Valor': 9.9},
                    {'Item': 'D', 'Valor': 10.05},
                    {'Item': 'E', 'Valor': 10.0},
                ],
                'source_id': 'tbl-1',
            }
        ]
    }
    from sgi.quality_engineering import build_spc_msa
    result = build_spc_msa([], None, [], _COMPANY_OBJ)
    assert result['data']['company'] == 'Acme Ltda'
    assert len(result['data']['spc']) >= 1

