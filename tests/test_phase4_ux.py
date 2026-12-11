from __future__ import annotations

import os
from pathlib import Path
import pytest

from sgi.models import ConsultationJob
from sgi.native_service import Service
from sgi.provider_settings import save as save_providers


def test_cloud_connection_delegates_to_adaptive_ai(tmp_path, monkeypatch):
    import sgi.native_service as ns

    called = {}

    def fake_test_provider(base, model, key, *, api_style='compatible'):
        called['args'] = (base, model, key, api_style)
        return {'ok': True, 'model': model, 'latency_ms': 42, 'reply': 'OK'}

    monkeypatch.setattr(ns, 'test_provider_connection', fake_test_provider)
    s = Service(tmp_path / 'data')
    try:
        res = s.test_cloud_connection(
            'https://generativelanguage.googleapis.com/v1beta/openai',
            'gemini-2.5-flash',
            'sk-valid-test-key',
        )
        assert res['ok'] is True
        assert res['model'] == 'gemini-2.5-flash'
        assert res['latency_ms'] == 42
        assert called['args'] == (
            'https://generativelanguage.googleapis.com/v1beta/openai',
            'gemini-2.5-flash',
            'sk-valid-test-key',
            'compatible',
        )
        # Custom OpenAI-compatible HTTPS URL and Anthropic API style work
        custom = s.test_cloud_connection('https://vllm.empresa.exemplo/v1', 'qwen-custom', 'sk-custom')
        assert custom['ok'] is True
        assert called['args'] == ('https://vllm.empresa.exemplo/v1', 'qwen-custom', 'sk-custom', 'compatible')

        anth = s.test_cloud_connection('https://api.anthropic.com/v1', 'claude-sonnet-4-5', 'sk-ant-key')
        assert anth['ok'] is True
        assert called['args'] == ('https://api.anthropic.com/v1', 'claude-sonnet-4-5', 'sk-ant-key', 'anthropic')

        with pytest.raises(ValueError, match='HTTPS'):
            s.test_cloud_connection('http://evil.example/v1', 'model-x', 'sk-key')
    finally:
        s.close()


def test_add_company_persists_website_cnae_and_uf(tmp_path):
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company(
            'Metalúrgica Exemplo Ltda',
            cnpj='11.222.333/0001-81',
            sector='Fabricação de estruturas metálicas',
            description='Unidade fabril principal',
            headcount=85,
            website='empresa-exemplo.com.br',
            cnae_principal={'codigo': '2511000', 'descricao': 'Fabricação de estruturas metálicas'},
            cnaes_secundarios=[{'codigo': '2599399', 'descricao': 'Serviços de usinagem'}],
            uf='sp',
        )
        companies = s.companies()
        assert len(companies) == 1
        c = companies[0]
        assert c['id'] == cid
        assert c['website'] == 'https://empresa-exemplo.com.br/'
        assert c['cnae_principal'] == '2511000 - Fabricação de estruturas metálicas'
        assert c['cnaes_secundarios'] == [{'codigo': '2599399', 'descricao': 'Serviços de usinagem'}]
        assert c['uf'] == 'SP'
        assert c['headcount'] == 85
    finally:
        s.close()


def test_export_job_to_folder_extracts_editable_deliverables(tmp_path):
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Indústria Exportação', sector='Metalurgia')
        with s.factory() as db:
            job = ConsultationJob(
                company_id=cid,
                request_text='Elaborar diagnóstico e plano de ação',
                options={},
                steps=['diagnostico'],
                results=[
                    {
                        'tool': 'diagnostico',
                        'label': 'Diagnóstico SGI',
                        'data': {
                            'scope': 'Sistema de Gestão Integrado',
                            'summary': 'Diagnóstico inicial baseado no acervo.',
                            'rows': [{'area': 'Qualidade', 'state': 'Parcial', 'action': 'Padronizar registros'}],
                        },
                        'review_state': 'aguardando revisão',
                    }
                ],
                cursor=1,
                status='concluído',
                automatic=True,
            )
            db.add(job)
            db.commit()
            jid = job.id

        out_dir = tmp_path / 'entregaveis_abertos'
        info = s.export_job_to_folder(cid, jid, out_dir)
        assert Path(info['folder']) == out_dir.resolve()
        assert len(info['files']) >= 1
        assert any(f.endswith(('.docx', '.xlsx', '.pptx', '.pdf')) for f in info['editable_files'])
        for rel in info['files']:
            assert (out_dir / rel).is_file()
    finally:
        s.close()


def test_work_screen_zero_friction_defaults_and_advanced_panel(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    monkeypatch.delenv('SGI_AI_MODEL', raising=False)
    from sgi import consultation
    consultation.configured_providers(explicit=None)

    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / 'data'
    s = Service(data_dir)
    monkeypatch.setattr(s, 'discover_ai', lambda: [])
    try:
        cid = s.add_company(
            'Empresa UX',
            sector='Engenharia',
            website='https://empresa-ux.com.br/',
            cnae_principal='7112000 - Serviços de engenharia',
            uf='MG',
        )
        win = native_main.Window(s)
        win.timer.stop()
        try:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.ai_models = []

            # The default profile works without generation.
            win.reload_companies(cid)
            win.work('qualidade')
            assert set(win.agent_cards.keys()) == {'qualidade', 'seguranca', 'dados', 'treinamento'}
            assert win.advanced_toggle.isChecked() is False
            assert win.advanced_panel.isHidden() is True
            assert win.execution_profile.currentData() == 'local_especializado'
            assert win.research.isChecked() is True
            assert win.website.text() == 'https://empresa-ux.com.br/'
            assert win.doclist.acceptDrops() is True

            # Toggling advanced options reveals the technical controls
            win.advanced_toggle.setChecked(True)
            assert win.advanced_panel.isHidden() is False

            # Local AI is available as an explicit choice.
            save_providers(
                data_dir,
                [
                    {
                        'name': 'ollama-local',
                        'base_url': 'http://127.0.0.1:11434/v1',
                        'model': 'qwen3:4b',
                        'key_env': 'SGI_LOCAL_API_KEY',
                        'local': True,
                        'api_style': 'ollama',
                    }
                ],
            )
            consultation.configured_providers(explicit=None)
            win.work('seguranca')
            assert win.execution_profile.currentData() == 'local_especializado'
            local_profile = win.execution_profile.findData('ia_local')
            assert local_profile >= 0
            win.execution_profile.setCurrentIndex(win.execution_profile.findData('simbolico'))
            assert not win.research.isEnabled()
            assert not win.website.isEnabled()
            win.execution_profile.setCurrentIndex(local_profile)
            assert win.research.isEnabled()
            assert win.research.isChecked() is True
            assert win.cloud.isChecked() is False
            assert win.advanced_panel.isHidden() is True
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_drag_and_drop_attachments_accepts_supported_and_rejects_invalid(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    valid_file = tmp_path / 'evidencia.csv'
    valid_file.write_text('Data;Valor\n01/10/2026;10\n', encoding='utf-8')
    invalid_file = tmp_path / 'executavel.exe'
    invalid_file.write_bytes(b'MZ')

    drop_list = native_main.FileDropListWidget()
    accepted_seen = []
    rejected_seen = []
    drop_list.filesDropped.connect(accepted_seen.extend)
    drop_list.unsupportedDropped.connect(rejected_seen.extend)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(valid_file)), QUrl.fromLocalFile(str(invalid_file))])

    enter_evt = QDragEnterEvent(
        QPointF(10, 10).toPoint(),
        Qt.CopyAction,
        mime,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    drop_list.dragEnterEvent(enter_evt)
    assert enter_evt.isAccepted()

    drop_evt = QDropEvent(
        QPointF(10, 10),
        Qt.CopyAction,
        mime,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    drop_list.dropEvent(drop_evt)
    assert drop_evt.isAccepted()
    assert accepted_seen == [str(valid_file)]
    assert rejected_seen == ['executavel.exe']
    drop_list.deleteLater()
    app.processEvents()


def test_job_screen_displays_granular_progress_provider_warnings_and_open_folder_btn(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Empresa Progresso')
        with s.factory() as db:
            job = ConsultationJob(
                company_id=cid,
                request_text='Elaborar curso NR-12 e plano de auditoria',
                options={'planning_notes': ['Site consultado com sucesso.']},
                steps=['curso', 'auditoria'],
                progress={
                    'stage': 'curso',
                    'percent': 65,
                    'provider': 'ollama-local',
                    'message': 'Gerando módulo 2 de 3',
                },
                results=[
                    {
                        'tool': 'curso',
                        'label': 'Curso NR-12',
                        'data': {'title': 'Segurança em Máquinas'},
                        'review_state': 'aguardando revisão',
                        'quality_warnings': ['Validar carga horária prática com SESMT.'],
                        'planning_notes': ['Estruturado em 3 módulos.'],
                    }
                ],
                cursor=1,
                status='aguardando revisão',
                automatic=True,
            )
            db.add(job)
            db.commit()
            jid = job.id

        win = native_main.Window(s)
        win.timer.stop()
        try:
            win.job(cid, jid)
            state_txt = win.jobstate.text()
            assert 'IA: ollama-local' in state_txt
            assert '65%' in state_txt
            assert 'Gerando módulo 2 de 3' in state_txt
            assert win.warnings_label.isHidden() is False
            assert 'Validar carga horária prática com SESMT.' in win.warnings_label.text()
            assert win.open_folder_btn.isEnabled() is True
            assert win.export_btn.isEnabled() is True
            assert 'Site consultado com sucesso.' in win.error.text()
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_job_screen_localizes_terminal_progress_stage(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_main

    app = QApplication.instance() or QApplication([])
    service = Service(tmp_path / 'data')
    monkeypatch.setattr(service, 'discover_ai', lambda: [])
    try:
        company_id = service.add_company('Empresa Sintética — Progresso')
        with service.factory() as db:
            job = ConsultationJob(
                company_id=company_id,
                request_text='Calcular indicador',
                options={},
                steps=['indicadores'],
                progress={'stage': 'concluido', 'percent': 100},
                results=[],
                cursor=1,
                status='aguardando revisão',
                automatic=True,
            )
            db.add(job)
            db.commit()
            job_id = job.id

        window = native_main.Window(service)
        window.timer.stop()
        try:
            window.job(company_id, job_id)
            window.show()
            app.processEvents()
            assert 'Concluído' in window.jobstate.text()
            assert 'concluido' not in window.jobstate.text()
            screenshot = tmp_path / 'job-terminal-stage.png'
            assert window.grab().save(str(screenshot))
            assert screenshot.is_file() and screenshot.stat().st_size > 0
        finally:
            window.pool.waitForDone(5000)
            app.processEvents()
            window.pending.clear()
            window.close()
            window.deleteLater()
            app.processEvents()
    finally:
        service.close()


def test_parse_ollama_pull_line_real_outputs():
    from native_review_ui import parse_ollama_pull_line

    assert parse_ollama_pull_line('pulling manifest')[0] == 2
    pct, msg = parse_ollama_pull_line('\x1b[?25lpulling 8934d96d3f08...  42% ▕██████    ▏ 1.1 GB/2.6 GB\x1b[K')
    assert pct == 42
    assert '42%' in msg
    assert parse_ollama_pull_line('verifying sha256 digest')[0] == 95
    assert parse_ollama_pull_line('writing manifest')[0] == 98
    assert parse_ollama_pull_line('success')[0] == 100


def test_ai_setup_wizard_accepts_new_model_tags_without_fixed_defaults(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QLabel
    import native_main
    import native_review_ui

    app = QApplication.instance() or QApplication([])
    s = Service(tmp_path / 'data')
    try:
        win = native_main.Window(s)
        win.timer.stop()
        try:
            dlg = native_review_ui.ai_setup_wizard(win, initial_tab=0)
            assert dlg.tabs.count() == 2
            assert dlg.tabs.tabText(0) == 'IA Local (Ollama)'
            assert dlg.tabs.tabText(1) == 'IA em Nuvem'
            assert 'RAM' in dlg.hardware_label.text()
            assert dlg.local_model.isEditable()
            dlg.local_model.setEditText('studio/brand-new:3b')
            assert dlg.local_model.currentText() == 'studio/brand-new:3b'
            assert dlg.pull_bar.minimum() == 0 and dlg.pull_bar.maximum() == 100
            providers = [dlg.cloud_base.itemText(i) for i in range(dlg.cloud_base.count())]
            for expected in (
                'Google Gemini',
                'OpenAI',
                'Anthropic (Claude)',
                'Groq',
                'OpenRouter',
                'DeepSeek',
                'Mistral AI',
                'xAI (Grok)',
                'Cerebras',
                'Together AI',
            ):
                assert expected in providers
            assert any('URL personalizada' in p for p in providers)
            assert dlg.cloud_model.currentText() == ''
            assert dlg.cloud_catalog.isEnabled()
            win.ai_ready(['studio/brand-new:3b'])
            assert not any('Nenhuma IA configurada' in lab.text() and not lab.isHidden()
                           for lab in win.page.findChildren(QLabel))
            dlg.close()
            dlg.deleteLater()
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_startup_auto_sanitizes_legacy_translategemma_and_updates_ui(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    monkeypatch.delenv('SGI_AI_MODEL', raising=False)
    from PySide6.QtWidgets import QApplication, QLabel
    from sgi import adaptive_ai, consultation
    from sgi.provider_settings import load as load_providers
    import native_main

    consultation.configured_providers(explicit=None)
    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / 'data'
    s = Service(data_dir)
    save_providers(
        data_dir,
        [
            {
                'name': 'ollama-local',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'translategemma:12b',
                'key_env': 'SGI_LOCAL_API_KEY',
                'local': True,
                'api_style': 'ollama',
                'discovered': True,
            }
        ],
    )
    consultation.configured_providers(explicit=None)

    fake_inventory = [
        {
            'name': 'translategemma:12b',
            'role': 'tradução',
            'fits': True,
            'size': 8 * 2**30,
            'capabilities': ['completion', 'vision'],
            'context_length': 8192,
        },
        {
            'name': 'qwen3.5:4b',
            'role': 'texto',
            'fits': True,
            'size': 3 * 2**30,
            'capabilities': ['completion', 'tools', 'thinking', 'vision'],
            'context_length': 32768,
        },
    ]
    monkeypatch.setattr(adaptive_ai, 'model_inventory', lambda **kwargs: fake_inventory)

    try:
        win = native_main.Window(s)
        win.timer.stop()
        try:
            win.settings()
            win.pool.waitForDone(5000)
            app.processEvents()

            saved_models = [p['model'] for p in load_providers(data_dir) if p.get('local')]
            assert 'translategemma:12b' not in saved_models
            assert 'qwen3.5:4b' in saved_models
            assert 'qwen3.5:4b' in win.status.text()
            assert any('qwen3.5:4b' in lab.text() for lab in win.page.findChildren(QLabel))
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_ai_setup_wizard_local_mode_auto_vs_pinned(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    monkeypatch.delenv('SGI_AI_MODEL', raising=False)
    from PySide6.QtWidgets import QApplication
    from sgi import consultation
    import native_main
    import native_review_ui

    consultation.configured_providers(explicit=None)
    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / 'data'
    s = Service(data_dir)
    save_providers(
        data_dir,
        [
            {
                'name': 'ollama-local',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'qwen3.5:4b',
                'key_env': 'SGI_LOCAL_API_KEY',
                'local': True,
                'api_style': 'ollama',
                'discovered': True,
            },
            {
                'name': 'ollama-alt',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'qwen3:4b',
                'key_env': 'SGI_LOCAL_API_KEY',
                'local': True,
                'api_style': 'ollama',
                'discovered': True,
            },
        ],
    )
    consultation.configured_providers(explicit=None)
    monkeypatch.setattr(s, 'discover_ai', lambda: ['qwen3.5:4b', 'qwen3:4b'])
    monkeypatch.setattr(native_review_ui, 'model_inventory', lambda: [
        {
            'name': 'qwen3.5:4b',
            'role': 'texto',
            'fits': True,
            'size': 3 * 2**30,
            'capabilities': ['completion', 'tools', 'thinking', 'vision'],
            'context_length': 32768,
            'parameter_size': '4B',
        },
        {
            'name': 'qwen3:4b',
            'role': 'texto',
            'fits': True,
            'size': 2500 * 2**20,
            'capabilities': ['completion', 'tools', 'thinking'],
            'context_length': 32768,
            'parameter_size': '4B',
        },
    ])

    try:
        win = native_main.Window(s)
        win.timer.stop()
        try:
            win.pool.waitForDone(5000)
            app.processEvents()
            dlg = native_review_ui.ai_setup_wizard(win, initial_tab=0)
            app.processEvents()
            win.pool.waitForDone(5000)
            app.processEvents()

            assert dlg.local_table.rowCount() == 2
            assert 'raciocínio' in dlg.local_table.item(0, 2).text()
            assert 'visão' in dlg.local_table.item(0, 2).text()
            assert dlg.mode_auto_radio.isChecked() is True

            dlg.mode_pinned_radio.setChecked(True)
            idx = dlg.pinned_model_combo.findText('qwen3:4b')
            assert idx >= 0
            dlg.pinned_model_combo.setCurrentIndex(idx)
            dlg.apply_mode_btn.click()
            assert s.local_mode()['mode'] == 'pinned'
            assert s.local_mode()['preferred_model'] == 'qwen3:4b'
            assert 'fixo: qwen3:4b' in dlg.active_label.text()

            dlg.mode_auto_radio.setChecked(True)
            assert s.local_mode()['mode'] == 'auto'
            dlg.close()
            dlg.deleteLater()
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_ai_setup_wizard_live_ollama_catalog_search_fills_pull_tag(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_main
    import native_review_ui

    app = QApplication.instance() or QApplication([])
    s = Service(tmp_path / 'data')
    monkeypatch.setattr(s, 'discover_ai', lambda: [])
    monkeypatch.setattr(native_review_ui, 'model_inventory', lambda: [])

    seen = {}

    def fake_catalog(query='', sort='popular'):
        seen['args'] = (query, sort)
        return [
            {
                'name': 'qwen3.5',
                'description': 'Modelo multimodal moderno com raciocínio e ferramentas.',
                'sizes': ['4b', '9b', '27b'],
                'capabilities': ['tools', 'thinking', 'vision'],
            }
        ]

    monkeypatch.setattr(s, 'search_ollama_catalog', fake_catalog)

    try:
        win = native_main.Window(s)
        win.timer.stop()
        try:
            dlg = native_review_ui.ai_setup_wizard(win, initial_tab=0)
            dlg.catalog_query.setText('qwen')
            idx_newest = dlg.catalog_sort.findData('newest')
            dlg.catalog_sort.setCurrentIndex(idx_newest)
            dlg.catalog_search_btn.click()
            win.pool.waitForDone(5000)
            app.processEvents()

            assert seen['args'] == ('qwen', 'newest')
            assert dlg.catalog_results.rowCount() == 1
            assert dlg.catalog_results.item(0, 0).text() == 'qwen3.5'
            assert '4b, 9b, 27b' in dlg.catalog_results.item(0, 1).text()

            dlg.catalog_results.cellClicked.emit(0, 0)
            assert dlg.local_model.currentText() == 'qwen3.5:4b'
            assert dlg.catalog_tag_combo.count() == 3
            dlg.close()
            dlg.deleteLater()
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_ai_setup_wizard_custom_url_and_remove_saved_provider(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    monkeypatch.delenv('SGI_AI_MODEL', raising=False)
    from PySide6.QtWidgets import QApplication
    from sgi import consultation
    from sgi.provider_settings import load as load_providers
    import native_main
    import native_review_ui

    consultation.configured_providers(explicit=None)
    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / 'data'
    s = Service(data_dir)
    monkeypatch.setattr(s, 'discover_ai', lambda: [])
    monkeypatch.setattr(native_review_ui, 'model_inventory', lambda: [])

    monkeypatch.setattr(s, 'test_cloud_connection', lambda base, model, key='': {'ok': True, 'base_url': base, 'model': model, 'latency_ms': 18, 'reply': 'OK'})
    monkeypatch.setattr(s, 'cloud_models', lambda base, key='': [{'id': 'qwen3.5-35b-a3b', 'label': 'Qwen 3.5 35B'}])

    try:
        win = native_main.Window(s)
        win.timer.stop()
        try:
            dlg = native_review_ui.ai_setup_wizard(win, initial_tab=1)
            custom_idx = dlg.cloud_base.findData('__custom__')
            assert custom_idx >= 0
            dlg.cloud_base.setCurrentIndex(custom_idx)
            assert dlg.cloud_custom_url.isEnabled() is True
            assert dlg.cloud_custom_url.isHidden() is False

            dlg.cloud_custom_url.setText('http://127.0.0.1:1234/v1')
            dlg.cloud_custom_name.setText('lmstudio')
            dlg.cloud_secret.setText('local-token')
            dlg.cloud_secret.editingFinished.emit()
            win.pool.waitForDone(5000)
            app.processEvents()
            assert dlg.cloud_model.findText('qwen3.5-35b-a3b') >= 0

            dlg.cloud_secret.clear()
            dlg.cloud_model.setEditText('qwen3.5-35b-a3b')
            dlg.cloud_save_btn.click()
            win.pool.waitForDone(5000)
            app.processEvents()

            assert 'lmstudio' in dlg.saved_provider_rows
            assert any(p['name'] == 'lmstudio' and p['base_url'] == 'http://127.0.0.1:1234/v1'
                       for p in load_providers(data_dir))

            dlg.saved_provider_rows['lmstudio']['remove_btn'].click()
            assert 'lmstudio' not in dlg.saved_provider_rows
            assert not any(p['name'] == 'lmstudio' for p in load_providers(data_dir))
            dlg.close()
            dlg.deleteLater()
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_ollama_pull_worker_streams_real_progress(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import native_review_ui

    app = QApplication.instance() or QApplication([])
    fake_ollama = tmp_path / 'fake_ollama.cmd'
    fake_ollama.write_text(
        '@echo off\r\n'
        'echo pulling manifest\r\n'
        'echo pulling abc123... 35%%\r\n'
        'echo pulling abc123... 80%%\r\n'
        'echo verifying sha256 digest\r\n'
        'echo writing manifest\r\n'
        'echo success\r\n',
        encoding='ascii',
    )
    monkeypatch.setattr(native_review_ui, 'installed', lambda: [{'name': 'qwen3:4b'}])

    events = []
    done_models = []
    errors = []

    worker = native_review_ui.OllamaPullWorker(['qwen3:4b'], executable=str(fake_ollama))
    worker.progress.connect(lambda pct, msg: events.append((pct, msg)))
    worker.finished_ok.connect(done_models.extend)
    worker.failed.connect(errors.append)
    worker.start()
    assert worker.wait(10000)
    app.processEvents()

    assert errors == []
    assert done_models == ['qwen3:4b']
    pcts = [p for p, _ in events]
    assert 35 in pcts and 80 in pcts and 100 in pcts
