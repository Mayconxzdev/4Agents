from __future__ import annotations

import os
from pathlib import Path
import pytest

from sgi.lock_utils import instance_lock
from sgi.models import ConsultationJob, Document, DocumentPassage, IndexRun
from sgi.native_service import Service
from sgi.provider_settings import save as save_providers


def test_instance_lock_exclusivity_and_release(tmp_path):
    lock_dir = tmp_path / 'lock_test'
    with instance_lock(lock_dir) as first:
        assert first is True
        with instance_lock(lock_dir) as second:
            assert second is False
    with instance_lock(lock_dir) as third:
        assert third is True


def test_native_main_uses_sgi_lock_utils():
    src = Path('native_main.py').read_text(encoding='utf-8')
    assert 'from sgi.lock_utils import instance_lock' in src
    assert 'from desktop_main import instance_lock' not in src


def test_service_jobs_contract_fields(tmp_path):
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Empresa Contrato')
        with s.factory() as db:
            job = ConsultationJob(
                company_id=cid,
                request_text='Elaborar diagnóstico e formulário de inspeção',
                options={'planning_notes': ['Site não informado; usado acervo local.']},
                steps=['diagnostico', 'formulario'],
                results=[
                    {
                        'tool': 'formulario',
                        'label': 'Formulário de Inspeção',
                        'data': {'title': 'Checklist', 'fields': []},
                        'review_state': 'aguardando revisão',
                        'quality_warnings': ['Confirmar periodicidade de inspeção.'],
                        'planning_notes': ['Gerado com base nos anexos vigentes.'],
                    }
                ],
                cursor=2,
                status='aguardando revisão',
                automatic=True,
            )
            db.add(job)
            db.commit()
            jid = job.id

        jobs = s.jobs(cid)
        assert len(jobs) == 1
        j = jobs[0]
        assert j['id'] == jid
        assert isinstance(j['progress'], dict)
        assert j['planning_notes'] == ['Site não informado; usado acervo local.']
        assert len(j['results']) == 1
        res = j['results'][0]
        assert res['tool'] == 'formulario'
        assert res['label'] == 'Formulário de Inspeção'
        assert res['data'] == {'title': 'Checklist', 'fields': []}
        assert res['review_state'] == 'aguardando revisão'
        assert res['quality_warnings'] == ['Confirmar periodicidade de inspeção.']
        assert res['planning_notes'] == ['Gerado com base nos anexos vigentes.']
    finally:
        s.close()


def test_document_confidentiality_and_cloud_gating(tmp_path, monkeypatch):
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    monkeypatch.delenv('SGI_AI_MODEL', raising=False)
    from sgi import consultation
    consultation.configured_providers(explicit=None)

    data_dir = tmp_path / 'data'
    s = Service(data_dir)
    try:
        save_providers(
            data_dir,
            [
                {
                    'name': 'nuvem-autorizada',
                    'base_url': 'https://api.openai.com/v1',
                    'model': 'gpt-4.1-mini',
                    'key_env': 'SGI_TEST_CLOUD_KEY',
                    'local': False,
                    'api_style': 'compatible',
                }
            ],
        )
        cid = s.add_company('Empresa Nuvem')
        f_local = tmp_path / 'interno.txt'
        f_local.write_text('Relatório interno sigiloso de processos.', encoding='utf-8')
        f_pub = tmp_path / 'publico.txt'
        f_pub.write_text('Catálogo institucional público da empresa.', encoding='utf-8')

        did_local = s.import_file(cid, f_local)
        did_pub = s.import_file(cid, f_pub)

        docs = {d['id']: d for d in s.docs(cid)}
        assert docs[did_local]['confidentiality'] == 'local'
        assert docs[did_pub]['confidentiality'] == 'local'

        with pytest.raises(ValueError):
            s.set_document_confidentiality(cid, did_pub, 'secreto')

        updated = s.set_document_confidentiality(cid, did_pub, 'público')
        assert updated == {'id': did_pub, 'confidentiality': 'público'}

        # Selecting a local doc must block cloud execution
        with pytest.raises(ValueError, match='Nuvem bloqueada'):
            s.create_job(
                cid,
                'qualidade',
                'Prepare um diagnóstico de qualidade a partir dos documentos.',
                [did_local],
                ai=True,
                cloud=True,
            )

        # Selecting only public doc must allow cloud even though a local doc exists in company
        jid_pub = s.create_job(
            cid,
            'qualidade',
            'Prepare um diagnóstico de qualidade a partir do catálogo público.',
            [did_pub],
            ai=True,
            cloud=True,
        )
        assert jid_pub > 0

        # Selecting no docs must also allow cloud
        jid_empty = s.create_job(
            cid,
            'qualidade',
            'Prepare um diagnóstico inicial de qualidade da organização.',
            [],
            ai=True,
            cloud=True,
        )
        assert jid_empty > jid_pub
    finally:
        s.close()


def test_document_replace_and_delete(tmp_path):
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Empresa Acervo')
        other_cid = s.add_company('Outra Empresa')
        f1 = tmp_path / 'manual_v1.txt'
        f1.write_text('Manual de qualidade versão 1.', encoding='utf-8')
        f2 = tmp_path / 'manual_v2.txt'
        f2.write_text('Manual de qualidade versão 2 revisada.', encoding='utf-8')

        d1 = s.import_file(cid, f1)
        s.set_document_confidentiality(cid, d1, 'público')

        d2 = s.replace_document(cid, d1, f2)
        assert d2 != d1

        current_docs = s.docs(cid)
        assert len(current_docs) == 1
        assert current_docs[0]['id'] == d2
        assert current_docs[0]['revision_index'] == 2
        assert current_docs[0]['series_id'] == d1
        assert current_docs[0]['confidentiality'] == 'público'

        with s.factory() as db:
            old_row = db.get(Document, d1)
            new_row = db.get(Document, d2)
            assert old_row is not None and old_row.is_current is False
            assert old_row.series_id == d1
            assert new_row is not None and new_row.is_current is True
            assert new_row.series_id == d1
            assert new_row.revision_index == 2
            stored_file = s.folder / 'uploads' / new_row.storage_name
            assert stored_file.is_file()

        # Cross-company delete must fail
        with pytest.raises(ValueError):
            s.delete_document(other_cid, d2)

        assert s.delete_document(cid, d2) is True
        assert s.docs(cid) == []
        assert not stored_file.exists()

        with s.factory() as db:
            assert db.get(Document, d2) is None
            assert db.query(DocumentPassage).filter_by(document_id=d2).count() == 0
            assert db.query(IndexRun).filter_by(document_id=d2).count() == 0
    finally:
        s.close()


def test_update_company_website_and_cloud_presets(tmp_path):
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Empresa Site')
        with pytest.raises(ValueError):
            s.update_company_website(cid, 'http://inseguro.example/')
        with pytest.raises(ValueError):
            s.update_company_website(cid, 'https://127.0.0.1/')

        res = s.update_company_website(cid, 'https://example.com/')
        assert res == 'https://example.com/'

        from sgi.adaptive_ai import CLOUD_PRESETS

        presets = s.cloud_providers()
        names = [p['name'] for p in presets]
        assert names == [p['name'] for p in CLOUD_PRESETS]
        assert {'Google Gemini', 'OpenAI', 'Anthropic (Claude)', 'Groq', 'OpenRouter', 'DeepSeek'} <= set(names)
        for p in presets:
            assert p['base_url'].startswith('https://')
            assert 'default_model' not in p and 'models' not in p

        with pytest.raises(ValueError):
            s.test_cloud_connection('http://unknown.example/v1', 'model-x', 'sk-test')
        with pytest.raises(ValueError):
            s.test_cloud_connection('https://api.openai.com/v1', 'bad model name!', 'sk-test')
        with pytest.raises(ValueError):
            s.test_cloud_connection('https://api.openai.com/v1', 'gpt-5', '')
    finally:
        s.close()


def test_qt_incorporate_dialog_and_refresh_job_without_keyerror(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QDialog
    import native_main
    import native_review_ui

    app = QApplication.instance() or QApplication([])
    s = Service(tmp_path / 'data')
    try:
        cid = s.add_company('Empresa UI')
        with s.factory() as db:
            job = ConsultationJob(
                company_id=cid,
                request_text='Criar formulário e plano de auditoria',
                options={'planning_notes': ['Sem anexos; aplicado roteiro padrão.']},
                steps=['formulario'],
                results=[
                    {
                        'tool': 'formulario',
                        'label': 'Checklist de Qualidade',
                        'data': {'title': 'Checklist de Qualidade'},
                        'review_state': 'aguardando revisão',
                        'quality_warnings': ['Revisar responsável antes de incorporar.'],
                        'planning_notes': ['Campos baseados no setor informado.'],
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
            assert 'Sem anexos; aplicado roteiro padrão.' in win.error.text()
            assert 'ALERTAS DE QUALIDADE: Revisar responsável antes de incorporar.' in win.results.toPlainText()
            assert 'NOTAS: Campos baseados no setor informado.' in win.results.toPlainText()

            # Ensure incorporate_dialog opens without KeyError on r['tool']
            opened = []
            monkeypatch.setattr(QDialog, 'exec', lambda self: (opened.append(self.windowTitle()), 0)[1])
            native_review_ui.incorporate_dialog(win, cid, jid)
            assert opened == ['Incorporar rascunho revisado']
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
            win.deleteLater()
            app.processEvents()
    finally:
        s.close()


def test_build_and_installer_scripts_target_native_desktop():
    ps1 = Path('scripts/build_windows.ps1').read_text(encoding='utf-8')
    assert 'native_main.py' in ps1
    assert 'desktop_main.py' not in ps1
    assert 'uvicorn' not in ps1
    assert 'PySide6' in ps1
    assert 'templates;templates' in ps1
    assert 'static;static' in ps1

    bat = Path('instalar_windows.bat').read_text(encoding='utf-8')
    assert 'ABRIR_PORTAL.cmd' in bat
    assert 'start_windows.bat' not in bat
