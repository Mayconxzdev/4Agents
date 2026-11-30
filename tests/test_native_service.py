import time
from io import BytesIO
from zipfile import ZipFile
from openpyxl import load_workbook
import pytest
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
