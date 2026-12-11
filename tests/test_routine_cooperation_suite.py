"""Acceptance suite for Professional Routine Automation & 4-Domain Cooperation."""
from __future__ import annotations

from datetime import date
import os
from pathlib import Path
import time

import pytest
from sqlalchemy import select

from sgi.models import AuditPlan, ConsultationJob, CorrectiveAction, Finding
from sgi.native_service import Service
from sgi.routine_coordinator import measure_automation_metrics


def _wait_job(svc: Service, cid: int, jid: int, timeout: float = 25.0) -> dict:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = next((j for j in svc.jobs(cid) if j['id'] == jid), None)
        if last and last['status'] in ('aguardando revisão', 'pausado', 'cancelado'):
            return last
        time.sleep(0.05)
    pytest.fail(f'Trabalho #{jid} não concluiu no prazo. Último estado: {last}')


def _seed_unseen_coldchain_docs(folder: Path) -> tuple[Path, Path]:
    pop_file = folder / 'pop_cadeia_frio_rev1.md'
    pop_file.write_text(
        """# Recebimento e Controle de Temperatura em Câmara Fria
Todos os lotes refrigerados de insumos farmacêuticos e vacinas devem ser recebidos entre 2°C e 8°C com conferência imediata em termômetro calibrado e registro no formulário FQ-FRIO-01.
- Conferir certificado de calibração vigente do termômetro digital
- Registrar temperatura na entrada, lote, fornecedor e responsável
- Segregar em quarentena qualquer carga acima de 8°C ou abaixo de 2°C

# Monitoramento Contínuo e Resposta a Excursão Térmica
Sensores de temperatura realizam leitura contínua a cada 15 minutos com alarme sonoro e registro diário validado pela garantia da qualidade. Em excursão térmica, a equipe aciona o plano de contingência, transfere lotes críticos para câmara reserva e abre registro de não conformidade imediato.
- Verificar alarmes e gráficos de temperatura em cada troca de turno
- Transferir insumos para câmara reserva validada em caso de falha elétrica
- Registrar desvio e investigar causa raiz antes de qualquer liberação de lote

# Segurança Operacional em Câmara Fria e EPIs Térmicos
O acesso à câmara fria exige vestimenta térmica adequada (jaqueta, luvas e bota isolante), inspeção da trava antipânico interna da porta e respeito ao tempo máximo de permanência com pausa de recuperação térmica.
- Inspecionar trava antipânico interna antes de fechar a porta da câmara
- Utilizar conjunto térmico completo fornecido e registrado em ficha de EPI
""",
        encoding='utf-8',
    )
    kpi_file = folder / 'indicadores_cadeia_frio.csv'
    kpi_file.write_text(
        'mes;conformidade_termica;desvios_abertos\n'
        '2026-09;98.5;1\n'
        '2026-10;94.0;4\n'
        '2026-11;87.2;9\n',
        encoding='utf-8',
    )
    return pop_file, kpi_file


# ---------------------------------------------------------------------------
# 1. Five Unseen Triggers & Different Dynamic Cooperation Orders (No Fixed Order)
# ---------------------------------------------------------------------------

def test_five_triggers_produce_distinct_dynamic_cooperation_and_metrics(tmp_path):
    svc = Service(tmp_path / 'coop_data')
    try:
        cid = svc.add_company(
            'BioFrio Distribuição Logística Ltda',
            sector='Logística Farmacêutica Refrigerada',
            description='Armazenagem em câmara fria com monitoramento térmico contínuo e movimentação elétrica.',
            headcount=42,
        )
        pop_file, kpi_file = _seed_unseen_coldchain_docs(tmp_path)
        doc_pop = svc.import_file(cid, pop_file)
        doc_kpi = svc.import_file(cid, kpi_file)
        assert doc_pop and doc_kpi

        scenarios = [
            (
                'auditoria',
                'A partir da auditoria interna de cadeia de frio, gerar plano de ação 5W2H, análise 8D e treinamento de 2 horas para operadores',
                [doc_pop],
            ),
            (
                'documento',
                'Analisar documento revisado do procedimento de câmara fria, gerar consulta documental, procedimento estruturado e treinamento de 2 horas',
                [doc_pop],
            ),
            (
                'indicador',
                'A partir da planilha de indicadores de conformidade térmica, analisar desvios, gerar 5W2H e formulário de coleta contínua',
                [doc_pop, doc_kpi],
            ),
            (
                'alteracao_normativa',
                'Avaliar alteração normativa e enquadramento de NRs para câmara fria, atualizar GRO/PGR, roteiro de inspeção SST e plano 5W2H',
                [doc_pop],
            ),
            (
                'treinamento',
                'Necessidade de treinamento de 2 horas sobre controle de câmara fria com formulário de verificação pós-curso',
                [doc_pop],
            ),
        ]

        seen_orders: dict[str, list[str]] = {}
        seen_lead_agents: dict[str, str] = {}
        metrics_all: dict[str, dict] = {}

        for expected_trigger, prompt_txt, docs_sel in scenarios:
            t0 = time.monotonic()
            started = svc.start_cooperative_work(
                cid,
                prompt_txt,
                doc_ids=docs_sel,
                ai=False,
                guided_answers={'course_audience': 'Operadores de Câmara Fria'},
                facts={'NR-06': 'sim', 'NR-11': 'sim'},
            )
            plan = started['plan']
            assert plan['trigger'] == expected_trigger, f'Esperado gatilho {expected_trigger}, obtido {plan["trigger"]}'
            assert started['job_id'] is not None
            job = _wait_job(svc, cid, started['job_id'])
            elapsed = time.monotonic() - t0

            assert job['status'] == 'aguardando revisão', f'{expected_trigger}: {job}'
            rev = svc.consolidated_review(cid, started['job_id'])
            assert rev['domains_count'] >= 2, f'{expected_trigger} deve envolver >= 2 domínios'
            assert len(rev['cross_domain_links']) >= 1, f'{expected_trigger} deve registrar vínculos entre domínios'

            seen_orders[expected_trigger] = rev['steps_executed']
            seen_lead_agents[expected_trigger] = plan['agents_sequence'][0]
            m = measure_automation_metrics(plan, rev, elapsed_seconds=elapsed, human_clicks=2, human_interventions=1)
            assert m['time_saved_pct'] > 80.0
            assert m['questions_asked'] == 0
            assert m['rework_events'] == 0
            metrics_all[expected_trigger] = m

        # Prove NO single hardcoded sequence: at least 4 distinct execution sequences & all 4 agents lead!
        assert len({tuple(v) for v in seen_orders.values()}) == 5
        assert seen_lead_agents['auditoria'] == 'agente_01_iso'
        assert seen_lead_agents['alteracao_normativa'] == 'agente_02_sst'
        assert seen_lead_agents['indicador'] == 'agente_03_dados'
        assert seen_lead_agents['treinamento'] == 'agente_04_ensino'
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 2. Watch Folder, Assisted Onboarding, Deduplication, Revision & 4-Domain Impact
# ---------------------------------------------------------------------------

def test_watch_folder_onboarding_revision_detection_and_cross_domain_impacts(tmp_path):
    watch_dir = tmp_path / 'pasta_autorizada_cliente'
    watch_dir.mkdir()
    pop_v1, kpi_file = _seed_unseen_coldchain_docs(watch_dir)
    # Drop an MS Office temp lock file that MUST be ignored
    (watch_dir / '~$temp_lock.docx').write_bytes(b'lock')

    svc = Service(tmp_path / 'watch_data')
    try:
        # Assisted onboarding + automatic initial watch folder sync
        onboard = svc.assisted_company_onboarding(
            '11.222.333/0001-81',
            sector='Logística Farmacêutica',
            description='Operação de cadeia de frio',
            watch_folder=str(watch_dir),
            lookup_fn=lambda digits: {
                'name': 'FrioMed Logística Integrada S.A.',
                'cnpj': digits,
                'sector': 'Armazenagem Frigorificada',
                'cnae_principal': '5211-7/99',
                'uf': 'SP',
            },
        )
        cid = onboard['company_id']
        assert onboard['enriched_from_lookup'] is True
        assert onboard['name'] == 'FrioMed Logística Integrada S.A.'
        assert len(onboard['initial_sync']['imported']) == 2
        cats = {x['filename']: x['category'] for x in onboard['initial_sync']['imported']}
        assert cats[pop_v1.name] == 'procedimento'
        assert cats[kpi_file.name] == 'planilha'

        # Second sync with unchanged files -> 100% deduplicated, 0 re-imports
        sync_dup = svc.sync_watch_folders(cid)
        assert len(sync_dup['imported']) == 0
        assert len(sync_dup['duplicates_skipped']) == 2

        # Run a cooperative job (audit + 5W2H + course) and batch-incorporate drafts in 1 click!
        started = svc.start_cooperative_work(
            cid,
            'A partir da auditoria de cadeia de frio, elaborar 5W2H e curso de 2 horas para operadores',
            ai=False,
            guided_answers={'course_audience': 'Operadores de Câmara Fria'},
        )
        job = _wait_job(svc, cid, started['job_id'])
        assert job['status'] == 'aguardando revisão'

        batch = svc.batch_incorporate(cid, started['job_id'], 'Consultora Beatriz')
        assert len(batch['incorporated']) >= 2  # nc_5w2h + curso incorporated in 1 consolidated step!

        # Now drop REVISED version of the POP into the watched folder!
        pop_v2 = watch_dir / 'pop_cadeia_frio_rev2.md'
        pop_v2.write_text(
            pop_v1.read_text(encoding='utf-8')
            + '\n# Nova Exigência de Dupla Checagem Rev 2\n'
            'A partir da revisão 2, toda excursão térmica acima de 10 minutos exige bloqueio automático do lote no WMS.\n',
            encoding='utf-8',
        )
        sync_rev = svc.sync_watch_folders(cid)
        assert len(sync_rev['revisions_detected']) == 1
        assert sync_rev['revisions_detected'][0]['filename'] == 'pop_cadeia_frio_rev2.md'
        assert len(sync_rev['impacts']) == 1

        impact = sync_rev['impacts'][0]
        assert impact['total_impacts'] >= 3
        assert len(impact['impacted_jobs']) >= 1
        assert len(impact['impacted_courses']) >= 1
        assert len(impact['impacted_audits']) >= 1
        assert len(impact['event_actions']) >= 2
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 3. Simulated Failure During Long Job + Diagnosis & Preserved Recovery
# ---------------------------------------------------------------------------

def test_long_job_failure_diagnosis_and_recovery_preserves_completed_steps(tmp_path):
    svc = Service(tmp_path / 'recovery_data')
    try:
        cid = svc.add_company('Planta MetalFrio', sector='Industrial', description='Câmaras e manutenção')
        pop_file, _ = _seed_unseen_coldchain_docs(tmp_path)
        doc_id = svc.import_file(cid, pop_file)

        started = svc.start_cooperative_work(
            cid,
            'A partir da auditoria de cadeia de frio, elaborar 5W2H e treinamento de 2 horas',
            doc_ids=[doc_id],
            ai=False,
        )
        jid = started['job_id']
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão'
        assert len(job['results']) >= 3

        # Simulate a real mid-execution crash after step 2 (preserving first 2 valid results!)
        with svc.factory() as db:
            jrow = db.get(ConsultationJob, jid)
            orig_steps = list(jrow.steps)
            jrow.results = list(jrow.results[:2])
            jrow.cursor = 2
            jrow.status = 'pausado'
            jrow.last_error = 'Falha operacional simulada na etapa 3 (queda de energia/processo interrompido)'
            jrow.run_token = None
            db.commit()

        diag = svc.diagnose_job_failure(cid, jid)
        assert diag['status'] == 'pausado'
        assert diag['can_resume'] is True
        assert diag['preserved_valid_results'] == 2
        assert diag['failed_step'] == orig_steps[2]

        rec = svc.recover_job(cid, jid)
        assert rec['recovered'] is True
        assert rec['resumed_at_cursor'] == 2

        recovered_job = _wait_job(svc, cid, jid)
        assert recovered_job['status'] == 'aguardando revisão'
        assert len(recovered_job['results']) == len(orig_steps)
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 4. Radar, Recurring Routines, Organized Deliverables (.ics + .eml) & Minimal Questions
# ---------------------------------------------------------------------------

def test_radar_recurring_routines_organized_deliverables_ics_eml_and_indispensable_questions(tmp_path):
    svc = Service(tmp_path / 'radar_data')
    try:
        cid = svc.add_company('Indústria SolNascente', sector='Alimentos', description='Envase e qualidade')

        # Indispensable-only question check: asking for indicator analysis with zero spreadsheets
        plan_missing = svc.plan_cooperative_work(cid, 'Analisar planilha de indicadores de refugo mensal e metas')
        assert len(plan_missing['indispensable_questions']) == 1
        assert plan_missing['indispensable_questions'][0]['key'] == 'spreadsheet_input'

        pop_file, kpi_file = _seed_unseen_coldchain_docs(tmp_path)
        svc.import_file(cid, pop_file)
        svc.import_file(cid, kpi_file)

        # Seed overdue corrective action & recurring routine
        with svc.factory() as db:
            f = Finding(company_id=cid, title='Excursão térmica sem bloqueio', severity='alta', status='aberto')
            db.add(f)
            db.flush()
            db.add(CorrectiveAction(
                company_id=cid,
                finding_id=f.id,
                title='Instalar alarme redundante na câmara 02',
                owner='Eng. Marcos',
                due_date='2026-11-15',
                status='em andamento',
                efficacy_verified=False,
            ))
            db.commit()

        rt = svc.add_recurring_routine(
            cid,
            'Revisão Mensal de Indicadores e Ações',
            'A partir da planilha de indicadores, atualizar BI e plano 5W2H de desvios',
            cadence_days=30,
            next_due_date='2026-12-01',
        )
        radar = svc.routine_radar(cid, reference_date=date(2026, 12, 2))
        assert len(radar['overdue_actions']) == 1
        assert len(radar['due_routines']) == 1
        assert radar['total_alerts'] >= 2

        # Export RFC 5545 .ics calendar
        ics_path = tmp_path / 'agenda.ics'
        ics_txt = svc.export_deadlines_ics(cid, str(ics_path))
        assert ics_path.is_file()
        assert 'BEGIN:VCALENDAR' in ics_txt and 'BEGIN:VEVENT' in ics_txt and 'Instalar alarme redundante' in ics_txt

        # Prepare recurring routine automatically in 1 click
        prep = svc.prepare_recurring_routine(cid, rt['id'])
        assert prep['job_id'] is not None
        job = _wait_job(svc, cid, prep['job_id'])
        assert job['status'] == 'aguardando revisão'

        # Organize deliverables by domain + ICS + EML review draft
        org = svc.organize_job_deliverables(cid, prep['job_id'], target_dir=tmp_path / 'entregas_lote')
        org_root = Path(org['organized_folder'])
        assert (org_root / '00-Resumo-Executivo-e-Revisao' / 'INDICE-ENTREGAS.txt').is_file()
        assert (org_root / '00-Resumo-Executivo-e-Revisao' / 'revisao-consolidada.json').is_file()
        assert (org_root / '00-Resumo-Executivo-e-Revisao' / 'agenda-prazos-sgi.ics').is_file()
        eml_path = org_root / '00-Resumo-Executivo-e-Revisao' / 'rascunho-comunicado-revisao.eml'
        assert eml_path.is_file()
        assert 'PENDENTE_APROVACAO_HUMANA' in eml_path.read_text(encoding='utf-8')
        assert '03-Documentos-Dados-e-BI' in org['domains']
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 5. Windows Desktop UI: Unified Cooperative Bar, Routine Page & Consolidated Review
# ---------------------------------------------------------------------------

def test_desktop_ui_cooperative_bar_routine_page_and_consolidated_review(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QLabel, QTableWidget
    import native_main
    from native_routine_ui import consolidated_review_dialog

    app = QApplication.instance() or QApplication([])
    svc = Service(tmp_path / 'ui_routine_data')
    monkeypatch.setattr(svc, 'discover_ai', lambda: [])

    cid = svc.add_company('BioFrio UI Ltda', sector='Logística', description='Câmara fria')
    pop_file, _ = _seed_unseen_coldchain_docs(tmp_path)
    svc.import_file(cid, pop_file)

    started = svc.start_cooperative_work(
        cid,
        'A partir da auditoria de câmara fria, gerar 5W2H e curso de 2 horas',
        ai=False,
    )
    job = _wait_job(svc, cid, started['job_id'])
    assert job['status'] == 'aguardando revisão'

    win = native_main.Window(svc)
    try:
        win.cid = cid
        win.home()
        app.processEvents()
        home_labels = ' | '.join(lbl.text() for lbl in win.findChildren(QLabel))
        assert 'Trabalho cooperativo' in home_labels
        assert 'Trabalho cooperativo automático' not in home_labels

        win.routine_page()
        app.processEvents()
        rot_labels = ' | '.join(lbl.text() for lbl in win.findChildren(QLabel))
        assert 'Radar de pendências, prazos e impactos' in rot_labels
        assert 'Pastas monitoradas autorizadas' in rot_labels
        assert 'Rotinas recorrentes de consultoria' in rot_labels

        dlg = consolidated_review_dialog(win, cid, started['job_id'])
        try:
            tables = dlg.findChildren(QTableWidget)
            assert len(tables) == 2
            assert tables[0].rowCount() >= 3
            assert tables[1].rowCount() >= 1
        finally:
            dlg.close()
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        svc.close()
        app.processEvents()
