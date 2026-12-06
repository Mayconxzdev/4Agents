"""Acceptance suite for Native Windows UX, Adaptive Editorial Design, Visual QA & Windows Distribution."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

import pytest

from sgi.editorial_design import (
    contrast_ratio,
    render_adaptive_dashboard_html,
    render_editorial_form_pdf,
    render_editorial_handbook_pdf,
    render_editorial_report_pdf,
    render_editorial_slides_pptx,
    render_process_diagram_svg,
    resolve_editorial_profile,
)
from sgi.editorial_qa import (
    audit_editorial_profile_wcag,
    audit_pdf_visual_quality,
    audit_pptx_visual_quality,
)
from sgi.native_service import Service


def _wait_job(svc: Service, cid: int, jid: int, timeout: float = 25.0) -> dict:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = next((j for j in svc.jobs(cid) if j['id'] == jid), None)
        if last and last['status'] in ('aguardando revisão', 'pausado', 'cancelado'):
            return last
        time.sleep(0.05)
    pytest.fail(f'Trabalho #{jid} não concluiu. Último estado: {last}')


# ---------------------------------------------------------------------------
# 1. Adaptive Editorial Profiles & WCAG 2.2 AA Contrast Guarantees
# ---------------------------------------------------------------------------

def test_adaptive_editorial_profiles_vary_by_sector_purpose_audience_and_enforce_wcag():
    pharma = {'name': 'BioFrio Farmacêutica', 'sector': 'Logística Farmacêutica e Cadeia de Frio'}
    metal = {'name': 'AçoSul Usinagem', 'sector': 'Indústria Metalúrgica e Manufatura'}
    agro = {'name': 'VerdeCampo Alimentos', 'sector': 'Indústria de Alimentos e Agronegócio'}
    custom = {'name': 'Cliente Marca Clara', 'sector': 'Serviços', 'brand_color': 'B8E986'}  # intentionally low-contrast pastel

    p_pharma = resolve_editorial_profile(pharma, purpose='apostila_treinamento', audience='operacional')
    p_metal = resolve_editorial_profile(metal, purpose='documento_tecnico_pop', audience='tecnico')
    p_agro = resolve_editorial_profile(agro, purpose='relatorio_executivo', audience='diretoria')
    p_custom = resolve_editorial_profile(custom, purpose='relatorio_executivo', audience='diretoria')

    # Distinct visual identities — never one rigid template!
    assert len({p_pharma.primary, p_metal.primary, p_agro.primary}) == 3
    assert len({p_pharma.cover_style, p_metal.cover_style}) == 2
    assert p_pharma.body_pt > p_agro.body_pt  # operational reading gets larger comfortable body font

    # Even an ultra-light custom brand color is auto-darkened to pass WCAG 2.2 AA
    for prof in (p_pharma, p_metal, p_agro, p_custom):
        qa = audit_editorial_profile_wcag(prof)
        assert qa['passed'], f'Falha WCAG no perfil {prof.sector_key}: {qa["failures"]}'
        assert contrast_ratio(prof.primary, 'FFFFFF') >= 4.5


# ---------------------------------------------------------------------------
# 2. Real-Render Visual QA across PDF, Handbook, PPTX, Form, Dashboard & SVG
# ---------------------------------------------------------------------------

def test_editorial_deliverables_pass_real_render_visual_qa(tmp_path):
    company = {
        'name': 'FrioMed Logística Integrada S.A.',
        'sector': 'Logística Farmacêutica e Armazenagem Frigorificada',
        'cnae_principal': '5211-7/99',
    }

    report_pdf, rep_prof = render_editorial_report_pdf(
        company=company,
        title='Diagnóstico Integrado de Cadeia de Frio e Conformidade SGI',
        subtitle='Avaliação combinada ISO 9001, NR-11, NR-06 e Indicadores Térmicos',
        doc_code='SGI-REL-2026',
        audience='diretoria',
        kpis=[
            {'value': '94,2%', 'label': 'Conformidade térmica'},
            {'value': '4', 'label': 'Domínios integrados'},
            {'value': '2', 'label': 'Ações prioritárias'},
            {'value': '100%', 'label': 'Evidências rastreáveis'},
        ],
        executive_summary='A operação apresenta controle estável na câmara principal e oportunidade imediata de reforço na calibração trimestral.',
        sections=[
            {
                'title': 'Contexto Operacional e Riscos Críticos',
                'paragraphs': ['A unidade movimenta insumos termolábeis entre 2°C e 8°C com monitoramento a cada 15 minutos.'],
                'bullets': [
                    'Padronizar checagem da trava antipânico antes de cada turno.',
                    'Reduzir tempo de resposta a excursão térmica para menos de 10 minutos.',
                ],
                'table': {
                    'headers': ['Frente', 'Situação', 'Prioridade'],
                    'rows': [
                        ['Calibração de sensores', 'Vigente (revisar em 30 dias)', 'Alta'],
                        ['EPI térmico NR-06', 'Entregue com ficha assinada', 'Média'],
                        ['Treinamento operadores', 'Reciclagem programada', 'Alta'],
                    ],
                },
            },
        ],
        chart_spec={
            'title': 'Conformidade Térmica Mensal (%)',
            'labels': ['Jul', 'Ago', 'Set', 'Out', 'Nov'],
            'values': [97.4, 96.8, 98.5, 94.0, 95.6],
        },
        traceability_rows=[['#01', 'pop_cadeia_frio_rev2.md', 'Procedimento vigente verificado']],
    )
    rep_qa = audit_pdf_visual_quality(report_pdf, output_dir=tmp_path / 'qa_report', prefix='relatorio', min_pages=2)
    assert rep_qa['passed'], f'Falhas visuais no relatório PDF: {rep_qa["issues"]}'
    assert rep_qa['page_count'] >= 2

    hb_pdf, _ = render_editorial_handbook_pdf(
        company=company,
        course={
            'title': 'Segurança e Controle Térmico em Câmara Fria',
            'audience': 'Operadores de logística refrigerada',
            'duration_hours': 2.0,
            'objectives': 'Capacitar operadores no controle entre 2°C e 8°C, resposta a excursões e uso correto de EPIs térmicos.',
            'modules': [
                {
                    'title': 'Recebimento e Conferência Térmica',
                    'minutes': 45,
                    'content': 'Todo lote deve ser conferido na doca climatizada.\n- Conferir calibração do termômetro\n- Registrar temperatura e lote',
                    'exercise': 'Simular recebimento com temperatura em 9,1°C e preencher o registro de quarentena.',
                },
                {
                    'title': 'Segurança Pessoal e EPIs em Ambiente Frio',
                    'minutes': 75,
                    'content': 'Nunca entrar na câmara sem conjunto térmico completo.\n- Testar trava antipânico interna\n- Respeitar pausas térmicas',
                    'exercise': 'Inspecionar jaqueta, luva, bota e alarme interno em dupla.',
                },
            ],
            'questions': [
                {'question': 'Qual a faixa térmica padrão de recebimento?', 'options': ['0°C a 4°C', '2°C a 8°C', '10°C a 15°C']},
            ],
        },
    )
    hb_qa = audit_pdf_visual_quality(hb_pdf, output_dir=tmp_path / 'qa_handbook', prefix='apostila', min_pages=2)
    assert hb_qa['passed'], f'Falhas visuais na apostila PDF: {hb_qa["issues"]}'

    form_pdf, _ = render_editorial_form_pdf(
        company=company,
        title='Checklist de Inspeção Diária da Câmara Fria',
        doc_code='FQ-FRIO-01',
        fields=['Data', 'Câmara / Setor', 'Operador Responsável', 'Turno'],
        checklist_items=[
            'Temperatura interna dentro da faixa de 2°C a 8°C',
            'Certificado de calibração do sensor principal vigente',
            'Trava antipânico interna testada e desobstruída',
            'Conjunto de EPI térmico íntegro e disponível na antecâmara',
        ],
        instructions='Preencher no início de cada turno e encaminhar desvios imediatamente à Garantia da Qualidade.',
    )
    form_qa = audit_pdf_visual_quality(form_pdf, output_dir=tmp_path / 'qa_form', prefix='formulario', min_pages=1)
    assert form_qa['passed'], f'Falhas visuais no formulário PDF: {form_qa["issues"]}'

    slides_pptx, _ = render_editorial_slides_pptx(
        company=company,
        title='Segurança e Controle Térmico na Cadeia de Frio',
        subtitle='Treinamento operacional padronizado — FrioMed Logística',
        audience='operacional',
        slides_data=[
            {
                'title': 'Recebimento Controlado (2°C a 8°C)',
                'bullets': [
                    'Conferir certificado de calibração do termômetro digital.',
                    'Registrar lote, fornecedor e temperatura no FQ-FRIO-01.',
                    'Segregar imediatamente cargas fora da faixa térmica.',
                ],
                'kpi_value': '2°C – 8°C',
                'takeaway': 'Nenhuma carga fora de especificação pode ser liberada sem análise da Garantia da Qualidade.',
            },
            {
                'title': 'Proteção Individual e Trava Antipânico',
                'bullets': [
                    'Usar jaqueta, luva e bota térmica registradas em ficha de EPI.',
                    'Testar a trava antipânico interna antes de fechar a porta.',
                    'Cumprir as pausas obrigatórias de recuperação térmica.',
                ],
                'takeaway': 'Segurança pessoal vem antes de qualquer meta de velocidade na movimentação.',
            },
        ],
    )
    pptx_qa = audit_pptx_visual_quality(slides_pptx)
    assert pptx_qa['passed'], f'Falhas visuais nos slides PPTX: {pptx_qa["issues"]}'
    assert pptx_qa['slide_count'] == 5  # Cover + Agenda + 2 Content + Closing
    assert all(s['has_speaker_notes'] for s in pptx_qa['slides'])

    dash_html, _ = render_adaptive_dashboard_html(
        company=company,
        title='Painel Executivo — Cadeia de Frio',
        period_label='Set–Nov/2026',
        kpis=[
            {'label': 'Conformidade térmica', 'value': '95,6%', 'status': 'ok', 'status_label': 'Na meta'},
            {'label': 'Desvios abertos', 'value': '3', 'status': 'warn', 'status_label': 'Acompanhar'},
        ],
        series=[{
            'name': 'Conformidade Térmica (%)',
            'target': 95.0,
            'points': [
                {'label': 'Set/26', 'value': 98.5},
                {'label': 'Out/26', 'value': 94.0},
                {'label': 'Nov/26', 'value': 95.6},
            ],
        }],
        alerts=['Recalibrar sensor reserva da Câmara 2 em até 15 dias.'],
    )
    assert '<svg ' in dash_html and 'http://' not in dash_html and 'https://' not in dash_html

    svg_diag, _ = render_process_diagram_svg(
        company=company,
        process_title='Fluxo de Recebimento Refrigerado',
        steps=[
            {'name': 'Chegada na doca climatizada', 'owner': 'Recebimento'},
            {'name': 'Medição térmica 2°C a 8°C', 'owner': 'Qualidade'},
            {'name': 'Armazenagem e registro FQ-01', 'owner': 'Logística'},
            {'name': 'Monitoramento contínuo 15 min', 'owner': 'Garantia'},
        ],
    )
    assert svg_diag.startswith('<svg ') and 'marker-end="url(#arrow)"' in svg_diag


# ---------------------------------------------------------------------------
# 3. Backup, Restore, Upgrade Snapshot, Rollback, CycloneDX SBOM & Integrity
# ---------------------------------------------------------------------------

def test_backup_upgrade_rollback_sbom_and_integrity_verification(tmp_path):
    data_dir = tmp_path / 'portal_data'
    svc = Service(data_dir)
    try:
        # Simulate prior version 1.2.0 state
        (data_dir / 'release_state.json').write_text(
            json.dumps({'app_name': 'Portal SGI', 'current_version': '1.2.0'}),
            encoding='utf-8',
        )
        cid = svc.add_company('Empresa Antes da Atualização Ltda', sector='Indústria', description='Teste upgrade')
        sample_doc = tmp_path / 'manual_teste.md'
        sample_doc.write_text('# Manual Operacional\nControle de recebimento e inspeção.', encoding='utf-8')
        svc.import_file(cid, sample_doc)

        # Prepare upgrade 1.2.0 -> 2.0.0: must automatically create pre-upgrade snapshot
        upg = svc.prepare_upgrade(target_version='2.0.0')
        assert upg['upgraded'] is True
        assert upg['previous_version'] == '1.2.0'
        assert upg['pre_upgrade_snapshot'] is not None
        assert Path(upg['pre_upgrade_snapshot']['snapshot_path']).is_file()

        # Mutate database after upgrade
        svc.add_company('Empresa Pós-Atualização Temporária', sector='Serviços')
        assert len(svc.companies()) == 2
        svc.close()

        # Perform verified rollback to 1.2.0 pre-upgrade snapshot
        svc2 = Service(data_dir)
        try:
            svc2.close()
            from sgi.windows_distribution import rollback_last_upgrade
            rb = rollback_last_upgrade(data_dir, confirm=True)
            assert Path(rb['rollback_point']).is_dir()
        finally:
            pass

        svc3 = Service(data_dir)
        try:
            names = [c['name'] for c in svc3.companies()]
            assert names == ['Empresa Antes da Atualização Ltda']

            # Hardware diagnostics (offline, zero Office/Docker/Python required)
            diag = svc3.hardware_diagnostics()
            assert diag['offline_ready'] is True
            assert diag['requires_office_install'] is False
            assert diag['requires_docker_install'] is False
            assert len(diag['checks']) >= 6

            # SBOM CycloneDX 1.6 + Third-party Licenses + SHA-256 Integrity Manifest + Tamper detection
            fake_payload = tmp_path / 'fake_dist'
            fake_payload.mkdir()
            (fake_payload / 'PortalSGI.exe').write_bytes(b'MZ-PORTAL-SGI-BINARY')
            (fake_payload / 'LEIA-ME.txt').write_text('Guia Portal SGI', encoding='utf-8')
            fake_setup = tmp_path / 'Portal_SGI_Setup_2.0.0_Windows_x64.exe'
            fake_setup.write_bytes(b'INNO-SETUP-PAYLOAD')

            sbom_rep = svc3.generate_sbom_and_licenses(
                tmp_path / 'sbom_out',
                payload_dir=fake_payload,
                installer_path=fake_setup,
            )
            assert sbom_rep['components_count'] >= 15
            sbom_json = json.loads(Path(sbom_rep['sbom_path']).read_text(encoding='utf-8'))
            assert sbom_json['bomFormat'] == 'CycloneDX'
            assert sbom_json['specVersion'] == '1.6'
            assert Path(sbom_rep['licenses_path']).is_file()
            assert sbom_rep['installer_sha256']

            ver_ok = svc3.verify_distribution_integrity(fake_payload, sbom_rep['manifest_path'])
            assert ver_ok['valid'] is True
            # Manifesto agora protege também SBOM e LICENCAS_TERCEIROS.
            assert ver_ok['verified_files'] == 4
            records = json.loads(Path(sbom_rep['manifest_path']).read_text(encoding='utf-8'))['payload']
            listed_paths = {record['path'] for record in records}
            assert 'LICENCAS_TERCEIROS.txt' in listed_paths
            assert any(path.startswith('sbom-portal-sgi-') for path in listed_paths)

            # Tamper with 1 file and verify integrity catches it
            (fake_payload / 'LEIA-ME.txt').write_text('ARQUIVO ADULTERADO', encoding='utf-8')
            ver_bad = svc3.verify_distribution_integrity(fake_payload, sbom_rep['manifest_path'])
            assert ver_bad['valid'] is False
            assert 'LEIA-ME.txt' in ver_bad['mismatched_files']
        finally:
            svc3.close()
    finally:
        try:
            svc.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 4. Native Windows UX, Global Search, Progressive Disclosure & Accessibility
# ---------------------------------------------------------------------------

def test_native_windows_ux_accessibility_search_diagnostics_and_editorial_export(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QCheckBox, QLabel
    import native_main
    from native_ux_polish import (
        apply_ux_theme,
        backup_rollback_dialog,
        first_run_onboarding_dialog,
        global_search_dialog,
        simplified_diagnostics_dialog,
    )

    app = QApplication.instance() or QApplication([])
    svc = Service(tmp_path / 'ux_data')
    monkeypatch.setattr(svc, 'discover_ai', lambda: [])

    cid = svc.add_company('FrioMed UX Ltda', sector='Logística Farmacêutica', description='Câmara fria 2°C a 8°C')
    doc_p = tmp_path / 'pop_camara_fria.md'
    doc_p.write_text('# Controle Térmico\nMonitorar temperatura entre 2°C e 8°C e registrar no FQ-01.', encoding='utf-8')
    svc.import_file(cid, doc_p)

    started = svc.start_cooperative_work(cid, 'Preparar auditoria e formulário operacional de câmara fria', ai=False)
    job = _wait_job(svc, cid, started['job_id'])
    assert job['status'] == 'aguardando revisão'

    # Export full adaptive editorial suite from completed job
    ed_suite = svc.export_editorial_suite(cid, started['job_id'], tmp_path / 'editorial_out', audience='diretoria')
    for key in ('report_pdf', 'slides_pptx', 'form_pdf', 'dashboard_html', 'process_svg'):
        assert Path(ed_suite['files'][key]).is_file()

    # Global search finds company, document and job in one call
    hits = svc.global_search(cid, 'camara fria')
    kinds = {h['kind'] for h in hits}
    assert 'documento' in kinds and 'trabalho' in kinds

    win = native_main.Window(svc)
    try:
        win.cid = cid
        # Verify multiple resolutions + High Contrast + 115% font scale cleanly
        for (rw, rh), (scale, hc) in (
            ((1280, 720), (1.0, False)),
            ((1024, 680), (1.15, True)),
        ):
            prefs = svc.save_ux_preferences({'font_scale': scale, 'high_contrast': hc})
            apply_ux_theme(win, prefs)
            win.resize(rw, rh)
            win.home()
            app.processEvents()
            win.settings()
            app.processEvents()
            # Discovery Lab must be collapsed by default (progressive disclosure!)
            adv_boxes = [cb for cb in win.findChildren(QCheckBox) if 'Discovery Lab' in cb.text()]
            assert adv_boxes and adv_boxes[0].isChecked() is False

        # Open every new UX dialog without error
        for dlg_fn in (
            lambda: global_search_dialog(win, 'camara'),
            lambda: simplified_diagnostics_dialog(win),
            lambda: backup_rollback_dialog(win),
            lambda: first_run_onboarding_dialog(win),
        ):
            dlg = dlg_fn()
            try:
                dlg.show()
                app.processEvents()
                assert dlg.findChildren(QLabel)
            finally:
                dlg.close()
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        svc.close()
        app.processEvents()
