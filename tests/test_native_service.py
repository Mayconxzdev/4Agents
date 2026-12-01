import time
from io import BytesIO
from zipfile import ZipFile
from openpyxl import load_workbook
import pytest


def test_native_pause_and_cancel_preserve_committed_results(tmp_path):
    from sgi.models import ConsultationJob
    from sgi.native_service import Service

    service = Service(tmp_path / 'data')
    service.worker.shutdown()
    try:
        company = service.add_company('Empresa do ensaio')
        with service.factory() as db:
            job = ConsultationJob(company_id=company, request_text='Diagnóstico e ações', options={},
                status='executando', run_token='token-em-execucao', cursor=1,
                steps=['diagnostico', 'auditoria'], results=[{'tool': 'diagnostico', 'data': {'evidence': 'preserved'}}])
            db.add(job)
            db.commit()
            job_id = job.id
        service.stop_job(company, job_id)
        service.stop_job(company, job_id, cancel=True)
        with service.factory() as db:
            job = db.get(ConsultationJob, job_id)
            assert job.status == 'cancelado' and job.run_token is None and job.cursor == 1
            assert job.results[0]['data']['evidence'] == 'preserved'
        with pytest.raises(ValueError):
            service.resume(company, job_id)
    finally:
        service.close()


def test_native_restores_backup_with_powerpoint_into_a_separate_workspace(tmp_path):
    from pptx import Presentation
    from sgi.native_service import Service

    deck = tmp_path / 'treinamento.pptx'
    ppt = Presentation()
    ppt.slides.add_slide(ppt.slide_layouts[0]).shapes.title.text = 'Rastreabilidade documental'
    ppt.save(deck)
    service = Service(tmp_path / 'current')
    try:
        cid = service.add_company('Empresa de recuperação')
        service.import_file(cid, deck)
        archive = tmp_path / 'backup.zip'
        service.backup(archive)
        target = tmp_path / 'restored'
        service.restore_backup_copy(archive, target)
        with pytest.raises(ValueError):
            service.restore_backup_copy(archive, service.folder)
        restored = Service(target)
        try:
            assert restored.companies()[0]['name'] == 'Empresa de recuperação'
            imported = next((target / 'uploads').glob('*.pptx'))
            assert imported.read_bytes() == deck.read_bytes()
            assert service.companies()[0]['id'] == cid
        finally:
            restored.close()
    finally:
        service.close()
from sgi.company_lookup import valid_cnpj,normalize_cnpj
from sgi.native_service import Service
from sgi.native_exports import sheet_file

def test_cnpj_formats():
    assert valid_cnpj('33.000.167/0001-01')
    assert valid_cnpj('00.000.000/E08G-12')
    assert normalize_cnpj('00.000.000/e08g-12')=='00000000E08G12'
    assert not valid_cnpj('00.000.000/E08G-13')
    assert not valid_cnpj('00000000000000')

def test_spreadsheet_no_formula_injection():
    raw=sheet_file('Test',['Texto','Valor'],[['=1+1',3]],True)
    wb=load_workbook(BytesIO(raw))
    assert wb.active['A2'].data_type=='s'
    assert wb.active['B2'].value==3
    assert wb.active._charts
    wb.close()

def test_native_jobs_and_outputs(tmp_path):
    s=Service(tmp_path/'data')
    try:
        cid=s.add_company('Empresa de teste','33000167000101','Manutenção')
        assert s.add_company('Duplicada','33.000.167/0001-01')==cid
        other=s.add_company('Outra empresa')
        path=tmp_path/'arquivo.csv';path.write_text('Data;Volume\n01/11/2026;8\n02/11/2026;12\n',encoding='utf-8')
        did=s.import_file(cid,path)
        assert s.import_file(cid,path)==did
        assert not s.docs(other)
        with pytest.raises(ValueError):s.create_job(other,'qualidade','Auditoria de registros.',[did])
        ids=[]
        for obj,metric in [('qualidade',None),('seguranca',None),('dados',{'document_id':did,'name':'Volume','sheet':'','period_col':'Data','value_col':'Volume','denominator_col':'','operation':'soma','unit':'unidade'})]:
            ids.append((obj,s.create_job(cid,obj,'Preparar materiais de consultoria.',[did],metric=metric,facts={'NR-12':'sim'})))
        for obj,jid in ids:
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                j=next(x for x in s.jobs(cid) if x['id']==jid)
                if j['status'] not in ('na fila','executando'):break
                time.sleep(.1)
            assert j['status']=='aguardando revisão',j
            output=tmp_path/(obj+'.zip');s.export(cid,jid,output)
            with ZipFile(output) as z:
                assert not z.testzip()
                suffix={'qualidade':'checklist-auditoria.xlsx','seguranca':'matriz-nrs.xlsx','dados':'indicadores.xlsx'}[obj]
                n=next(n for n in z.namelist() if n.endswith(suffix))
                wb=load_workbook(BytesIO(z.read(n)))
                assert wb.active.max_row>1
                if obj=='dados':assert wb.active['B2'].value==20
                wb.close()
        assert not s.jobs(other)
    finally:s.close()
