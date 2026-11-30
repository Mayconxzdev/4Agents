"""Public-source industrial acceptance. All operational records are explicitly synthetic."""
from pathlib import Path
import sys,time,tempfile,json,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sgi.native_service import Service
from sgi.autonomy import company_research
from sgi.models import AuthorizedCriterion
from sgi.job_runner import lock
from sqlalchemy import select

def main():
    output=ROOT/'docs'/'qa_industrial_07';output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sgi-industrial-qa-') as td:
        root=Path(td);s=Service(root/'data');report=[]
        try:
            models=s.discover_ai();print('AI',models,flush=True);assert models
            for name,site,sector,focus in [
                ('Vesper','https://vesper.ind.br/','Ventilação industrial e equipamentos EX (declaração institucional)','rastreabilidade de documentação técnica de ventiladores industriais e locação; confirmar escopo EX'),
                ('Vent Rio','https://www.ventrio.ind.br/','Ventilação, exaustão e climatização (declaração institucional)','controle de propostas e registros de inspeção de ventiladores, climatizadores e locação')]:
                start=time.monotonic()
                cid=s.add_company('[HOMOLOGAÇÃO] '+name,sector=sector,description='Site público: '+site+' | Nenhum processo interno, certificado ou resultado de campo foi verificado.')
                captures=company_research(site);print(name,'capturas',[(x['url'],len(x['text'])) for x in captures['captures']],flush=True)
                (output/(name+'-fontes.json')).write_text(json.dumps(captures,ensure_ascii=False,indent=2),encoding='utf-8')
                source=root/(name+'-site.txt');source.write_text('\n'.join('Fonte: '+x['url']+' | '+x['retrieved_at']+' | '+x['sha256_html']+'\n'+x['text'] for x in captures['captures']),encoding='utf-8')
                did=s.import_file(cid,source)
                # Artificial data only, not data or claims about either organization.
                csv=root/(name+'-SIMULACAO.csv');csv.write_text('Data;Propostas;Inspecoes\n01/10/2026;8;3\n15/10/2026;12;5\n03/11/2026;9;4\n14/11/2026;11;6\n',encoding='utf-8')
                sid=s.import_file(cid,csv)
                with s.factory() as db:
                    db.add(AuthorizedCriterion(company_id=cid,reference='Critério interno fictício de homologação',edition='2026-11',code='QA-01',summary='Cada registro técnico deve identificar versão, responsável e aprovação.',provenance='Critério original de teste, não norma ISO.',ai_allowed=True,reviewer='Homologação simulada'));db.commit()
                specs=[
                    ('qualidade','Mapear processos e preparar auditoria de '+focus+'. Separar hipóteses de dados públicos.',[did],True,False),
                    ('seguranca','Investigar NRs e riscos potenciais ligados a '+focus+'. Não declarar aplicabilidade nem exposição real.',[did],False,True),
                    ('dados','Analisar planilha SIMULADA de propostas e inspeções; gerar estatísticas e gráficos mensais.',[sid],False,False),
                    ('treinamento','Criar curso de 1 hora com 2 módulos e 3 perguntas sobre '+focus+'. Usar somente fatos públicos e exemplos didáticos identificados.',[did],True,False)]
                for obj,prompt,ids,ai,official in specs:
                    t=time.monotonic()
                    jid=s.create_job(cid,obj,prompt,ids,ai=ai,research=official,auto=True)
                    deadline=time.monotonic()+480
                    while time.monotonic()<deadline:
                        j=next(x for x in s.jobs(cid) if x['id']==jid)
                        if j['status'] not in ('na fila','executando'):break
                        time.sleep(.5)
                    item={'company':name,'objective':obj,'status':j['status'],'steps':j['steps'],'cursor':j['cursor'],'error':j['error'],'planning_notes':j.get('planning_notes'),'seconds':round(time.monotonic()-t,2)}
                    if j['results']:
                        zpath=output/(name+'-'+obj+'.zip');s.export(cid,jid,zpath)
                        with zipfile.ZipFile(zpath) as z:
                            assert not z.testzip()
                            item['files']=z.namelist()
                    report.append(item);(output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                    print(json.dumps(item,ensure_ascii=False),flush=True)
                    if j['status'] in ('na fila','executando'):raise RuntimeError('Prazo de teste excedido; não marcar como concluído')
                print(name,'TOTAL',round(time.monotonic()-start,2),flush=True)
            print('RESULTADO',sum(x['status']=='aguardando revisão' for x in report),'/',len(report),flush=True)
        finally:s.close()
if __name__=='__main__':main()
