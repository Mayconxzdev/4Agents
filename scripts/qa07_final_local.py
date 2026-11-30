"""Current source acceptance, both industrial websites, no external AI or production DB."""
from pathlib import Path
import sys,time,tempfile,json,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sgi.native_service import Service
from sgi.native_review import add_criterion,criteria,audits,review_check
from sgi.quality_gate import review_generated
from openpyxl import load_workbook
from io import BytesIO
from sqlalchemy import select
from sgi.models import Document
def main():
    output=ROOT/'docs'/'qa07_final_local';output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sgi-final-local-') as td:
        root=Path(td);s=Service(root/'data');report=[]
        try:
            for name,site in [('Vesper','https://vesper.ind.br/'),('Vent Rio','https://www.ventrio.ind.br/')]:
                cid=s.add_company('[TESTE] '+name,sector='Ventilação e equipamentos industriais',description='Site público: '+site+'; atividades de campo não verificadas.')
                add_criterion(s,cid,'Critério interno fictício','2026-11','QA-01','Identificar cada registro técnico, sua revisão e responsável.','Critério original de simulação','Testador',True)
                f=root/(name+'-SIMULACAO.csv');f.write_text('Data;Propostas;Inspecoes\n01/10/2026;8;3\n15/10/2026;12;5\n03/11/2026;9;4\n14/11/2026;11;6\n',encoding='utf-8');did=s.import_file(cid,f)
                jid=s.create_job(cid,'qualidade','Preparar auditoria, investigar segurança, e calcular indicadores de uma planilha simulada.',[did],research=True,website=site,auto=True)
                deadline=time.monotonic()+240
                while time.monotonic()<deadline:
                    j=next(x for x in s.jobs(cid) if x['id']==jid)
                    if j['status'] not in ('na fila','executando'):break
                    time.sleep(.5)
                assert j['status']=='aguardando revisão',j['error']
                assert {'pesquisa_empresa','normas_fontes','nrs','auditoria','bi_auto'}<=set(j['steps'])
                aud=audits(s,cid)[0];check=aud['checks'][0]
                review_check(s,cid,check['id'],'atendido','Somente teste de interface, documento simulado.','Testador',did)
                assert audits(s,cid)[0]['checks'][0]['outcome']=='atendido'
                path=output/(name+'-composto.zip');s.export(cid,jid,path)
                with zipfile.ZipFile(path) as z:
                    assert z.testzip() is None
                    raw=json.loads(z.read('resultados.json'))
                    rs={r['tool']:r['data'] for r in raw['resultados']}
                    assert len(rs['normas_fontes']['catalog'])==36
                    assert any(x['url'].endswith('.pdf') for x in rs['normas_fontes']['captures'])
                    assert len(rs['nrs']['rows'])==36
                    assert any(x.get('source_hash') for x in rs['nrs']['rows'])
                    s1=next(x for x in rs['bi_auto']['series'] if x['column']=='Propostas' and x['operation']=='soma')
                    assert [x['value'] for x in s1['measurements']]==[20,20]
                    rows=rs['pesquisa_empresa']['captures'];assert len(rows)>=1
                    item={'empresa':name,'status':j['status'],'etapas':j['steps'],'capturas_site':len(rows),'capturas_nr':len(rs['normas_fontes']['captures']),'nrs':36,'somas_simuladas':[20,20],'arquivo':path.name}
                    print(json.dumps(item,ensure_ascii=False),flush=True);report.append(item)
            (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            assert review_generated({'observation':'INMETRO 115:2026'},[{'text':'INMETRO 115:2022'}])
            print('FINAL LOCAL OK',flush=True)
        finally:s.close()
if __name__=='__main__':main()
