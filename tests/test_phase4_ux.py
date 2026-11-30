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
        with pytest.raises(ValueError, match='Provedor externo não reconhecido'):
            s.test_cloud_connection('https://evil.example/v1', 'model-x', 'sk-key')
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

            # Without AI configured: use_ai False, research True (company has website), advanced panel collapsed
            win.reload_companies(cid)
            win.work('qualidade')
            assert set(win.agent_cards.keys()) == {'qualidade', 'seguranca', 'dados', 'treinamento'}
            assert win.advanced_toggle.isChecked() is False
            assert win.advanced_panel.isHidden() is True
            assert win.use_ai.isChecked() is False
            assert win.research.isChecked() is True
            assert win.website.text() == 'https://empresa-ux.com.br/'
            assert win.doclist.acceptDrops() is True

            # Toggling advanced options reveals the technical controls
            win.advanced_toggle.setChecked(True)
            assert win.advanced_panel.isHidden() is False

            # With local AI configured: use_ai activates automatically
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
            assert win.use_ai.isChecked() is True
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
            assert 'Provedor: ollama-local' in state_txt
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


def test_parse_ollama_pull_line_real_outputs():
    from native_review_ui import parse_ollama_pull_line

    assert parse_ollama_pull_line('pulling manifest')[0] == 2
    pct, msg = parse_ollama_pull_line('\x1b[?25lpulling 8934d96d3f08...  42% ▕██████    ▏ 1.1 GB/2.6 GB\x1b[K')
    assert pct == 42
    assert '42%' in msg
    assert parse_ollama_pull_line('verifying sha256 digest')[0] == 95
    assert parse_ollama_pull_line('writing manifest')[0] == 98
    assert parse_ollama_pull_line('success')[0] == 100


def test_ai_setup_wizard_shows_ram_recommendation_and_tabs(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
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
            assert dlg.local_model.currentData() in ('qwen3:1.7b', 'qwen3:4b', 'qwen3:8b')
            assert dlg.include_embed.isChecked() is True
            assert dlg.pull_bar.minimum() == 0 and dlg.pull_bar.maximum() == 100
            providers = [dlg.cloud_base.itemText(i) for i in range(dlg.cloud_base.count())]
            assert providers == ['Gemini', 'Groq', 'OpenAI', 'OpenRouter']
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
