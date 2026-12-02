import time
from pathlib import Path
from contextlib import closing
from threading import Event as Signal
from zipfile import ZipFile

import pytest

from sgi.native_service import Service


def wait_job(service, company, unit, job_id):
    limit = time.monotonic() + 12
    while time.monotonic() < limit:
        job = next(x for x in service.jobs(company, scope_id=unit) if x['id'] == job_id)
        if job['status'] not in ('na fila', 'executando'):
            assert job['status'] == 'aguardando revisão', job
            return job
        time.sleep(.025)
    pytest.fail('A fila não terminou no prazo')


def test_units_and_verified_memory_are_scoped(tmp_path):
    service = Service(tmp_path / 'base')
    try:
        company = service.add_company('Cooperativa de reparos inédita')
        establishment = service.add_scope(company, 'estabelecimento', 'Sede')
        first = service.add_scope(company, 'unidade', 'Oficina', parent_id=establishment)
        second = service.add_scope(company, 'unidade', 'Recepção', parent_id=establishment)
        duplicate = tmp_path / 'procedimento.txt'
        duplicate.write_text('Somente a primeira unidade usa o padrão ALFA.', encoding='utf-8')
        doc = service.import_file(company, duplicate, scope_id=first)
        assert service.import_file(company, duplicate, scope_id=first) == doc
        assert not service.docs(company, scope_id=second)
        with pytest.raises(ValueError, match='escopo|unidade'):
            service.create_job(company, 'qualidade', 'Revisar os procedimentos autorizados.', [doc],
                               scope_id=second, execution_profile='simbolico')
        fact = service.record_memory(company, first, 'processo', 'Recebimento', {'controle': 'ALFA'},
                                     state='verificado', actor='Revisora', provenance={'origin': 'interna'})
        assert service.record_memory(company, first, 'processo', 'Recebimento', {'controle': 'ALFA'},
                                     state='verificado', actor='Revisora', provenance={'origin': 'interna'}) == fact
        assert not service.memory(company, scope_id=second)
        conflicting = service.record_memory(company,first,'processo','Recebimento',{'controle':'BETA'},
                                            state='declaração',actor='Revisora',provenance={'origin':'interna'})
        revision = service.evidence(company,conflicting,scope_id=first)
        assert revision['state']=='contradição' and revision['revision']==2
        assert any(source['relation']=='contradicts' and source['id']==fact for source in revision['sources'])
        assert service.evidence(company,fact,scope_id=first)['stale']
        dependent = service.record_memory(company, first, 'atividade', 'Conferir registro', {'atividade': 'Conferir'},
                                          state='verificado', actor='Revisora', provenance={'origin': 'interna'},
                                          source_ids=[conflicting])
        with pytest.raises(ValueError, match='depend'):
            service.record_memory(company, first, 'processo', 'Recebimento', {'controle': 'GAMA'},
                                  state='verificado', actor='Revisora', provenance={'origin': 'interna'},
                                  source_ids=[dependent])
        assert not service.evidence(company, dependent, scope_id=first)['stale']
        jid=service.create_job(company,'qualidade','Gere um diagnóstico do recebimento.',[doc],
                               scope_id=first,execution_profile='simbolico',deliverables=['diagnostico'])
        verified = wait_job(service,company,first,jid)['results'][0]['data']['memoria_verificada']
        assert [item['titulo'] for item in verified] == ['Conferir registro']
    finally:
        service.close()


def test_revision_rebuilds_only_affected_artifacts_and_restores_graph(tmp_path):
    import json
    from sgi.native_review import incorporate, submit_form, forms

    with closing(Service(tmp_path / 'base')) as service:
        cid = service.add_company('Associação Experimental Farol')
        site = service.add_scope(cid, 'estabelecimento', 'Centro de serviços')
        unit = service.add_scope(cid, 'unidade', 'Acervo', parent_id=site)
        independent_unit = service.add_scope(cid, 'unidade', 'Recepção', parent_id=site)
        alien = service.add_company('Outra empresa isolada')
        procedure = tmp_path / 'instrucao.txt'
        procedure.write_text('ALFA: utilize a sequência de três letras na bancada R.', encoding='utf8')
        table = tmp_path / 'contagens.csv'
        table.write_text('Período;Quantidade\n2026-01;8\n\n2026-01;12\n', encoding='utf8')
        course = Path(__file__).parents[1] / 'docs' / 'MODELO_PLANO_DIDATICO_SGI.txt'
        docs = [service.import_file(cid, p, scope_id=unit, execution_profile='simbolico')
                for p in (procedure, table, course)]
        other_doc = service.import_file(cid, table, scope_id=independent_unit, execution_profile='simbolico')
        assert other_doc != docs[1]
        old = service.document_evidence(cid, docs[0], scope_id=unit)
        cell = service.evidence_anchor(cid, docs[1], scope_id=unit, cell='$b$4')
        assert service.evidence_anchor(cid, docs[1], scope_id=unit, cell='B4') == cell
        assert service.evidence(cid,cell,scope_id=unit)['payload'] == {'row':4,'cell':'B4'}
        with pytest.raises(ValueError,match='coordenada'):
            service.evidence_anchor(cid,docs[1],scope_id=unit,cell='inválida')
        assert service.search_evidence(cid, 'ALFA', scope_id=unit)
        assert not service.search_evidence(cid, 'ALFA', scope_id=independent_unit)
        assert not service.search_evidence(alien, 'ALFA')
        with pytest.raises(ValueError, match='escopo'):
            service.evidence(alien, old['id'])
        source = {'document_id': docs[0]}
        fact = service.record_memory(cid,unit,'contexto','Acervo estabelecido',{'regra':'ALFA'},
                                     state='verificado',actor='Revisora SGI',provenance={'origin':'interna'})
        jid = service.create_job(
            cid, 'qualidade', 'Organize a rotina do acervo e componha o curso de 2 horas.', docs,
            scope_id=unit, execution_profile='simbolico',
            deliverables=['auditoria','indicadores','curso','formulario','perfil_dados'],
            metric={'document_id':docs[1],'period_col':'Período','value_col':'Quantidade','operation':'soma'},
            structured_inputs={'formulario': {'title':'Ficha de acervo', 'schema_lines':'Identificação | text | obrigatório'}},
            evidence_links={'curso':{'/modules/0':[source]},'indicadores':{'':[source]},'formulario':{'':[source]}},
        )
        initial = {r['tool']:r for r in wait_job(service,cid,unit,jid)['results']}
        assert initial['diagnostico']['data']['memoria_verificada'][0]['informação'] == {'regra':'ALFA'}
        assert fact in {s['id'] for s in service.evidence(cid,initial['diagnostico']['artifact_id'],scope_id=unit)['sources']}
        assert initial['indicadores']['data']['measurements'][0]['coordinates'] == {
            'row_ranges':[[2,2],[4,4]], 'columns':['A','B'],
        }
        assert initial['curso']['data']['modules'][1]
        independent_job = service.create_job(cid,'qualidade','Gere diagnóstico da recepção.',[other_doc],
                                             scope_id=independent_unit, execution_profile='simbolico',
                                             deliverables=['diagnostico'])
        independent_result = wait_job(service,cid,independent_unit,independent_job)['results'][0]
        form_index = next(i for i,r in enumerate(wait_job(service,cid,unit,jid)['results']) if r['tool']=='formulario')
        form_id = incorporate(service,cid,jid,form_index,'Revisora SGI',scope_id=unit)
        assert len(forms(service,cid,scope_id=unit)) == 1
        assert not forms(service,cid,scope_id=independent_unit)
        replacement = tmp_path / 'nova-revisao.txt'
        replacement.write_text('BETA: utilize a sequência de quatro letras na bancada R.', encoding='utf8')
        current = service.replace_document(cid,docs[0],replacement,scope_id=unit,execution_profile='simbolico')
        after = {r['tool']:r for r in service.jobs(cid,scope_id=unit)[0]['results']}
        expected = {'diagnostico','auditoria','indicadores','curso','formulario'}
        assert {r['tool'] for r in after.values() if r['stale']} == expected
        assert after['curso']['stale_parts'] == ['/modules/0']
        assert {n['payload']['tool'] for n in service.impacted(cid,old['id'],scope_id=unit)} == expected
        assert not service.evidence(cid,independent_result['artifact_id'],scope_id=independent_unit)['stale']
        with pytest.raises(ValueError,match='desatualizada'):
            submit_form(service,cid,form_id,{'f_1':'A-1'},scope_id=unit)
        with pytest.raises(ValueError,match='escopo'):
            service.export(cid,jid,tmp_path/'exposicao.zip',scope_id=independent_unit)

        service.worker.shutdown()
        replay = service.replay_affected(cid,jid,scope_id=unit)
        service.stop_job(cid,replay,scope_id=unit,cancel=True)
        service.worker.start()
        assert service.replay_affected(cid,jid,scope_id=unit) == replay
        assert service.replay_affected(cid,jid,scope_id=unit) == replay
        revised = {r['tool']:r for r in wait_job(service,cid,unit,replay)['results']}
        assert not any(r['stale'] for r in revised.values())
        assert revised['perfil_dados']['artifact_id'] == initial['perfil_dados']['artifact_id']
        assert revised['diagnostico']['artifact_revision'] == 2
        assert revised['curso']['artifact_revision'] == 2
        assert revised['curso']['data']['modules'][1] == initial['curso']['data']['modules'][1]
        def unchanged_module(artifact):
            parents=service.evidence(cid,artifact,scope_id=unit)['sources']
            return next(node['id'] for node in parents if node['payload'].get('path')=='/modules/1')
        assert unchanged_module(revised['curso']['artifact_id']) == unchanged_module(initial['curso']['artifact_id'])
        actions = [e['details'] for e in service.events(cid,scope_id=unit)
                   if e['entity_id']==replay and e['action']=='executar']
        assert set(actions) == expected
        archive = tmp_path / 'backup.zip'
        service.backup(archive)
        restored_dir = service.restore_backup_copy(archive,tmp_path/'restaurada')
        with closing(Service(restored_dir)) as restored:
            assert {row['id'] for row in restored.docs(cid,scope_id=unit)} == {current,docs[1],docs[2]}
            assert restored.evidence(cid,old['id'],scope_id=unit)['stale']
            assert restored.impacted(cid,old['id'],scope_id=unit)
            assert restored.jobs(cid,scope_id=unit)[0]['id'] == replay
            assert [j['id'] for j in restored.jobs(cid,scope_id=independent_unit)] == [independent_job]
            output = tmp_path / 'confirmacao.zip'
            restored.export(cid,replay,output,scope_id=unit)
            with ZipFile(output) as bundle:
                assert bundle.testzip() is None
                assert not any(item['stale'] for item in json.loads(bundle.read('rastreabilidade.json')))


def test_interrupted_step_keeps_committed_graph_and_retry_does_not_duplicate(tmp_path):
    from sgi.capabilities import CapabilityRegistry, CapabilitySpec

    entered, release = Signal(), Signal()
    registry = CapabilityRegistry()
    registry.register(CapabilitySpec(key='primeiro',output='primeiro'), lambda ctx: {'data': {'valor': 1}})

    def second(ctx):
        entered.set()
        assert release.wait(8)
        return {'data': {'valor': ctx.inputs['primeiro']['valor']+1}}

    registry.register(CapabilitySpec(key='segundo',output='segundo',requires=('primeiro',)),second)
    with closing(Service(tmp_path/'base',registry=registry)) as service:
        cid = service.add_company('Organização de recuperação')
        jid = service.create_job(cid,'recuperação','Componha dois resultados encadeados.',[],
                                 deliverables=['segundo'],execution_profile='simbolico')
        try:
            assert entered.wait(8)
            service.stop_job(cid,jid)
            paused = service.jobs(cid)[0]
            assert paused['status'] == 'pausado' and paused['cursor'] == 1
            kept = paused['results'][0]['artifact_id']
        finally:
            release.set()
        service.resume(cid,jid)
        job = wait_job(service,cid,None,jid)
        assert [r['tool'] for r in job['results']] == ['primeiro','segundo']
        assert job['results'][0]['artifact_id'] == kept
        assert service.evidence(cid,job['results'][1]['artifact_id'])['sources'][0]['id'] == kept
        assert len([e for e in service.events(cid) if e['action']=='executar']) == 2


def test_document_history_rejects_stale_first_anchor_and_never_reuses_deleted_id(tmp_path):
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError
    from sgi.enterprise_memory import record_result
    from sgi.models import ConsultationJob, Event

    with closing(Service(tmp_path/'base')) as service:
        cid = service.add_company('Biblioteca de ensaios')
        original = tmp_path/'original.txt'
        original.write_text('ALFA identifica o registro controlado.', encoding='utf-8')
        successor = tmp_path/'revisao.txt'
        successor.write_text('BETA identifica a revisão vigente.', encoding='utf-8')
        different = tmp_path/'outro.txt'
        different.write_text('GAMA identifica um documento de outra série.', encoding='utf-8')
        old_id = service.import_file(cid, original, execution_profile='simbolico')
        source = service.search_evidence(cid,'ALFA')[0]
        source['id'] = source['passage_id']
        new_id = service.replace_document(cid,old_id,successor,execution_profile='simbolico')
        with service.factory() as db:
            job = ConsultationJob(company_id=cid,request_text='Revisar registro',options={'document_ids':[old_id]})
            db.add(job)
            db.flush()
            result = {'tool':'afirmação', 'data':{'source_ids':[source['id']]}, 'sources':[source]}
            with pytest.raises(ValueError, match='evidência foi alterada'):
                record_result(db,job,result)
            db.rollback()
        compare_id = service.create_job(cid,'qualidade','Compare as duas revisões.',[old_id,new_id],
                                        deliverables=['revisoes'], execution_profile='simbolico')
        comparison = wait_job(service,cid,None,compare_id)['results'][0]
        assert comparison['data']['diff']
        compare_sources = service.evidence(cid,comparison['artifact_id'])['sources']
        assert {source['relation'] for source in compare_sources} == {'compares'}
        assert {source['payload']['document_id'] for source in compare_sources} == {old_id,new_id}
        retired = service.document_evidence(cid,new_id)
        service.delete_document(cid,new_id)
        replacement_id = service.import_file(cid,different,execution_profile='simbolico')
        fresh = service.document_evidence(cid,replacement_id)
        assert replacement_id != new_id and fresh['identity'] != retired['identity']
        assert not fresh['stale'] and service.evidence(cid,retired['id'])['stale']
        with service.factory() as db, pytest.raises(IntegrityError, match='aceita somente novos registros'):
            db.execute(update(Event).values(details='alteração indevida'))


def test_revision_replay_resumes_pending_work_when_no_committed_result_is_stale(tmp_path):
    from sgi.capabilities import CapabilityRegistry, CapabilitySpec

    entered, release = Signal(), Signal()
    registry = CapabilityRegistry()
    registry.register(CapabilitySpec(key='independente',output='independente'), lambda ctx: {'data': {'valor': 1}})

    def from_document(ctx):
        entered.set()
        assert release.wait(8)
        used = ctx.goal.documents[0]
        return {'data': {'document_id': used.document_id, 'sha256': used.sha256}}

    registry.register(CapabilitySpec(key='referencia',output='referencia',requires=('independente',)),from_document)
    with closing(Service(tmp_path/'base',registry=registry)) as service:
        cid = service.add_company('Arquivo de conservação')
        first = tmp_path/'procedimento.txt'
        first.write_text('Procedimento anterior.',encoding='utf8')
        old = service.import_file(cid,first,execution_profile='simbolico')
        jid = service.create_job(cid,'trabalho','Execute as etapas encadeadas.',[old],
                                 deliverables=['referencia'],execution_profile='simbolico')
        try:
            assert entered.wait(8)
            service.stop_job(cid,jid)
            latest = tmp_path/'seguinte.txt'
            latest.write_text('Procedimento atualizado.',encoding='utf8')
            current = service.replace_document(cid,old,latest,execution_profile='simbolico')
            paused = service.jobs(cid)[0]
            assert paused['cursor'] == 1 and paused['can_replay'] and not paused['results'][0]['stale']
            replay = service.replay_affected(cid,jid)
        finally:
            release.set()
        new = wait_job(service,cid,None,replay)['results']
        assert new[0]['artifact_id'] == paused['results'][0]['artifact_id']
        assert new[1]['data']['document_id'] == current
        assert [event['details'] for event in service.events(cid) if event['entity_id'] == replay
                and event['entity'] == 'trabalho' and event['action'] == 'executar'] == ['referencia']


def test_windows_scope_selector_revision_and_update_button(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton
    from native_main import Window

    app = QApplication.instance() or QApplication([])
    with closing(Service(tmp_path/'base')) as service:
        cid=service.add_company('Organização QT experimental')
        site=service.add_scope(cid,'estabelecimento','Sede')
        first=service.add_scope(cid,'unidade','Produção',parent_id=site)
        second=service.add_scope(cid,'unidade','Expedição',parent_id=site)
        path=tmp_path/'texto.txt'
        path.write_text('ALFA etiqueta azul da bancada B.',encoding='utf8')
        previous=service.import_file(cid,path,scope_id=first,execution_profile='simbolico')
        other=tmp_path/'outra.doc.txt'
        other.write_text('ÔMEGA identifica envio da Expedição.',encoding='utf8')
        service.import_file(cid,other,scope_id=second,execution_profile='simbolico')
        win=Window(service)

        def process_until(predicate):
            until=time.monotonic()+8
            while time.monotonic()<until:
                app.processEvents()
                if predicate():
                    return
                time.sleep(.025)
            pytest.fail('A atualização da janela não chegou no prazo')

        try:
            win.show()
            win.reload_companies(cid)
            win.work('qualidade')
            win.scope_combo.setCurrentIndex(win.scope_combo.findData(second))
            assert win.doclist.count()==1 and 'outra.doc.txt' in win.doclist.item(0).text()
            win.scope_combo.setCurrentIndex(win.scope_combo.findData(first))
            assert win.doclist.count()==1 and 'texto.txt' in win.doclist.item(0).text()
            win.execution_profile.setCurrentIndex(win.execution_profile.findData('simbolico'))
            win.load_docs([previous])
            win.prompt.setPlainText('Organize a auditoria preliminar das operações.')
            win.submit_button.click()
            process_until(lambda:win.current_job is not None)
            original=win.current_job[1]
            first_result=wait_job(service,cid,first,original)
            win.work('qualidade')
            win.load_docs([previous])
            path2=tmp_path/'revisao2.txt'
            path2.write_text('BETA etiqueta verde da bancada B.',encoding='utf8')
            monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *_: (str(path2),''))
            win.replace_selected_doc()
            process_until(lambda:bool(service.docs(cid,scope_id=first) and
                                     service.docs(cid,scope_id=first)[0]['revision_index']==2))
            win.job(cid,original)
            assert not win.replay_btn.isHidden()
            win.replay_btn.click()
            process_until(lambda:win.current_job is not None and win.current_job[1]!=original)
            new=wait_job(service,cid,first,win.current_job[1])
            by_tool={r['tool']:r for r in new['results']}
            old_by_tool={r['tool']:r for r in first_result['results']}
            assert by_tool['diagnostico']['artifact_revision']==old_by_tool['diagnostico']['artifact_revision']+1
            assert by_tool['auditoria']['artifact_revision']==2
            archive = tmp_path/'backup-nativo.zip'
            restoration_parent = tmp_path/'restauracoes'
            restoration_parent.mkdir()
            monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *_: (str(archive),''))
            monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *_: (str(archive),''))
            monkeypatch.setattr(QFileDialog,'getExistingDirectory',lambda *_: str(restoration_parent))
            monkeypatch.setattr(QMessageBox,'question',lambda *_: QMessageBox.No)
            win.settings()

            def click_settings(label):
                cards = [win.content.itemAt(index).widget() for index in range(win.content.count())]
                control = next(widget for card in cards if card is not None
                               for widget in card.findChildren(QPushButton) if widget.text() == label)
                control.click()

            click_settings('Criar backup')
            process_until(archive.exists)
            click_settings('Restaurar backup em nova pasta')
            process_until(lambda: any(restoration_parent.glob('Portal-SGI-restaurado-*')))
            with closing(Service(next(restoration_parent.glob('Portal-SGI-restaurado-*')))) as restored:
                assert restored.jobs(cid,scope_id=first)[0]['id'] == new['id']
                assert restored.evidence(cid,by_tool['auditoria']['artifact_id'],scope_id=first)['sources']
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
