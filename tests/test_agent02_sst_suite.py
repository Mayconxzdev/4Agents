"""Comprehensive homologation suite for Agent 02 (SST, Brazilian NRs, GRO/PGR, Inspections, Incidents)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx
import pytest
from docx import Document as DocxDocument
from openpyxl import load_workbook

from sgi import native_review as review
from sgi.goals import ExecutionProfile
from sgi.native_service import Service
from sgi.nr_rule_packs import (
    detect_normative_impact,
    evaluate_establishment_nrs,
    load_rule_packs,
)
from sgi.official_nr import extract_official_metadata


def _wait_job(svc: Service, cid: int, jid: int, *, scope_id: int | None = None, timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = next(x for x in svc.jobs(cid, scope_id=scope_id) if x['id'] == jid)
        if job['status'] not in ('na fila', 'executando'):
            return job
        time.sleep(0.05)
    raise TimeoutError(f'Job {jid} did not finish within {timeout}s')


# ---------------------------------------------------------------------------
# 1. Eight Unseen Companies Across 8 Distinct Brazilian Segments (Zero Hardcoding)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    'name,cnae,headcount,porte,desc,doc_text,expected_nrs,unexpected_nrs',
    [
        (
            'Hospital Santa Clara',
            '8610-1/01',
            180,
            '',
            'Serviços hospitalares, UTI, coleta laboratorial e radiologia.',
            'Procedimento de descarte de perfurocortantes, material biológico e operação de autoclave.',
            {'NR-32', 'NR-13', 'NR-15', 'NR-04', 'NR-05'},
            {'NR-22', 'NR-31', 'NR-18'},
        ),
        (
            'Construtora Horizonte Sul',
            '4120-4/00',
            85,
            '',
            'Construção civil de edifícios residenciais com canteiro de obras.',
            'Montagem de andaime fachadeiro, escavação de fundação e trabalho em altura acima de 2 metros.',
            {'NR-18', 'NR-35', 'NR-21', 'NR-05'},
            {'NR-32', 'NR-22', 'NR-31'},
        ),
        (
            'Fazenda Boa Esperança Agro',
            '0115-6/00',
            42,
            '',
            'Cultivo de soja e milho, atividade rural com pulverização.',
            'Operação de trator, colheitadeira, pulverizador com agrotóxico e limpeza de silo agrícola.',
            {'NR-31', 'NR-21', 'NR-33'},
            {'NR-32', 'NR-18', 'NR-22'},
        ),
        (
            'Supermercado Estrela Varejo',
            '4711-3/02',
            60,
            '',
            'Comércio varejista com frente de caixa e depósito.',
            'Postos de checkout ergonômicos, operação de empilhadeira no almoxarifado e inspeção de extintores.',
            {'NR-17', 'NR-11', 'NR-23', 'NR-05'},
            {'NR-22', 'NR-31', 'NR-32'},
        ),
        (
            'TechNova Consultoria Digital ME',
            '6201-5/01',
            8,
            'ME',
            'Escritório de desenvolvimento de software em estações de trabalho informatizadas.',
            'Relatório administrativo de mobiliário, cadeira ergonômica e iluminação do escritório.',
            {'NR-17', 'NR-01', 'NR-05'},
            {'NR-12', 'NR-18', 'NR-22', 'NR-31', 'NR-32'},
        ),
        (
            'TransLog Centro de Distribuição',
            '5211-7/99',
            115,
            '',
            'Logística, armazenagem e expedição em docas com frota própria.',
            'Movimentação de cargas com empilhadeira e porta-palete; tanque de diesel para abastecimento interno.',
            {'NR-11', 'NR-20', 'NR-16', 'NR-04', 'NR-05'},
            {'NR-32', 'NR-22', 'NR-31'},
        ),
        (
            'Mineradora Serra Branca S.A.',
            '0710-3/01',
            65,
            '',
            'Extração mineral de ferro em lavra a céu aberto e britagem.',
            'Operação de britador, exposição a poeira mineral/sílica, plano de fogo com explosivo no paiol.',
            {'NR-22', 'NR-19', 'NR-15', 'NR-21', 'NR-04', 'NR-05'},
            {'NR-32', 'NR-31', 'NR-36'},
        ),
        (
            'Metalúrgica Forja Real Ltda',
            '2421-1/00',
            140,
            '',
            'Indústria metalúrgica com laminação, usinagem e tratamento térmico.',
            'Prensa hidráulica, torno CNC, forno industrial de fundição, caldeira a vapor e subestação elétrica.',
            {'NR-12', 'NR-14', 'NR-13', 'NR-10', 'NR-25', 'NR-04', 'NR-05'},
            {'NR-32', 'NR-31', 'NR-22'},
        ),
    ],
)
def test_eight_unseen_segments_dynamic_nr_selection(
    name, cnae, headcount, porte, desc, doc_text, expected_nrs, unexpected_nrs
):
    profile = {
        'name': name,
        'cnae_principal': cnae,
        'headcount': headcount,
        'porte': porte,
        'sector': desc,
        'description': desc,
    }
    res = evaluate_establishment_nrs(profile, [('Documento Operacional', doc_text)])
    candidates = {r['code'] for r in res['rows'] if r['candidate']}

    for code in expected_nrs:
        assert code in candidates, f'{name}: esperado {code} entre candidatas {sorted(candidates)}'
    for code in unexpected_nrs:
        assert code not in candidates, f'{name}: não deveria ativar {code} (candidatas: {sorted(candidates)})'

    # Check specific enquadramento rules
    if name == 'TechNova Consultoria Digital ME':
        assert res['enquadramento']['risk_grade'] == 1
        assert res['enquadramento']['pgr_exemption'] is not None
        assert res['enquadramento']['sesmt']['required'] is False
        assert res['enquadramento']['cipa']['representative_required'] is True
    if name == 'Mineradora Serra Branca S.A.':
        assert res['enquadramento']['risk_grade'] == 4
        assert res['enquadramento']['sesmt']['required'] is True  # GR 4 >= 50
        assert res['enquadramento']['cipa']['required'] is True   # GR 4 >= 20


# ---------------------------------------------------------------------------
# 2. Confirmed, Denied, Unknown, Contradictory, Insufficient Info & Revoked Docs
# ---------------------------------------------------------------------------

def test_epistemic_states_contradictions_insufficient_and_revoked_refs():
    profile = {
        'name': 'Empresa Mista Sem CNAE',
        'cnae_principal': '',
        'headcount': None,
        'sector': 'Manutenção industrial',
        'description': 'Serviços de manutenção predial e elétrica.',
    }
    docs = [
        (
            'Manual Antigo SST',
            'Seguimos o PPRA anual, o PCMAT da obra e solicitamos inspeção prévia da NR-02 e registro da NR-27. '
            'Realizamos manutenção de telhado com linha de vida e cinto paraquedista acima de 3 metros.',
        )
    ]
    facts = {
        'NR-10': 'sim',   # confirmed
        'NR-34': 'não',   # denied cleanly
        'NR-35': 'não',   # CONTRADICTION (telhado + linha de vida + cinto paraquedista in doc!)
    }
    res = evaluate_establishment_nrs(profile, docs, facts=facts)
    by_code = {r['code']: r for r in res['rows']}

    assert by_code['NR-10']['epistemic_state'] == 'condição confirmada'
    assert by_code['NR-34']['epistemic_state'] == 'não aplicável (declarado)'
    assert by_code['NR-35']['epistemic_state'] == 'contradição detectada'
    assert any(c['code'] == 'NR-35' for c in res['contradictions'])

    # Insufficient info when CNAE & headcount are missing
    assert by_code['NR-04']['epistemic_state'] == 'informação insuficiente'
    assert by_code['NR-05']['epistemic_state'] == 'informação insuficiente'

    # Revoked NRs and obsolete programs detected
    alert_codes = {a['code'] for a in res['revoked_alerts']}
    assert {'NR-02', 'NR-27', 'PPRA', 'PCMAT'} <= alert_codes


# ---------------------------------------------------------------------------
# 3. Vigência Changes, Normative Impact & Extensible Custom Rule Pack
# ---------------------------------------------------------------------------

def test_vigencia_extraction_normative_impact_and_custom_rule_pack(tmp_path: Path):
    html_rev = '<html><body><h1>NR-02</h1><p>Norma Regulamentadora revogada pela Portaria SEPRT nº 915, de 30 de julho de 2019.</p></body></html>'
    meta_rev = extract_official_metadata(html_rev, 'Norma Regulamentadora revogada pela Portaria SEPRT nº 915, de 30 de julho de 2019.')
    assert meta_rev['vigencia_status'] == 'revogada'

    html_fut = '<html><body><p>Portaria MTE nº 1.419/2024 entra em vigor em 26/05/2025.</p></body></html>'
    meta_fut = extract_official_metadata(html_fut, 'Portaria MTE nº 1.419/2024 entra em vigor em 26/05/2025.')
    assert meta_fut['vigencia_status'] == 'vigencia_futura_ou_transicao'
    assert '2025-05-26' in meta_fut['effective_dates']

    impacts = detect_normative_impact(
        {'NR-01': {'latest_portaria': 'Portaria MTP 4.219/2022', 'updated_at': '2022-12-20', 'vigencia_status': 'vigente'}},
        {'NR-01': {'latest_portaria': 'Portaria MTE 1.419/2024', 'updated_at': '2024-08-27', 'vigencia_status': 'vigente'}},
    )
    assert len(impacts) == 1
    assert impacts[0]['code'] == 'NR-01'
    assert impacts[0]['severity'] == 'alta'

    # Extensible custom JSON Rule Pack without touching Python code
    packs_dir = tmp_path / 'rule_packs'
    packs_dir.mkdir()
    custom_pack = {
        'pack_id': 'br-custom-quimica',
        'version': '1.0',
        'rules': [
            {
                'code': 'NR-20',
                'title': 'Inflamáveis (Regra Corporativa Estendida)',
                'signals': {'activities': ['mistura de resina epoxi'], 'equipment': [], 'exposures': [], 'installations': []},
            }
        ],
    }
    (packs_dir / 'custom_quimica.json').write_text(json.dumps(custom_pack, ensure_ascii=False), encoding='utf-8')
    base_pack = load_rule_packs()
    ext_pack = load_rule_packs(data_dir=tmp_path)
    assert ext_pack['pack_digest'] != base_pack['pack_digest']
    assert len(ext_pack['loaded_packs']) == 2
    res_ext = evaluate_establishment_nrs(
        {'name': 'Química Custom', 'sector': 'mistura de resina epoxi'},
        [],
        data_dir=tmp_path,
    )
    nr20 = next(r for r in res_ext['rows'] if r['code'] == 'NR-20')
    assert nr20['candidate'] is True
    assert 'mistura de resina epoxi' in nr20['profile_clues']


# ---------------------------------------------------------------------------
# 4. Different Establishments (Units) + Full End-to-End Pipeline + Windows UI
# ---------------------------------------------------------------------------

def test_different_establishments_end_to_end_gro_inspection_incident_and_ui(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida no perfil simbólico!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    svc = Service(tmp_path / 'data_sst')
    try:
        cid = svc.add_company(
            'Grupo Industrial Atlântico S.A.',
            sector='Holding com escritório administrativo e fábrica de estruturas metálicas',
            headcount=15,
            cnae_principal='6201-5/01',
            description='Grupo empresarial com matriz administrativa e unidade fabril independente.',
        )
        # Create two distinct establishments (scopes)
        scope_office = svc.add_scope(cid, 'estabelecimento', 'Matriz Administrativa (Escritório)', identifier='0001')
        scope_plant = svc.add_scope(cid, 'estabelecimento', 'Fábrica de Estruturas Metálicas', identifier='0002')

        # Import plant operational + incident document into the industrial scope
        plant_doc = tmp_path / 'relatorio_fabrica.md'
        plant_doc.write_text(
            '# Relatório Operacional e Ocorrência — Unidade Fabril\n\n'
            '## Equipamentos e Atividades\n'
            'Operação de ponte rolante, prensa dobradeira, torno CNC, compressor de ar e soldagem em altura com linha de vida.\n'
            'A unidade ainda faz referência ao antigo PPRA de 2020.\n\n'
            '## Incidente Registrado: Quase acidente com queda de carga na ponte rolante\n'
            'Durante o içamento de viga metálica, houve rompimento parcial de cinta sem inspeção prévia, quase atingindo operador.\n',
            encoding='utf-8',
        )
        d_plant = svc.import_file(cid, str(plant_doc), execution_profile=ExecutionProfile.SYMBOLIC, scope_id=scope_plant)

        # Job 1: Office establishment (GR 1, 15 employees, ME/EPP-like office)
        j_off = svc.create_job(
            cid,
            'seguranca',
            'Executar investigação de NRs para a matriz administrativa.',
            [],
            deliverables=['nrs'],
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
            scope_id=scope_office,
            goal_context={'establishment_cnae': '6201-5/01', 'establishment_headcount': 15, 'establishment_porte': 'EPP'},
        )
        job_off = _wait_job(svc, cid, j_off, scope_id=scope_office)
        nrs_off = job_off['results'][0]['data']
        assert nrs_off['enquadramento']['risk_grade'] == 1
        assert nrs_off['enquadramento']['sesmt']['required'] is False
        assert 'NR-12' not in {r['code'] for r in nrs_off['rows'] if r['candidate']}

        # Job 2: Industrial plant establishment (GR 4, 120 employees -> SESMT + CIPA + GRO/PGR + Inspection + Incident)
        j_pl = svc.create_job(
            cid,
            'seguranca',
            'Investigar NRs, elaborar inventário GRO/PGR, roteiro de inspeção SST e investigar quase acidente na ponte rolante.',
            [d_plant],
            deliverables=['nrs', 'gro_pgr', 'inspecao_sst', 'incidente_sst'],
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
            scope_id=scope_plant,
            facts={'NR-35': 'não'},  # Contradiction with "linha de vida" in doc!
            goal_context={'establishment_cnae': '2511-0/00', 'establishment_headcount': 120},
        )
        job_pl = _wait_job(svc, cid, j_pl, scope_id=scope_plant)
        assert job_pl['status'] == 'aguardando revisão'
        by_tool = {r['tool']: r for r in job_pl['results']}

        nrs_pl = by_tool['nrs']['data']
        assert nrs_pl['enquadramento']['risk_grade'] == 4
        assert nrs_pl['enquadramento']['sesmt']['required'] is True
        assert nrs_pl['enquadramento']['cipa']['required'] is True
        assert any(c['code'] == 'NR-35' for c in nrs_pl['contradictions'])
        assert any(a['code'] == 'PPRA' for a in nrs_pl['revoked_alerts'])

        gro = by_tool['gro_pgr']['data']
        assert gro['summary']['total_risks'] >= 3
        assert len(gro['training_needs']) >= 2

        insp = by_tool['inspecao_sst']['data']
        assert insp['total_items'] >= 5
        assert any('CONTRADIÇÃO' in it['question'] for it in insp['checklist'])

        inc = by_tool['incidente_sst']['data']
        assert len(inc['investigations']) >= 1
        assert 'CAT' in inc['investigations'][0]['legal_governance_note']

        # Export bundle and verify all Agent 02 Excel & Word deliverables open cleanly
        export_dir = tmp_path / 'export_sst'
        info = svc.export_job_to_folder(cid, j_pl, str(export_dir), scope_id=scope_plant)
        files = {f.replace('\\', '/') for f in info['files']}
        assert any(f.endswith('matriz-nrs.xlsx') for f in files)
        assert any(f.endswith('inventario-gro-pgr.xlsx') for f in files)
        assert any(f.endswith('relatorio-gro-pgr.docx') for f in files)
        assert any(f.endswith('roteiro-inspecao-sst.xlsx') for f in files)
        assert any(f.endswith('investigacao-incidente-sst.docx') for f in files)

        for rel in files:
            full_p = Path(info['folder']) / rel
            assert full_p.exists() and full_p.stat().st_size > 100
            if rel.endswith('matriz-nrs.xlsx'):
                wb = load_workbook(full_p)
                assert {'Matriz NRs', 'Enquadramento SST', 'Adequação e Capacitação', 'Revogações e Impacto'} <= set(wb.sheetnames)
            elif rel.endswith('.xlsx'):
                wb = load_workbook(full_p)
                assert len(wb.sheetnames) >= 1
            elif rel.endswith('.docx'):
                doc = DocxDocument(full_p)
                assert len(doc.paragraphs) + len(doc.tables) > 0

        # Incorporate GRO/PGR adequacy plan into CorrectiveAction + record professional NR decision in Evidence Graph
        gro_idx = next(i for i, r in enumerate(job_pl['results']) if r['tool'] == 'gro_pgr')
        fid = review.incorporate(svc, cid, j_pl, gro_idx, 'Eng. Roberto Lima (CREA-SP 506123)', scope_id=scope_plant)
        assert fid is not None
        assert len(review.corrective_actions(svc, cid, scope_id=scope_plant)) >= 1

        dec_id = review.record_nr_decision(
            svc, cid, 'NR-35', 'contradição esclarecida',
            'Vistoria confirmou trabalho em altura na cobertura; incluído no PGR e agendada capacitação.',
            'Eng. Roberto Lima (CREA-SP 506123)', due_date='2026-12-30', scope_id=scope_plant,
        )
        assert dec_id is not None
        decs = review.nr_decisions(svc, cid, scope_id=scope_plant)
        assert len(decs) == 1 and decs[0]['nr_code'] == 'NR-35'
    finally:
        svc.close()

    # Verify Windows Qt UI renders SST decisions & CAPA cards cleanly
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    ui_svc = Service(tmp_path / 'data_sst')
    ui_svc.discover_ai = lambda: []
    win = native_main.Window(ui_svc)
    try:
        win.cid = cid
        win.scope_id = scope_plant
        win.review_page()
        app.processEvents()
        texts = [lbl.text() for lbl in win.findChildren(native_main.QLabel)]
        assert any('decisões profissionais sst' in t.lower() for t in texts)
        assert any('NR-35' in t for t in texts)
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        ui_svc.close()
