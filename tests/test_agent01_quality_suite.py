"""Comprehensive homologation suite for Agent 01 (QMS, ISO, Implementation, Audits, CAPA, FMEA, SPC/MSA)."""
from __future__ import annotations

import math
import os
import statistics
import time
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from docx import Document as DocxDocument
from openpyxl import Workbook, load_workbook
from PIL import Image

from sgi import native_review as review
from sgi.capability_adapters import builtin_registry, normalize_request
from sgi.goals import ExecutionProfile
from sgi.native_service import Service
from sgi.quality_engineering import (
    MSA_K1,
    MSA_K2,
    MSA_K3,
    SPC_CONSTANTS,
    compute_fmea_ap,
    compute_msa_grr,
    compute_spc,
)


def _wait_job(svc: Service, cid: int, jid: int, timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = next(x for x in svc.jobs(cid) if x['id'] == jid)
        if job['status'] not in ('na fila', 'executando'):
            return job
        time.sleep(0.05)
    raise TimeoutError(f'Job {jid} did not finish within {timeout}s')


def _xlsx_bytes(headers: list[str], rows: list[list[object]], sheet_name: str = 'Dados') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Independent Quantitative Verification (FMEA AP, SPC, MSA Gauge R&R)
# ---------------------------------------------------------------------------

def test_fmea_action_priority_aiag_vda_table():
    assert compute_fmea_ap(9, 6, 1) == 'Alta'
    assert compute_fmea_ap(9, 4, 2) == 'Alta'
    assert compute_fmea_ap(9, 4, 1) == 'Média'
    assert compute_fmea_ap(9, 2, 5) == 'Alta'
    assert compute_fmea_ap(9, 2, 4) == 'Média'
    assert compute_fmea_ap(9, 1, 10) == 'Baixa'
    assert compute_fmea_ap(7, 4, 5) == 'Alta'
    assert compute_fmea_ap(7, 4, 4) == 'Média'
    assert compute_fmea_ap(7, 2, 4) == 'Baixa'
    assert compute_fmea_ap(5, 6, 7) == 'Alta'
    assert compute_fmea_ap(3, 8, 7) == 'Média'
    assert compute_fmea_ap(1, 10, 10) == 'Baixa'


def test_spc_imr_and_xbar_r_independent_math():
    # I-MR verification (n=1)
    vals = [10.02, 9.98, 10.05, 10.01, 9.97, 10.04, 10.00, 9.99, 10.03, 10.01]
    res = compute_spc(vals, subgroup_size=1, lsl=9.80, usl=10.20)
    mean_exp = statistics.fmean(vals)
    mrs = [abs(vals[i] - vals[i - 1]) for i in range(1, len(vals))]
    mr_bar_exp = statistics.fmean(mrs)
    sigma_w_exp = mr_bar_exp / 1.128
    sigma_o_exp = statistics.stdev(vals)
    ucl_exp = mean_exp + 2.66 * mr_bar_exp
    lcl_exp = mean_exp - 2.66 * mr_bar_exp
    cp_exp = (10.20 - 9.80) / (6.0 * sigma_w_exp)
    cpk_exp = min((10.20 - mean_exp) / (3.0 * sigma_w_exp), (mean_exp - 9.80) / (3.0 * sigma_w_exp))
    pp_exp = (10.20 - 9.80) / (6.0 * sigma_o_exp)

    assert res['chart_type'] == 'I-MR'
    assert res['stable'] is True
    assert math.isclose(res['mean'], mean_exp, abs_tol=1e-3)
    assert math.isclose(res['cl_r'], mr_bar_exp, abs_tol=1e-3)
    assert math.isclose(res['ucl_x'], ucl_exp, abs_tol=1e-3)
    assert math.isclose(res['lcl_x'], lcl_exp, abs_tol=1e-3)
    assert math.isclose(res['capability']['cp'], cp_exp, abs_tol=1e-2)
    assert math.isclose(res['capability']['cpk'], cpk_exp, abs_tol=1e-2)
    assert math.isclose(res['capability']['pp'], pp_exp, abs_tol=1e-2)

    # X-bar/R verification (n=3, 5 subgroups) with 1 out-of-control subgroup
    subgroups = [
        [20.0, 20.1, 19.9],
        [20.1, 20.0, 20.2],
        [19.9, 20.0, 20.1],
        [20.0, 19.8, 20.1],
        [22.5, 22.4, 22.6],  # obvious special cause
    ]
    flat = [x for g in subgroups for x in g]
    res_xr = compute_spc(flat, subgroup_size=3, lsl=19.5, usl=20.5)
    xbars = [statistics.fmean(g) for g in subgroups]
    ranges = [max(g) - min(g) for g in subgroups]
    cl_x = statistics.fmean(xbars)
    cl_r = statistics.fmean(ranges)
    c3 = SPC_CONSTANTS[3]
    assert res_xr['chart_type'].startswith('X-bar/R')
    assert math.isclose(res_xr['cl_x'], cl_x, abs_tol=1e-3)
    assert math.isclose(res_xr['ucl_x'], cl_x + c3['A2'] * cl_r, abs_tol=1e-3)
    assert math.isclose(res_xr['ucl_r'], c3['D4'] * cl_r, abs_tol=1e-3)
    assert 5 in res_xr['out_of_control_x']
    assert res_xr['stable'] is False


def test_msa_gauge_rr_independent_math():
    # 2 appraisers, 5 parts, 2 trials each
    data_grid = {
        'OpA': {
            'P1': [10.00, 10.02],
            'P2': [10.50, 10.52],
            'P3': [11.00, 10.98],
            'P4': [11.50, 11.52],
            'P5': [12.00, 12.02],
        },
        'OpB': {
            'P1': [10.01, 10.03],
            'P2': [10.51, 10.53],
            'P3': [11.01, 11.00],
            'P4': [11.51, 11.53],
            'P5': [12.01, 12.03],
        },
    }
    rows = [
        {'appraiser': app, 'part': part, 'value': v}
        for app, parts in data_grid.items()
        for part, vals in parts.items()
        for v in vals
    ]
    tol = 2.0
    res = compute_msa_grr(rows, tolerance=tol)

    # Independent calculation
    r_a = statistics.fmean([max(v) - min(v) for v in data_grid['OpA'].values()])
    r_b = statistics.fmean([max(v) - min(v) for v in data_grid['OpB'].values()])
    r_db = (r_a + r_b) / 2.0
    x_a = statistics.fmean([x for v in data_grid['OpA'].values() for x in v])
    x_b = statistics.fmean([x for v in data_grid['OpB'].values() for x in v])
    x_diff = abs(x_a - x_b)
    part_means = [
        statistics.fmean(data_grid['OpA'][p] + data_grid['OpB'][p])
        for p in ('P1', 'P2', 'P3', 'P4', 'P5')
    ]
    rp = max(part_means) - min(part_means)
    ev = r_db * MSA_K1[2]
    av_sq = (x_diff * MSA_K2[2]) ** 2 - (ev ** 2) / (5 * 2)
    av = math.sqrt(av_sq) if av_sq > 0 else 0.0
    grr = math.sqrt(ev ** 2 + av ** 2)
    pv = rp * MSA_K3[5]
    tv = math.sqrt(grr ** 2 + pv ** 2)
    pct_grr = (grr / tv) * 100.0
    pct_tol = (6.0 * grr / tol) * 100.0
    ndc = int(1.41 * (pv / grr))

    assert math.isclose(res['ev'], ev, abs_tol=1e-4)
    assert math.isclose(res['av'], av, abs_tol=1e-4)
    assert math.isclose(res['grr'], grr, abs_tol=1e-4)
    assert math.isclose(res['pv'], pv, abs_tol=1e-4)
    assert math.isclose(res['tv'], tv, abs_tol=1e-4)
    assert math.isclose(res['pct_grr'], pct_grr, abs_tol=0.05)
    assert math.isclose(res['pct_tolerance'], pct_tol, abs_tol=0.05)
    assert res['ndc'] == ndc
    assert 'Aceitável' in res['status']


# ---------------------------------------------------------------------------
# 2. Selective Activation (Capabilities used ONLY when appropriate)
# ---------------------------------------------------------------------------

def test_agent01_selective_capability_activation():
    registry = builtin_registry()
    basic = normalize_request(
        'qualidade',
        'Executar diagnóstico documental e auditoria interna.',
        {},
        registry,
        auto=True,
        form=False,
        procedure=False,
    )
    assert 'diagnostico' in basic
    assert 'auditoria' in basic
    for specialized in ('spc_msa', 'riscos_fmea', 'capa_8d', 'sipoc_bpmn', 'implantacao_sgi'):
        assert specialized not in basic

    full = normalize_request(
        'qualidade',
        'Elaborar cronograma de implantação PDCA, mapa SIPOC e BPMN, matriz FMEA, análise SPC/MSA e relatório 8D com Ishikawa.',
        {},
        registry,
        auto=True,
        form=False,
        procedure=False,
    )
    for specialized in ('implantacao_sgi', 'sipoc_bpmn', 'riscos_fmea', 'spc_msa', 'capa_8d'):
        assert specialized in full


# ---------------------------------------------------------------------------
# 3. End-to-End Unseen Company #1: Precision Machining Industry (Industrial)
# ---------------------------------------------------------------------------

def test_unseen_industrial_company_sipoc_fmea_spc_msa_audit(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida no perfil simbólico!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    svc = Service(tmp_path / 'data_ind')
    try:
        cid = svc.add_company(
            'Usinagem Precisão Alpha Ltda',
            sector='Usinagem CNC de eixos e flanges metálicos para linha automotiva',
            headcount=48,
            description='Operação em 2 turnos com torneamento CNC, retífica cilíndrica e metrologia tridimensional.',
        )

        # Attach operational manual (MD)
        manual_p = tmp_path / 'manual_operacional_alpha.md'
        manual_p.write_text(
            '# Manual de Processos — Usinagem Precisão Alpha\n\n'
            '## Processo 1: Recebimento de Aço\n'
            'Responsável: Almoxarifado Técnico\n'
            'Entradas: Pedido de compra, certificado de corrida do aço\n'
            'Saídas: Lote liberado com etiqueta de rastreabilidade\n'
            'Riscos: Recebimento de aço fora de especificação química\n\n'
            '## Processo 2: Torneamento CNC\n'
            'Responsável: Líder de Usinagem\n'
            'Entradas: Lote liberado com etiqueta de rastreabilidade, desenho técnico\n'
            'Saídas: Eixo usinado em tolerância dimensional\n'
            'Riscos: Desgaste de inserto gerando diâmetro fora de tolerância\n\n'
            '## Processo 3: Inspeção Dimensional e Expedição\n'
            'Responsável: Inspetor da Qualidade\n'
            'Entradas: Eixo usinado em tolerância dimensional\n'
            'Saídas: Certificado dimensional e lote expedido\n'
            'Riscos: Instrumento de medição sem calibração vigente\n',
            encoding='utf-8',
        )
        d_manual = svc.import_file(cid, str(manual_p), execution_profile=ExecutionProfile.SYMBOLIC)

        # Attach FMEA risk table (XLSX)
        fmea_p = tmp_path / 'fmea_cnc.xlsx'
        fmea_p.write_bytes(_xlsx_bytes(
            ['Processo', 'Modo de Falha', 'Efeito', 'Causa', 'Controle Atual', 'S', 'O', 'D', 'Ação Recomendada'],
            [
                ['Torneamento CNC', 'Diâmetro externo acima do LSE', 'Rejeição em linha do cliente', 'Desgaste excessivo de inserto', 'Inspeção a cada 20 peças', 9, 5, 4, 'Implementar troca preventiva de inserto e carta CEP'],
                ['Inspeção Dimensional', 'Erro de leitura no micrômetro', 'Liberação de peça não conforme', 'Falta de validação MSA', 'Calibração anual', 8, 3, 5, 'Executar estudo MSA Gauge R&R semestral'],
            ],
            sheet_name='FMEA',
        ))
        d_fmea = svc.import_file(cid, str(fmea_p), execution_profile=ExecutionProfile.SYMBOLIC)

        # Attach SPC dimensional sheet (XLSX)
        spc_p = tmp_path / 'spc_diametro.xlsx'
        spc_rows = []
        vals = [
            25.00, 25.01, 24.99,
            25.02, 25.00, 25.01,
            24.98, 25.00, 24.99,
            25.01, 25.02, 25.00,
            25.00, 24.99, 25.01,
        ]
        for idx, v in enumerate(vals):
            spc_rows.append([f'SG-{(idx // 3) + 1:02d}', v, 24.90, 25.10])
        spc_p.write_bytes(_xlsx_bytes(['Subgrupo', 'Diametro_mm', 'LSL', 'USL'], spc_rows, sheet_name='SPC'))
        d_spc = svc.import_file(cid, str(spc_p), execution_profile=ExecutionProfile.SYMBOLIC)

        # Attach MSA Gauge R&R sheet (XLSX)
        msa_p = tmp_path / 'msa_micrometro.xlsx'
        msa_rows = []
        for op, offset in (('Carlos', 0.0), ('Marina', 0.005)):
            for p_idx, base in enumerate((24.92, 24.96, 25.00, 25.04, 25.08), 1):
                msa_rows.append([f'P{p_idx}', op, round(base + offset, 4), 0.20])
                msa_rows.append([f'P{p_idx}', op, round(base + offset + 0.002, 4), 0.20])
        msa_p.write_bytes(_xlsx_bytes(['Peca', 'Operador', 'Medicao', 'Tolerancia'], msa_rows, sheet_name='MSA'))
        d_msa = svc.import_file(cid, str(msa_p), execution_profile=ExecutionProfile.SYMBOLIC)

        jid = svc.create_job(
            cid,
            'qualidade',
            'Executar diagnóstico, mapeamento de processos, SIPOC e BPMN, matriz FMEA, análise SPC/MSA e auditoria interna.',
            [d_manual, d_fmea, d_spc, d_msa],
            deliverables=['diagnostico', 'processos', 'sipoc_bpmn', 'riscos_fmea', 'spc_msa', 'auditoria'],
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
        )
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão'

        by_tool = {r['tool']: r for r in job['results']}
        assert set(by_tool) >= {'diagnostico', 'processos', 'sipoc_bpmn', 'riscos_fmea', 'spc_msa', 'auditoria'}

        # Validate SIPOC/BPMN
        sipoc_data = by_tool['sipoc_bpmn']['data']
        assert len(sipoc_data['sipoc']) >= 3
        ET.fromstring(sipoc_data['bpmn_xml'])  # Valid BPMN 2.0 XML

        # Validate FMEA
        fmea_data = by_tool['riscos_fmea']['data']
        assert fmea_data['summary']['ap_alta'] >= 1
        assert any(r['scored_from_source'] for r in fmea_data['fmea'])

        # Validate SPC & MSA
        spc_msa_data = by_tool['spc_msa']['data']
        assert len(spc_msa_data['spc']) >= 1
        assert len(spc_msa_data['msa']) >= 1
        assert spc_msa_data['spc'][0]['capability']['cpk'] is not None

        # Validate contextualized audit checklist includes FMEA & SIPOC questions
        audit_qs = ' '.join(by_tool['auditoria']['data'].get('questions_sample') or [])
        assert 'FMEA' in audit_qs or 'SIPOC' in audit_qs or 'processo' in audit_qs.lower()

        # Export desktop bundle and verify visual/editable files open cleanly
        export_dir = tmp_path / 'export_ind'
        info = svc.export_job_to_folder(cid, jid, str(export_dir))
        files = {f.replace('\\', '/') for f in info['files']}
        assert any(f.endswith('sipoc-processos.xlsx') for f in files)
        assert any(f.endswith('fluxograma-processos.png') for f in files)
        assert any(f.endswith('fluxograma-processos.mmd') for f in files)
        assert any(f.endswith('processos.bpmn') for f in files)
        assert any(f.endswith('mapa-sipoc-bpmn.docx') for f in files)
        assert any(f.endswith('matriz-riscos-fmea.xlsx') for f in files)
        assert any(f.endswith('fmea-prioridades.png') for f in files)
        assert any(f.endswith('relatorio-fmea.docx') for f in files)
        assert any(f.endswith('analise-spc-msa.xlsx') for f in files)
        assert any(f.endswith('carta-spc-01.png') for f in files)
        assert any(f.endswith('relatorio-spc-msa.docx') for f in files)

        for rel in files:
            full_p = Path(info['folder']) / rel
            assert full_p.exists() and full_p.stat().st_size > 100
            if rel.endswith('.png'):
                with Image.open(full_p) as im:
                    assert im.width >= 800 and im.height >= 300
            elif rel.endswith('.xlsx'):
                wb = load_workbook(full_p)
                assert len(wb.sheetnames) >= 1
            elif rel.endswith('.docx'):
                doc = DocxDocument(full_p)
                assert len(doc.paragraphs) + len(doc.tables) > 0
            elif rel.endswith('.bpmn'):
                ET.fromstring(full_p.read_text(encoding='utf-8'))
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 4. End-to-End Unseen Company #2: Healthcare Clinic + CAPA/8D + UI Verification
# ---------------------------------------------------------------------------

def test_unseen_healthcare_company_implementation_capa_8d_and_ui(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida no perfil simbólico!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    svc = Service(tmp_path / 'data_health')
    try:
        cid = svc.add_company(
            'Clínica Diagnóstica Horizonte',
            sector='Análises clínicas, coleta laboratorial e exames de imagem',
            headcount=32,
            description='Duas unidades de atendimento com coleta, triagem de amostras e emissão de laudos.',
        )

        # Register authorized internal criterion (respecting licensing)
        review.add_criterion(
            svc,
            cid,
            'Padrão Interno de Qualidade Laboratorial',
            'Rev. 2026',
            'QL-04',
            'Controlar temperatura de refrigeração de amostras biológicas entre 2°C e 8°C com registro diário e calibração vigente.',
            'Documento interno aprovado pela diretoria técnica da Clínica Horizonte',
            'Dra. Helena Costa',
            ai_allowed=False,
        )

        log_p = tmp_path / 'inspecao_coleta.md'
        log_p.write_text(
            '# Relatório de Inspeção Interna — Coleta e Triagem\n\n'
            '## Desvio 1: Registro de temperatura da geladeira de amostras incompleto\n'
            'Evidência: Planilha de temperatura sem preenchimento nos dias 12, 13 e 14 no turno da tarde.\n'
            'Causa provável: Falta de definição clara de substituto no turno da tarde e ausência de alarme.\n'
            'Ação corretiva: Definir escala de cobertura e instalar datalogger com alerta.\n\n'
            '## Desvio 2: Certificado de calibração de termômetro vencido\n'
            'Evidência: Termômetro T-02 da sala de triagem com calibração vencida há 45 dias.\n'
            'Causa provável: Cronograma de calibração sem alerta antecipado de 30 dias.\n'
            'Ação corretiva: Enviar T-02 para calibração RBC e incluir alerta mensal no SGI.\n',
            encoding='utf-8',
        )
        d_log = svc.import_file(cid, str(log_p), execution_profile=ExecutionProfile.SYMBOLIC)

        jid = svc.create_job(
            cid,
            'qualidade',
            'Executar diagnóstico, plano de implantação PDCA, auditoria, registro de não conformidades 5W2H e investigação CAPA 8D com Ishikawa.',
            [d_log],
            deliverables=['diagnostico', 'implantacao_sgi', 'auditoria', 'nc_5w2h', 'capa_8d'],
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
        )
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão'

        by_tool = {r['tool']: r for r in job['results']}
        assert len(by_tool['implantacao_sgi']['data']['schedule']) == 5
        assert len(by_tool['capa_8d']['data']['cases_8d']) >= 1

        # Export and verify Gantt XLSX, Implementation DOCX, Ishikawa PNG, 8D DOCX/XLSX
        export_dir = tmp_path / 'export_health'
        info = svc.export_job_to_folder(cid, jid, str(export_dir))
        files = {f.replace('\\', '/') for f in info['files']}
        assert any(f.endswith('cronograma-implantacao.xlsx') for f in files)
        assert any(f.endswith('plano-implantacao.docx') for f in files)
        assert any(f.endswith('ishikawa-6m.png') for f in files)
        assert any(f.endswith('capa-8d-ishikawa.docx') for f in files)
        assert any(f.endswith('capa-eficacia.xlsx') for f in files)

        # Incorporate CAPA 8D into Finding + CorrectiveAction and verify effectiveness governance
        capa_idx = next(i for i, r in enumerate(job['results']) if r['tool'] == 'capa_8d')
        fid = review.incorporate(svc, cid, jid, capa_idx, 'Dra. Helena Costa')
        assert fid is not None

        actions = review.corrective_actions(svc, cid)
        assert len(actions) >= 1
        first_act = actions[0]
        assert first_act['efficacy_verified'] is False
        assert first_act['finding_status'] == 'aberto'

        # Must block closing without effectiveness verification
        with pytest.raises(ValueError, match='verificação formal de eficácia'):
            review.verify_action_effectiveness(
                svc, cid, first_act['id'], 'encerrada', 'Implantada', False, '', 'Dra. Helena Costa'
            )

        # Approve effectiveness with objective evidence
        for act in actions:
            review.verify_action_effectiveness(
                svc,
                cid,
                act['id'],
                'encerrada',
                'Datalogger instalado e calibração RBC emitida.',
                True,
                '30 dias consecutivos sem falha de registro de temperatura.',
                'Dra. Helena Costa',
            )
        updated = review.corrective_actions(svc, cid)
        assert all(a['efficacy_verified'] is True and a['status'] == 'encerrada' for a in updated)
        assert all(a['finding_status'] == 'encerrado' for a in updated)
    finally:
        svc.close()

    # Verify Windows Qt UI renders review_page with CAPA effectiveness card without errors
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    ui_svc = Service(tmp_path / 'data_health')
    ui_svc.discover_ai = lambda: []
    win = native_main.Window(ui_svc)
    try:
        win.cid = cid
        win.review_page()
        app.processEvents()
        texts = [lbl.text() for lbl in win.findChildren(native_main.QLabel)]
        assert any('verificação de eficácia' in t.lower() for t in texts)
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        ui_svc.close()
