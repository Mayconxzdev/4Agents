"""Extração local e geração de entregáveis. Sem IA e sem publicação externa."""
from io import BytesIO
from pathlib import Path
import csv
from docx import Document as Docx
from docx.shared import Pt, Cm
from pptx import Presentation
from pptx.util import Inches, Pt as PPTPt
from pptx.dml.color import RGBColor
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib.enums import TA_LEFT
from xml.sax.saxutils import escape
from openpyxl import load_workbook

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD = 15 * 1024 * 1024


def extract_content(filename: str, content: bytes) -> tuple[str, str]:
    """(text,status) stored locally; bounded output for memory safety."""
    ext = Path(filename).suffix.lower()
    if ext in (".png", ".jpg", ".jpeg"):
        return "", "imagem: OCR não habilitado"
    try:
        if ext == ".pdf":
            reader = PdfReader(BytesIO(content))
            text = "\n".join((p.extract_text() or "") for p in reader.pages[:60])
            if not text.strip(): return "", "PDF sem texto: requer OCR"
            if len(reader.pages)>60 or len(text)>200000:
                return text[:200000], "parcial: páginas/texto limitados"
            return text, "extraído"
        if ext == ".docx":
            doc = Docx(BytesIO(content))
            text = "\n".join(p.text for p in doc.paragraphs)
            for table in doc.tables:
                text += "\n" + "\n".join(" | ".join(c.text for c in row.cells) for row in table.rows)
            return text[:200000], "extraído"
        if ext in (".txt", ".md", ".csv"):
            return content.decode("utf-8-sig", errors="replace")[:200000], "extraído"
        if ext == ".xlsx":
            wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
            lines = []
            for ws in wb.worksheets[:12]:
                lines.append(f"PLANILHA: {ws.title}")
                for row in ws.iter_rows(max_row=1200, max_col=40, values_only=True):
                    lines.append(" | ".join("" if c is None else str(c) for c in row))
                    if sum(len(s) for s in lines) > 200000:
                        break
            wb.close()
            return "\n".join(lines)[:200000], "extraído"
    except Exception as exc:
        return "", f"falha na extração: {type(exc).__name__}"
    return "", "não suportado"


def _report_lines(company, documents, findings, actions, reviews, requirements, indicators, measurements,
                  evidence_links=None, audit_plans=None, audit_checks=None):
    docnames={d.id:f"{d.title} (revisão {d.edition}; {'atual' if d.is_current else 'substituída'})" for d in documents}
    audit_plans=audit_plans or []
    audit_checks=audit_checks or []
    evidence_links=evidence_links or []
    lines = [
        ("Perfil do atendimento", [f"Empresa: {company.name}", f"Setor: {company.sector or 'Não informado'}", f"Trabalhadores: {company.headcount if company.headcount is not None else 'Não informado'}", f"Descrição: {company.description or 'Não informada'}"]),
        ("Acervo documental", [f"{d.title} — {d.category}, edição {d.edition}; extração: {d.extraction_status}" for d in documents] or ["Nenhum documento cadastrado."]),
        ("Triagem inicial de NRs — NÃO É PARECER", [f"{requirements[r.requirement_id].code}: {r.status}. Justificativa: {r.justification or 'Não informada'}; revisor: {r.reviewer or 'não informado'}" for r in reviews] or ["Nenhuma avaliação registrada. Necessária revisão das fontes e do contexto real."]),
        ("Matriz inicial de referência × evidência", [f"{requirements[e.requirement_id].code}: documento #{e.document_id} ({docnames.get(e.document_id,'não localizado')}), relação '{e.relevance}' — {e.note}" for e in evidence_links] or ["Nenhuma relação de evidência registrada. A triagem não é prova de conformidade."]),
        ("Planos de auditoria formalizados", [f"Plano #{p.id} — {p.title}; auditor {p.auditor}; "
          f"escopo {p.scope}; estado {p.status}; verificações registradas: "
          f"{sum(1 for c in audit_checks if c.plan_id==p.id)}; "
          f"pendentes: {sum(1 for c in audit_checks if c.plan_id==p.id and c.outcome=='não verificado')}"
          for p in audit_plans] or ["Nenhum plano formal de auditoria registrado."]),
        ("Resultados registrados em checklists de auditoria", [f"Plano #{c.plan_id}, verificação #{c.id}: "
          f"{c.question}; critério {c.criterion or 'não especificado'}; resultado {c.outcome}; "
          f"evidência #{c.document_id or 'não vinculada'}; revisor {c.reviewed_by or 'pendente'}; "
          f"observação {c.evidence_note or 'não registrada'}" for c in audit_checks] or
          ["Nenhuma verificação de auditoria preenchida."]),
        ("Achados e evidências", [f"{f.title} — {f.kind}; gravidade {f.severity}; critério: {f.criterion or 'não informado'}; documento vinculado: {f.document_id or 'nenhum'}; estado: {f.status}" for f in findings] or ["Nenhum achado registrado; ausência de achados não equivale a conformidade."]),
        ("Ações corretivas", [f"{a.title} — {a.status}; responsável {a.owner or 'não informado'}; prazo {a.due_date or 'não informado'}; eficácia verificada: {'sim' if a.efficacy_verified else 'não'}" for a in actions] or ["Nenhuma ação registrada."]),
        ("Indicadores", [f"{i.name} ({i.unit}) — meta {i.target if i.target is not None else 'não informada'}; medições: {', '.join(str(m.period)+': '+str(m.value) for m in measurements if m.indicator_id == i.id) or 'nenhuma'}" for i in indicators] or ["Nenhum indicador registrado."]),
        ("Limitações e validação", ["Documento gerado a partir dos registros cadastrados pelo consultor, sem verificação independente de campo.", "Os requisitos devem ser confrontados com a edição oficial vigente, o contexto do estabelecimento e as evidências pertinentes.", "A triagem não constitui laudo, parecer de SST, auditoria certificadora ou atestado de conformidade."]),
    ]
    return lines


def company_report(company, documents, findings, actions, reviews, requirements, indicators, measurements,
                   format="docx", evidence_links=None, audit_plans=None, audit_checks=None) -> tuple[bytes, str]:
    title = f"Dossiê de atendimento — {company.name}"
    lines = _report_lines(company, documents, findings, actions, reviews, requirements, indicators,
                          measurements, evidence_links, audit_plans, audit_checks)
    if format == "docx":
        doc = Docx()
        s = doc.styles["Normal"]
        s.font.name, s.font.size = "Aptos", Pt(10)
        doc.add_heading(title, 0)
        doc.add_paragraph("Portal SGI | Emissão para revisão do consultor")
        for heading, items in lines:
            doc.add_heading(heading, 1)
            for item in items:
                doc.add_paragraph(item, style="List Bullet")
        buff = BytesIO(); doc.save(buff)
        return buff.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if format == "pdf":
        buff = BytesIO()
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(name="BodySGI", parent=styles["Normal"], leading=14, spaceAfter=4))
        body = [Paragraph(escape(title), styles["Title"]), Spacer(1, 14)]
        for heading, items in lines:
            section = [Paragraph(escape(heading), styles["Heading2"])]
            for item in items:
                section.append(Paragraph("• " + escape(item), styles["BodySGI"]))
            # A pequena seção de ressalvas não pode ficar partida com uma única
            # frase isolada na página seguinte. Se faltar espaço, mover inteira.
            if heading == "Limitações e validação":
                body.append(KeepTogether(section))
            else:
                body.extend(section)
        SimpleDocTemplate(buff, pagesize=(595,842), leftMargin=45,rightMargin=45, topMargin=50, bottomMargin=40).build(body)
        return buff.getvalue(), "application/pdf"
    raise ValueError("Formato inválido")


def course_package(course, company, format="docx") -> tuple[bytes, str]:
    """Materiais editáveis da mesma fonte fornecida pelo instrutor.

    Quando faltam questões ou conteúdo, o arquivo traz pendências explícitas,
    nunca gabaritos ou requisitos técnicos inventados.
    """
    modules = course.modules or []
    questions = course.questions or []
    title = course.title
    duration = f"{course.duration_hours:g} hora(s)" if course.duration_hours is not None else "A definir"
    audience = course.audience or "A definir pelo instrutor"
    objectives = course.objectives or "A definir pelo instrutor"
    prerequisites = course.prerequisites or "A verificar conforme o público"
    refs = course.references or "Fontes a cadastrar e conferir antes da utilização"
    mime_docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    if format in ("docx", "plano", "avaliacao", "gabarito"):
        doc=Docx()
        normal=doc.styles["Normal"]
        normal.font.name="Aptos"
        normal.font.size=Pt(10.5)
        sec=doc.sections[0]
        sec.top_margin=Cm(2.2); sec.bottom_margin=Cm(2.0)
        doc.add_heading(title,0)
        subtitle={"docx":"Apostila do participante","plano":"Plano de ensino",
                  "avaliacao":"Avaliação de aprendizagem","gabarito":"Gabarito do instrutor"}[format]
        doc.add_paragraph(f"{subtitle} | {company.name}")
        if format in ("plano","docx"):
            doc.add_heading("Dados da formação",1)
            for field,value in (("Público",audience),("Carga horária",duration),
                                ("Objetivos",objectives),("Pré-requisitos",prerequisites)):
                doc.add_paragraph(f"{field}: {value}")
        if format=="plano":
            doc.add_heading("Programa e objetivos por unidade",1)
            for i,m in enumerate(modules,1):
                doc.add_heading(f"{i}. {m['title']}",2)
                doc.add_paragraph(m.get('content') or 'Desenvolver e validar conteúdo técnico.')
            doc.add_heading("Estratégia de avaliação",1)
            doc.add_paragraph(f"Questões cadastradas: {len(questions)}. Recomenda-se revisão de pertinência, nível e critérios pelo instrutor.")
            doc.add_heading("Referências e materiais",1);doc.add_paragraph(refs)
        elif format=="docx":
            doc.add_heading("Programa do curso",1)
            for index,m in enumerate(modules,1):
                doc.add_paragraph(f"{index}. {m['title']}",style="List Number")
            for index,m in enumerate(modules,1):
                doc.add_heading(f"Módulo {index} — {m['title']}",1)
                content=m.get('content') or 'Conteúdo técnico pendente de elaboração e revisão pelo instrutor.'
                for para in content.splitlines():
                    if para.strip(): doc.add_paragraph(para)
                doc.add_heading("Atividade de aplicação",2)
                doc.add_paragraph(f"Analise uma situação de sua organização relacionada a '{m['title']}' e descreva como registraria observações e evidências verificáveis.")
            doc.add_heading("Preparação para a avaliação",1)
            doc.add_paragraph("Revise os objetivos e os casos trabalhados. O instrumento de avaliação e o gabarito podem ser baixados separadamente, quando cadastrados pelo instrutor.")
            doc.add_heading("Referências",1);doc.add_paragraph(refs)
        elif format in ("avaliacao","gabarito"):
            doc.add_paragraph(f"Público: {audience} | Duração do curso: {duration}")
            if not questions:
                doc.add_heading("Avaliação pendente",1)
                doc.add_paragraph("Nenhuma questão técnica e respectiva resposta foi cadastrada. O instrutor deve preparar e validar o instrumento antes de utilizá-lo.")
            for i,q in enumerate(questions,1):
                doc.add_heading(f"Questão {i}",2)
                doc.add_paragraph(q['question'])
                if format=="gabarito":
                    doc.add_paragraph(f"Resposta esperada: {q['answer']}")
                    doc.add_paragraph(f"Justificativa: {q.get('rationale') or 'Não cadastrada pelo instrutor.'}")
                else:
                    for _ in range(3):doc.add_paragraph("________________________________________________________________________________")
        doc.add_heading("Controle de revisão",1)
        doc.add_paragraph("Conferir referências, conteúdos, exemplos, público, critérios pedagógicos e eventuais exigências legais antes da aplicação.")
        buff=BytesIO();doc.save(buff)
        return buff.getvalue(),mime_docx

    if format=="pptx":
        prs=Presentation()
        prs.slide_width=Inches(13.33); prs.slide_height=Inches(7.5)
        def slide(heading,body):
            lay=prs.slide_layouts[6]
            s=prs.slides.add_slide(lay)
            bg=s.background.fill;bg.solid();bg.fore_color.rgb=RGBColor(12,26,47)
            line=s.shapes.add_shape(1,Inches(.82),Inches(1.83),Inches(1.0),Inches(.065))
            line.fill.solid();line.fill.fore_color.rgb=RGBColor(66,203,171)
            line.line.fill.background()
            tb=s.shapes.add_textbox(Inches(.82),Inches(.72),Inches(11.7),Inches(.95))
            p=tb.text_frame.paragraphs[0];p.text=heading[:100];tb.text_frame.word_wrap=True;p.font.size=PPTPt(26 if len(heading)>65 else 31);p.font.bold=True;p.font.color.rgb=RGBColor(244,249,255)
            bb=s.shapes.add_textbox(Inches(.82),Inches(2.18),Inches(11.6),Inches(4.25))
            bb.text_frame.word_wrap=True
            p=bb.text_frame.paragraphs[0];p.text=body;p.font.size=PPTPt(20);p.font.color.rgb=RGBColor(207,224,236)
            footer=s.shapes.add_textbox(Inches(.82),Inches(6.97),Inches(11.6),Inches(.3))
            ft=footer.text_frame.paragraphs[0];ft.text=f"{company.name}  •  Material para revisão do instrutor"
            ft.font.size=PPTPt(10);ft.font.color.rgb=RGBColor(134,160,185)
        def split_text(text, max_chars=440):
            words=text.split()
            chunks=[];current=""
            for word in words:
                if len(current)+len(word)+1>max_chars and current:
                    chunks.append(current);current=""
                current=(current+" "+word).strip()
            if current: chunks.append(current)
            return chunks or ["Conteúdo ainda não fornecido pelo instrutor."]
        slide(title,f"Público: {audience}\nDuração: {duration}\nObjetivos: {objectives[:300]}")
        agenda=[f"{i}. {m['title']}" for i,m in enumerate(modules,1)]
        for i in range(0,len(agenda),5):
            slide("Roteiro da formação"+(f" ({i//5+1})" if len(agenda)>5 else ""),"\n".join(agenda[i:i+5]))
        if not agenda:slide("Roteiro da formação","Programa a desenvolver.")
        for i,m in enumerate(modules,1):
            parts=split_text(m.get("content") or "Conteúdo técnico a elaborar e validar pelo instrutor.")
            for j,part in enumerate(parts,1):
                suffix=f" ({j}/{len(parts)})" if len(parts)>1 else ""
                slide(f"{i:02d} · {m['title']}"[:84]+suffix,part)
            slide(f"Atividade · {m['title']}","Aplicação: apresente um caso real e identifique evidências necessárias.\nDiscussão orientada e registro das conclusões.")
        slide("Síntese e avaliação",f"Retomar os objetivos do curso.\nQuestões disponíveis: {len(questions)}.\nRevisar fontes, requisitos e conteúdo antes de ministrar.")
        buff=BytesIO();prs.save(buff)
        return buff.getvalue(),"application/vnd.openxmlformats-officedocument.presentationml.presentation"

    if format in ("pdf","divulgacao"):
        buff=BytesIO();styles=getSampleStyleSheet()
        styles.add(ParagraphStyle(name="SGIText",parent=styles["BodyText"],leading=15,spaceAfter=9))
        if format=="divulgacao":
            styles.add(ParagraphStyle(name="SGIMain",parent=styles["Title"],fontSize=25,
                                      leading=31,textColor=colors.HexColor("#173451"),spaceAfter=18))
            blocks=[Spacer(1,32),Paragraph(escape(title),styles["SGIMain"]),
                    Paragraph("PROGRAMA DE CAPACITAÇÃO",styles["Heading3"]),Spacer(1,20),
                    Paragraph(escape(course.promotional_text or
                       "Descrição de divulgação ainda não cadastrada; revisar antes de publicar."),styles["SGIText"]),
                    Paragraph(escape(f"Para quem: {audience}"),styles["SGIText"]),
                    Paragraph(escape(f"Carga horária: {duration}"),styles["SGIText"]),
                    Paragraph(escape(f"Objetivos: {objectives}"),styles["SGIText"]),
                    Spacer(1,12),Paragraph("Conteúdo",styles["Heading2"])]
            for m in modules:blocks.append(Paragraph("• "+escape(m['title']),styles["SGIText"]))
            blocks.append(Spacer(1,20))
            blocks.append(Paragraph("Revisão editorial e técnica necessária antes da publicação.",styles["Italic"]))
        else:
            blocks=[Paragraph(escape(title),styles["Title"]),Paragraph("Apostila de apoio | "+escape(company.name),styles["Normal"]),Spacer(1,18),
                    Paragraph(escape(f"Público: {audience} | Duração: {duration}"),styles["SGIText"]),
                    Paragraph(escape(f"Objetivos: {objectives}"),styles["SGIText"])]
            for i,m in enumerate(modules,1):
                blocks.append(Paragraph(escape(f"Módulo {i}: {m['title']}"),styles["Heading2"]))
                for paragraph in (m.get('content') or 'Conteúdo técnico a validar pelo instrutor.').splitlines():
                    if paragraph.strip(): blocks.append(Paragraph(escape(paragraph),styles["SGIText"]))
                blocks.append(Spacer(1,12))
            blocks.append(Paragraph("Referências",styles["Heading2"]))
            blocks.append(Paragraph(escape(refs),styles["SGIText"]))
            blocks.append(Paragraph("Revisão normativa e validação pedagógica necessárias antes do uso.",styles["Italic"]))
        SimpleDocTemplate(buff,leftMargin=55,rightMargin=55).build(blocks)
        return buff.getvalue(),"application/pdf"
    raise ValueError("Formato inválido")


def validate_office_container(filename: str, data: bytes) -> None:
    """Bound ZIP container metadata before handing OOXML files to parsers.

    Limit exposure to decompression bombs and unexpected archive content. This
    is not a malware scanner, parser sandbox or guarantee of safety.
    """
    from zipfile import ZipFile, BadZipFile
    ext = Path(filename).suffix.lower()
    if ext not in (".docx", ".xlsx"):
        return
    try:
        with ZipFile(BytesIO(data)) as package:
            entries=package.infolist()
            if len(entries)>3000 or not entries:
                raise ValueError("Documento Office com número excessivo de partes")
            total=0
            for entry in entries:
                name=entry.filename
                if (name.startswith("/") or "\\" in name or ":" in name or
                    ".." in Path(name).parts or entry.file_size>35*1024*1024):
                    raise ValueError("Documento Office com estrutura inválida")
                total += entry.file_size
                if total>75*1024*1024:
                    raise ValueError("Documento Office descompactado acima do limite")
                if entry.file_size>5*1024*1024 and entry.compress_size and entry.file_size/max(1,entry.compress_size)>250:
                    raise ValueError("Documento Office com compactação suspeita")
            if "[Content_Types].xml" not in package.namelist():
                raise ValueError("Pacote Office inválido: estrutura ausente")
    except (BadZipFile, OSError) as exc:
        raise ValueError("Arquivo Office inválido ou corrompido") from exc
