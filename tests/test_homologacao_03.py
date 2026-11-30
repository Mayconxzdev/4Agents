"""Homologação HTTP com arquivos de amostra pública e cenários sintéticos adversariais."""
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

from docx import Document as Word
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from pptx import Presentation
from pypdf import PdfReader
from sqlalchemy import select

from sgi.app import create_app
from sgi.models import DocumentPassage, Document

FIXTURE=Path(__file__).parent/'fixtures'/'ipp_populacao_rio_amostra_publica.csv'


def t(client, uri='/'):
    result=client.get(uri)
    assert result.status_code==200
    return re.search(r'name="csrf_token" value="([^"]+)"',result.text).group(1)


def post(client,uri,data=None,**kw):
    return client.post(uri,data={'csrf_token':t(client),**(data or {})},follow_redirects=False,**kw)


def new_client(tmp_path):
    client=TestClient(create_app(tmp_path,testing=True))
    client.__enter__()
    assert post(client,'/setup',{'username':'auditor','password':'Senha-Muito-Forte-123'}).status_code==303
    return client


def company(client,name):
    response=post(client,'/empresas',{'name':name,'sector':'Serviços técnicos','headcount':'35'})
    assert response.status_code==303,response.text[:300]
    return int(response.headers['location'].split('/')[-1])


def upload(client,company_id,filename,content,category='Evidência'):
    r=post(client,f'/empresas/{company_id}/documentos',{'category':category,'title':filename},
           files={'file':(filename,content,'application/octet-stream')})
    assert r.status_code==303,(r.status_code,r.text[:500])
    return r


def pdf_multiplas_paginas():
    out=BytesIO();pdf=canvas.Canvas(out)
    pdf.setFont('Helvetica',14)
    pdf.drawString(52,765,'Demonstrativo de auditoria (SINTETICO)')
    pdf.drawString(52,730,'Atendimento ao programa e escopo do trabalho')
    pdf.showPage()
    pdf.drawString(52,765,'Monitoramento de recomendacoes - acompanhamento pendente')
    pdf.drawString(52,730,'Planilha de status: 7 de 12 recomendacoes analisadas')
    pdf.showPage()
    pdf.drawString(52,765,'Capacitacao da equipe e plano de melhoria')
    pdf.save();return out.getvalue()


def word_com_tabela():
    document=Word()
    document.add_heading('POP simulado de laboratório',0)
    document.add_paragraph('Controle de amostras e rastreabilidade de registros.')
    table=document.add_table(rows=2,cols=2)
    table.cell(0,0).text='Etapa';table.cell(0,1).text='Responsável'
    table.cell(1,0).text='Validação de equipamentos';table.cell(1,1).text='Técnico de laboratório'
    buf=BytesIO();document.save(buf);return buf.getvalue()


def test_pdf_pagina_versao_e_isolamento(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Instituto público referência')
        b=company(client,'[TESTE] Indústria de máquinas')
        upload(client,a,'relatorio.pdf',pdf_multiplas_paginas())
        found=client.get(f'/empresas/{a}/evidencias',params={'q':'recomendacoes'})
        assert found.status_code==200
        assert 'página 2' in found.text
        assert 'relatorio.pdf' in found.text
        assert '7 de 12' in found.text
        assert 'Nenhum trecho localizado' in client.get(f'/empresas/{b}/evidencias',params={'q':'recomendacoes'}).text
        assert client.get(f'/empresas/{b}/documentos/1/baixar').status_code==404
        newer=pdf_multiplas_paginas().replace(b'7 de 12',b'8 de 12')
        # A nova revisão também pode mudar de formato; a antiga não deve surgir na pesquisa.
        assert post(client,f'/empresas/{a}/documentos/1/revisoes',{'edition':'2','note':'correção do relatório'},
                    files={'file':('revisado.txt',b'revisao oficialmente registrada: novo ciclo 2026','text/plain')}).status_code==303
        prior=client.get(f'/empresas/{a}/evidencias',params={'q':'recomendacoes'}).text
        assert 'Nenhum trecho localizado' in prior
        assert 'revisao oficialmente registrada' in client.get(f'/empresas/{a}/evidencias',params={'q':'novo ciclo'}).text
        assert client.get(f'/empresas/{a}/documentos/1/baixar').status_code==200  # histórico preservado


def test_docx_tabelas_csv_publico_e_nrs(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Laboratório clínico')
        upload(client,a,'pop_laboratorio.docx',word_com_tabela(),'Procedimento')
        found=client.get(f'/empresas/{a}/evidencias',params={'q':'validação equipamentos'})
        assert 'tabela 1, linha 2' in found.text and 'Técnico de laboratório' in found.text
        raw=FIXTURE.read_bytes()
        upload(client,a,'ripsa_populacao_rio_amostra_publica.csv',raw,'Registro')
        assert '6312372' in client.get(f'/empresas/{a}/evidencias',params={'q':'6312372'}).text
        assert '48266' in client.get(f'/empresas/{a}/documentos?q=48266').text or 'ripsa_populacao' in client.get(f'/empresas/{a}/documentos?q=48266').text
        nr=post(client,f'/empresas/{a}/nrs/1',{'status':'investigar',
                 'justification':'Aguardar perfil dos estabelecimentos; não é parecer.','reviewer':'Consultor de testes'})
        assert nr.status_code==303
        link=post(client,f'/empresas/{a}/nrs/1/evidencias',{'document_id':'1',
                 'note':'Procedimento relacionado para futura verificação, sem concluir aplicabilidade.','relevance':'a verificar'})
        assert link.status_code==303
        assert 'futura verificação' in client.get(f'/empresas/{a}/nrs').text


def test_escaneado_invalido_sem_inventar_evidencia(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Arquivos difíceis')
        upload(client,a,'imagem.png',b'\x89PNG\r\n\x1a\n' + b'0'*70)
        upload(client,a,'documento_corrompido.pdf',b'%PDF-nao-e-um-pdf-valido')
        page=client.get(f'/empresas/{a}/documentos').text
        assert 'OCR não habilitado' in page
        assert 'falha na extração' in page or 'falha de indexação' in page
        assert 'Nenhum trecho localizado' in client.get(f'/empresas/{a}/evidencias',params={'q':'controles internos'}).text
        assert post(client,f'/empresas/{a}/documentos',files={'file':('suspeito.docx',b'PKinvalid','application/octet-stream')}).status_code==422


def test_fluxo_integrado_dos_quatro_pacotes_sem_conclusoes_fabricadas(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Empresa industrial integrada')
        upload(client,a,'inspecao.pdf',pdf_multiplas_paginas())
        assert post(client,f'/empresas/{a}/auditoria/planos',{
            'title':'Auditoria de registros','objective':'Conferir rastreabilidade documental',
            'scope':'Departamento de manutenção','auditor':'Consultor responsável',
            'criteria':'Procedimento interno autorizado','checklist':'Registros foram verificados? | Procedimento interno PR-001'}).status_code==303
        assert post(client,f'/empresas/{a}/auditoria/planos/1/verificacoes/1',{
            'outcome':'não determinado','evidence_note':'Faltam documentos do período de amostragem',
            'document_id':'1','reviewed_by':'Consultor responsável'}).status_code==303
        assert post(client,f'/empresas/{a}/auditoria/planos/1/encerrar',{
            'signed_by':'Consultor responsável','closing_note':'Ressalva registrada; investigação continua'}).status_code==303
        assert post(client,f'/empresas/{a}/indicadores',{'name':'Inspeções registradas','target':'95','unit':'%','formula_note':'Amostra de teste'}).status_code==303
        csv=b'periodo;valor;fonte\n2026-09;88,0;Planilha de teste\n2026-10;91,5;Planilha de teste\n'
        assert post(client,f'/empresas/{a}/indicadores/1/importar-csv',files={'file':('serie.csv',csv,'text/csv')}).status_code==303
        assert post(client,f'/empresas/{a}/formularios',{'title':'Inspeção por equipe',
             'fields':'Responsável | text | obrigatório\nData | date | obrigatório\nAprovado? | yesno | obrigatório'}).status_code==303
        assert post(client,f'/empresas/{a}/formularios/1',{'f_1':'Supervisão','f_2':'2026-11-22','f_3':'não'}).status_code==303
        assert post(client,f'/empresas/{a}/cursos',{'title':'Treinamento em registros e evidências',
              'audience':'Equipe técnica','objectives':'Registrar evidências verificáveis',
              'modules':'Registro | Identificação de origem e tratamento de exceções\nRevisão | Verificação independente dos registros',
              'questions':'O que é evidência? | Registro verificável | Justificativa técnica pendente'}).status_code==303
        assert client.get(f'/empresas/{a}/relatorio/pdf').content.startswith(b'%PDF-')
        assert client.get(f'/empresas/{a}/relatorio/docx').status_code==200
        ppt=client.get(f'/empresas/{a}/cursos/1/exportar/pptx')
        assert len(Presentation(BytesIO(ppt.content)).slides)>=5
        eval_doc=client.get(f'/empresas/{a}/cursos/1/exportar/avaliacao')
        assert eval_doc.status_code==200
        backup=client.get('/backup');assert backup.status_code==200
        with ZipFile(BytesIO(backup.content)) as z:
            assert 'portal_sgi.sqlite3' in z.namelist()
        assert 'não determinado' in client.get(f'/empresas/{a}/auditoria/planos/1').text


def test_reindexacao_de_documento_legado_e_hash(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Atualização de versão')
        upload(client,a,'antigo.txt',b'Rastreabilidade industrial ciclo futuro')
        db_factory=client.app.state.factory
        with db_factory() as db:
            db.query(DocumentPassage).delete();db.commit()
        assert 'Nenhum trecho localizado' in client.get(f'/empresas/{a}/evidencias',params={'q':'ciclo futuro'}).text
        assert post(client,f'/empresas/{a}/evidencias/reindexar').status_code==303
        assert 'Rastreabilidade industrial' in client.get(f'/empresas/{a}/evidencias',params={'q':'ciclo futuro'}).text
        # Não reindexar conteúdo adulterado após SHA divergente
        with db_factory() as db:
            doc=db.scalar(select(Document).where(Document.company_id==a))
            p=tmp_path/'uploads'/doc.storage_name
            p.write_bytes(b'conteudo que foi alterado sem permissao')
            db.query(DocumentPassage).delete();db.commit()
        assert post(client,f'/empresas/{a}/evidencias/reindexar').status_code==303
        assert 'Nenhum trecho localizado' in client.get(f'/empresas/{a}/evidencias',params={'q':'permissao'}).text
        assert client.get(f'/empresas/{a}/documentos/1/baixar').status_code==409


def test_busca_protegida_contra_xss_e_linguagem_natural(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Informação sensível')
        upload(client,a,'registros.txt',b'Indicador de controles internos para revisao')
        assert 'Indicador de controles' in client.get(f'/empresas/{a}/evidencias',params={'q':'controles internos'}).text
        text=client.get(f'/empresas/{a}/evidencias',params={'q':'<script>alert(123)</script>'}).text
        assert '<script>alert(123)</script>' not in text
        assert '&lt;script&gt;' in text


def test_pdf_mais_de_60_paginas_indica_extracao_parcial(tmp_path):
    out=BytesIO();pdf=canvas.Canvas(out)
    for num in range(1,63):
        pdf.drawString(48,740,f'Ficha de evidencia sintética folha {num}')
        pdf.showPage()
    pdf.save()
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Relatório extenso')
        upload(client,a,'relatorio_62_paginas.pdf',out.getvalue())
        page=client.get(f'/empresas/{a}/documentos').text
        assert 'parcial' in page and 'relatorio_62_paginas.pdf' in page
        assert 'página 60' in client.get(f'/empresas/{a}/evidencias',params={'q':'folha 60'}).text
        assert 'Nenhum trecho localizado' in client.get(f'/empresas/{a}/evidencias',params={'q':'folha 61'}).text


def test_verificacao_estrutural_curso_incompleto_nao_sugere_certificacao(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Cursos de inspeção')
        assert post(client,f'/empresas/{a}/cursos',{
          'title':'Introdução rápida','audience':'Técnicos', 'modules':'Introdução | Tópicos gerais'}).status_code==303
        page=client.get(f'/empresas/{a}/cursos/1/qualidade').text
        assert 'Rascunho com pendências' in page
        assert '9 critérios estruturais' in page
        assert 'Não comprovam precisão normativa' in page
        assert client.get(f'/empresas/{a}/cursos/1/exportar/pdf').status_code==200
        b=company(client,'[TESTE] Outra instituição')
        assert client.get(f'/empresas/{b}/cursos/1/qualidade').status_code==404


def test_importacao_csv_com_erro_rejeita_transacao_completa(tmp_path):
    with new_client(tmp_path) as client:
        a=company(client,'[TESTE] Indicadores críticos')
        assert post(client,f'/empresas/{a}/indicadores',{'name':'Medição do processo'}).status_code==303
        csv_bad=b'periodo;valor;fonte\n2026-09;90;prova\n2026-13;82;erro\n'
        result=post(client,f'/empresas/{a}/indicadores/1/importar-csv',files={'file':('indicadores.csv',csv_bad,'text/csv')})
        assert result.status_code==422
        assert '90.0' not in client.get(f'/empresas/{a}/indicadores').text


def test_diagramacao_pdf_nao_cria_pagina_solta_por_ressalva(tmp_path):
    """Protege saída editorial contra uma segunda página com só uma ressalva."""
    from types import SimpleNamespace as NS
    from sgi.documents import company_report
    company_ = NS(name='[TESTE] Indústria de componentes',sector='Serviços técnicos',headcount=35,description='')
    docs=[NS(id=1,title='inspecao_pdf.pdf',edition='1',is_current=True,category='Evidência',extraction_status='extraído')]
    plans=[NS(id=1,title='Plano de inspeção documental',auditor='Consultor SGI',scope='Processos operacionais',status='em execução')]
    checks=[NS(plan_id=1,id=1,question='Conferir documentos?',criterion='Procedimento interno',outcome='não determinado',document_id=1,reviewed_by='Consultor SGI',evidence_note='Informação não fornecida na amostra')]
    result, mimetype=company_report(company_,docs,[],[],[],{},[],[],format='pdf',audit_plans=plans,audit_checks=checks)
    pdf=PdfReader(BytesIO(result))
    assert mimetype=='application/pdf'
    assert len(pdf.pages)==1
    assert 'A triagem não constitui laudo' in pdf.pages[0].extract_text()
