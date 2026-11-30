"""Editable work products for the desktop. Keep candidate evidence distinct from decisions."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import LineChart, Reference
from openpyxl.utils import get_column_letter
from docx import Document
from sqlalchemy import select
from .models import AuditCheck
from .job_export import export_bundle

def sheet_file(title,headers,rows,chart=False):
    wb=Workbook();ws=wb.active;ws.title=title[:31];ws.append(headers)
    for row in rows:
        ws.append([str(x) if isinstance(x,(dict,list)) else x for x in row])
    for row in ws.iter_rows():
        for c in row:
            if c.data_type=='f':c.data_type='s'
            c.alignment=Alignment(vertical='top',wrap_text=True)
    for c in ws[1]:
        c.fill=PatternFill('solid',fgColor='006F72');c.font=Font(color='FFFFFF',bold=True)
    for i,h in enumerate(headers,1):ws.column_dimensions[get_column_letter(i)].width=min(55,max(16,len(h)+4))
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    if chart and ws.max_row>=2:
        ch=LineChart();ch.title='Evolução do indicador';ch.y_axis.title='Valor';ch.x_axis.title='Período'
        ch.add_data(Reference(ws,min_col=2,min_row=1,max_row=ws.max_row),titles_from_data=True)
        ch.set_categories(Reference(ws,min_col=1,min_row=2,max_row=ws.max_row))
        ws.add_chart(ch,'G2')
    out=BytesIO();wb.save(out);return out.getvalue()

def form_doc(data):
    d=Document();d.add_heading(data['title'],0)
    d.add_paragraph('Rascunho para revisão e preenchimento. Confirme os campos e condições antes de utilizar.')
    for f in data.get('fields',[]):
        d.add_heading(f['label']+(' *' if f.get('required') else ''),2)
        if f.get('condition'):d.add_paragraph('Preencher conforme condição: '+str(f['condition']))
        if f.get('options'):d.add_paragraph('   '.join('□ '+o for o in f['options']))
        elif f.get('type')=='yesno':d.add_paragraph('□ Sim     □ Não')
        else:d.add_paragraph('________________________________________________________')
    out=BytesIO();d.save(out);return out.getvalue()

def export_desktop(db,job,company):
    base=export_bundle(job,company);out=BytesIO()
    with ZipFile(BytesIO(base)) as src,ZipFile(out,'w',ZIP_DEFLATED) as z:
        for name in src.namelist():z.writestr(name,src.read(name))
        for i,r in enumerate(job.results,1):
            prefix=f'{i:02d}-{r["tool"]}';data=r.get('data',{})
            if r['tool']=='auditoria' and data.get('plan_id'):
                checks=db.scalars(select(AuditCheck).where(AuditCheck.company_id==company.id,AuditCheck.plan_id==data['plan_id']).order_by(AuditCheck.id))
                z.writestr(prefix+'/checklist-auditoria.xlsx',sheet_file('Checklist',['Pergunta','Critério','Resultado','Evidência','Responsável'],[[c.question,c.criterion,c.outcome,c.evidence_note,c.reviewed_by] for c in checks]))
            if r['tool']=='nrs':
                rows=[[x['code'],x['title'],x['state'],x['question'],x['declared'],'; '.join(x.get('documents_to_investigate',[])),x['source'],''] for x in data['rows']]
                z.writestr(prefix+'/matriz-nrs.xlsx',sheet_file('Investigação NR',['NR','Tema','Triagem preliminar','Pergunta','Informação declarada','Documentos candidatos','Fonte','Revisão profissional'],rows))
            if r['tool']=='indicadores':
                rows=[[x['period'],x['value'],x['rows'],x.get('numerator'),x.get('denominator')] for x in data['measurements']]
                z.writestr(prefix+'/indicadores.xlsx',sheet_file('Indicadores',['Período','Valor','Registros','Numerador','Denominador'],rows,True))
            if r['tool']=='bi_auto':
                rows=[[a['filename'],a['sheet'],a['column'],a['operation'],m['period'],m['value'],m['rows'],a['sha256']] for a in data['series'] for m in a['measurements']]
                z.writestr(prefix+'/estatisticas.xlsx',sheet_file('Estatísticas',['Arquivo','Aba','Coluna','Operação','Período','Valor','Registros','SHA256'],rows))
                for n,a in enumerate(data['series'][:16],1):
                    z.writestr(prefix+f'/serie-{n:02d}.xlsx',sheet_file('Série',['Período','Valor','Registros'],[[m['period'],m['value'],m['rows']] for m in a['measurements']],True))
            if r['tool']=='formulario':
                z.writestr(prefix+'/formulario-preenchivel.docx',form_doc(data))
    return out.getvalue()
