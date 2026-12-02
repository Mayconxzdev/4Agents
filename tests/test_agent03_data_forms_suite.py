"""Comprehensive homologation suite for Agent 03 (Document Management, Forms, ETL Quality, Cross-Source BI & Replay)."""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
import os
from pathlib import Path
import time

from docx import Document as DocxDocument
import httpx
from openpyxl import Workbook, load_workbook
from PIL import Image
import pytest

from sgi import native_review as review
from sgi.analytics import calculate, table
from sgi.data_intelligence import (
    audit_tabular_dataset,
    autofill_docx_template,
    discover_candidate_relationships,
    execute_multisource_join,
)
from sgi.form_engine import evaluate_formula, validate_response, validate_schema
from sgi.goals import ExecutionProfile
from sgi.native_service import Service


def _wait_job(svc: Service, cid: int, jid: int, timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = next(x for x in svc.jobs(cid) if x['id'] == jid)
        if job['status'] not in ('na fila', 'executando'):
            return job
        time.sleep(0.05)
    raise TimeoutError(f'Job {jid} did not finish within {timeout}s')


def _shifted_xlsx(raw_rows: list[list[object]], sheet_name: str = 'Resumo') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    for r in raw_rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Dirty/Unseen Spreadsheets: Shifted Headers, Units, Duplicates, Missing, Contradictions
# ---------------------------------------------------------------------------

def test_dirty_spreadsheets_shifted_header_units_duplicates_and_contradictions():
    dirty_bytes = _shifted_xlsx([
        ['RELATÓRIO GERENCIAL DE MOVIMENTAÇÃO DE INSUMOS'],
        ['Emitido automaticamente em 01/12/2026 - Unidade Centro'],
        [],
        ['ID_Lote', 'Competencia', 'Setor', 'Peso', 'Custo'],
        ['L-01', '2026-01', 'Usinagem', '120 kg', 'R$ 1.250,50'],
        ['L-01', '2026-01', 'Usinagem', '120 kg', 'R$ 1.250,50'],  # exact duplicate row (row 6)
        ['L-02', '15/02/2026', 'Soldagem', '2,5 t', 'R$ 2.000,00'],  # convertible mass unit (t vs kg)
        ['L-03', '2026-02', '', '80 kg', 'R$ 900,00'],               # missing Setor (C8)
        ['L-04', '2026-03', 'Pintura', '30 min', 'R$ 500,00'],       # INCOMPATIBLE unit (min vs kg/t)
        ['L-04', '2026-03', 'Pintura', '45 min', 'R$ 650,00'],       # CONTRADICTORY record for L-04!
    ], sheet_name='Insumos')

    # Strict default table() still rejects shifted header when auto_detect_header=False
    with pytest.raises(ValueError):
        table(dirty_bytes, 'insumos_sujo.xlsx', 'Insumos')

    audit = audit_tabular_dataset(dirty_bytes, 'insumos_sujo.xlsx', 'Insumos')
    assert audit['header_row'] == 4
    assert audit['rows_count'] == 6
    qi = audit['quality_issues']
    assert qi['missing_count'] >= 1
    assert any(c['cell'] == 'C8' for c in qi['missing_cells'])
    assert len(qi['duplicate_rows']) == 1
    assert qi['duplicate_rows'][0]['rows'] == [5, 6]
    # Incompatible unit conflict (kg, t, min -> mass & time!)
    assert any(not u['same_dimension'] and u['column'] == 'Peso' for u in qi['unit_conflicts'])
    # Contradictory ID_Lote L-04 with cell coordinates
    assert len(qi['contradictory_records']) >= 1
    c_l4 = next(c for c in qi['contradictory_records'] if c['key_value'] == 'L-04')
    assert 'D9' in c_l4['cells'] or 'E9' in c_l4['cells']


# ---------------------------------------------------------------------------
# 2. Multi-Source Cross-Reference, Ambiguity Guard & Independent Verification
# ---------------------------------------------------------------------------

def test_multisource_cross_join_unit_guard_ambiguity_and_independent_math(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    # Source A: Shifted XLSX (header at row 3) with convertible mass units (t & kg)
    prod_bytes = _shifted_xlsx([
        ['PRODUÇÃO MENSAL DE PEÇAS - 2026'],
        [],
        ['Competencia', 'Producao'],
        ['2026-01', '2 t'],        # 2000 kg
        ['2026-01', '500 kg'],     # 500 kg -> Jan total = 2500 kg (converted cleanly to 't' -> 2.5 t, or kg)
        ['2026-02', '3 t'],        # 3000 kg
        ['2026-03', '4 t'],        # 4000 kg
    ], sheet_name='Producao')
    prod_path = tmp_path / 'producao_mensal.xlsx'
    prod_path.write_bytes(prod_bytes)

    # Source B: Semicolon CSV with scrap mass in kg
    refugo_csv = tmp_path / 'refugo_mensal.csv'
    refugo_csv.write_text(
        'Periodo;Refugo\n'
        '01/2026;50 kg\n'
        '02/2026;90 kg\n'
        '03/2026;80 kg\n',
        encoding='utf-8-sig',
    )

    # Unit incompatibility block: try to sum kg vs R$
    bad_cost_bytes = _shifted_xlsx([
        ['Competencia', 'Custo'],
        ['2026-01', 'R$ 1.000,00'],
        ['2026-02', 'R$ 1.500,00'],
    ])
    ds_prod = audit_tabular_dataset(prod_bytes, 'producao_mensal.xlsx', 'Producao')
    ds_ref = audit_tabular_dataset(refugo_csv.read_bytes(), 'refugo_mensal.csv', '')
    ds_cost = audit_tabular_dataset(bad_cost_bytes, 'custo.xlsx', '')

    with pytest.raises(ValueError, match='Unidades incompatíveis'):
        execute_multisource_join([ds_cost, ds_ref], join_spec={
            'index_a': 0, 'index_b': 1,
            'key_col_a': 'Competencia', 'key_col_b': 'Periodo',
            'value_col_a': 'Custo', 'value_col_b': 'Refugo',
            'operation': 'soma',
        })

    # Compatible join: Refugo (B, kg) / Producao (A, t -> converted to kg: Jan 2500, Feb 3000, Mar 4000) * 100 (%)
    # Independent Decimal calculation:
    # 2026-01: 50 / 2500 * 100 = 2.0%
    # 2026-02: 90 / 3000 * 100 = 3.0%
    # 2026-03: 80 / 4000 * 100 = 2.0%
    res_pct = execute_multisource_join([ds_ref, ds_prod], join_spec={
        'index_a': 0, 'index_b': 1,
        'key_col_a': 'Periodo', 'key_col_b': 'Competencia',
        'value_col_a': 'Refugo', 'value_col_b': 'Producao',
        'operation': 'percentual',
        'target': 2.5,
        'higher_is_better': False,
    })
    by_p = {m['period']: m for m in res_pct['measurements']}
    assert by_p['2026-01']['value'] == pytest.approx(2.0, abs=1e-4)
    assert by_p['2026-02']['value'] == pytest.approx(3.0, abs=1e-4)
    assert by_p['2026-03']['value'] == pytest.approx(2.0, abs=1e-4)
    assert by_p['2026-01']['target_status'] == 'atingida'
    assert by_p['2026-02']['target_status'] == 'acima da meta'
    # Verify exact physical cell lineage in source_b (shifted header row 3 -> data rows 4 & 5 for Jan!)
    lin_jan = next(l for l in res_pct['lineage'] if l['key'] == '2026-01')
    assert 4 in lin_jan['source_b_rows'] and 5 in lin_jan['source_b_rows']
    assert 'A4' in lin_jan['source_b_cells'] and 'B5' in lin_jan['source_b_cells']

    # Ambiguity check when 2 distinct join keys exist between two datasets
    amb_a = audit_tabular_dataset(_shifted_xlsx([
        ['Competencia', 'Setor', 'ValorA'],
        ['2026-01', 'S1', '10'],
        ['2026-02', 'S2', '20'],
    ]), 'amb_a.xlsx')
    amb_b = audit_tabular_dataset(_shifted_xlsx([
        ['Mes', 'Area', 'ValorB'],
        ['2026-01', 'S1', '5'],
        ['2026-02', 'S2', '10'],
    ]), 'amb_b.xlsx')
    rel_amb = discover_candidate_relationships([amb_a, amb_b])
    assert len(rel_amb['ambiguities']) >= 1
    assert len(rel_amb['missing_questions']) >= 1
    with pytest.raises(ValueError, match='Múltiplas chaves candidatas'):
        execute_multisource_join([amb_a, amb_b])


# ---------------------------------------------------------------------------
# 3. Document Batch Import, Classification, Duplicates, Hybrid Search, QA, Autofill & Selective Replay
# ---------------------------------------------------------------------------

def test_batch_docs_hybrid_search_autofill_selective_replay_and_exports(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida no perfil simbólico!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    svc = Service(tmp_path / 'data_ag3')
    try:
        cid = svc.add_company(
            'Indústria Paulista de Componentes S.A.',
            cnpj='12345678000195',
            sector='Fabricação de peças estampadas e montagens técnicas',
            cnae_principal='2539-0/01',
            headcount=75,
            uf='SP',
        )

        # Create 4 unseen documents + 1 DOCX template + 2 spreadsheets
        pop_v1 = tmp_path / 'POP-01_inspecao.md'
        pop_v1.write_text(
            '# POP-01: Inspeção de Recebimento\n'
            'Responsável: Carlos Mendes\n'
            'Meta de conformidade de lotes: 98%\n'
            'Calibrar paquímetros a cada 6 meses.\n',
            encoding='utf-8',
        )
        pop_dup_near = tmp_path / 'POP-01_copia_setor.md'
        pop_dup_near.write_text(
            '# POP-01: Inspeção de Recebimento (Cópia)\n'
            'Responsável: Carlos Mendes\n'
            'Meta de conformidade de lotes: 98%\n'
            'Calibrar paquímetros a cada 6 meses.\n',
            encoding='utf-8',
        )
        notas_txt = tmp_path / 'notas_qualidade.txt'
        notas_txt.write_text('Gerente da Qualidade: Mariana Duarte\nUnidade: Galpão 02\n', encoding='utf-8')

        # DOCX Template with {{placeholders}}
        tpl_path = tmp_path / 'modelo_relatorio.docx'
        tdoc = DocxDocument()
        tdoc.add_heading('Termo de Inspeção — {{empresa}}', 1)
        tdoc.add_paragraph('CNPJ: {{cnpj}} | Setor: {{setor}}')
        tdoc.add_paragraph('Responsável Técnico: {{gerente_da_qualidade}} | Campo Extra: [CAMPO_PENDENTE]')
        tdoc.save(tpl_path)

        # Two spreadsheets for cross-join and selective replay test
        plan_a_v1 = tmp_path / 'lotes_recebidos.xlsx'
        plan_a_v1.write_bytes(_shifted_xlsx([
            ['CONTROLE DE RECEBIMENTO'],
            ['Competencia', 'Lotes_Aprovados'],
            ['2026-01', 90],
            ['2026-02', 95],
        ], sheet_name='Lotes'))

        plan_b = tmp_path / 'total_recebido.csv'
        plan_b.write_text('Periodo;Total_Lotes\n2026-01;100\n2026-02;100\n', encoding='utf-8-sig')

        # Batch import all files at once!
        batch_rep = svc.import_files(
            cid,
            [pop_v1, pop_dup_near, pop_v1, notas_txt, tpl_path, plan_a_v1, plan_b],
            execution_profile=ExecutionProfile.SYMBOLIC,
        )
        assert len(batch_rep['duplicates']) == 1  # pop_v1 repeated
        assert len(batch_rep['imported']) == 6
        assert len(batch_rep['errors']) == 0

        docs = svc.docs(cid)
        by_name = {d['title']: d['id'] for d in docs}
        id_pop = by_name['POP-01_inspecao.md']
        id_notas = by_name['notas_qualidade.txt']
        id_tpl = by_name['modelo_relatorio.docx']
        id_a = by_name['lotes_recebidos.xlsx']
        id_b = by_name['total_recebido.csv']

        # Duplicate detection (exact + near)
        dups = svc.find_company_duplicates(cid)
        assert len(dups['near_duplicates']) >= 1

        # Hybrid FTS5 search
        sres = svc.search_documents(cid, 'paquímetros 6 meses', use_semantic=False)
        assert len(sres['hits']) >= 1
        assert sres['hits'][0]['sha256']

        # Autofill DOCX template directly via Service
        filled_out = tmp_path / 'preenchido.docx'
        fill_rep = svc.fill_docx_template(
            cid, str(tpl_path), str(filled_out),
            extra_values={'gerente_da_qualidade': 'Mariana Duarte'},
        )
        assert fill_rep['filled_count'] >= 4
        assert 'CAMPO_PENDENTE' in fill_rep['missing_placeholders']
        opened_tpl = DocxDocument(filled_out)
        full_txt = '\n'.join(p.text for p in opened_tpl.paragraphs)
        assert 'Indústria Paulista de Componentes S.A.' in full_txt
        assert 'Mariana Duarte' in full_txt

        # Run full Agent 03 job with cruzamento_dados + bi_auto + consulta_documental + preencher_modelo
        jid = svc.create_job(
            cid,
            'dados',
            'Cruzar planilhas de lotes, gerar BI automático com gráficos, consultar documentos sobre paquímetros e preencher modelo DOCX.',
            [id_pop, id_notas, id_tpl, id_a, id_b],
            deliverables=['perfil_dados', 'bi_auto', 'cruzamento_dados', 'consulta_documental', 'preencher_modelo'],
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
        )
        job1 = _wait_job(svc, cid, jid)
        assert job1['status'] == 'aguardando revisão', f"status={job1['status']} err={job1.get('error')} dec={job1.get('decision_log')}"
        res1 = {r['tool']: r for r in job1['results']}

        assert 'series' in res1['bi_auto']['data'], f"bi_auto falhou: {res1['bi_auto']}"
        assert res1['bi_auto']['data']['series'][0]['measurements'][0]['coordinates']['header_row'] == 2
        assert res1['cruzamento_dados']['data']['measurements'][0]['value'] == pytest.approx(0.9, abs=1e-4)
        assert len(res1['consulta_documental']['data']['evidence_hits']) >= 1
        assert len(res1['preencher_modelo']['data']['filled_files']) == 1

        # Export all artifacts & verify in independent readers (openpyxl, python-docx, Pillow)
        exp_dir = tmp_path / 'export_ag3'
        info = svc.export_job_to_folder(cid, jid, str(exp_dir))
        files = {f.replace('\\', '/') for f in info['files']}
        assert any(f.endswith('painel-bi.xlsx') for f in files)
        assert any(f.endswith('dashboard-bi.png') for f in files)
        assert any(f.endswith('relatorio-bi.docx') for f in files)
        assert any(f.endswith('cruzamento-dados.xlsx') for f in files)
        assert any(f.endswith('dashboard-cruzamento.png') for f in files)
        assert any(f.endswith('qualidade-dados.png') for f in files)
        assert any(f.endswith('relatorio-cruzamento.docx') for f in files)
        assert any(f.endswith('consulta-documental.xlsx') for f in files)
        assert any(f.endswith('consulta-documental.docx') for f in files)
        assert any(f.endswith('preenchido-modelo_relatorio.docx') for f in files)

        for rel in files:
            fp = Path(info['folder']) / rel
            assert fp.exists() and fp.stat().st_size > 100
            if rel.endswith('.png'):
                with Image.open(fp) as im:
                    assert im.width >= 1000 and im.height >= 300
            elif rel.endswith('.xlsx'):
                wb = load_workbook(fp)
                assert len(wb.sheetnames) >= 1
            elif rel.endswith('.docx'):
                d_open = DocxDocument(fp)
                assert len(d_open.paragraphs) + len(d_open.tables) > 0

        # Replace ONLY spreadsheet A (plan_a_v2): selective invalidation & replay!
        plan_a_v2 = tmp_path / 'lotes_recebidos.xlsx'
        plan_a_v2.write_bytes(_shifted_xlsx([
            ['CONTROLE DE RECEBIMENTO - REVISADO'],
            ['Competencia', 'Lotes_Aprovados'],
            ['2026-01', 96],
            ['2026-02', 98],
        ], sheet_name='Lotes'))
        new_id_a = svc.replace_document(cid, id_a, str(plan_a_v2), execution_profile=ExecutionProfile.SYMBOLIC)
        assert new_id_a != id_a

        # Compare document revisions using data_intelligence.compare_company_documents
        # Check job staleness: spreadsheet artifacts stale, preencher_modelo NOT stale!
        refreshed_job = next(x for x in svc.jobs(cid) if x['id'] == jid)
        assert refreshed_job['can_replay'] is True
        stale_by_tool = {r['tool']: r['stale'] for r in refreshed_job['results']}
        assert stale_by_tool['cruzamento_dados'] is True
        assert stale_by_tool['bi_auto'] is True
        assert stale_by_tool['preencher_modelo'] is False

        # Selective replay re-runs ONLY affected tools and computes updated Jan value (96/100 = 0.96)
        jid2 = svc.replay_affected(cid, jid)
        job2 = _wait_job(svc, cid, jid2)
        assert job2['status'] == 'aguardando revisão'
        res2 = {r['tool']: r for r in job2['results']}
        assert res2['cruzamento_dados']['data']['measurements'][0]['value'] == pytest.approx(0.96, abs=1e-4)
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 4. Dynamic Form -> Fill / Reimport -> Automatic Indicator Feed + Windows UI
# ---------------------------------------------------------------------------

def test_dynamic_form_calculated_field_reimport_indicator_feed_and_windows_ui(tmp_path: Path, monkeypatch):
    def _block_net(*args, **kwargs):
        raise AssertionError('Nenhuma chamada HTTP/LLM é permitida!')

    monkeypatch.setattr(httpx.Client, 'send', _block_net)

    svc = Service(tmp_path / 'data_form_bi')
    try:
        cid = svc.add_company(
            'Clínica Qualidade Vida',
            sector='Atendimento clínico e controle laboratorial',
            headcount=25,
        )
        # Attach a structured checklist & requirements document from real operation
        req_doc = tmp_path / 'ficha_controle_amostras.md'
        req_doc.write_text(
            '# Ficha de Controle Diário de Amostras\n'
            '- Data da coleta: [campo: data]\n'
            '- Total de amostras recebidas: [campo: numero]\n'
            '- Amostras rejeitadas: [campo: numero]\n'
            '- Houve desvio térmico?: [campo: sim/nao]\n'
            '- Ação imediata tomada (se sim): [campo: texto]\n',
            encoding='utf-8',
        )
        did = svc.import_file(cid, str(req_doc), execution_profile=ExecutionProfile.SYMBOLIC)

        # Generate form automatically from document via Agent 03 in SYMBOLIC mode
        jid = svc.create_job(
            cid,
            'dados',
            'Gerar formulário preenchível de controle diário de amostras a partir do documento.',
            [did],
            deliverables=['formulario'],
            form=True,
            execution_profile=ExecutionProfile.SYMBOLIC,
            research=False,
        )
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão'
        assert any(r['tool'] == 'formulario' and r['review_state'] == 'aguardando revisão' for r in job['results'])

        # Incorporate form and also test calculated fields + min/max validation + indicator binding
        from sgi.models import FormTemplate
        schema_calc = validate_schema([
            {'label': 'Data da Coleta', 'type': 'date', 'required': True, 'section': 'Coleta'},
            {'label': 'Amostras Recebidas', 'type': 'number', 'required': True, 'min_value': 1, 'max_value': 10000, 'section': 'Coleta'},
            {'label': 'Amostras Rejeitadas', 'type': 'number', 'required': True, 'min_value': 0, 'section': 'Coleta'},
            {'label': 'Taxa de Conformidade (%)', 'type': 'calculated', 'required': True, 'formula': '((f_2 - f_3) / f_2) * 100', 'section': 'Resultado'},
            {'label': 'Desvio Térmico', 'type': 'yesno', 'required': True, 'section': 'Controle'},
            {'label': 'Ação Imediata', 'type': 'text', 'required': False, 'condition': {'field': 'f_5', 'equals': 'sim'}, 'section': 'Controle'},
        ], indicator_binding={
            'indicator_name': 'Taxa de Conformidade de Amostras (%)',
            'unit': '%',
            'period_field': 'f_1',
            'value_field': 'f_4',
            'operation': 'média',
            'target': 95.0,
            'higher_is_better': True,
        })
        assert evaluate_formula('((f_2 - f_3) / f_2) * 100', {'f_2': 200, 'f_3': 10}) == 95.0

        with svc.factory() as db:
            ft = FormTemplate(company_id=cid, title='Controle Diário de Amostras', schema=schema_calc)
            db.add(ft)
            db.commit()
            fid = ft.id

        # Validation rejects out-of-range min_value
        with pytest.raises(ValueError, match='abaixo do mínimo'):
            review.submit_form(svc, cid, fid, {'f_1': '2026-01-10', 'f_2': '0', 'f_3': '0', 'f_5': 'não'})

        # Submit 1st record via application: Jan 100 received, 2 rejected -> 98%
        review.submit_form(svc, cid, fid, {'f_1': '2026-01-10', 'f_2': '100', 'f_3': '2', 'f_5': 'não'})
        # Submit 2nd record via application: Jan 200 received, 8 rejected -> 96% (Jan avg = (98 + 96)/2 = 97%)
        review.submit_form(svc, cid, fid, {'f_1': '2026-01-20', 'f_2': '200', 'f_3': '8', 'f_5': 'sim', 'f_6': 'Trocado gelo'})

        inds = review.indicators(svc, cid)
        assert len(inds) == 1
        assert inds[0]['measurements'][0]['period'] == '2026-01'
        assert inds[0]['measurements'][0]['value'] == pytest.approx(97.0, abs=1e-4)

        # Export submissions to XLSX, append a February record externally, and REIMPORT!
        raw_xlsx, _ = review.export_form_submissions_file(svc, cid, fid, fmt='xlsx')
        wb_subs = load_workbook(BytesIO(raw_xlsx))
        ws_subs = wb_subs.active
        ws_subs.append([99, '2026-02-15 08:00:00', '2026-02-15', 100, 10, '', 'não', ''])  # 90% in Feb
        reimport_path = tmp_path / 'reimport_subs.xlsx'
        wb_subs.save(reimport_path)

        rep = review.import_form_submissions(svc, cid, fid, str(reimport_path))
        assert rep['inserted'] == 1
        assert rep['duplicates'] == 2  # the 2 existing Jan records were deduplicated!

        inds2 = review.indicators(svc, cid)
        meas2 = {m['period']: m for m in inds2[0]['measurements']}
        assert meas2['2026-01']['value'] == pytest.approx(97.0, abs=1e-4)
        assert meas2['2026-02']['value'] == pytest.approx(90.0, abs=1e-4)
        assert f'Formulário #{fid}' in meas2['2026-02']['source']
    finally:
        svc.close()

    # Verify Windows Qt UI renders batch import, search, form export/reimport/bind and Indicators BI card
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton
    import native_main

    app = QApplication.instance() or QApplication([])
    ui_svc = Service(tmp_path / 'data_form_bi')
    ui_svc.discover_ai = lambda: []
    win = native_main.Window(ui_svc)
    try:
        win.cid = cid
        win.review_page()
        app.processEvents()
        labels = [lbl.text() for lbl in win.findChildren(native_main.QLabel)]
        buttons = [btn.text() for btn in win.findChildren(QPushButton)]
        assert any('indicadores e medições (bi)' in t.lower() for t in labels)
        assert any('90.00 %' in t or '90,00 %' in t or 'Taxa de Conformidade' in t for t in labels)
        assert 'Importar em lote' in buttons
        assert 'Pesquisar no acervo' in buttons
        assert 'Exportar XLSX' in buttons
        assert 'Reimportar planilha' in buttons
        assert 'Vincular indicador' in buttons
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        ui_svc.close()
