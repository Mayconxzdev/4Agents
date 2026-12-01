import time
from zipfile import ZipFile
from pathlib import Path

import pytest
from sqlalchemy import select

from sgi.models import ConsultationJob, Event
from sgi.native_service import Service


def test_symbolic_queue_completes_independent_work_and_records_missing_course(tmp_path, monkeypatch):
    from sgi import autonomy, native_service

    def forbidden(*args, **kwargs):
        pytest.fail('O perfil simbólico tentou descobrir um modelo ou acessar um site')

    monkeypatch.setattr(native_service, 'configured_providers', forbidden)
    monkeypatch.setattr(autonomy, 'public_url', forbidden)
    service = Service(tmp_path / 'base')
    try:
        cid = service.add_company('Cooperativa de acervos', website='https://example.org')
        path = tmp_path / 'registros.csv'
        path.write_text('Período;Quantidade\n2026-10;8\n2026-10;12\n', encoding='utf-8')
        did = service.import_file(cid, path, execution_profile='simbolico')
        jid = service.create_job(
            cid, 'dados', 'Calcule os indicadores e prepare também um curso de orientação.',
            [did], auto=True, research=True, execution_profile='simbolico',
        )
        for _ in range(200):
            state = service.jobs(cid)[0]
            if state['status'] not in ('na fila', 'executando'):
                break
            time.sleep(.05)
        assert state['status'] == 'aguardando revisão', state
        with service.factory() as db:
            job = db.get(ConsultationJob, jid)
            assert job.options['goal_spec']['execution_profile'] == 'simbolico'
            assert job.options['goal_spec']['documents'][0]['document_id'] == did
            assert job.options['providers'] == []
            assert job.cursor == len(job.steps)
            assert any(
                r['tool'] == 'curso' and r['review_state'] == 'pendente de insumo' for r in job.results
            )
            assert 'bi_auto' in {r['tool'] for r in job.results}
            assert db.scalar(select(Event).where(Event.entity_id == jid, Event.action == 'registrar pendência'))
        output = tmp_path / 'entregas.zip'
        service.export(cid, jid, output)
        with ZipFile(output) as bundle:
            assert bundle.testzip() is None
            assert 'resultados.json' in bundle.namelist()
            assert not any('apostila' in file for file in bundle.namelist())
    finally:
        service.close()


def test_local_specialized_import_never_falls_through_to_generative_vision(tmp_path, monkeypatch):
    from PIL import Image

    from sgi import indexing

    def forbidden(*args, **kwargs):
        pytest.fail('A importação especializada acionou visão generativa')

    monkeypatch.setattr(indexing, 'resolve_local_vision_model', forbidden)
    monkeypatch.setattr(indexing, '_ocr', lambda path: '')
    source = tmp_path / 'digitalizado.png'
    Image.new('RGB', (40, 40), color='white').save(source)
    service = Service(tmp_path / 'base')
    try:
        cid = service.add_company('Empresa de documentos')
        assert service.import_file(cid, source, execution_profile='local_especializado')
    finally:
        service.close()


def test_queue_rejects_goal_with_different_document_fingerprint(tmp_path):
    from sgi.job_runner import next_step

    service = Service(tmp_path / 'base')
    service.worker.shutdown()
    try:
        cid = service.add_company('Equipe de qualidade de serviços')
        manual = tmp_path / 'rotina.txt'
        manual.write_text('Registros revisados pela equipe a cada solicitação.', encoding='utf-8')
        did = service.import_file(cid, manual)
        jid = service.create_job(cid, 'qualidade', 'Examine os registros do atendimento.', [did], execution_profile='simbolico')
        with service.factory() as db:
            job = db.get(ConsultationJob, jid)
            options = dict(job.options)
            goal = dict(options['goal_spec'])
            goal['documents'] = [{**goal['documents'][0], 'sha256': '0' * 64}]
            job.options = {**options, 'goal_spec': goal}
            db.commit()
        message = next_step(service.factory, service.folder, cid, jid, 0, None, queued=True)
        assert 'revisão documental diverge' in message
        state = service.jobs(cid)[0]
        assert state['status'] == 'pausado' and state['cursor'] == 0 and state['results'] == []
    finally:
        service.close()


def test_windows_work_screen_runs_four_domains_without_models(tmp_path):
    from PySide6.QtWidgets import QApplication
    from native_main import Window

    app = QApplication.instance() or QApplication([])
    service = Service(tmp_path / 'base')
    win = Window(service)
    try:
        cid = service.add_company('Oficina didática de restauração')
        dataset = tmp_path / 'ordens.csv'
        dataset.write_text('Período;Quantidade\n2026-11;8\n2026-11;12\n', encoding='utf-8')
        plan = Path(__file__).parents[1] / 'docs' / 'MODELO_PLANO_DIDATICO_SGI.txt'
        win.reload_companies(cid)
        win.work('qualidade')
        win.execution_profile.setCurrentIndex(win.execution_profile.findData('simbolico'))
        win.prompt.setPlainText('Organize uma auditoria, investigue NRs, calcule indicadores e componha um curso de 2 horas.')
        win.structured_inputs = {
            'formulario': {'title': 'Ficha da oficina', 'schema_lines': 'Identificação da ordem | text | obrigatório'},
        }
        win.import_file_paths([dataset, plan])
        for _ in range(160):
            app.processEvents()
            if len(win.selected_docs()) == 2:
                break
            time.sleep(.025)
        assert len(win.selected_docs()) == 2
        win.submit_button.click()
        jobs = []
        for _ in range(240):
            app.processEvents()
            jobs = service.jobs(cid)
            if jobs and jobs[0]['status'] not in ('na fila', 'executando'):
                break
            time.sleep(.025)
        assert jobs and jobs[0]['status'] == 'aguardando revisão', jobs
        job = jobs[0]
        results = {r['tool']: r for r in job['results']}
        for tool in ('auditoria', 'nrs', 'bi_auto', 'formulario', 'curso'):
            assert results[tool]['review_state'] != 'pendente de insumo', results[tool]
            assert not results[tool]['models_used']
        assert results['bi_auto']['data']['series'][0]['measurements'][0]['value'] == 20
        output = tmp_path / 'pacote.zip'
        service.export(cid, job['id'], output)
        with ZipFile(output) as bundle:
            assert bundle.testzip() is None
            for name in ('checklist-auditoria.xlsx', 'matriz-nrs.xlsx', 'formulario-preenchivel.docx', 'apostila.pdf'):
                assert any(f.endswith('/'+name) for f in bundle.namelist()), name
    finally:
        win.pool.waitForDone(5000)
        app.processEvents()
        win.pending.clear()
        win.close()
        service.close()
