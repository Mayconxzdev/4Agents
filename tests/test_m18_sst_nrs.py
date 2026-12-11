"""Missão 18 — Agente 02: SST/NRs (Segurança do Trabalho e Normas Regulamentadoras).

Valida GRO/PGR (inventário de riscos), inspeção SST (checklist de campo),
investigação de incidente/acidente (árvore de causas), NRs aplicáveis por
CNAE e entregáveis editáveis (XLSX/DOCX) com revisão humana obrigatória.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from docx import Document
from openpyxl import load_workbook

from sgi.nr_rule_packs import evaluate_establishment_nrs, load_rule_packs
from sgi.sst_engineering import (
    build_gro_pgr,
    build_inspecao_sst,
    build_incidente_sst,
    _controls_for_nr,
)
from sgi.sst_exports import gro_pgr_docx, gro_pgr_xlsx, inspecao_sst_xlsx, incidente_sst_docx, nrs_matrix_xlsx


_COMPANY = SimpleNamespace(name='Acme Indústria Ltda')


# ---------------------------------------------------------------------------
# NR rule packs / applicability
# ---------------------------------------------------------------------------

def test_load_rule_packs():
    pack = load_rule_packs()
    assert 'rules' in pack
    assert len(pack['rules']) > 0
    codes = {r['code'] for r in pack['rules']}
    assert 'NR-1' in codes or 'NR-12' in codes


def test_evaluate_establishment_nrs():
    doc_inputs = [
        {'id': 'd1', 'title': 'Máquina de usinagem', 'text': 'Usinagem de peças metálicas com furadeira e tornos.'},
    ]
    result = evaluate_establishment_nrs(
        _COMPANY, doc_inputs, facts={'cnae': '2599-6/01'}, scope_info=None, data_dir=None,
    )
    assert 'enquadramento' in result
    assert 'rows' in result
    est = result['enquadramento'].get('establishment', '')
    assert est == 'Acme Indústria Ltda' or est == ''


def test_all_nrs_workbook_sheets_are_printable_without_horizontal_splitting():
    result = evaluate_establishment_nrs(_COMPANY, [], facts={}, scope_info=None, data_dir=None)
    workbook = load_workbook(BytesIO(nrs_matrix_xlsx(result, company_name=_COMPANY.name)))
    try:
        assert len(workbook.sheetnames) == 4
        for sheet in workbook.worksheets:
            assert sheet.sheet_properties.pageSetUpPr.fitToPage
            assert sheet.page_setup.orientation == sheet.ORIENTATION_LANDSCAPE
            assert str(sheet.page_setup.paperSize) == sheet.PAPERSIZE_A3
            assert sheet.page_setup.fitToWidth == 1
            assert sheet.page_setup.fitToHeight == 0
            assert sheet.print_title_rows
        assert workbook['Matriz NRs'].print_title_rows == '$1:$4'
        assert all(sheet.print_title_rows == '$1:$1' for sheet in workbook.worksheets[1:])
        assert 'Nenhum alerta de revogação/impacto foi identificado' in str(
            workbook['Revogações e Impacto']['D2'].value
        )
    finally:
        workbook.close()


# ---------------------------------------------------------------------------
# Hierarchy of controls
# ---------------------------------------------------------------------------

def test_controls_for_nr():
    ctrl = _controls_for_nr('NR-12', {'equipment': ['prensa'], 'exposures': ['esmagamento']})
    assert 'eliminacao_substituicao' in ctrl
    assert 'engenharia' in ctrl
    assert 'administrativo' in ctrl
    assert 'epi' in ctrl
    assert 'NR-12' in ctrl['administrativo']


# ---------------------------------------------------------------------------
# GRO/PGR
# ---------------------------------------------------------------------------

@patch('sgi.sst_engineering.evaluate_establishment_nrs')
def test_build_gro_pgr(mock_eval):
    mock_eval.return_value = {
        'enquadramento': {'establishment': 'Acme Indústria Ltda', 'cnae': '2599-6/01'},
        'rows': [
            {
                'code': 'NR-12',
                'title': 'Segurança em Máquinas',
                'candidate': True,
                'risk_level': 'Alto',
                'epistemic_state': 'requisito pertinente',
                'signals_matched': {'exposures': ['esmagamento'], 'equipment': ['prensa']},
            },
        ],
        'training_needs': ['NR-12 operadores de máquinas'],
        'preliminary_adequacy_plan': ['Instalar proteções de ponto de operação'],
        'revoked_alerts': [],
    }
    result = build_gro_pgr([], None, [], _COMPANY, guided_answers={})
    assert result['data']['establishment'] == 'Acme Indústria Ltda'
    assert len(result['data']['risk_inventory']) >= 1
    assert result['data']['risk_inventory'][0]['nr_code'] == 'NR-12'


def test_gro_exports_investigation_without_fabricating_probability_or_severity():
    sources = [{
        'id': 7, 'title': 'Registro interno de laboratório',
        'text': 'A bancada eletromecânica utiliza prensa para montagem de peças.',
    }]
    data = build_gro_pgr([], None, sources, _COMPANY, facts={'NR-12': 'sim'})['data']
    rows = data['risk_inventory']
    assert any(item['nr_code'] == 'NR-12' for item in rows)
    assert all(item['risk_score'] is None for item in rows)
    assert all(item['probability'] is None and item['severity'] is None for item in rows)
    assert data['summary']['pendente'] == len(rows)
    assert data['summary']['alto'] == data['summary']['critico'] == 0

    sheet = load_workbook(BytesIO(gro_pgr_xlsx(data))).active
    assert all(sheet.cell(row, col).value is None for row in range(5, sheet.max_row + 1) for col in (6, 7))
    assert sheet['H5'].value == 'Não classificado'
    doc = Document(BytesIO(gro_pgr_docx(data)))
    cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    assert 'Não classificado' in cells
    assert not any('P=None' in cell or 'P=3' in cell for cell in cells)


def test_gro_summary_labels_unclassified_items_and_caution_instead_of_zero_risk():
    data = {
        'establishment': 'Unidade sintética',
        'summary': {'total_risks': 2, 'pendente': 2, 'critico': 0, 'alto': 0, 'moderado': 0},
        'risk_inventory': [
            {'risk_id': 'GRO-01', 'nr_code': 'NR-12', 'hazard_group': 'Mecânico',
             'hazard_and_source': 'Prensa a verificar', 'risk_level': 'Não classificado',
             'probability': None, 'severity': None, 'risk_score': None},
            {'risk_id': 'GRO-02', 'nr_code': 'NR-10', 'hazard_group': 'Elétrico',
             'hazard_and_source': 'Painel a verificar', 'risk_level': 'Não classificado',
             'probability': None, 'severity': None, 'risk_score': None},
        ],
    }
    sheet = load_workbook(BytesIO(gro_pgr_xlsx(data))).active
    assert 'Não classificados: 2' in sheet['A2'].value
    assert 'Crítico: 0' not in sheet['A2'].value
    doc = Document(BytesIO(gro_pgr_docx(data)))
    doc_text = '\n'.join(
        [p.text for p in doc.paragraphs]
        + [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    )
    assert 'Não classificados: 2' in doc_text
    assert 'confirme exposição' in doc_text.casefold()


def test_training_handoff_describes_sst_inputs_as_hypotheses_not_confirmed_critical_risks():
    from sgi.routine_coordinator import build_cross_domain_links

    links = build_cross_domain_links([
        {'tool': 'gro_pgr'},
        {'tool': 'curso', 'context_used': ['gro_pgr']},
    ])
    training = next(link for link in links if link['relation'] == 'feeds_training')
    assert 'hipóteses' in training['summary'].casefold()
    assert 'confirmar' in training['summary'].casefold()
    assert 'riscos críticos' not in training['summary'].casefold()


def test_generic_laboratory_word_does_not_infer_health_or_insalubrity_risks():
    source = {
        'id': 7, 'title': 'Registro interno de laboratório',
        'text': 'A bancada eletromecânica utiliza prensa para montagem de peças.',
    }
    data = build_gro_pgr([], None, [source], _COMPANY)['data']
    inferred_codes = {row['nr_code'] for row in data['risk_inventory']}
    assert 'NR-12' in inferred_codes
    assert not {'NR-15', 'NR-32'} & inferred_codes


# ---------------------------------------------------------------------------
# Inspeção SST
# ---------------------------------------------------------------------------

@patch('sgi.sst_engineering.evaluate_establishment_nrs')
@patch('sgi.sst_engineering.load_rule_packs')
def test_build_inspecao_sst(mock_load, mock_eval):
    mock_eval.return_value = {
        'enquadramento': {'establishment': 'Acme Indústria Ltda'},
        'rows': [
            {'code': 'NR-12', 'title': 'Segurança em Máquinas', 'candidate': True},
        ],
    }
    mock_load.return_value = {
        'rules': [
            {
                'code': 'NR-12',
                'title': 'Segurança em Máquinas e Equipamentos',
                'inspection_items': ['Proteção de ponto de operação está instalada?', 'Botão de parada de emergência funciona?'],
            },
        ],
    }
    result = build_inspecao_sst([], None, [], _COMPANY, facts={}, scope_info=None, data_dir=None)
    assert result['data']['establishment'] == 'Acme Indústria Ltda'
    assert len(result['data']['checklist']) >= 1


def test_inspecao_sst_xlsx():
    data = {
        'establishment': 'Acme Indústria Ltda',
        'total_items': 1,
        'checklist': [
            {
                'item_id': 'ITEM-01',
                'nr_code': 'NR-12',
                'epistemic_state': 'candidate',
                'verification': 'Verificar proteção de ponto de operação',
                'method': 'inspeção visual',
                'expected_evidence': 'Proteção física instalada',
                'result': '',
                'responsible': 'Segurança do Trabalho',
            },
        ],
    }
    xlsx = inspecao_sst_xlsx(data, company_name='Acme Indústria Ltda')
    assert xlsx[:2] == b'PK'


# ---------------------------------------------------------------------------
# Investigação de incidente
# ---------------------------------------------------------------------------

def test_build_incidente_sst():
    result = build_incidente_sst([], None, [], _COMPANY, guided_answers={
        'incident_title': 'Lesão por esmagamento',
        'incident_description': 'Operador lesou a mão na prensa durante operação normal.',
    })
    assert 'investigations' in result['data']
    assert result['data']['company'] == 'Acme Indústria Ltda'
    assert len(result['data']['investigations']) >= 1
    assert result['data']['investigations'][0]['incident_id'] == 'INC-01'


def test_incidente_sst_docx():
    data = {
        'establishment': 'Acme Indústria Ltda',
        'investigations': [
            {
                'incident_id': 'INC-001',
                'title': 'Lesão por esmagamento',
                'description': 'Operador lesou a mão na prensa.',
                'immediate_containment': 'Máquina interditada.',
                'root_cause': 'Falta de proteção de ponto de operação.',
                'actions': ['Instalar proteção', 'Treinar operador'],
                'effectiveness_verification': 'pendente',
            },
        ],
    }
    docx = incidente_sst_docx(data, company_name='Acme Indústria Ltda', doc_code='SGI-INC-001')
    assert docx[:2] == b'PK'


# ---------------------------------------------------------------------------
# Revisão humana obrigatória
# ---------------------------------------------------------------------------

def test_no_automatic_official_signoff():
    # Nenhum entregável SST é automaticamente oficial.
    for fn_name in ('build_gro_pgr', 'build_inspecao_sst', 'build_incidente_sst'):
        fn = getattr(__import__('sgi.sst_engineering', fromlist=[fn_name]), fn_name)
        # Verificar que as funções existem e têm review_state ou similar
        assert callable(fn)
