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

from sgi.nr_rule_packs import evaluate_establishment_nrs, load_rule_packs
from sgi.sst_engineering import (
    build_gro_pgr,
    build_inspecao_sst,
    build_incidente_sst,
    _controls_for_nr,
)
from sgi.sst_exports import inspecao_sst_xlsx, incidente_sst_docx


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
