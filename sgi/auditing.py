"""Exportações de plano de auditoria sem conclusões geradas automaticamente."""
from io import BytesIO
from xml.sax.saxutils import escape
from docx import Document as Docx
from docx.shared import Pt, Cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


def audit_export(company, plan, checks, documents, fmt: str):
    """Representa unicamente o trabalho humano registrado no banco."""
    docnames={d.id:f"{d.title} (documento #{d.id}, revisão {d.edition}, SHA-256 {d.sha256[:16]}…)" for d in documents}
    header=[("Empresa", company.name),( "Título",plan.title),("Objetivo",plan.objective or "A definir"),
            ("Escopo",plan.scope or "A definir"),("Critérios",plan.criteria or "A especificar e validar"),
            ("Responsável",plan.auditor or "Não informado"),("Data planejada",plan.scheduled_for or "Não definida"),
            ("Status",plan.status)]
    rows=[]
    for i,c in enumerate(checks,1):
        evidence=docnames.get(c.document_id,"Não vinculada")
        rows.append((f"{i}. {c.question}", c.criterion or "Critério não registrado",c.outcome,
                     evidence,c.evidence_note or "Sem justificativa registrada",c.reviewed_by or "Não avaliado"))
    footer=f"Revisão e encerramento: {plan.signed_by or 'Pendente'} | {plan.closing_note or 'Sem nota de fechamento'}"
    disclaimer=("Registro de auditoria interna gerado com dados cadastrados pelo consultor. "
                "Não comprova conformidade, habilitação técnica ou certificação. "
                "Critérios normativos e evidências exigem verificação profissional.")
    if fmt=='docx':
        doc=Docx();doc.styles['Normal'].font.name='Aptos';doc.styles['Normal'].font.size=Pt(10)
        doc.styles['Normal'].paragraph_format.space_after=Pt(3)
        doc.styles['Heading 2'].paragraph_format.space_before=Pt(8)
        doc.styles['Heading 2'].paragraph_format.space_after=Pt(3)
        doc.sections[0].top_margin=Cm(1.8)
        doc.sections[0].bottom_margin=Cm(1.8)
        doc.add_heading('Plano e registro de auditoria',0)
        for k,v in header: doc.add_paragraph(f'{k}: {v}')
        doc.add_heading('Checklist, achados e rastreabilidade',1)
        for question,criterion,outcome,evidence,note,reviewer in rows:
            doc.add_heading(question,2)
            for k,v in [('Critério',criterion),('Avaliação registrada',outcome),('Evidência',evidence),
                        ('Observação',note),('Revisor',reviewer)]:doc.add_paragraph(f'{k}: {v}')
        doc.add_heading('Fechamento',1);doc.add_paragraph(footer)
        doc.add_paragraph(disclaimer)
        b=BytesIO();doc.save(b)
        return b.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if fmt=='pdf':
        b=BytesIO();styles=getSampleStyleSheet()
        styles.add(ParagraphStyle(name='SGIAudit',parent=styles['Normal'],spaceAfter=8,leading=14))
        story=[Paragraph('Plano e registro de auditoria',styles['Title']),Spacer(1,8)]
        for k,v in header: story.append(Paragraph(f'<b>{escape(k)}:</b> {escape(v)}',styles['SGIAudit']))
        story.append(Paragraph('Checklist e rastreabilidade',styles['Heading2']))
        for question,criterion,outcome,evidence,note,reviewer in rows:
            story.append(Paragraph(escape(question),styles['Heading3']))
            for k,v in [('Critério',criterion),('Avaliação registrada',outcome),('Evidência',evidence),
                        ('Observação',note),('Revisor',reviewer)]:
                story.append(Paragraph(f'<b>{escape(k)}:</b> {escape(v)}',styles['SGIAudit']))
        story.extend([Paragraph('Fechamento',styles['Heading2']),Paragraph(escape(footer),styles['SGIAudit']),
                      Paragraph(escape(disclaimer),styles['SGIAudit'])])
        SimpleDocTemplate(b,pagesize=(595,842),leftMargin=48,rightMargin=48,topMargin=52,bottomMargin=48).build(story)
        return b.getvalue(),'application/pdf'
    raise ValueError('Formato inválido')
