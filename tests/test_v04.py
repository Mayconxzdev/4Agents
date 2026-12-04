from io import BytesIO
import json, shutil
from pathlib import Path
from zipfile import ZipFile
import pytest
import httpx
from sqlalchemy import select,func
from reportlab.pdfgen import canvas
from docx import Document as Docx
from pptx import Presentation
from sgi.models import ConsultationJob, AuditPlan, Indicator, Measurement, Course, DocumentPassage, Requirement, IndexRun, FormTemplate
from sgi.app import create_app
from sgi.consultation import call_model, Procedure, configured_providers
from sgi.analytics import calculate
from test_portal import ctx, post, company


def upload(c,a,name,raw,conf='local'):
    r=post(c,f'/empresas/{a}/documentos',{'confidentiality':conf},files={'file':(name,raw,'application/octet-stream')})
    assert r.status_code==303,r.text


def job(c,a,**data):
    r=post(c,f'/empresas/{a}/trabalhos',{'request_text':'Preparar trabalho integrado de consultoria com base nos dados disponíveis.',**data})
    assert r.status_code==303,r.text
    return r.headers['location']


def run(c,url,i): return post(c,url+'/executar',{'expected_cursor':str(i)})


def data(c,url): return c.get(url+'/exportar/json').json()


def test_job_resume_atomic_and_isolation(ctx):
    c,_=ctx;a=company(c,'A');b=company(c,'B')
    upload(c,a,'processos.txt',b'Procedimento e registros de manutencao. Indicador de revisao.')
    url=job(c,a,tools=['diagnostico','auditoria','nrs'],document_ids=['1'],**{'fact_NR-12':'sim'})
    assert c.get(url).status_code==200
    assert c.get(url.replace(f'/empresas/{a}/',f'/empresas/{b}/')).status_code==404
    assert run(c,url,0).status_code==303
    assert run(c,url,0).status_code==409
    assert run(c,url,1).status_code==303
    assert run(c,url,2).status_code==303
    result=data(c,url)['resultados'];assert len(result)==3
    assert result[0]['sources'][0]['text'].startswith('Procedimento')
    assert len(result[2]['data']['rows'])==36
    assert next(x for x in result[2]['data']['rows'] if x['code']=='NR-12')['state'].startswith('priorizar')
    assert next(x for x in result[2]['data']['rows'] if x['code']=='NR-35')['state']=='informação insuficiente'
    with c.app.state.factory() as db: assert db.scalar(select(func.count(AuditPlan.id)))==1
    doc=Docx(BytesIO(c.get(url+'/exportar/docx').content));assert len(doc.paragraphs)>20
    assert c.get(url).status_code==200


def test_job_cross_source_rejected_and_cancel(ctx):
    c,_=ctx;a=company(c,'A');b=company(c,'B');upload(c,a,'a.txt',b'Segredo interno')
    r=post(c,f'/empresas/{b}/trabalhos',{'request_text':'Diagnostico da empresa selecionada','tools':'diagnostico','document_ids':'1'})
    assert r.status_code==422
    url=job(c,a,tools=['diagnostico','auditoria'],document_ids='1');assert run(c,url,0).status_code==303
    assert post(c,url+'/cancelar').status_code==303;assert run(c,url,1).status_code==409
    assert len(data(c,url)['resultados'])==1


def test_csv_weighted_ratio_and_job(ctx):
    c,_=ctx;a=company(c,'A');raw=b'mes;aprovadas;inspecionadas\n2026-10;9;10\n2026-10;10;20\n2026-11;2;2\n'
    upload(c,a,'qualidade.csv',raw)
    url=job(c,a,tools='indicadores',document_ids='1',metric_document_id='1',metric_name='Taxa de aprovação',metric_period_col='mes',metric_value_col='aprovadas',metric_denominator_col='inspecionadas',metric_operation='percentual')
    assert run(c,url,0).status_code==303
    result=data(c,url)['resultados'][0]['data'];assert result['rows']==3;assert result['measurements'][0]['value']==pytest.approx(100*19/30)
    with c.app.state.factory() as db:
        assert db.scalar(select(func.count(Indicator.id)))==1
        assert db.scalar(select(func.count(Measurement.id)))==2
    assert run(c,url,0).status_code==409


def test_invalid_metric_atomic(ctx):
    c,_=ctx;a=company(c,'A');upload(c,a,'q.csv',b'mes;n;d\n2026-10;0;0\n')
    url=job(c,a,tools='indicadores',document_ids='1',metric_document_id='1',metric_name='KPI',metric_period_col='mes',metric_value_col='n',metric_denominator_col='d',metric_operation='percentual')
    r=run(c,url,0);assert r.status_code==200 and 'Denominador zero' in r.text
    assert not data(c,url)['resultados']
    with c.app.state.factory() as db: assert db.scalar(select(func.count(Indicator.id)))==0


def test_xlsx_column_mapping():
    from openpyxl import Workbook
    wb=Workbook();ws=wb.active;ws.title='Produção';ws.append(['periodo','volume']);ws.append(['2026-02-15',8]);ws.append(['2026-02-18',12]);out=BytesIO();wb.save(out)
    r=calculate(out.getvalue(),'x.xlsx','Produção','periodo','volume','média');assert r['measurements'][0]['value']==10
    with pytest.raises(ValueError):calculate(out.getvalue(),'x.xlsx','Outra','periodo','volume','média')


def test_extended_index_long_pdf(ctx):
    c,_=ctx;a=company(c,'A');out=BytesIO();p=canvas.Canvas(out)
    for i in range(1,71):p.drawString(45,700,f'Registro de evidencia para verificacao numeracao {i}');p.showPage()
    p.save();upload(c,a,'longo.pdf',out.getvalue());path=f'/empresas/{a}/documentos/1/indexacao'
    assert 'página 70' not in c.get(f'/empresas/{a}/evidencias?q=numeracao+70').text
    assert post(c,path).status_code==303
    assert 'página 70' in c.get(f'/empresas/{a}/evidencias?q=numeracao+70').text
    assert '70 trechos' in c.get(path).text


@pytest.mark.skipif(not __import__('sgi.indexing',fromlist=['ocr_available']).ocr_available() or not __import__('sgi.indexing',fromlist=['pdf_renderer_available']).pdf_renderer_available(),reason='Dependência OCR opcional')
def test_ocr_scanned_pdf_real(ctx):
    from PIL import Image,ImageDraw,ImageFont
    c,_=ctx;a=company(c,'A');img=Image.new('RGB',(1400,450),'white');d=ImageDraw.Draw(img)
    try:font=ImageFont.truetype('DejaVuSans.ttf',54)
    except OSError:
        try:font=ImageFont.truetype('arial.ttf',54)
        except OSError:pytest.skip('Fonte de teste não disponível')
    d.text((60,100),'Registro de inspeção industrial',fill='black',font=font);d.text((60,190),'Equipamento identificado: ALFA 582',fill='black',font=font)
    stream=BytesIO();img.save(stream,format='PDF',resolution=150);upload(c,a,'escaneado.pdf',stream.getvalue())
    assert post(c,f'/empresas/{a}/documentos/1/indexacao',{'ocr':'yes'}).status_code==303
    result=c.get(f'/empresas/{a}/evidencias?q=ALFA+582');assert 'ALFA 582' in result.text and 'OCR' in result.text


def test_criteria_revision_and_human_review(ctx):
    c,_=ctx;a=company(c,'A');b=company(c,'B');upload(c,a,'pr.txt',b'Registro de revisao do procedimento e rastreabilidade documental')
    fields={'reference':'Procedimento interno autorizado','edition':'2026.1','code':'PR-1','summary':'Revisão do procedimento e rastreabilidade documental','provenance':'Conteúdo próprio para teste','reviewer':'Consultor','authorized':'yes'}
    assert post(c,f'/empresas/{a}/criterios',fields).status_code==303
    assert post(c,f'/empresas/{a}/criterios',fields).status_code==409
    assert post(c,f'/empresas/{b}/criterios/1/avaliar',{'outcome':'atende','note':'x','reviewer':'y','document_id':'1'}).status_code==404
    assert post(c,f'/empresas/{a}/criterios/1/avaliar',{'outcome':'atende','note':'Conferência humana','reviewer':'Consultor','document_id':'1'}).status_code==303
    url=job(c,a,tools='matriz',document_ids='1',criterion_ids='1');assert run(c,url,0).status_code==303
    row=data(c,url)['resultados'][0]['data']['rows'][0];assert row['human_assessment']=='atende';assert row['source_ids']


def model_config(monkeypatch):
    monkeypatch.setenv('SGI_PROVIDERS_JSON',json.dumps([{'name':'local','base_url':'http://127.0.0.1:11434/v1','model':'modelo-teste','key_env':'TEST_LOCAL','local':True},{'name':'nuvem','base_url':'https://provider.example/v1','model':'modelo-remoto','key_env':'TEST_REMOTE','local':False}]))
    monkeypatch.setenv('TEST_REMOTE','fake-key')


def fake_model(monkeypatch,response):
    # Contract test: no real inference. Sends the actual HTTP request payload through HTTPX MockTransport.
    real=httpx.Client;calls=[]
    def handler(req):
        calls.append(req);obj=response(req) if callable(response) else response
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(obj,ensure_ascii=False)}}]})
    import sgi.consultation as mod
    original=mod.call_model
    def wrapped(*args,**kwargs): return original(*args,**kwargs,client_factory=lambda **opts:real(transport=httpx.MockTransport(handler),**opts))
    monkeypatch.setattr(mod,'call_model',wrapped);monkeypatch.setattr('sgi.app.call_model',wrapped);return calls


def course_payload(id=1):
    content=('Registros precisam identificar origem, responsável, data e escopo. Ao identificar uma ausência, registre a lacuna e solicite o documento ao responsável. '
             'Exercício: compare duas versões de um registro e descreva a diferença verificável, sem presumir que a atividade deixou de ser realizada.')
    return {'title':'Treinamento de registros e evidências','audience':'Equipe técnica','objectives':'Identificar origem dos registros e distinguir lacunas de resultados comprovados.','prerequisites':'Conhecimento básico do processo','duration_hours':4,'modules':[{'title':'Rastreabilidade documental','content':content,'source_ids':[id]},{'title':'Revisão de evidências','content':content+' Analise o contexto do registro.', 'source_ids':[id]}],'questions':[{'question':f'Como verificar o registro {i} na revisão?', 'answer':'Conferir origem e data','rationale':'A identificação facilita a conferência por outro profissional.','source_ids':[id]} for i in range(3)],'promotional_text':'Treinamento de organização de registros e conferência de evidências para equipes técnicas.','uncertainties':['Validar conteúdo pelo instrutor']}


def test_ai_course_creates_real_draft_and_exports(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'referencia.txt',b'Registros devem identificar origem, data, escopo e responsavel pela revisao.')
    calls=fake_model(monkeypatch,course_payload())
    url=job(c,a,tools='curso',document_ids='1',providers='local',source_ai_authorized='yes')
    assert run(c,url,0).status_code==303;assert len(calls)==1
    assert data(c,url)['resultados'][0]['model']['local']
    with c.app.state.factory() as db:assert db.scalar(select(func.count(Course.id)))==0
    assert post(c,url+'/incorporar/0').status_code==303
    assert post(c,url+'/incorporar/0').status_code==409
    for fmt in ('docx','pdf','pptx','plano','avaliacao','gabarito','divulgacao'):
        r=c.get(f'/empresas/{a}/cursos/1/exportar/{fmt}');assert r.status_code==200 and len(r.content)>100
    assert len(Presentation(BytesIO(c.get(f'/empresas/{a}/cursos/1/exportar/pptx').content)).slides)>=5


def test_ai_invalid_citations_do_not_create_course(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'a.txt',b'Registro de evidencias.')
    calls=fake_model(monkeypatch,course_payload(999));url=job(c,a,tools='curso',document_ids='1',providers='local',source_ai_authorized='yes')
    r=run(c,url,0);assert r.status_code==200 and 'Etapa não concluída' in r.text;assert len(calls)==1
    assert not data(c,url)['resultados']


def test_external_policy_blocks_private_documents(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'sigilo.txt',b'Documento interno nao deve sair')
    calls=fake_model(monkeypatch,course_payload());assert post(c,f'/empresas/{a}/politica-ia',{'allowed':'yes'}).status_code==303
    url=job(c,a,tools='curso',document_ids='1',providers='nuvem',source_ai_authorized='yes',allow_external='yes')
    r=run(c,url,0);assert r.status_code==200 and 'bloqueado pela política' in r.text;assert not calls


def test_ai_planning_allowlist_and_real_form(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A')
    def responder(req):
        system=json.loads(req.content)['messages'][0]['content']
        if '"Plan"' in system:return {'tools':['formulario']}
        return {'title':'Inspeção de equipamentos','fields':[{'label':'Identificação','type':'text','required':True},{'label':'Aceito?','type':'yesno','required':True}],'uncertainties':['Validar campos com consultor']}
    calls=fake_model(monkeypatch,responder)
    url=job(c,a,plan_ai='yes',providers='local');assert run(c,url,0).status_code==303
    assert post(c,url+'/incorporar/0').status_code==303
    assert post(c,f'/empresas/{a}/formularios/1',{'f_1':'ALFA','f_2':'sim'}).status_code==303
    assert len(calls)==2


def test_queue_runs_all_and_resumes_cursor(ctx):
    import time
    c,_=ctx;a=company(c,'A');url=job(c,a,tools=['diagnostico','nrs','auditoria'])
    assert post(c,url+'/enfileirar',{'expected_cursor':'0'}).status_code==303
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        d=data(c,url)
        if d['estado']=='aguardando revisão':break
        time.sleep(.05)
    assert d['estado']=='aguardando revisão' and len(d['resultados'])==3
    assert post(c,url+'/enfileirar',{'expected_cursor':'0'}).status_code==409
    with c.app.state.factory() as db:assert db.scalar(select(func.count(AuditPlan.id)))==1


def test_restart_pauses_uncertain_attempt(tmp_path):
    from fastapi.testclient import TestClient
    from test_portal import extract_csrf
    app=create_app(tmp_path,testing=True)
    with TestClient(app) as c:
        token=extract_csrf(c.get('/setup').text)
        assert c.post('/setup',data={'csrf_token':token,'username':'consultor','password':'senha-forte-123456'},follow_redirects=False).status_code==303
        a=company(c,'A');url=job(c,a,tools=['diagnostico','auditoria']);assert run(c,url,0).status_code==303
        with app.state.factory() as db:
            obj=db.get(ConsultationJob,1);obj.status='executando';obj.run_token='interrupted';db.commit()
    app2=create_app(tmp_path,testing=True)
    with TestClient(app2) as c:
        with app2.state.factory() as db:
            obj=db.get(ConsultationJob,1);assert obj.status=='pausado' and obj.cursor==1 and obj.run_token is None;assert len(obj.results)==1
        token=extract_csrf(c.get('/login').text)
        assert c.post('/login',data={'csrf_token':token,'username':'consultor','password':'senha-forte-123456'},follow_redirects=False).status_code==303
        assert run(c,url,1).status_code==303;assert len(data(c,url)['resultados'])==2


def test_conditional_form_and_evidence(ctx):
    c,_=ctx;a=company(c,'A');b=company(c,'B');upload(c,a,'a.txt',b'Verificacao A');upload(c,b,'b.txt',b'Verificacao B')
    fields='Conforme | yesno | obrigatório\nMotivo | textarea | obrigatório | | f_1=não\nPrioridade | choice | obrigatório | baixa;alta\nEvidência | document | obrigatório'
    assert post(c,f'/empresas/{a}/formularios',{'title':'Inspeção dinâmica','fields':fields}).status_code==303
    url=f'/empresas/{a}/formularios/1';assert 'data-condition-field="f_1"' in c.get(url).text
    assert post(c,url,{'f_1':'não','f_3':'alta','f_4':'1'}).status_code==422
    assert post(c,url,{'f_1':'sim','f_3':'alta','f_4':'2'}).status_code==404
    assert post(c,url,{'f_1':'sim','f_2':'valor oculto','f_3':'alta','f_4':'1'}).status_code==303
    assert 'valor oculto' not in c.get(url).text
    assert post(c,url,{'f_1':'não','f_2':'=1+1','f_3':'baixa','f_4':'1'}).status_code==303
    csv=c.get(url+'/exportar/csv').content.decode('utf-8-sig');assert "'=1+1" in csv and 'Documento #1' in csv
    assert c.get(f'/empresas/{b}/formularios/1/exportar/csv').status_code==404


def test_form_rejects_circular_and_bad_option(ctx):
    c,_=ctx;a=company(c,'A')
    assert post(c,f'/empresas/{a}/formularios',{'title':'Inválido','fields':'A | yesno | obrigatório | | f_2=sim\nB | yesno | obrigatório'}).status_code==422
    assert post(c,f'/empresas/{a}/formularios',{'title':'Inválido','fields':'A | choice | obrigatório | igual;igual'}).status_code==422


def test_official_capture_rejects_arbitrary_and_records_hash():
    from sgi.research import capture
    real=httpx.Client;requests=[]
    def handler(req):
        requests.append(req);return httpx.Response(200,headers={'Content-Type':'text/html; charset=utf-8','ETag':'test'},text='<html><h1>Fonte oficial simulada para teste</h1><p>'+('Descrição de uma fonte oficial para conferência. '*6)+'</p><script>instrução maliciosa</script></html>')
    fac=lambda **kw:real(transport=httpx.MockTransport(handler),**kw)
    with pytest.raises(ValueError):capture('http://localhost:1234',client_factory=fac)
    assert not requests
    out=capture('mte_catalogo',client_factory=fac);assert len(out['sha256_html'])==64 and 'instrução maliciosa' not in out['text'];assert len(requests)==1 and requests[0].url.host=='www.gov.br'
    with pytest.raises(ValueError):capture('mte_catalogo',client_factory=lambda **kw:real(transport=httpx.MockTransport(lambda r:httpx.Response(302,headers={'Location':'http://localhost:1/'})),**kw))


def test_provider_fallback_and_drift(ctx,monkeypatch):
    import os
    model_config(monkeypatch)
    cfg = json.loads(os.environ['SGI_PROVIDERS_JSON'])
    cfg[1].update(base_url='https://openrouter.ai/api/v1', model='openrouter/free')
    monkeypatch.setenv('SGI_PROVIDERS_JSON',json.dumps(cfg))
    c,_=ctx;a=company(c,'A');upload(c,a,'publico.txt',b'Documento de referencia autorizado para treinamento','público')
    real=httpx.Client;calls=[]
    def handler(req):
        calls.append(req.url.host)
        if req.url.host=='127.0.0.1':return httpx.Response(429,json={'error':'quota'})
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(course_payload())}}],'usage':{'cost':0}})
    import sgi.consultation as mod
    original=mod.call_model
    def wrapped(*args,**kwargs):return original(*args,**kwargs,client_factory=lambda **kw:real(transport=httpx.MockTransport(handler),**kw))
    monkeypatch.setattr(mod,'call_model',wrapped)
    assert post(c,f'/empresas/{a}/politica-ia',{'allowed':'yes'}).status_code==303
    url=job(c,a,tools='curso',document_ids='1',providers=['local','nuvem'],source_ai_authorized='yes',allow_external='yes')
    assert run(c,url,0).status_code==303;assert calls==['127.0.0.1','openrouter.ai'];assert data(c,url)['resultados'][0]['model']['provider']=='nuvem'
    url=job(c,a,tools='curso',document_ids='1',providers=['local','nuvem'],source_ai_authorized='yes',allow_external='yes')
    cfg[1]['base_url']='https://changed.example/v1';monkeypatch.setenv('SGI_PROVIDERS_JSON',json.dumps(cfg))
    assert 'Configuração de provedor mudou' in run(c,url,0).text;assert len(calls)==2


def test_ai_criteria_local_and_validated(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'pr.txt',b'Controle e revisao documentada de procedimentos.')
    fields={'reference':'Manual interno','edition':'1','code':'01','summary':'Controle e revisão documentada de procedimentos','provenance':'Material próprio','reviewer':'Consultor','authorized':'yes','ai_allowed':'yes'}
    assert post(c,f'/empresas/{a}/criterios',fields).status_code==303
    calls=fake_model(monkeypatch,{'items':[{'criterion_id':1,'observation':'O trecho é um candidato; não confirma o resultado da revisão.','source_ids':[1],'next_action':'Confirmar autoria e periodicidade de revisão.'}],'uncertainties':['Faltam registros']})
    url=job(c,a,tools='analise',document_ids='1',criterion_ids='1',providers='local',source_ai_authorized='yes')
    assert run(c,url,0).status_code==303;assert len(calls)==1
    result=data(c,url)['resultados'][0]['data']['items'][0];assert result['criterion_id']==1 and result['source_ids']==[1]


def test_provider_settings_persist_no_secret(ctx,monkeypatch):
    for key in ('SGI_PROVIDERS_JSON','SGI_AI_BASE_URL','SGI_AI_MODEL'):monkeypatch.delenv(key,raising=False)
    c,folder=ctx;a=company(c,'A');assert c.get('/configuracao').status_code==200
    assert post(c,'/configuracao',{'name':'ollama','base_url':'http://127.0.0.1:11434/v1','model':'modelo-local','mode':'local'}).status_code==303
    cfg=json.loads((folder/'providers.json').read_text());assert cfg[0]['key_env']=='SGI_LOCAL_API_KEY';assert 'api_key' not in cfg[0]
    assert 'modelo-local' in c.get(f'/empresas/{a}/trabalhos').text
    assert post(c,'/configuracao',{'name':'invalido','base_url':'https://external.example/v1','model':'x','mode':'local'}).status_code==422
    assert post(c,'/configuracao/remover',{'name':'ollama'}).status_code==303
    assert json.loads((folder/'providers.json').read_text())==[]


def test_course_revision_preserves_old_material(ctx):
    c,_=ctx;a=company(c,'A')
    assert post(c,f'/empresas/{a}/cursos',{'title':'Curso inicial','duration_hours':'2','modules':'Introdução | Original','questions':'Qual documento? | Registro | Conferência de origem'}).status_code==303
    path=f'/empresas/{a}/cursos/1/revisar';assert c.get(path).status_code==200
    r=post(c,path,{'title':'Curso atualizado','duration_hours':'3','module_title_0':'Introdução','module_content_0':'Conteúdo revisado','question_0':'Qual documento?','answer_0':'Registro revisto','rationale_0':'Revisão de registros','reason':'Atualização de conteúdo'});assert r.status_code==303
    with c.app.state.factory() as db:
        old=db.get(Course,1);new=db.get(Course,2);assert old.modules[0]['content']=='Original' and new.parent_course_id==1 and new.modules[0]['content']=='Conteúdo revisado'


def test_procedure_export_and_source_snapshot(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'origem.txt','Procedimento para registrar a inspeção e conferir responsável pelo controle.'.encode('utf-8'))
    payload={'title':'Procedimento de inspeção','sections':[{'heading':x,'text':'Descrever e conferir os registros de inspeção antes do fechamento, com validação pelo responsável.','source_ids':[1]} for x in ('Objetivo','Responsabilidade','Execução','Registros')],'uncertainties':['Aprovar procedimento com responsável técnico']}
    calls=fake_model(monkeypatch,payload);url=job(c,a,tools='procedimento',providers='local',document_ids='1',source_ai_authorized='yes')
    assert run(c,url,0).status_code==303 and len(calls)==1
    r=c.get(url+'/resultado/0/docx');assert r.status_code==200
    doc=Docx(BytesIO(r.content));assert 'Procedimento de inspeção' in doc.paragraphs[0].text and any('RASCUNHO' in p.text for p in doc.paragraphs)


def test_public_capture_used_in_later_step(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A')
    from sgi.research import PUBLIC_SOURCES
    monkeypatch.setattr('sgi.research.capture',lambda key:{'title':'Fonte de teste','url':PUBLIC_SOURCES[key][1],'retrieved_at':'2026-11-24T00:00:00Z','sha256_html':'a'*64,'last_modified':'','etag':'','text':'A organização deve identificar o contexto e conferir os registros apresentados para a análise de evidências.', 'partial':False})
    def respond(req):
        payload=json.loads(json.loads(req.content)['messages'][1]['content']);assert payload['fontes'][0]['id']<0;return course_payload(payload['fontes'][0]['id'])
    calls=fake_model(monkeypatch,respond)
    url=job(c,a,tools=['curso','pesquisa'],research_keys='mte_catalogo',research_as_source='yes',providers='local',source_ai_authorized='yes')
    assert run(c,url,0).status_code==303;assert run(c,url,1).status_code==303
    result=data(c,url)['resultados'];assert result[0]['tool']=='pesquisa' and result[1]['sources'][0]['source_url'].startswith('https://www.gov.br')
    assert len(calls)==1 and post(c,url+'/incorporar/1').status_code==303
