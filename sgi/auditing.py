"""Exportações de plano de auditoria e apoio estruturado para achados e ações 5W2H."""
from __future__ import annotations
import re
from io import BytesIO
from xml.sax.saxutils import escape
from docx import Document as Docx
from docx.shared import Pt, Cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from .models import Finding, CorrectiveAction

_ISO_DATE_RE = re.compile(r'\b(20\d{2}-\d{2}-\d{2})\b')
_BR_DATE_RE = re.compile(r'\b(\d{2})/(\d{2})/(20\d{2})\b')


def _extract_due_date(when_text: str) -> str:
    text = str(when_text or '').strip()
    m = _ISO_DATE_RE.search(text)
    if m:
        return m.group(1)
    m2 = _BR_DATE_RE.search(text)
    if m2:
        return f'{m2.group(3)}-{m2.group(2)}-{m2.group(1)}'
    return ''


def format_5w2h_note(action_5w2h: dict) -> str:
    """Formata os sete campos 5W2H para registro rastreável em CorrectiveAction."""
    fields = [
        ('What (O quê)', action_5w2h.get('what', '')),
        ('Why (Por quê)', action_5w2h.get('why', '')),
        ('Where (Onde)', action_5w2h.get('where', '')),
        ('When (Quando)', action_5w2h.get('when', '')),
        ('Who (Quem)', action_5w2h.get('who', '')),
        ('How (Como)', action_5w2h.get('how', '')),
        ('How much (Quanto custa)', action_5w2h.get('how_much', '')),
    ]
    return '\n'.join(f'{label}: {str(val).strip()}' for label, val in fields)


def build_nc_5w2h_drafts(company, data: dict, sources: list[dict]) -> dict:
    """Converte rascunho validado de NC/5W2H em estruturas alinhadas a Finding e CorrectiveAction."""
    source_by_id = {s['id']: s for s in (sources or []) if isinstance(s, dict) and 'id' in s}
    finding_drafts = []
    action_drafts = []
    for idx, item in enumerate(data.get('findings') or [], 1):
        src_ids = list(item.get('source_ids') or [])
        doc_id = None
        for sid in src_ids:
            src = source_by_id.get(sid)
            if src and src.get('document_id'):
                doc_id = src['document_id']
                break
        action = dict(item.get('action_5w2h') or {})
        finding_draft = {
            'draft_index': idx,
            'company_id': getattr(company, 'id', None),
            'title': str(item.get('title', ''))[:200],
            'description': (
                f"{item.get('description', '').strip()}\n"
                f"Evidência/lacuna: {item.get('evidence_summary', '').strip()}\n"
                f"Hipótese de causa raiz: {item.get('root_cause_hypothesis', '').strip()}"
            ).strip(),
            'kind': item.get('kind', 'não conformidade'),
            'severity': item.get('severity', 'média'),
            'document_id': doc_id,
            'criterion': str(item.get('criterion', ''))[:300],
            'source_ids': src_ids,
            'status': 'rascunho',
        }
        action_draft = {
            'draft_index': idx,
            'finding_draft_index': idx,
            'company_id': getattr(company, 'id', None),
            'title': str(action.get('what', ''))[:200],
            'owner': str(action.get('who', ''))[:120],
            'due_date': _extract_due_date(action.get('when', ''))[:12],
            'status': 'planejada',
            'evidence_note': format_5w2h_note(action),
            'what': action.get('what', ''),
            'why': action.get('why', ''),
            'where': action.get('where', ''),
            'when': action.get('when', ''),
            'who': action.get('who', ''),
            'how': action.get('how', ''),
            'how_much': action.get('how_much', ''),
            'source_ids': src_ids,
        }
        finding_drafts.append(finding_draft)
        action_drafts.append(action_draft)
    return {
        'finding_drafts': finding_drafts,
        'corrective_action_drafts': action_drafts,
    }


def materialize_nc_5w2h(db, company, data: dict, sources: list[dict], *, scope_id=None) -> list[int]:
    """Cria registros Finding e CorrectiveAction no banco somente após aprovação humana explícita."""
    drafts = build_nc_5w2h_drafts(company, data, sources)
    finding_ids = []
    for f_draft, a_draft in zip(drafts['finding_drafts'], drafts['corrective_action_drafts']):
        finding = Finding(
            company_id=company.id,
            scope_id=scope_id,
            title=f"[Rascunho] {f_draft['title']}"[:200],
            description=f_draft['description'],
            kind=f_draft['kind'],
            severity=f_draft['severity'],
            document_id=f_draft['document_id'],
            criterion=f_draft['criterion'],
            status='aberto',
        )
        db.add(finding)
        db.flush()
        action = CorrectiveAction(
            company_id=company.id,
            scope_id=scope_id,
            finding_id=finding.id,
            title=a_draft['title'][:200],
            owner=a_draft['owner'][:120],
            due_date=a_draft['due_date'][:12],
            status='planejada',
            evidence_note=a_draft['evidence_note'],
        )
        db.add(action)
        db.flush()
        finding_ids.append(finding.id)
    return finding_ids


def audit_export(company, plan, checks, documents, fmt: str, *, findings=None, actions=None):
    """Representa unicamente o trabalho humano registrado no banco."""
    docnames = {d.id: f"{d.title} (documento #{d.id}, revisão {d.edition}, SHA-256 {d.sha256[:16]}…)" for d in documents}
    header = [
        ("Empresa", company.name),
        ("Título", plan.title),
        ("Objetivo", plan.objective or "A definir"),
        ("Escopo", plan.scope or "A definir"),
        ("Critérios", plan.criteria or "A especificar e validar"),
        ("Responsável", plan.auditor or "Não informado"),
        ("Data planejada", plan.scheduled_for or "Não definida"),
        ("Status", plan.status),
    ]
    rows = []
    for i, c in enumerate(checks, 1):
        evidence = docnames.get(c.document_id, "Não vinculada")
        rows.append((
            f"{i}. {c.question}",
            c.criterion or "Critério não registrado",
            c.outcome,
            evidence,
            c.evidence_note or "Sem justificativa registrada",
            c.reviewed_by or "Não avaliado",
        ))
    actions_by_finding = {}
    for act in (actions or []):
        actions_by_finding.setdefault(act.finding_id, []).append(act)
    footer = f"Revisão e encerramento: {plan.signed_by or 'Pendente'} | {plan.closing_note or 'Sem nota de fechamento'}"
    disclaimer = (
        "Registro de auditoria interna gerado com dados cadastrados pelo consultor. "
        "Não comprova conformidade, habilitação técnica ou certificação. "
        "Critérios normativos e evidências exigem verificação profissional."
    )
    if fmt == 'docx':
        doc = Docx()
        doc.styles['Normal'].font.name = 'Aptos'
        doc.styles['Normal'].font.size = Pt(10)
        doc.styles['Normal'].paragraph_format.space_after = Pt(3)
        doc.styles['Heading 2'].paragraph_format.space_before = Pt(8)
        doc.styles['Heading 2'].paragraph_format.space_after = Pt(3)
        doc.sections[0].top_margin = Cm(1.8)
        doc.sections[0].bottom_margin = Cm(1.8)
        doc.add_heading('Plano e registro de auditoria', 0)
        for k, v in header:
            doc.add_paragraph(f'{k}: {v}')
        doc.add_heading('Checklist, achados e rastreabilidade', 1)
        for question, criterion, outcome, evidence, note, reviewer in rows:
            doc.add_heading(question, 2)
            for k, v in [
                ('Critério', criterion),
                ('Avaliação registrada', outcome),
                ('Evidência', evidence),
                ('Observação', note),
                ('Revisor', reviewer),
            ]:
                doc.add_paragraph(f'{k}: {v}')
        if findings:
            doc.add_heading('Achados e planos de ação 5W2H', 1)
            for idx, f in enumerate(findings, 1):
                doc.add_heading(f'{idx}. {f.title} ({f.kind} — {f.severity})', 2)
                doc.add_paragraph(f'Critério: {f.criterion or "Não informado"}')
                doc.add_paragraph(f'Descrição: {f.description or "Sem descrição"}')
                doc.add_paragraph(f'Status: {f.status}')
                for act in actions_by_finding.get(f.id, []):
                    doc.add_paragraph(f'Ação corretiva: {act.title} | Responsável: {act.owner or "A definir"} | Prazo: {act.due_date or "A definir"} | Status: {act.status}')
                    if act.evidence_note:
                        doc.add_paragraph(act.evidence_note)
        doc.add_heading('Fechamento', 1)
        doc.add_paragraph(footer)
        doc.add_paragraph(disclaimer)
        b = BytesIO()
        doc.save(b)
        return b.getvalue(), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    if fmt == 'pdf':
        b = BytesIO()
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name='SGIAudit', parent=styles['Normal'], spaceAfter=8, leading=14))
        story = [Paragraph('Plano e registro de auditoria', styles['Title']), Spacer(1, 8)]
        for k, v in header:
            story.append(Paragraph(f'<b>{escape(k)}:</b> {escape(v)}', styles['SGIAudit']))
        story.append(Paragraph('Checklist e rastreabilidade', styles['Heading2']))
        for question, criterion, outcome, evidence, note, reviewer in rows:
            story.append(Paragraph(escape(question), styles['Heading3']))
            for k, v in [
                ('Critério', criterion),
                ('Avaliação registrada', outcome),
                ('Evidência', evidence),
                ('Observação', note),
                ('Revisor', reviewer),
            ]:
                story.append(Paragraph(f'<b>{escape(k)}:</b> {escape(v)}', styles['SGIAudit']))
        if findings:
            story.append(Paragraph('Achados e planos de ação 5W2H', styles['Heading2']))
            for idx, f in enumerate(findings, 1):
                story.append(Paragraph(escape(f'{idx}. {f.title} ({f.kind} — {f.severity})'), styles['Heading3']))
                story.append(Paragraph(f'<b>Critério:</b> {escape(f.criterion or "Não informado")}', styles['SGIAudit']))
                story.append(Paragraph(f'<b>Descrição:</b> {escape(f.description or "Sem descrição")}', styles['SGIAudit']))
                for act in actions_by_finding.get(f.id, []):
                    story.append(Paragraph(
                        f'<b>Ação:</b> {escape(act.title)} | <b>Responsável:</b> {escape(act.owner or "A definir")} | <b>Prazo:</b> {escape(act.due_date or "A definir")}',
                        styles['SGIAudit'],
                    ))
                    if act.evidence_note:
                        story.append(Paragraph(escape(act.evidence_note).replace('\n', '<br/>'), styles['SGIAudit']))
        story.extend([
            Paragraph('Fechamento', styles['Heading2']),
            Paragraph(escape(footer), styles['SGIAudit']),
            Paragraph(escape(disclaimer), styles['SGIAudit']),
        ])
        SimpleDocTemplate(b, pagesize=(595, 842), leftMargin=48, rightMargin=48, topMargin=52, bottomMargin=48).build(story)
        return b.getvalue(), 'application/pdf'
    raise ValueError('Formato inválido')
