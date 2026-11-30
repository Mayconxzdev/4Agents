from io import BytesIO
from docx import Document
from docx.shared import Pt, Cm, RGBColor

LABELS={'state':'Situação','source':'Fonte','source_ids':'Trechos de referência','sources':'Referências','data':'Resultados','title':'Título','heading':'Seção','text':'Conteúdo','content':'Conteúdo','question':'Pergunta','answer':'Resposta','rationale':'Justificativa','uncertainties':'Incertezas','scope':'Escopo','profile':'Perfil','checks':'Verificações','action':'Ação sugerida','area':'Área','rows':'Registros','code':'Código','declared':'Informado','measurements':'Medições','period':'Período','value':'Valor','diff':'Diferenças','modules':'Módulos','questions':'Questões','fields':'Campos','sha256':'SHA-256'}

def export_job(job,company):
    doc=Document();sec=doc.sections[0];sec.top_margin=Cm(2);sec.bottom_margin=Cm(2)
    doc.styles['Normal'].font.name='Aptos';doc.styles['Normal'].font.size=Pt(10.5)
    for name in ('Title','Heading 1','Heading 2','Heading 3'):
        doc.styles[name].font.color.rgb=RGBColor.from_string('174853')
    sec.header.paragraphs[0].text='PORTAL SGI  |  CONSULTORIA E EVIDÊNCIAS'
    sec.footer.paragraphs[0].text='Rascunho técnico • Revisão profissional obrigatória'
    doc.add_heading('Trabalho de consultoria SGI',0);doc.add_paragraph(f'{company.name} | Trabalho #{job.id} | {job.status}')
    doc.add_paragraph('RASCUNHO — revisão profissional obrigatória. Não constitui parecer ou certificação.')
    doc.add_heading('Solicitação',1);doc.add_paragraph(job.request_text)
    if getattr(job,'options',{}).get('planning_notes'):
        doc.add_heading('Limites e pré-requisitos',1)
        for note in job.options['planning_notes']:doc.add_paragraph(note,style='List Bullet')
    def show(data,depth=0):
        if isinstance(data,dict):
            for k,v in data.items():
                if k=='text' and isinstance(v,str) and len(v)>2000 and ('sha256_html' in data or 'retrieved_at' in data):v=v[:1400]+' … Consulte captura integral disponível no pacote.'
                title=LABELS.get(k,k.replace('_',' ').capitalize())
                if isinstance(v,(dict,list)):
                    if v: doc.add_heading(title,min(4,depth+2));show(v,depth+1)
                elif v is not None: doc.add_paragraph(f'{title}: {v}')
        elif isinstance(data,list):
            for v in data:
                if isinstance(v,(dict,list)): show(v,depth)
                else: doc.add_paragraph(str(v),style='List Bullet')
        else: doc.add_paragraph(str(data))
    for r in job.results:
        doc.add_heading(r['label'],1)
        data=r.get('data',{})
        if r['tool'] in ('pesquisa','pesquisa_empresa','normas_fontes'):
            data={k:v for k,v in data.items() if k!='catalog'}
        show(data)
        if r.get('quality_warnings'):
            doc.add_heading('Alertas de revisão técnica',2)
            for warning in r['quality_warnings']:doc.add_paragraph(warning,style='List Bullet')

        if r.get('sources'): doc.add_heading('Fontes consultadas (candidatas)',2);show(r['sources'])
        if r.get('model'): doc.add_heading('Modelo utilizado',2);show(r['model'])
        doc.add_paragraph(r['disclaimer'])
    if job.cursor<len(job.steps): doc.add_paragraph('Trabalho incompleto: etapas restantes não foram executadas.')
    out=BytesIO();doc.save(out);return out.getvalue()


def export_result(result,company,job_id):
    if result['tool']!='procedimento':
        from types import SimpleNamespace
        return export_job(SimpleNamespace(id=job_id,status='rascunho',request_text=result['label'],results=[result],cursor=1,steps=[result['tool']]),company)
    data=result['data'];doc=Document();s=doc.sections[0];s.top_margin=Cm(2);s.bottom_margin=Cm(2);doc.styles['Normal'].font.name='Aptos';doc.styles['Normal'].font.size=Pt(10.5)
    doc.add_heading(data['title'],0);doc.add_paragraph(f'{company.name} | RASCUNHO DE PROCEDIMENTO | Trabalho #{job_id}')
    doc.add_paragraph('Revisão: preliminar. Responsável, vigência, aprovação e código documental a confirmar.')
    for section in data['sections']:
        doc.add_heading(section['heading'],1)
        for p in section['text'].splitlines():
            if p.strip():doc.add_paragraph(p)
        doc.add_paragraph('Trechos de referência: '+(', '.join('#'+str(i) for i in section['source_ids']) or 'a confirmar'))
    doc.add_heading('Pendências de revisão',1)
    for p in data['uncertainties']:doc.add_paragraph(p,style='List Bullet')
    doc.add_heading('Fontes candidatas',1)
    for src in result.get('sources',[]):doc.add_paragraph(f"#{src['id']} — {src['title']} · {src['location']} · edição {src['edition']} · SHA-256 {src['sha256']}")
    doc.add_paragraph(result['disclaimer']);out=BytesIO();doc.save(out);return out.getvalue()


def export_bundle(job,company):
    """Portable review package with individual outputs and all course formats."""
    from zipfile import ZipFile, ZIP_DEFLATED
    import json
    from .consultation import course_from_result
    from .documents import course_package
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('LEIA-ME.txt', f'Trabalho #{job.id} — {company.name}\nEstado: {job.status}\nEtapas realizadas: {job.cursor}/{len(job.steps)}\nTodos os resultados são rascunhos para revisão profissional. Não são pareceres, certificados ou aprovações.\n'.encode('utf-8'))
        z.writestr('relatorio-geral.docx',export_job(job,company))
        z.writestr('resultados.json',json.dumps({'empresa':company.name,'pedido':job.request_text,'estado':job.status,'etapas':job.steps,'resultados':job.results},ensure_ascii=False,indent=2).encode('utf-8'))
        for i,r in enumerate(job.results,1):
            prefix=f'{i:02d}-{r["tool"]}'
            if r['tool'] in ('pesquisa','pesquisa_empresa','normas_fontes'):
                for n,c in enumerate(r['data'].get('captures',[]),1):
                    z.writestr(f'{prefix}/fontes/fonte-{n:02d}.txt',('\n'.join(str(c.get(k,'')) for k in ('title','url','retrieved_at','sha256_html','notes','text'))).encode('utf-8'))

            z.writestr(f'{prefix}/relatorio.docx',export_result(r,company,job.id))
            if r['tool']=='curso':
                course=course_from_result(company,r)
                formats={'apostila.docx':'docx','apostila.pdf':'pdf','slides.pptx':'pptx','plano-de-aula.docx':'plano','avaliacao.docx':'avaliacao','gabarito.docx':'gabarito','divulgacao.pdf':'divulgacao'}
                for filename,fmt in formats.items():
                    raw,_=course_package(course,company,fmt)
                    z.writestr(f'{prefix}/{filename}',raw)
    return out.getvalue()
