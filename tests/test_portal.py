"""Fluxos reais HTTP; banco/arquivos isolados para cada caso de teste."""
import os
import re
from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from docx import Document as Docx
from pptx import Presentation

from sgi.app import create_app


@pytest.fixture
def ctx(tmp_path):
    app = create_app(tmp_path, testing=True)
    with TestClient(app) as client:
        page = client.get('/setup')
        token = extract_csrf(page.text)
        r = client.post('/setup', data={'csrf_token': token, 'username': 'consultor', 'password': 'senha-Forte-com-123'}, follow_redirects=False)
        assert r.status_code == 303
        yield client, tmp_path


def extract_csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "CSRF token missing on HTML page"
    return match.group(1)


def token(client, url='/'):
    r=client.get(url)
    assert r.status_code==200, r.text[:250]
    return extract_csrf(r.text)


def post(client, url, data=None, **kwargs):
    data = dict(data or {})
    data['csrf_token'] = token(client)
    return client.post(url, data=data, follow_redirects=False, **kwargs)


def company(client, name):
    r=post(client,'/empresas',{'name':name,'sector':'indústria', 'headcount':'18'})
    assert r.status_code==303, r.text
    return int(r.headers['location'].split('/')[-1])


def test_bootstrap_and_auth(tmp_path):
    with TestClient(create_app(tmp_path, testing=True)) as client:
        assert client.get('/', follow_redirects=False).status_code == 303
        assert client.get('/', follow_redirects=False).headers['location'] == '/login'
        assert client.get('/login', follow_redirects=False).headers['location'] == '/setup'
        c=extract_csrf(client.get('/setup').text)
        assert client.post('/setup',data={'csrf_token':c,'username':'admin','password':'fraca'},follow_redirects=False).status_code==200
        c=extract_csrf(client.get('/setup').text)
        assert client.post('/setup',data={'csrf_token':c,'username':'admin','password':'senha-Forte-123456'},follow_redirects=False).status_code==303
        assert client.get('/').status_code==200
        assert client.get('/setup', follow_redirects=False).headers['location']=='/login'
        bad=client.post('/empresas',data={'name':'intruso'},follow_redirects=False)
        assert bad.status_code==403
        assert post(client,'/logout').status_code==303
        assert client.get('/empresas', follow_redirects=False).status_code==303
        assert post(client,'/login',{'username':'admin','password':'errada'}).status_code==200
        assert post(client,'/login',{'username':'admin','password':'senha-Forte-123456'}).status_code==303


def test_company_documents_isolation_and_search(ctx):
    c, _ = ctx
    a,b=company(c,'Indústria Horizonte'),company(c,'Escritório Azul')
    doc=b'Inspecao de maquinas e manutencao programada, registros de campo.'
    r=post(c,f'/empresas/{a}/documentos',{'title':'Procedimento de manutenção','category':'Procedimento'},
           files={'file':('procedimento.txt',doc,'text/plain')})
    assert r.status_code==303, r.text
    index=c.get(f'/empresas/{a}/documentos?q=manutencao')
    assert 'Procedimento de manutenção' in index.text
    assert 'Inspecao de maquinas' in c.get(f'/empresas/{a}/documentos?q=Inspecao').text or 'Procedimento de manutenção' in c.get(f'/empresas/{a}/documentos?q=Inspecao').text
    assert 'Procedimento de manutenção' not in c.get(f'/empresas/{b}/documentos').text
    assert c.get(f'/empresas/{b}/documentos/1/baixar').status_code==404
    assert c.get(f'/empresas/{a}/documentos/1/baixar').content==doc
    assert post(c,f'/empresas/{a}/documentos',files={'file':('malware.exe',b'bad','application/octet-stream')}).status_code==415
    assert post(c,f'/empresas/{a}/documentos',files={'file':('vazio.txt',b'','text/plain')}).status_code==413


def test_nr_triage_requires_author_and_reason(ctx):
    c,_=ctx;a=company(c,'Tecelagem Sol')
    page=c.get(f'/empresas/{a}/nrs');assert 'NR-12' in page.text
    invalid=post(c,f'/empresas/{a}/nrs/1',{'status':'potencialmente aplicável','justification':'','reviewer':'Ana'})
    assert invalid.status_code==422
    accepted=post(c,f'/empresas/{a}/nrs/1',{'status':'investigar','justification':'Avaliar atividade e exposições da unidade.','reviewer':'Ana'})
    assert accepted.status_code==303
    assert 'Avaliar atividade e exposições da unidade' in c.get(f'/empresas/{a}/nrs').text


def test_audits_actions_and_cross_company_evidence(ctx):
    c,_=ctx;a=company(c,'Indústria Alfa');b=company(c,'Indústria Beta')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('registro.txt',b'comprovante','text/plain')}).status_code==303
    cross=post(c,f'/empresas/{b}/auditoria/achados',{'title':'Achado indevido','document_id':'1'})
    assert cross.status_code==404
    r=post(c,f'/empresas/{a}/auditoria/achados',{'title':'Inspeção sem registro',
           'description':'Registro não localizado no acervo examinado','criterion':'Procedimento interno PR-01',
           'document_id':'1','kind':'não conformidade proposta','severity':'média'})
    assert r.status_code==303
    assert post(c,f'/empresas/{b}/auditoria/1/acoes',{'title':'Ação fora da empresa'}).status_code==404
    assert post(c,f'/empresas/{a}/auditoria/1/acoes',{'title':'Solicitar e verificar registros','owner':'Ana','due_date':'2026-12-14'}).status_code==303
    fail=post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'concluída','evidence_note':'Registro recuperado'})
    assert fail.status_code==422
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'em execução','evidence_note':'Registro recebido'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'executada','evidence_note':'Registro recuperado'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'verificação de eficácia','evidence_note':'Registro recuperado'}).status_code==303
    okay=post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'concluída','evidence_note':'Registro recuperado',
          'efficacy':'yes','verified_by':'Supervisora Ana','verification_note':'Acompanhamento confirmou eficácia'})
    assert okay.status_code==303
    page=c.get(f'/empresas/{a}/auditoria').text
    assert 'encerrado' in page and 'Solicitar e verificar registros' in page


def test_indicator_measurement_validation_and_update(ctx):
    c,_=ctx;a=company(c,'Empresa de Serviços')
    assert post(c,f'/empresas/{a}/indicadores',{'name':'Aderência à inspeção','target':'95','unit':'%'}) .status_code==303
    assert post(c,f'/empresas/{a}/indicadores/1/medicoes',{'period':'2026-13','value':'40'}).status_code==422
    assert post(c,f'/empresas/{a}/indicadores/1/medicoes',{'period':'2026-11','value':'89.5','source':'Controle mestre'}).status_code==303
    assert post(c,f'/empresas/{a}/indicadores/1/medicoes',{'period':'2026-11','value':'90.5','source':'Revisão'}).status_code==303
    page=c.get(f'/empresas/{a}/indicadores').text
    assert '90.5' in page and '89.5' not in page


def test_real_form_submission_and_company_isolation(ctx):
    c,_=ctx;a=company(c,'Indústria Z');b=company(c,'Indústria Y')
    fields='Equipamento | text | obrigatório\nData | date | obrigatório\nEstá conforme? | yesno | obrigatório\nValor | number | opcional'
    assert post(c,f'/empresas/{a}/formularios',{'title':'Inspeção de máquinas','fields':fields}).status_code==303
    assert c.get(f'/empresas/{b}/formularios/1').status_code==404
    assert post(c,f'/empresas/{a}/formularios/1',{'f_1':'Torno','f_2':'2026-11-20','f_3':'talvez'}).status_code==422
    assert post(c,f'/empresas/{a}/formularios/1',{'f_1':'Torno','f_2':'2026-11-20','f_3':'sim','f_4':'45.2'}).status_code==303
    result=c.get(f'/empresas/{a}/formularios/1').text
    assert 'Torno' in result and '45.2' in result


def test_course_and_report_exports_are_valid(ctx):
    c,_=ctx;a=company(c,'Consultoria Delta')
    r=post(c,f'/empresas/{a}/cursos',{'title':'Rotina de inspeção', 'audience':'Supervisores',
             'objectives':'Saber registrar observações',
             'modules':'Introdução | Explicação do propósito da inspeção\nEvidências | Como registrar e localizar evidências'})
    assert r.status_code==303
    doc=c.get(f'/empresas/{a}/cursos/1/exportar/docx')
    assert doc.status_code==200
    assert 'Rotina de inspeção' in '\n'.join(p.text for p in Docx(BytesIO(doc.content)).paragraphs)
    ppt=c.get(f'/empresas/{a}/cursos/1/exportar/pptx')
    assert ppt.status_code==200 and len(Presentation(BytesIO(ppt.content)).slides)==7
    assert c.get(f'/empresas/{a}/cursos/1/exportar/pdf').content[:5]==b'%PDF-'
    report=c.get(f'/empresas/{a}/relatorio/docx')
    assert report.status_code==200
    assert 'Consultoria Delta' in '\n'.join(p.text for p in Docx(BytesIO(report.content)).paragraphs)
    assert c.get(f'/empresas/{a}/relatorio/pdf').content[:5]==b'%PDF-'
    assert c.get(f'/empresas/{a}/cursos/199/exportar/docx').status_code==404


def test_backup_contains_sqlite_and_uploaded_file(ctx):
    c,_=ctx;a=company(c,'Armazém Boa Vista')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('medicao.csv',b'periodo,valor\n2026-11,88','text/csv')}).status_code==303
    res=c.get('/backup')
    assert res.status_code==200
    with ZipFile(BytesIO(res.content)) as z:
        names=z.namelist()
        assert 'portal_sgi.sqlite3' in names and any(n.startswith('uploads/') for n in names)
        assert 'secret.key' not in names
        assert z.read('portal_sgi.sqlite3')[:16]==b'SQLite format 3\x00'


def test_ai_is_not_implicitly_enabled(ctx):
    c,_=ctx;a=company(c,'Indústria Confidencial')
    page=c.get(f'/assistente/{a}').text
    assert 'Nenhum modelo configurado' in page
    response=post(c,f'/assistente/{a}',{'prompt':'Quero um roteiro de auditoria detalhado'})
    assert response.status_code==200 and 'Configure modelo' in response.text


def test_no_stored_xss(ctx):
    c,_=ctx;company(c,'<script>alert(1)</script>')
    html=c.get('/empresas').text
    assert '&lt;script&gt;' in html
    assert '<script>alert(1)</script>' not in html


def test_no_cross_company_report_or_course(ctx):
    c,_=ctx;a=company(c,'Empresa A');b=company(c,'Empresa B')
    assert post(c,f'/empresas/{a}/cursos',{'title':'Treinamento interno','modules':'Modulo | Conteúdo'}).status_code==303
    assert c.get(f'/empresas/{b}/cursos/1/exportar/docx').status_code==404
    assert c.get('/empresas/999/relatorio/pdf').status_code==404


def test_diagnostic_creates_real_tasks_idempotently(ctx):
    c,_=ctx;a=company(c,'Empresa para Diagnóstico')
    page=c.get(f'/empresas/{a}/diagnostico')
    assert page.status_code==200
    assert '10 verificações determinísticas' in page.text
    assert post(c,f'/empresas/{a}/diagnostico/gerar-tarefas').status_code==303
    page=c.get(f'/empresas/{a}').text
    assert 'Solicitar e inventariar documentos do estabelecimento' in page
    assert post(c,f'/empresas/{a}/diagnostico/gerar-tarefas').status_code==303
    page2=c.get(f'/empresas/{a}').text
    assert page2.count('Solicitar e inventariar documentos do estabelecimento')==1


def test_nr_evidence_matrix_is_company_scoped(ctx):
    c,_=ctx;a=company(c,'Empresa de Máquinas');b=company(c,'Empresa de Roupas')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('prova.txt',b'Registro de manutencao','text/plain')}).status_code==303
    assert post(c,f'/empresas/{b}/nrs/1/evidencias',{'document_id':'1','note':'Não deveria passar'}).status_code==404
    assert post(c,f'/empresas/{a}/nrs/1/evidencias',{'document_id':'1','note':'Procedimento observado','relevance':'relacionada'}).status_code==303
    assert 'Procedimento observado' in c.get(f'/empresas/{a}/nrs').text
    doc=c.get(f'/empresas/{a}/relatorio/docx').content
    assert 'Procedimento observado' in '\n'.join(p.text for p in Docx(BytesIO(doc)).paragraphs)


def test_restoration_validates_and_recovers(ctx, tmp_path):
    from scripts.restore_backup import restore
    c,_=ctx;a=company(c,'Indústria de Teste de Backup')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('arquivo.txt',b'conteudo','text/plain')}).status_code==303
    backup=c.get('/backup').content
    backup_path=tmp_path/'back.zip';backup_path.write_bytes(backup)
    target=tmp_path/'destination';target.mkdir()
    recovery=restore(backup_path,target,confirm=True,check_server=False)
    assert (target/'portal_sgi.sqlite3').is_file()
    assert len(list((target/'uploads').iterdir()))==1
    from sqlite3 import connect
    with connect(target/'portal_sgi.sqlite3') as db:
        assert db.execute('select count(*) from companies').fetchone()[0]==1
    assert recovery.is_dir()
    bad=tmp_path/'evil.zip'
    with ZipFile(bad,'w') as z:
        z.writestr('../unsafe.txt', 'bad')
        z.writestr('portal_sgi.sqlite3', backup)
    with pytest.raises(ValueError,match='Caminho inesperado'):
        restore(bad,target,confirm=True,check_server=False)


def test_all_areas_render_after_records(ctx):
    c,_=ctx;a=company(c,'Empresa renderizada')
    for suffix in ('','/documentos','/nrs','/auditoria','/indicadores','/formularios','/cursos','/diagnostico'):
        r=c.get(f'/empresas/{a}{suffix}')
        assert r.status_code==200, (suffix,r.text[:300])
        assert '<!doctype html>' in r.text.lower()
        assert 'Empresa renderizada' in r.text
    assert c.get(f'/assistente/{a}').status_code==200
    assert c.get('/historico').status_code==200


def test_negative_measurement_does_not_get_abs_bar_chart(ctx):
    c,_=ctx;a=company(c,'Empresa Desvio')
    assert post(c,f'/empresas/{a}/indicadores',{'name':'Variação de saldo'}).status_code==303
    assert post(c,f'/empresas/{a}/indicadores/1/medicoes',{'period':'2026-11','value':'-25','source':'Conciliação'}).status_code==303
    page=c.get(f'/empresas/{a}/indicadores').text
    assert 'Valores negativos detectados' in page
    assert '<td>-25.0</td>' in page


def test_coordinator_requires_approval_and_records_real_work(ctx):
    c,_=ctx;a=company(c,'Empresa Planejamento')
    r=post(c,f'/empresas/{a}/orquestrador',{'request_text':'Faça diagnóstico e gere tarefas das pendências existentes'})
    assert r.status_code==303
    initial=c.get(f'/empresas/{a}').text
    assert 'Completar perfil e atividades do estabelecimento' not in initial
    plans=c.get(f'/empresas/{a}/orquestrador').text
    assert 'aguardando aprovação' in plans
    assert 'Gerar tarefas reais' in plans
    r=post(c,f'/empresas/{a}/orquestrador/1/decidir',{'decision':'executar'})
    assert r.status_code==303
    assert 'Completar perfil e atividades do estabelecimento' in c.get(f'/empresas/{a}').text
    assert post(c,f'/empresas/{a}/orquestrador/1/decidir',{'decision':'executar'}).status_code==409
    assert 'executado' in c.get(f'/empresas/{a}/orquestrador').text


def test_coordinator_rejects_and_is_company_scoped(ctx):
    c,_=ctx;a=company(c,'Empresa X');b=company(c,'Empresa Y')
    assert post(c,f'/empresas/{a}/orquestrador',{'request_text':'Crie tarefa para solicitar nota fiscal'}) .status_code==303
    assert post(c,f'/empresas/{b}/orquestrador/1/decidir',{'decision':'executar'}).status_code==404
    assert post(c,f'/empresas/{a}/orquestrador/1/decidir',{'decision':'rejeitar'}).status_code==303
    assert 'solicitar nota fiscal' not in c.get(f'/empresas/{a}').text
    assert post(c,f'/empresas/{a}/orquestrador/1/decidir',{'decision':'executar'}).status_code==409


def test_action_transitions_cannot_skip_efficacy(ctx):
    c,_=ctx;a=company(c,'Empresa Transição')
    assert post(c,f'/empresas/{a}/auditoria/achados',{'title':'Achado'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/1/acoes',{'title':'Ação'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'verificação de eficácia','evidence_note':'Teste'}).status_code==422
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'em execução'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/acoes/1',{'status':'executada'}).status_code==422


def test_full_training_pack_uses_instructor_content(ctx):
    c,_=ctx;a=company(c,'Empresa Treinamento')
    payload={'title':'Inspeção e registros','audience':'Equipe operacional','duration_hours':'8',
      'objectives':'Reconhecer como registrar as evidências','prerequisites':'Conhecimentos básicos de inspeção',
      'modules':'Registro | Conteúdo prático fornecido pelo instrutor',
      'questions':'O que comprova uma inspeção? | Registro datado verificável | A trilha documental apoia verificação',
      'references':'Procedimento interno PR-22 (material da empresa)',
      'promotional_text':'Treinamento prático de inspeção e organização de registros.'}
    assert post(c,f'/empresas/{a}/cursos',payload).status_code==303
    for fmt,expected in [('plano','Plano de ensino'),('avaliacao','Questão 1'),('gabarito','Registro datado verificável')]:
        response=c.get(f'/empresas/{a}/cursos/1/exportar/{fmt}')
        assert response.status_code==200
        doc=Docx(BytesIO(response.content))
        content='\n'.join(p.text for p in doc.paragraphs)
        assert expected in content
    promo=c.get(f'/empresas/{a}/cursos/1/exportar/divulgacao')
    assert promo.status_code==200 and promo.content.startswith(b'%PDF-')
    ppt=Presentation(BytesIO(c.get(f'/empresas/{a}/cursos/1/exportar/pptx').content))
    assert len(ppt.slides)==5


def test_security_headers_and_no_external_scripts(ctx):
    c,_=ctx
    r=c.get('/')
    assert r.headers['x-content-type-options']=='nosniff'
    assert r.headers['x-frame-options']=='DENY'
    assert "script-src 'self'" in r.headers['content-security-policy']
    assert 'src="https://' not in r.text

# 0.2: tests for complete audit plan workflow, document revisions and bulk import

def test_audit_plan_full_lifecycle_with_evidence_and_exports(ctx):
    c,_=ctx
    a,b=company(c,'Oficina Horizonte'),company(c,'Escritório Irmão')
    assert post(c,f'/empresas/{a}/documentos', files={'file':('procedimento.txt',b'Procedimento PR-01 e checklist de inspecao','text/plain')}).status_code==303
    data={'title':'Auditoria interna do processo de inspeções','objective':'Avaliar registros do processo',
          'scope':'Unidade produtiva e inspeções do período','criteria':'Procedimento interno PR-01',
          'auditor':'Auditor Júnior','scheduled_for':'2026-12-15',
          'checklist':'Procedimentos foram revisados? | PR-01\nExistem evidências de inspeções executadas? | Registro interno REC-02'}
    bad=post(c,f'/empresas/{a}/auditoria/planos',{**data,'checklist':''})
    assert bad.status_code==422
    res=post(c,f'/empresas/{a}/auditoria/planos',data)
    assert res.status_code==303,res.text
    assert res.headers['location'].endswith('/1')
    assert c.get(f'/empresas/{b}/auditoria/planos/1').status_code==404
    assert post(c,f'/empresas/{b}/auditoria/planos/1/encerrar',{'signed_by':'Outra','closing_note':'Inacessível'}).status_code==404
    check_url=f'/empresas/{a}/auditoria/planos/1/verificacoes/'
    assert post(c,check_url+'1',{'outcome':'atende','reviewed_by':'Ana','evidence_note':'Documento localizado','document_id':'999'}).status_code==404
    assert post(c,check_url+'1',{'outcome':'atende','reviewed_by':'','evidence_note':'Conforme'}).status_code==422
    assert post(c,check_url+'1',{'outcome':'atende','reviewed_by':'Ana','evidence_note':'Procedimento localizado','document_id':'1'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/planos/1/encerrar',{'signed_by':'Ana','closing_note':'Há pendências'}).status_code==422
    assert post(c,check_url+'2',{'outcome':'não atende','reviewed_by':'Ana','evidence_note':'Registros ainda não recebidos'}).status_code==303
    assert post(c,check_url+'2/achado',{'title':'Ausência de registros comprovados','severity':'alta'}).status_code==303
    assert 'Ausência de registros comprovados' in c.get(f'/empresas/{a}/auditoria').text
    docx=c.get(f'/empresas/{a}/auditoria/planos/1/exportar/docx')
    assert docx.status_code==200
    content='\n'.join(p.text for p in Docx(BytesIO(docx.content)).paragraphs)
    assert 'Procedimento localizado' in content and 'PR-01' in content and 'SHA-256' in content
    pdf=c.get(f'/empresas/{a}/auditoria/planos/1/exportar/pdf')
    assert pdf.status_code==200 and pdf.content.startswith(b'%PDF-')
    assert post(c,f'/empresas/{a}/auditoria/planos/1/encerrar',{'signed_by':'Ana','closing_note':'Registrar plano de ação para não atendimento'}).status_code==303
    assert post(c,check_url+'1',{'outcome':'não atende','reviewed_by':'Ana','evidence_note':'Alteração posterior'}).status_code==409
    assert 'concluído' in c.get(f'/empresas/{a}/auditoria/planos/1').text
    assert c.get(f'/empresas/{b}/auditoria/planos/1/exportar/pdf').status_code==404


def test_document_revision_is_immutable_and_integrity_checked(ctx):
    c,root=ctx;a=company(c,'Laboratório de Controle');b=company(c,'Empresa Paralela')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('pr01.txt',b'procedimento versao anterior','text/plain')}).status_code==303
    oldurl=f'/empresas/{a}/documentos/1/baixar'
    assert c.get(oldurl).content==b'procedimento versao anterior'
    url=f'/empresas/{a}/documentos/1/revisoes'
    assert 'Sequência 1' in c.get(url).text
    assert post(c,f'/empresas/{b}/documentos/1/revisoes',{'edition':'2','note':'intrusão'}, files={'file':('pr02.txt',b'dado','text/plain')}).status_code==404
    revision=post(c,url,{'edition':'02','note':'Revisão em função do novo checklist'},
                  files={'file':('pr02.txt',b'procedimento versao nova em uso','text/plain')})
    assert revision.status_code==303,revision.text
    assert revision.headers['location'].endswith('/2/revisoes')
    assert c.get(oldurl).content==b'procedimento versao anterior'
    assert c.get(f'/empresas/{a}/documentos/2/baixar').content==b'procedimento versao nova em uso'
    assert 'Sequência 2' in c.get(f'/empresas/{a}/documentos/2/revisoes').text
    assert 'pr02.txt' in c.get(f'/empresas/{a}/documentos').text
    assert f'/empresas/{a}/documentos/1/baixar' not in c.get(f'/empresas/{a}/documentos').text
    assert post(c,url,{'edition':'03','note':'Tentativa em versão substituída'},
             files={'file':('pr03.txt',b'outro','text/plain')}).status_code==409
    files=list((root/'uploads').glob('*.txt'))
    assert len(files)==2
    newer=next(p for p in files if p.read_bytes()==b'procedimento versao nova em uso')
    newer.write_bytes(b'arquivo alterado sem registro')
    assert c.get(f'/empresas/{a}/documentos/2/baixar').status_code==409


def test_fts_search_company_scoped_accents_and_injection(ctx):
    c,_=ctx;a=company(c,'Empresa Norte');b=company(c,'Empresa Sul')
    assert c.app.state.fts_enabled
    assert post(c,f'/empresas/{a}/documentos',{'title':'Manual interno'},
        files={'file':('manual.txt','Revisão de manutenção com peças sobressalentes.'.encode(),'text/plain')}).status_code==303
    assert 'Manual interno' in c.get(f'/empresas/{a}/documentos?q=manutencao').text
    assert 'Manual interno' not in c.get(f'/empresas/{b}/documentos?q=manutencao').text
    assert c.get(f'/empresas/{a}/documentos?q=%22%27%20OR%20*').status_code==200


def test_bad_office_zip_bomb_rejected(ctx):
    from zipfile import ZipFile as Z
    c,_=ctx;a=company(c,'Empresa Segura')
    archive=BytesIO()
    with Z(archive,'w',compression=8,compresslevel=9) as z:
        z.writestr('[Content_Types].xml','<types />')
        z.writestr('word/document.xml', b'x'*(6*1024*1024))
    response=post(c,f'/empresas/{a}/documentos',files={'file':('teste.docx',archive.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    assert response.status_code==422
    assert not list(c.app.state.folder.joinpath('uploads').iterdir())


def test_indicator_csv_atomic_import_overwrite_and_company_scope(ctx):
    c,_=ctx;a=company(c,'Empresa de Inspeções');b=company(c,'Empresa Vizinha')
    assert post(c,f'/empresas/{a}/indicadores',{'name':'Taxa de auditorias no prazo'}).status_code==303
    url=f'/empresas/{a}/indicadores/1/importar-csv'
    assert post(c,f'/empresas/{b}/indicadores/1/importar-csv',files={'file':('medicoes.csv',b'periodo;valor\n2026-01;50','text/csv')}).status_code==404
    invalid=b'periodo;valor;fonte\n2026-01;75,5;Planilha interna\n2026-13;33;Errado\n'
    assert post(c,url,files={'file':('medicoes.csv',invalid,'text/csv')}).status_code==422
    assert '75.5' not in c.get(f'/empresas/{a}/indicadores').text
    valid=b'periodo;valor;fonte\n2026-01;75,5;Planilha interna\n2026-02;88,25;Auditoria\n'
    assert post(c,url,files={'file':('medicoes.csv',valid,'text/csv')}).status_code==303
    page=c.get(f'/empresas/{a}/indicadores').text
    assert '75.5' in page and '88.25' in page
    assert post(c,url,files={'file':('medicoes.csv',valid,'text/csv')}).status_code==409
    overwrite='periodo;valor;fonte\n2026-01;99,5;Revisão autorizada\n'.encode()
    assert post(c,url,{'overwrite':'yes'},files={'file':('medicoes.csv',overwrite,'text/csv')}).status_code==303
    page=c.get(f'/empresas/{a}/indicadores').text
    assert '99.5' in page and '75.5' not in page


def test_schema_upgrade_additive_and_old_database_preserved(tmp_path):
    import sqlite3
    from sgi.app import create_app
    from sgi.storage import SCHEMA_VERSION
    target=tmp_path/'portal_sgi.sqlite3'
    with sqlite3.connect(target) as conn:
        conn.execute('CREATE TABLE documents (id INTEGER PRIMARY KEY, title TEXT, extracted_text TEXT)')
        conn.execute("INSERT INTO documents(id,title,extracted_text) VALUES(47,'Registro antigo','Conteúdo anterior')")
    application=create_app(tmp_path,testing=True)
    with sqlite3.connect(target) as conn:
        columns={r[1] for r in conn.execute('PRAGMA table_info(documents)')}
        assert {'series_id','revision_index','is_current','scope_id'}.issubset(columns)
        assert conn.execute('SELECT id,series_id,revision_index,is_current FROM documents').fetchone()==(47,47,1,1)
        assert conn.execute('SELECT company_id,scope_id FROM documents WHERE id=47').fetchone()==(None,None)
        assert conn.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION==5
    assert application.version=='0.5.0'


def test_ai_document_context_is_explicit_and_company_scoped(ctx,monkeypatch):
    import httpx
    c,_=ctx;a=company(c,'Empresa IA Local');b=company(c,'Empresa Outra')
    assert post(c,f'/empresas/{a}/documentos', files={'file':('fonte.txt',b'Inspecao interna registrada em 2026-11-20.','text/plain')}).status_code==303
    monkeypatch.setenv('SGI_AI_BASE_URL','http://127.0.0.1:11434/v1')
    monkeypatch.setenv('SGI_AI_MODEL','modelo-local-teste')
    monkeypatch.delenv('SGI_AI_EXTERNAL',raising=False)
    assert post(c,f'/assistente/{a}',{'prompt':'Avalie a documentação disponível para preparar um roteiro','document_id':'1'}).status_code==422
    assert post(c,f'/assistente/{b}',{'prompt':'Avalie o documento indevido','document_id':'1','document_permission':'yes'}).status_code==404
    requests=[]
    original_client=httpx.Client
    def local_client(*args,**kwargs):
        def reply(req):
            requests.append(req)
            return httpx.Response(200,json={'choices':[{'message':{'content':'Rascunho com fonte documental #1, sujeito à revisão.'}}]})
        return original_client(transport=httpx.MockTransport(reply),timeout=kwargs.get('timeout',35))
    monkeypatch.setattr(httpx,'Client',local_client)
    r=post(c,f'/assistente/{a}',{'prompt':'Prepare roteiro para o processo de inspeção','document_id':'1','document_permission':'yes'})
    assert r.status_code==200 and 'Rascunho com fonte documental #1' in r.text
    assert requests and 'Inspecao interna registrada' in requests[0].content.decode()
    assert 'SHA-256' in requests[0].content.decode()
    assert 'Empresa Outra' not in requests[0].content.decode()


def test_external_ai_cannot_receive_local_or_internal_docs(ctx,monkeypatch):
    c,_=ctx;a=company(c,'Confidencialidade Empresarial')
    assert post(c,f'/empresas/{a}/documentos',files={'file':('restrito.txt',b'Lista interna com dados da empresa','text/plain')}).status_code==303
    monkeypatch.setenv('SGI_AI_BASE_URL','https://api.exemplo.com/v1')
    monkeypatch.setenv('SGI_AI_MODEL','modelo-teste')
    monkeypatch.setenv('SGI_AI_EXTERNAL','1')
    assert post(c,f'/empresas/{a}/politica-ia',{'allowed':'yes'}).status_code==303
    response=post(c,f'/assistente/{a}',{'prompt':'Analise este documento para planejamento',
        'consent':'yes','document_id':'1','document_permission':'yes'})
    assert response.status_code==403 and 'não podem ser enviados' in response.text


def test_coordinator_composes_nr_and_audit_followups_with_approval(ctx):
    c,_=ctx;a=company(c,'Indústria Consultiva');b=company(c,'Outro Cliente')
    assert post(c,f'/empresas/{a}/nrs/1',{'status':'informação insuficiente',
        'justification':'Faltam dados da unidade','reviewer':'Ana'}).status_code==303
    assert post(c,f'/empresas/{a}/auditoria/planos',{
        'title':'Plano de auditoria fabril','objective':'Analisar registros internos',
        'scope':'Unidade principal','auditor':'Ana',
        'checklist':'O procedimento está documentado? | PR-01'}).status_code==303
    # The plan is stored but no tasks may run without explicit approval.
    url=f'/empresas/{a}/orquestrador'
    assert post(c,url,{'request_text':'Verifique pendências da auditoria e triagem de NRs para abrir tarefas'}).status_code==303
    assert 'de auditoria' in c.get(url).text and 'das NRs' in c.get(url).text
    assert 'Auditoria #1: investigar verificação #1' not in c.get(f'/empresas/{a}').text
    assert post(c,f'{url}/1/decidir',{'decision':'executar'}).status_code==303
    page=c.get(f'/empresas/{a}').text
    assert 'Auditoria #1: investigar verificação #1' in page
    assert 'Investigar NR-01: dados e evidências pendentes' in page
    assert 'Auditoria #1: investigar verificação #1' not in c.get(f'/empresas/{b}').text
    assert post(c,f'{url}/1/decidir',{'decision':'executar'}).status_code==409
    assert post(c,url,{'request_text':'Verifique pendências da auditoria e triagem de NRs para abrir tarefas'}).status_code==303
    assert post(c,f'{url}/2/decidir',{'decision':'executar'}).status_code==303
    assert c.get(f'/empresas/{a}').text.count('Investigar NR-01: dados e evidências pendentes')==1
