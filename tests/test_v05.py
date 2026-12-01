from io import BytesIO
from zipfile import ZipFile
from sqlalchemy import select,func
from sgi.models import ConsultationJob,Course
from test_portal import ctx,post,company
from test_v04 import upload,model_config,fake_model,course_payload,run,data


def test_guided_quality_and_nr(ctx):
    c,_=ctx; a=company(c,'A');upload(c,a,'procedimentos.txt',b'Processos, auditoria, revisao e manutencao.')
    base=f'/empresas/{a}/trabalhos'
    r=c.get(base);assert r.status_code==200 and 'O que você precisa fazer?' in r.text
    assert all(x in r.text for x in ['Qualidade, ISO','Normas e segurança','Documentos, formulários','Cursos e treinamentos'])
    assert 'Ferramentas de execução' not in r.text
    assert 'Ferramentas de execução' in c.get(base+'?modo=avancado').text
    r=post(c,base,{'objective':'qualidade','request_text':'Preparar diagnóstico e plano de auditoria','document_ids':'1'})
    assert r.status_code==303,r.text;url=r.headers['location']
    assert run(c,url,0).status_code==303;assert run(c,url,1).status_code==303
    assert [x['tool'] for x in data(c,url)['resultados']]==['diagnostico','auditoria']
    r=c.get(url+'/exportar/zip');assert r.status_code==200
    with ZipFile(BytesIO(r.content)) as z:
        assert {'LEIA-ME.txt','relatorio-geral.docx','01-diagnostico/relatorio.docx','02-auditoria/relatorio.docx'}<=set(z.namelist())
        assert '2/2' in z.read('LEIA-ME.txt').decode()
    r=post(c,base,{'objective':'seguranca','request_text':'Investigar riscos e máquinas','fact_NR-12':'sim'});assert r.status_code==303
    assert run(c,r.headers['location'],0).status_code==303
    assert len(data(c,r.headers['location'])['resultados'][0]['data']['rows'])==36


def test_guided_data_and_validation(ctx):
    c,_=ctx;a=company(c,'A');b=company(c,'B');upload(c,a,'indicadores.csv',b'mes;valor\n2026-10;8\n2026-10;12\n')
    base=f'/empresas/{a}/trabalhos'
    r=post(c,base,{'objective':'dados','request_text':'Calcular volume mensal','document_ids':'1','metric_document_id':'1','metric_name':'Volume','metric_period_col':'mes','metric_value_col':'valor','metric_operation':'soma'})
    assert r.status_code==303,r.text;url=r.headers['location'];assert run(c,url,0).status_code==303;assert run(c,url,1).status_code==303
    assert data(c,url)['resultados'][1]['data']['measurements'][0]['value']==20
    assert c.get(url.replace(f'/empresas/{a}/',f'/empresas/{b}/')+'/exportar/zip').status_code==404
    r=post(c,base,{'objective':'treinamento','request_text':'Curso sobre indicadores sem modelo configurado'});assert r.status_code==200 and 'Falta uma informação' in r.text
    with c.app.state.factory() as db:assert db.scalar(select(func.count(ConsultationJob.id)))==1


def test_guided_course_automatic_local_and_zip(ctx,monkeypatch):
    model_config(monkeypatch);c,_=ctx;a=company(c,'A');upload(c,a,'referencia.txt',b'Registros devem identificar origem, data, escopo e responsavel pela revisao.')
    calls=fake_model(monkeypatch,course_payload())
    r=post(c,f'/empresas/{a}/trabalhos',{'objective':'treinamento','request_text':'Preparar treinamento de qualidade com quatro horas','document_ids':'1','guided_ai':'yes','source_ai_authorized':'yes'})
    assert r.status_code==303,r.text;url=r.headers['location'];assert run(c,url,0).status_code==303;assert len(calls)==1
    with ZipFile(BytesIO(c.get(url+'/exportar/zip').content)) as z:
        assert {'01-curso/apostila.docx','01-curso/apostila.pdf','01-curso/slides.pptx','01-curso/plano-de-aula.docx','01-curso/avaliacao.docx','01-curso/gabarito.docx','01-curso/divulgacao.pdf'}<=set(z.namelist())
        assert all(z.getinfo(n).file_size>100 for n in z.namelist() if n.endswith(('.pdf','.docx','.pptx')))
    with c.app.state.factory() as db:assert db.scalar(select(func.count(Course.id)))==0
    assert post(c,url+'/incorporar/0').status_code==303


def test_guided_mode_does_not_select_cloud_implicitly(ctx,monkeypatch):
    import json
    monkeypatch.setenv('SGI_PROVIDERS_JSON',json.dumps([{'name':'cloud','base_url':'https://example.com/v1','model':'x','key_env':'TEST_API_KEY','local':False}]))
    c,_=ctx;a=company(c,'A');upload(c,a,'referencia.txt',b'Registros de consulta.')
    r=post(c,f'/empresas/{a}/trabalhos',{'objective':'treinamento','request_text':'Preparar curso com referencia','document_ids':'1','guided_ai':'yes','source_ai_authorized':'yes'})
    assert r.status_code==200 and 'Configure uma IA local' in r.text
    with c.app.state.factory() as db:assert db.scalar(select(func.count(ConsultationJob.id)))==0


def test_native_ollama_enforces_schema_and_loopback(ctx,monkeypatch):
    import json,httpx
    from types import SimpleNamespace
    from sgi.consultation import call_model,Plan,configured_providers
    native={'name':'ollama','base_url':'http://127.0.0.1:11434/v1','model':'qwen3:4b','local':True,'key_env':'TEST_LOCAL','api_style':'ollama'}
    monkeypatch.setenv('SGI_PROVIDERS_JSON',json.dumps([native]))
    calls=[]
    def handler(req):
        if req.url.path=='/api/tags':
            return httpx.Response(200,json={'models':[{'name':native['model']}]})
        payload=json.loads(req.content);calls.append(req.url.path)
        assert req.url.path=='/api/chat' and payload['think'] is False and payload['stream'] is False and payload['format']['type']=='object'
        return httpx.Response(200,json={'done_reason':'stop','message':{'content':'{"tools":["diagnostico"]}'}})
    fac=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    res,meta=call_model(Plan,'Caso fictício',[],{'providers':['ollama']},SimpleNamespace(external_ai_allowed=False),client_factory=fac)
    assert res['tools']==['diagnostico'] and calls==['/api/chat'] and meta['local']
    import pytest
    with pytest.raises(ValueError):configured_providers(explicit=[{**native,'base_url':'https://example.com','local':False}])


def test_column_profile_brazilian_dates_and_isolation(ctx):
    from sgi.analytics import calculate
    c,_=ctx;a=company(c,'A');b=company(c,'B')
    raw='Data;Produção;Descrição\n31/01/2026;1,5;Operação\n30/01/2026;2,5;Operação\n'.encode('cp1252')
    upload(c,a,'dados.csv',raw)
    p=c.get(f'/empresas/{a}/documentos/1/colunas');assert p.status_code==200
    assert p.json()['rows']==2
    cols={x['name']:x for x in p.json()['columns']}
    assert cols['Data']['period'] and cols['Produção']['numeric'] and not cols['Descrição']['numeric']
    assert calculate(raw,'dados.csv','','Data','Produção','soma')['measurements'][0]['value']==4
    assert c.get(f'/empresas/{b}/documentos/1/colunas').status_code==404


def test_nr_investigation_preserves_uncertainty_and_links_candidates(ctx):
    c,_=ctx;a=company(c,'A');upload(c,a,'equipamentos.txt','Máquina de corte, inspeção da proteção de máquina e registros de manutenção de máquinas.'.encode())
    r=post(c,f'/empresas/{a}/trabalhos',{'objective':'seguranca','request_text':'Investigar máquina e registros de manutenção','document_ids':'1'});assert r.status_code==303
    url=r.headers['location'];assert run(c,url,0).status_code==303
    rows=data(c,url)['resultados'][0]['data']['rows'];assert len(rows)==36
    nr12=next(x for x in rows if x['code']=='NR-12')
    assert nr12['state']=='informação insuficiente' and nr12['candidate_source_ids']==[1]
    assert nr12['documents_to_investigate'] and nr12['review_required']
    assert all(x['rule_revision'] and x['documents_to_investigate'] for x in rows)
