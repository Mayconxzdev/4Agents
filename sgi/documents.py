"""Extração local e geração de entregáveis corporativos. Sem IA e sem publicação externa."""
from __future__ import annotations
import csv
from io import BytesIO, StringIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from docx import Document as Docx
from docx.shared import Pt, Cm
from openpyxl import load_workbook
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt as PPTPt
from pypdf import PdfReader
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import export_theme as theme

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".csv", ".xlsx", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD = 15 * 1024 * 1024
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
MIME_PDF = "application/pdf"


def _pdf_visual(png_bytes: bytes, *, max_width: float = 470, max_height: float = 275) -> RLImage:
    """Fit a PNG into a PDF frame without stretching or cropping its content."""
    with PILImage.open(BytesIO(png_bytes)) as visual:
        visual_width, visual_height = visual.size
    scale = min(max_width / visual_width, max_height / visual_height)
    return RLImage(
        BytesIO(png_bytes),
        width=visual_width * scale,
        height=visual_height * scale,
    )


def _clean_md_cell(value) -> str:
    if value is None:
        return ""
    text = re.sub(r"[\r\n\t]+", " ", str(value))
    text = " ".join(text.split())
    return text.replace("|", "\\|")


def _normalize_table_rows(rows) -> list[list[str]]:
    cleaned: list[list[str]] = []
    for row in rows or []:
        cells = [_clean_md_cell(c) for c in row]
        if any(cells):
            cleaned.append(cells)
    if not cleaned:
        return []
    last_nonempty = 0
    for row in cleaned:
        for idx, cell in enumerate(row):
            if cell:
                last_nonempty = max(last_nonempty, idx + 1)
    if last_nonempty <= 0:
        return []
    return [
        [row[i] if i < len(row) else "" for i in range(last_nonempty)]
        for row in cleaned
    ]


def format_markdown_table(rows) -> str:
    """Format a 2D sequence of cells as clean GitHub-style Markdown table."""
    norm = _normalize_table_rows(rows)
    if not norm:
        return ""
    ncols = len(norm[0])
    header = "| " + " | ".join(norm[0]) + " |"
    separator = "| " + " | ".join("---" for _ in range(ncols)) + " |"
    lines = [header, separator]
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def iter_markdown_table_chunks(rows, *, max_chars: int = 950) -> list[str]:
    """Split large tables into valid Markdown table chunks, repeating header + separator."""
    norm = _normalize_table_rows(rows)
    if not norm:
        return []
    ncols = len(norm[0])
    header = "| " + " | ".join(norm[0]) + " |"
    separator = "| " + " | ".join("---" for _ in range(ncols)) + " |"
    head_block = f"{header}\n{separator}"
    if len(norm) == 1:
        return [head_block]

    chunks: list[str] = []
    current_lines = [header, separator]
    current_len = len(head_block)
    for row in norm[1:]:
        line = "| " + " | ".join(row) + " |"
        if len(current_lines) > 2 and current_len + 1 + len(line) > max_chars:
            chunks.append("\n".join(current_lines))
            current_lines = [header, separator, line]
            current_len = len(head_block) + 1 + len(line)
        else:
            current_lines.append(line)
            current_len += 1 + len(line)
    if len(current_lines) > 2:
        chunks.append("\n".join(current_lines))
    return chunks


def parse_csv_rows(raw: bytes) -> list[list[str]]:
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.reader(StringIO(text), dialect))


def _split_layout_columns(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped:
        return []
    if "\t" in stripped:
        parts = [p.strip() for p in stripped.split("\t")]
        if len([p for p in parts if p]) >= 2:
            return parts
    if re.search(r"\s{3,}", stripped):
        return [p.strip() for p in re.split(r"\s{3,}", stripped)]
    if re.search(r"\s{2,}", stripped):
        return [p.strip() for p in re.split(r"\s{2,}", stripped)]
    return [stripped]


def _is_tabular_candidate(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped:
        return None
    if "\t" in stripped or re.search(r"\s{3,}", stripped):
        cols = _split_layout_columns(stripped)
        return cols if len(cols) >= 2 else None
    if re.search(r"\s{2,}", stripped):
        cols = [p.strip() for p in re.split(r"\s{2,}", stripped)]
        if len(cols) >= 2 and all(len(c) <= 60 for c in cols):
            return cols
    return None


def _align_sparse_table_rows(raw_lines: list[str], split_rows: list[list[str]]) -> list[list[str]]:
    counts = [len(r) for r in split_rows]
    if len(set(counts)) == 1:
        return split_rows
    # Align by column start offsets from the widest/header row when inner cells may be blank.
    ref_idx = max(range(len(split_rows)), key=lambda i: len(split_rows[i]))
    ref_line = raw_lines[ref_idx].rstrip()
    spans = [m.start() for m in re.finditer(r"\S+(?: \S+)*", ref_line)]
    if len(spans) < 2:
        return split_rows
    aligned: list[list[str]] = []
    for line in raw_lines:
        row_cells = [""] * len(spans)
        for m in re.finditer(r"\S+(?: \S+)*", line.rstrip()):
            pos = m.start()
            col = 0
            for idx, start in enumerate(spans):
                if pos >= max(0, start - 2):
                    col = idx
            row_cells[col] = (row_cells[col] + " " + m.group()).strip()
        aligned.append(row_cells)
    return aligned


def format_layout_text_with_markdown_tables(text: str) -> str:
    """Convert aligned multi-column blocks from PDF layout extraction into Markdown tables."""
    if not text or not text.strip():
        return ""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        cols = _is_tabular_candidate(lines[i])
        if cols is not None:
            j = i
            run_raw: list[str] = []
            run_cols: list[list[str]] = []
            while j < len(lines):
                c = _is_tabular_candidate(lines[j])
                if c is None:
                    break
                run_raw.append(lines[j])
                run_cols.append(c)
                j += 1
            if len(run_cols) >= 2:
                aligned = _align_sparse_table_rows(run_raw, run_cols)
                md = format_markdown_table(aligned)
                if md:
                    out.append(md)
                    i = j
                    continue
        cleaned = " ".join(lines[i].split())
        if cleaned:
            out.append(cleaned)
        i += 1
    return "\n".join(out)


def extract_pdf_page_markdown(page) -> str:
    """Extract PDF page text preserving tables as Markdown when layout spacing is present."""
    layout_text = ""
    try:
        layout_text = page.extract_text(extraction_mode="layout") or ""
    except Exception:
        layout_text = ""
    if layout_text.strip():
        formatted = format_layout_text_with_markdown_tables(layout_text)
        if formatted.strip():
            return formatted
    try:
        raw_text = page.extract_text() or ""
    except Exception:
        raw_text = ""
    return format_layout_text_with_markdown_tables(raw_text)


def extract_content(filename: str, content: bytes) -> tuple[str, str]:
    """(text,status) stored locally; bounded output for memory safety."""
    ext = Path(filename).suffix.lower()
    if ext in (".png", ".jpg", ".jpeg"):
        return "", "imagem: OCR não habilitado"
    try:
        if ext == ".pdf":
            reader = PdfReader(BytesIO(content))
            text = "\n\n".join(filter(None, (extract_pdf_page_markdown(p) for p in reader.pages[:60])))
            if not text.strip():
                return "", "PDF sem texto: requer OCR"
            if len(reader.pages) > 60 or len(text) > 200000:
                return text[:200000], "parcial: páginas/texto limitados"
            return text, "extraído"
        if ext == ".docx":
            doc = Docx(BytesIO(content))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for idx, table in enumerate(doc.tables, 1):
                md = format_markdown_table([[c.text for c in row.cells] for row in table.rows])
                if md:
                    parts.append(f"Tabela {idx}:\n{md}")
            text = "\n\n".join(parts)
            return text[:200000], "extraído"
        if ext == ".pptx":
            prs = Presentation(BytesIO(content))
            lines = []
            for idx, slide in enumerate(list(prs.slides)[:150], 1):
                lines.append(f"SLIDE {idx}:")
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False) and shape.text_frame:
                        for p in shape.text_frame.paragraphs:
                            if p.text.strip():
                                lines.append(p.text.strip())
                    if getattr(shape, "has_table", False) and shape.table:
                        md = format_markdown_table([[c.text or "" for c in row.cells] for row in shape.table.rows])
                        if md:
                            lines.append(md)
                if slide.has_notes_slide and slide.notes_slide and slide.notes_slide.notes_text_frame:
                    notes = "\n".join(p.text.strip() for p in slide.notes_slide.notes_text_frame.paragraphs if p.text.strip())
                    if notes:
                        lines.append(f"NOTAS SLIDE {idx}: {notes}")
                if sum(len(s) for s in lines) > 200000:
                    break
            text = "\n".join(lines)[:200000]
            return (text, "extraído") if text.strip() else ("", "apresentação sem texto")
        if ext == ".csv":
            rows = parse_csv_rows(content[:200000])
            md = format_markdown_table(rows)
            if md:
                return md[:200000], "extraído"
            return content.decode("utf-8-sig", errors="replace")[:200000], "extraído"
        if ext in (".txt", ".md"):
            return content.decode("utf-8-sig", errors="replace")[:200000], "extraído"
        if ext == ".xlsx":
            wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
            blocks = []
            total = 0
            try:
                for ws in wb.worksheets[:12]:
                    rows = list(ws.iter_rows(max_row=1200, max_col=40, values_only=True))
                    md = format_markdown_table(rows)
                    if md:
                        block = f"PLANILHA: {ws.title}\n{md}"
                        blocks.append(block)
                        total += len(block)
                        if total > 200000:
                            break
            finally:
                wb.close()
            return "\n\n".join(blocks)[:200000], "extraído"
    except Exception as exc:
        return "", f"falha na extração: {type(exc).__name__}"
    return "", "não suportado"


def _report_lines(company, documents, findings, actions, reviews, requirements, indicators, measurements,
                  evidence_links=None, audit_plans=None, audit_checks=None):
    docnames = {d.id: f"{d.title} (revisão {d.edition}; {'atual' if d.is_current else 'substituída'})" for d in documents}
    audit_plans = audit_plans or []
    audit_checks = audit_checks or []
    evidence_links = evidence_links or []
    lines = [
        ("Perfil do atendimento", [
            f"Empresa: {company.name}",
            f"Setor: {company.sector or 'Não informado'}",
            f"Trabalhadores: {company.headcount if company.headcount is not None else 'Não informado'}",
            f"Descrição: {company.description or 'Não informada'}",
        ]),
        ("Acervo documental", [f"{d.title} — {d.category}, edição {d.edition}; extração: {d.extraction_status}" for d in documents] or ["Nenhum documento cadastrado."]),
        ("Triagem inicial de NRs — NÃO É PARECER", [f"{requirements[r.requirement_id].code}: {r.status}. Justificativa: {r.justification or 'Não informada'}; revisor: {r.reviewer or 'não informado'}" for r in reviews] or ["Nenhuma avaliação registrada. Necessária revisão das fontes e do contexto real."]),
        ("Matriz inicial de referência × evidência", [f"{requirements[e.requirement_id].code}: documento #{e.document_id} ({docnames.get(e.document_id, 'não localizado')}), relação '{e.relevance}' — {e.note}" for e in evidence_links] or ["Nenhuma relação de evidência registrada. A triagem não é prova de conformidade."]),
        ("Planos de auditoria formalizados", [
            f"Plano #{p.id} — {p.title}; auditor {p.auditor}; "
            f"escopo {p.scope}; estado {p.status}; verificações registradas: "
            f"{sum(1 for c in audit_checks if c.plan_id == p.id)}; "
            f"pendentes: {sum(1 for c in audit_checks if c.plan_id == p.id and c.outcome == 'não verificado')}"
            for p in audit_plans
        ] or ["Nenhum plano formal de auditoria registrado."]),
        ("Resultados registrados em checklists de auditoria", [
            f"Plano #{c.plan_id}, verificação #{c.id}: "
            f"{c.question}; critério {c.criterion or 'não especificado'}; resultado {c.outcome}; "
            f"evidência #{c.document_id or 'não vinculada'}; revisor {c.reviewed_by or 'pendente'}; "
            f"observação {c.evidence_note or 'não registrada'}" for c in audit_checks
        ] or ["Nenhuma verificação de auditoria preenchida."]),
        ("Achados e evidências", [f"{f.title} — {f.kind}; gravidade {f.severity}; critério: {f.criterion or 'não informado'}; documento vinculado: {f.document_id or 'nenhum'}; estado: {f.status}" for f in findings] or ["Nenhum achado registrado; ausência de achados não equivale a conformidade."]),
        ("Ações corretivas", [f"{a.title} — {a.status}; responsável {a.owner or 'não informado'}; prazo {a.due_date or 'não informado'}; eficácia verificada: {'sim' if a.efficacy_verified else 'não'}" for a in actions] or ["Nenhuma ação registrada."]),
        ("Indicadores", [f"{i.name} ({i.unit}) — meta {i.target if i.target is not None else 'não informada'}; medições: {', '.join(str(m.period) + ': ' + str(m.value) for m in measurements if m.indicator_id == i.id) or 'nenhuma'}" for i in indicators] or ["Nenhum indicador registrado."]),
        ("Limitações e validação", [
            "Documento gerado a partir dos registros cadastrados pelo consultor, sem verificação independente de campo.",
            "Os requisitos devem ser confrontados com a edição oficial vigente, o contexto do estabelecimento e as evidências pertinentes.",
            "A triagem não constitui laudo, parecer de SST, auditoria certificadora ou atestado de conformidade.",
        ]),
    ]
    return lines


def company_report(company, documents, findings, actions, reviews, requirements, indicators, measurements,
                   format="docx", evidence_links=None, audit_plans=None, audit_checks=None) -> tuple[bytes, str]:
    title = f"Dossiê de atendimento — {company.name}"
    lines = _report_lines(company, documents, findings, actions, reviews, requirements, indicators,
                          measurements, evidence_links, audit_plans, audit_checks)
    if format == "docx":
        doc = Docx()
        theme.configure_docx(doc, doc_code="SGI-DOS-001", revision="01", company_name=company.name)
        theme.add_docx_cover(
            doc,
            doc_type="Dossiê de Consultoria SGI",
            title=title,
            subtitle="Consolidação de acervo documental, triagem, auditorias, achados e indicadores",
            company_name=company.name,
            doc_code="SGI-DOS-001",
            revision="01",
            metadata_rows=[
                ("Setor", company.sector or "Não informado"),
                ("Documentos cadastrados", str(len(documents))),
                ("Achados / Ações", f"{len(findings)} achado(s) / {len(actions)} ação(ões)"),
            ],
        )
        for heading, items in lines:
            doc.add_heading(heading, 1)
            for item in items:
                doc.add_paragraph(item, style="List Bullet")
        buff = BytesIO()
        doc.save(buff)
        return buff.getvalue(), MIME_DOCX
    if format == "pdf":
        buff = BytesIO()
        st = theme.pdf_styles()
        compact_h1 = st["H1"].clone("SGICompactH1", fontSize=11.5, leading=14, spaceBefore=6, spaceAfter=2)
        compact_bul = st["Bullet"].clone("SGICompactBul", fontSize=8.8, leading=11.5, spaceAfter=1.5)
        compact_title = st["CoverTitle"].clone("SGICompactTitle", fontSize=15, leading=19, textColor=colors.HexColor(f"#{theme.PRIMARY_DARK}"), spaceAfter=2)
        body = [
            Paragraph(escape(title), compact_title),
            Paragraph("Portal SGI  •  Dossiê de atendimento para revisão técnica do consultor", st["Muted"]),
            Spacer(1, 6),
        ]
        for heading, items in lines:
            section = [Paragraph(escape(heading), compact_h1)]
            for item in items:
                section.append(Paragraph("• " + escape(item), compact_bul))
            if heading == "Limitações e validação":
                body.append(KeepTogether(section))
            else:
                body.extend(section)
        on_first, on_later = theme.make_pdf_canvas_callbacks(company.name, "SGI-DOS-001", "01", skip_first_page=True)
        SimpleDocTemplate(buff, pagesize=A4, leftMargin=45, rightMargin=45, topMargin=42, bottomMargin=38).build(
            body, onFirstPage=on_first, onLaterPages=on_later
        )
        return buff.getvalue(), MIME_PDF
    raise ValueError("Formato inválido")


# ---------------------------------------------------------------------------
# Course Parsing & Structuring Helpers
# ---------------------------------------------------------------------------

def _parse_module_sections(raw_content: str) -> dict[str, object]:
    """Extract structured pedagogical blocks from module content."""
    clean, lineage = theme.strip_inline_lineage(raw_content or "")
    minutes = None
    time_from_material = False
    m_min = re.search(r"(?m)^Plano de tempo:\s*(\d+)\s*min([^\n]*)", clean, re.I)
    if m_min:
        minutes = int(m_min.group(1))
        time_from_material = "carga horária do material selecionado" in m_min.group(2).casefold()
        clean = re.sub(r"^Plano de tempo:[^\n]*\n?", "", clean, flags=re.I).strip()

    markers = [
        ("objectives", r"Objetivos da unidade\s*:"),
        ("case_study", r"Estudo de caso(?:\s+hipot[ée]tico)?\s*:"),
        ("practical_exercise", r"Exerc[ií]cio pr[aá]tico\s*:"),
        ("exercise_rubric", r"Crit[eé]rios de (?:corre[çc][ãa]o|avalia[çc][ãa]o)[^\n:]*\s*:"),
        ("key_takeaways", r"S[ií]ntese da unidade\s*:"),
    ]
    matches = []
    for key, pat in markers:
        found = re.search(rf"(?im)^\s*{pat}", clean)
        if found:
            matches.append((found.start(), found.end(), key))
    matches.sort(key=lambda x: x[0])

    result: dict[str, object] = {
        "minutes": minutes,
        "time_from_material": time_from_material,
        "objectives": "",
        "theory": "",
        "case_study": "",
        "practical_exercise": "",
        "exercise_rubric": "",
        "key_takeaways": "",
        "lineage": lineage,
    }
    if not matches:
        result["theory"] = clean
        return result

    prefix = clean[:matches[0][0]].strip()
    if prefix:
        result["theory"] = prefix

    for idx, (start, end, key) in enumerate(matches):
        next_start = matches[idx + 1][0] if idx + 1 < len(matches) else len(clean)
        block = clean[end:next_start].strip()
        if key == "objectives":
            # In composed modules, theory often follows objectives after a blank line without its own heading
            chunks = re.split(r"\n\s*\n", block, maxsplit=1)
            obj_lines = chunks[0].strip()
            result["objectives"] = obj_lines
            if len(chunks) > 1 and chunks[1].strip():
                result["theory"] = (str(result["theory"]) + "\n\n" + chunks[1].strip()).strip()
        else:
            result[key] = block

    if not result["theory"]:
        result["theory"] = clean
    return result


def _parse_question_options(q_text: str) -> tuple[str, list[str], str]:
    """Split question stem and A/B/C/D options if present. Returns (stem, options, q_type)."""
    text = (q_text or "").strip()
    # Match A) ... B) ... C) ... D) ... either multiline or inline
    pattern = re.compile(r"(?:^|\n|\s)([A-D])\)\s+")
    hits = list(pattern.finditer(text))
    labels = [h.group(1) for h in hits]
    if len(hits) >= 4 and labels[:4] == ["A", "B", "C", "D"]:
        stem = text[:hits[0].start()].strip()
        options = []
        for idx in range(4):
            start = hits[idx].end()
            end = hits[idx + 1].start() if idx + 1 < 4 else len(text)
            opt_body = text[start:end].strip()
            options.append(f"{labels[idx]}) {opt_body}")
        return stem or text, options, "Objetiva"
    return text, [], "Dissertativa"


def _fmt_clock(total_minutes: int) -> str:
    h, m = divmod(int(total_minutes), 60)
    return f"{h:02d}:{m:02d}"


def _build_minute_schedule(modules: list[dict], total_hours: float | None) -> list[list[str]]:
    """Build a real minute-by-minute schedule table covering opening, all modules and closing."""
    parsed_modules = [_parse_module_sections(mod.get("content") or "") for mod in modules]
    if parsed_modules and all(row["time_from_material"] for row in parsed_modules):
        cursor = 0
        rows = []
        for mod, parsed in zip(modules, parsed_modules):
            minutes = int(parsed["minutes"])
            rows.append([
                _fmt_clock(cursor),
                _fmt_clock(cursor + minutes),
                f"{minutes} min",
                str(mod["title"]),
                "Conforme o material didático selecionado",
                "Apostila e caderno de exercícios",
            ])
            cursor += minutes
        return rows

    total_min = max(1, round((total_hours or 2.0) * 60))
    open_min = 10 if total_min >= 90 else 5
    eval_min = 15 if total_min >= 90 else 10
    open_min = min(open_min, total_min // 6)
    eval_min = min(eval_min, total_min // 3)
    avail_min = total_min - open_min - eval_min
    n_mod = max(1, len(modules))
    q_min, rem = divmod(avail_min, n_mod)

    rows: list[list[str]] = []
    cursor = 0
    rows.append([
        _fmt_clock(cursor),
        _fmt_clock(cursor + open_min),
        f"{open_min} min",
        "Abertura, apresentação e alinhamento de objetivos",
        "Exposição dialogada",
        "Slides de abertura, lista de presença",
    ])
    cursor += open_min

    for idx, mod in enumerate(modules or [{"title": "Conteúdo técnico a definir"}], 1):
        parsed = _parse_module_sections(mod.get("content") or "")
        dur = q_min + (1 if idx - 1 < rem else 0)
        if not dur:
            continue
        theory_dur = min(dur - 1, round(dur * 0.65)) if dur >= 2 else dur
        prac_dur = dur - theory_dur
        rows.append([
            _fmt_clock(cursor),
            _fmt_clock(cursor + theory_dur),
            f"{theory_dur} min",
            f"Módulo {idx} — {mod['title']} (Conceitos e fundamentos)",
            "Aula expositiva dialogada com exemplos",
            "Apostila, slides, referências técnicas",
        ])
        cursor += theory_dur
        if not prac_dur:
            continue
        prac_label = "Estudo de caso e atividade prática" if (parsed["case_study"] or parsed["practical_exercise"]) else "Discussão orientada e aplicação prática"
        rows.append([
            _fmt_clock(cursor),
            _fmt_clock(cursor + prac_dur),
            f"{prac_dur} min",
            f"Módulo {idx} — {prac_label}",
            "Oficina prática / discussão em grupo",
            "Caderno de exercícios, estudo de caso",
        ])
        cursor += prac_dur

    rows.append([
        _fmt_clock(cursor),
        _fmt_clock(cursor + eval_min),
        f"{eval_min} min",
        "Síntese geral, avaliação de aprendizagem e encerramento",
        "Aplicação de avaliação e feedback",
        "Avaliação impressa/digital, gabarito do instrutor",
    ])
    return rows


def _collect_lineage_lines(course, modules: list[dict], questions: list[dict]) -> str:
    lines: list[str] = []
    if course.references:
        lines.extend(line.strip() for line in course.references.splitlines() if line.strip())
    for idx, m in enumerate(modules, 1):
        _, mod_lin = theme.strip_inline_lineage(m.get("content") or "")
        for item in mod_lin:
            lines.append(f"Módulo {idx} ({m['title']}): {item}")
    for idx, q in enumerate(questions, 1):
        rat = q.get("rationale") or ""
        if "Fontes candidatas:" in rat:
            _, _, tail = rat.partition("Fontes candidatas:")
            lines.append(f"Questão {idx}: Fontes candidatas: {tail.strip()}")
    return "\n".join(dict.fromkeys(lines))


# ---------------------------------------------------------------------------
# 8 Complete Corporate Course Artifacts
# ---------------------------------------------------------------------------

def course_package(course, company, format="docx") -> tuple[bytes, str]:
    """Generate the 8 complete corporate course artifacts from the same verified source.

    Supported formats:
      - 'plano':      plano-de-aula.docx (minute-by-minute schedule, methodology, resources, rubric)
      - 'docx':       apostila.docx (cover, TOC, formatted modules, callouts, technical appendix)
      - 'pdf':        apostila.pdf (executive PDF with headers/footers and clean page breaks)
      - 'pptx':       slides.pptx (cover, agenda, synthesized bullet slides, activity/closing)
      - 'exercicios': caderno-exercicios.docx (structured case studies and practical exercises)
      - 'avaliacao':  avaliacao.docx (candidate cover sheet, scoring table, objective A/B/C/D + essay)
      - 'gabarito':   gabarito.docx (1:1 parity with avaliacao, grounded answers and rationales)
      - 'divulgacao': divulgacao.pdf (visually structured commercial brochure)
    """
    modules = course.modules or []
    parsed_modules = [_parse_module_sections(m.get("content") or "") for m in modules]
    from_material = bool(parsed_modules) and all(m["time_from_material"] for m in parsed_modules)
    case_label = "Estudo de Caso" if from_material else "Estudo de Caso Hipotético"
    questions = course.questions or []
    title = course.title
    duration = f"{course.duration_hours:g} hora(s)" if course.duration_hours is not None else "A definir"
    audience = course.audience or "A definir pelo instrutor"
    objectives = course.objectives or "A definir pelo instrutor"
    prerequisites = course.prerequisites or "A verificar conforme o público"
    refs_lineage = _collect_lineage_lines(course, modules, questions)
    company_name = getattr(company, "name", "Organização")

    from .course_pedagogy import build_learning_graph, resolve_course_branding
    from .course_visuals import render_learning_graph_pages, render_workload_chart_png

    extra = getattr(course, "_extra", None) or {}
    course_dict = {
        "title": title,
        "audience": audience,
        "objectives": objectives,
        "prerequisites": prerequisites,
        "duration_hours": course.duration_hours or 2.0,
        "modules": modules,
        "questions": questions,
        "promotional_text": course.promotional_text or "",
    }
    brand_palette = resolve_course_branding(company, audience)
    learning_graph = extra.get("learning_graph") or build_learning_graph(course_dict)

    # 1) PLANO DE AULA (plano-de-aula.docx)
    if format == "plano":
        doc = Docx()
        theme.configure_docx(doc, doc_code="SGI-TRE-PLA", revision="01", company_name=company_name)
        theme.add_docx_cover(
            doc,
            doc_type="Plano de Aula / Plano de ensino",
            title=title,
            subtitle="Plano de ensino com cronograma detalhado, metodologia, recursos didáticos e rubrica de avaliação",
            company_name=company_name,
            doc_code="SGI-TRE-PLA",
            revision="01",
            metadata_rows=[
                ("Público-alvo", audience),
                ("Carga horária", duration),
                ("Módulos previstos", str(len(modules))),
                ("Questões cadastradas", str(len(questions))),
            ],
        )
        doc.add_heading("1. Ficha Técnica da Formação", 1)
        theme.add_styled_table(
            doc,
            ["Campo", "Detalhamento"],
            [
                ["Título do Curso", title],
                ["Público-alvo", audience],
                ["Carga Horária Total", duration],
                ["Objetivos de Aprendizagem", objectives],
                ["Pré-requisitos", prerequisites],
            ],
            col_widths_cm=[4.8, 12.2],
        )
        doc.add_paragraph()

        doc.add_heading("2. Cronograma Minuto a Minuto", 1)
        sched_rows = _build_minute_schedule(modules, course.duration_hours)
        theme.add_styled_table(
            doc,
            ["Início", "Fim", "Duração", "Etapa / Módulo", "Metodologia", "Recursos"],
            sched_rows,
            col_widths_cm=[1.5, 1.5, 1.7, 5.5, 3.4, 3.4],
        )
        doc.add_paragraph()

        doc.add_heading("3. Metodologia e Recursos Didáticos", 1)
        theme.add_callout_box(
            doc,
            "Estratégia Pedagógica",
            "Consulte os objetivos, as atividades e os critérios de avaliação do material didático por módulo."
            if from_material else
            "Alternância entre exposição dialogada fundamentada nos documentos internos, análise de estudos de caso "
            "hipotéticos e exercícios práticos orientados, encerrando com verificação formal de aprendizagem.",
        )
        theme.add_styled_table(
            doc,
            ["Recurso", "Finalidade no Treinamento"],
            [
                ["Apostila do Participante (DOCX/PDF)", "Referência técnica estruturada para acompanhamento e consulta posterior"],
                ["Apresentação de Slides (PPTX)", "Apoio visual com síntese dos conceitos-chave e direcionamento de debates"],
                ["Caderno de Exercícios (DOCX)", "Roteiros práticos para aplicação em sala"],
                ["Avaliação e Gabarito (DOCX)", "Verificação objetiva e dissertativa dos objetivos de aprendizagem"],
            ],
            col_widths_cm=[6.0, 11.0],
        )
        doc.add_paragraph()

        doc.add_heading("4. Ementa por Unidade", 1)
        for i, m in enumerate(modules, 1):
            parsed = _parse_module_sections(m.get("content") or "")
            doc.add_heading(f"Unidade {i} — {m['title']}", 2)
            if parsed["objectives"]:
                doc.add_paragraph("Objetivos específicos:\n" + str(parsed["objectives"]))
            bullets = theme.summarize_to_bullets(str(parsed["theory"]), max_bullets=4, max_chars=160)
            for b in bullets:
                doc.add_paragraph(b, style="List Bullet")

        doc.add_heading("5. Rubrica de Avaliação de Aprendizagem", 1)
        theme.add_styled_table(
            doc,
            ["Critério", "Insuficiente (0–4,9)", "Satisfatório (5,0–7,9)", "Pleno / Excelente (8,0–10,0)"],
            [
                ["Domínio conceitual", "Não identifica conceitos essenciais ou confunde requisitos.", "Identifica conceitos principais com pequenas lacunas.", "Explica conceitos com precisão e fundamentação técnica."],
                ["Aplicação prática", "Não consegue aplicar o conteúdo ao estudo de caso.", "Aplica parcialmente com apoio do instrutor.", "Resolve o estudo de caso com critérios verificáveis e autonomia."],
                ["Rastreabilidade e registros", "Omite registros ou propõe evidências não verificáveis.", "Cita registros básicos sem detalhar critérios.", "Define registros completos, responsáveis e critérios objetivos."],
            ],
            col_widths_cm=[3.2, 4.6, 4.6, 4.6],
        )
        doc.add_paragraph()

        trace_rows = learning_graph.get("traceability_matrix") or []
        if trace_rows:
            doc.add_heading("6. Matriz de Rastreabilidade (LearningGraph)", 1)
            theme.add_styled_table(
                doc,
                ["Objetivo", "Bloom", "Módulo", "Questões"],
                [
                    [
                        str(r.get("objective", ""))[:130],
                        str(r.get("bloom_level", "")),
                        f"M{r.get('module_order', '')}: {str(r.get('module_title', ''))[:55]}",
                        ", ".join(f"Q{q:02d}" for q in (r.get("question_indices") or [])) or "A vincular",
                    ]
                    for r in trace_rows[:16]
                ],
                col_widths_cm=[7.4, 2.4, 4.6, 2.6],
            )
            doc.add_paragraph()

        theme.add_callout_box(
            doc,
            "Controle de Revisão",
            f"Questões cadastradas: {len(questions)}. Conferir referências, tempos estimados, público e critérios pedagógicos antes da aplicação.",
            kind="warning",
        )
        theme.add_technical_appendix(doc, references=refs_lineage)
        buff = BytesIO()
        doc.save(buff)
        return buff.getvalue(), MIME_DOCX

    # 2) APOSTILA DOCX (apostila.docx)
    if format == "docx":
        doc = Docx()
        theme.configure_docx(doc, doc_code="SGI-TRE-APO", revision="01", company_name=company_name)
        theme.add_docx_cover(
            doc,
            doc_type="Apostila do Participante",
            title=title,
            subtitle="Material técnico de apoio e referência para capacitação",
            company_name=company_name,
            doc_code="SGI-TRE-APO",
            revision="01",
            metadata_rows=[
                ("Público-alvo", audience),
                ("Carga horária", duration),
                ("Pré-requisitos", prerequisites),
                ("Total de módulos", str(len(modules))),
            ],
        )
        doc.add_heading("Sumário do Programa", 1)
        doc.add_paragraph(f"Objetivos gerais: {objectives}")
        if modules:
            toc_rows = []
            for idx, m in enumerate(modules, 1):
                parsed = _parse_module_sections(m.get("content") or "")
                est = f"{parsed['minutes']} min" if parsed["minutes"] else "Conforme plano"
                toc_rows.append([f"Módulo {idx:02d}", m["title"], est])
            theme.add_styled_table(doc, ["Módulo", "Título da Unidade", "Tempo Estimado"], toc_rows, col_widths_cm=[2.6, 11.4, 3.0])
        else:
            doc.add_paragraph("Nenhum módulo cadastrado até o momento.")
        lg_pages = render_learning_graph_pages(learning_graph, title, company_name, brand_palette)
        wl_png = render_workload_chart_png(course_dict, company_name, brand_palette)
        doc.add_heading("Arquitetura Pedagógica e Distribuição de Carga", 2)
        for page_index, lg_png in enumerate(lg_pages, 1):
            if page_index > 1:
                doc.add_page_break()
            doc.add_picture(BytesIO(lg_png), width=Cm(16.0))
            doc.add_paragraph(
                f"Grafo de Aprendizagem — página {page_index} de {len(lg_pages)}. "
                "Sequência de pré-requisitos, módulos, práticas e verificação de objetivos."
            )
        doc.add_picture(BytesIO(wl_png), width=Cm(15.8))
        doc.add_paragraph("Barras proporcionais ao tempo planejado em cada unidade.")
        doc.add_page_break()

        for index, m in enumerate(modules, 1):
            parsed = _parse_module_sections(m.get("content") or "")
            doc.add_heading(f"Módulo {index} — {m['title']}", 1)
            if parsed["objectives"]:
                theme.add_callout_box(doc, "Objetivos da Unidade", str(parsed["objectives"]), kind="info")
            theory = str(parsed["theory"] or "Conteúdo técnico pendente de elaboração e revisão pelo instrutor.")
            for para in theory.splitlines():
                if para.strip():
                    if para.strip().startswith(("-", "•")):
                        doc.add_paragraph(para.strip().lstrip("-• ").strip(), style="List Bullet")
                    else:
                        doc.add_paragraph(para.strip())
            if parsed["case_study"]:
                theme.add_callout_box(doc, case_label, str(parsed["case_study"]), kind="info")
            if parsed["practical_exercise"]:
                theme.add_callout_box(doc, "Atividade Prática de Aplicação", str(parsed["practical_exercise"]), kind="warning")
            else:
                theme.add_callout_box(
                    doc,
                    "Atividade de Aplicação",
                    f"Analise uma situação da sua rotina relacionada a '{m['title']}' e descreva quais registros e evidências verificáveis devem ser mantidos.",
                    kind="info",
                )
            if parsed["key_takeaways"]:
                doc.add_heading("Pontos-Chave do Módulo", 2)
                for line in str(parsed["key_takeaways"]).splitlines():
                    if line.strip():
                        doc.add_paragraph(line.strip().lstrip("-• ").strip(), style="List Bullet")

        doc.add_heading("Preparação para a Avaliação", 1)
        doc.add_paragraph(
            "Revise os objetivos de aprendizagem, os estudos de caso e as atividades práticas. "
            "O instrumento formal de avaliação e o caderno de exercícios acompanham este pacote."
        )
        theme.add_callout_box(
            doc,
            "Controle de Revisão",
            "Conferir referências, conteúdos, exemplos, público, critérios pedagógicos e eventuais exigências legais antes da aplicação.",
            kind="warning",
        )
        theme.add_technical_appendix(doc, references=refs_lineage)
        buff = BytesIO()
        doc.save(buff)
        return buff.getvalue(), MIME_DOCX

    # 3) APOSTILA PDF (apostila.pdf)
    if format == "pdf":
        buff = BytesIO()
        st = theme.pdf_styles()
        blocks = [
            theme.pdf_banner("Apostila do Participante", title, f"{company_name}  •  Carga horária: {duration}"),
            Spacer(1, 14),
            theme.pdf_table(
                ["Controle Documental", "Especificação"],
                [
                    ["Código / Revisão", "SGI-TRE-APO  •  Rev. 01"],
                    ["Organização", company_name],
                    ["Público-alvo", audience],
                    ["Carga horária", duration],
                    ["Pré-requisitos", prerequisites],
                    ["Objetivos", objectives],
                ],
                col_widths=[145, 340],
            ),
            Spacer(1, 14),
            theme.pdf_callout(
                "Governança e Revisão",
                "Material de apoio para revisão técnica e validação pedagógica pelo instrutor antes da aplicação oficial.",
                kind="warning",
            ),
            PageBreak(),
            Paragraph("Sumário do Programa", st["H1"]),
        ]
        if modules:
            blocks.append(theme.pdf_table(
                ["Módulo", "Título da Unidade"],
                [[f"Módulo {i:02d}", m["title"]] for i, m in enumerate(modules, 1)],
                col_widths=[80, 405],
            ))
            blocks.append(Spacer(1, 12))
        lg_pages = render_learning_graph_pages(learning_graph, title, company_name, brand_palette)
        wl_png = render_workload_chart_png(course_dict, company_name, brand_palette)
        blocks.append(Paragraph("Arquitetura Pedagógica e Carga Horária", st["H2"]))
        for page_index, lg_png in enumerate(lg_pages, 1):
            blocks.append(KeepTogether([
                Paragraph(f"Grafo de Aprendizagem — página {page_index} de {len(lg_pages)}", st["Body"]),
                _pdf_visual(lg_png),
                Spacer(1, 8),
            ]))
        blocks.append(_pdf_visual(wl_png))
        blocks.append(Paragraph("Barras proporcionais ao tempo planejado em cada unidade.", st["Body"]))
        blocks.append(Spacer(1, 12))

        for i, m in enumerate(modules, 1):
            parsed = _parse_module_sections(m.get("content") or "")
            theory_lines = [p.strip() for p in str(parsed["theory"] or "Conteúdo técnico a validar pelo instrutor.").splitlines() if p.strip()]
            head_block = [Paragraph(escape(f"Módulo {i} — {m['title']}"), st["H1"])]
            if theory_lines:
                head_block.append(Paragraph(escape(theory_lines[0]), st["Body"]))
            blocks.append(KeepTogether(head_block))
            if parsed["objectives"]:
                blocks.append(theme.pdf_callout("Objetivos da Unidade", str(parsed["objectives"]), kind="info"))
            for para in theory_lines[1:]:
                if para.startswith(("-", "•")):
                    blocks.append(Paragraph("• " + escape(para.lstrip("-• ").strip()), st["Bullet"]))
                else:
                    blocks.append(Paragraph(escape(para), st["Body"]))
            if parsed["case_study"]:
                blocks.append(theme.pdf_callout(case_label, str(parsed["case_study"]), kind="info"))
            if parsed["practical_exercise"]:
                blocks.append(theme.pdf_callout("Exercício Prático", str(parsed["practical_exercise"]), kind="warning"))
            blocks.append(Spacer(1, 8))

        blocks.append(PageBreak())
        blocks.append(Paragraph("Apêndice Técnico — Rastreabilidade e Referências", st["H1"]))
        ref_lines = [ln.strip() for ln in refs_lineage.splitlines() if ln.strip()] or ["Fontes a cadastrar e conferir antes da utilização."]
        blocks.append(theme.pdf_table(["#", "Referência / Linhagem"], [[str(i), ln] for i, ln in enumerate(ref_lines, 1)], col_widths=[30, 455]))

        on_first, on_later = theme.make_pdf_canvas_callbacks(company_name, "SGI-TRE-APO", "01", skip_first_page=True)
        SimpleDocTemplate(buff, pagesize=A4, leftMargin=55, rightMargin=55, topMargin=52, bottomMargin=46).build(
            blocks, onFirstPage=on_first, onLaterPages=on_later
        )
        return buff.getvalue(), MIME_PDF

    # 4) SLIDES PPTX (slides.pptx)
    if format == "pptx":
        prs = Presentation()
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        blank_layout = prs.slide_layouts[6]
        slide_num = 0

        p_primary = PptxRGB(*brand_palette["primary_rgb"])
        p_dark = PptxRGB(*brand_palette["primary_dark_rgb"])
        p_accent = PptxRGB(*brand_palette["accent_rgb"])
        p_bg = PptxRGB(*brand_palette["bg_light_rgb"])
        p_callout = PptxRGB(*brand_palette["callout_rgb"])
        p_text = PptxRGB(*brand_palette["text_rgb"])
        p_muted = PptxRGB(*brand_palette["muted_rgb"])

        def _set_notes(slide, notes_text: str) -> None:
            if notes_text:
                tf = slide.notes_slide.notes_text_frame
                tf.text = notes_text[:2500]

        def add_cover_slide():
            nonlocal slide_num
            slide_num += 1
            s = prs.slides.add_slide(blank_layout)
            bg = s.background.fill
            bg.solid()
            bg.fore_color.rgb = p_dark

            accent_bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.32), Inches(7.5))
            accent_bar.fill.solid()
            accent_bar.fill.fore_color.rgb = p_accent
            accent_bar.line.fill.background()

            tag_box = s.shapes.add_textbox(Inches(0.95), Inches(1.0), Inches(11.2), Inches(0.45))
            pt = tag_box.text_frame.paragraphs[0]
            pt.text = f"PROGRAMA DE CAPACITAÇÃO  •  {company_name.upper()}"
            pt.font.name = "Calibri"
            pt.font.size = PPTPt(13)
            pt.font.bold = True
            pt.font.color.rgb = p_accent

            title_box = s.shapes.add_textbox(Inches(0.95), Inches(1.65), Inches(11.4), Inches(2.1))
            title_box.text_frame.word_wrap = True
            p = title_box.text_frame.paragraphs[0]
            p.text = title[:120]
            p.font.name = "Calibri"
            p.font.size = PPTPt(36 if len(title) <= 55 else 30)
            p.font.bold = True
            p.font.color.rgb = theme.PPT_WHITE

            rule = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(3.85), Inches(2.2), Inches(0.07))
            rule.fill.solid()
            rule.fill.fore_color.rgb = p_accent
            rule.line.fill.background()

            meta_box = s.shapes.add_textbox(Inches(0.95), Inches(4.2), Inches(11.2), Inches(2.2))
            meta_box.text_frame.word_wrap = True
            for idx_line, line in enumerate([
                f"Público-alvo: {audience}",
                f"Carga horária: {duration}",
                f"Objetivos: {objectives[:240]}",
            ]):
                pm = meta_box.text_frame.paragraphs[0] if idx_line == 0 else meta_box.text_frame.add_paragraph()
                pm.text = line
                pm.space_after = PPTPt(8)
                pm.font.name = "Calibri"
                pm.font.size = PPTPt(16)
                pm.font.color.rgb = theme.PPT_LIGHT_TEXT

            ftr = s.shapes.add_textbox(Inches(0.95), Inches(6.9), Inches(11.4), Inches(0.35))
            pf = ftr.text_frame.paragraphs[0]
            pf.text = f"SGI-TRE-SLD  •  Perfil: {brand_palette['label']}  •  Material para revisão do instrutor"
            pf.font.name = "Calibri"
            pf.font.size = PPTPt(10)
            pf.font.color.rgb = theme.PPT_LIGHT_TEXT

            _set_notes(
                s,
                f"Notas do Instrutor (Abertura — 10 min): Boas-vindas à turma de {audience} da {company_name}. "
                f"Apresentar carga horária ({duration}), pré-requisitos ({prerequisites}) e alinhamento dos objetivos. "
                f"Tom didático: {brand_palette['didactic_tone']}",
            )

        def add_content_slide(kicker: str, heading: str, bullets: list[str], *, highlight_box: str = "", notes: str = ""):
            nonlocal slide_num
            slide_num += 1
            s = prs.slides.add_slide(blank_layout)
            bg = s.background.fill
            bg.solid()
            bg.fore_color.rgb = p_bg

            top_bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.33), Inches(1.25))
            top_bar.fill.solid()
            top_bar.fill.fore_color.rgb = p_primary
            top_bar.line.fill.background()

            tk = s.shapes.add_textbox(Inches(0.75), Inches(0.16), Inches(11.8), Inches(0.32))
            pk = tk.text_frame.paragraphs[0]
            pk.text = kicker.upper()
            pk.font.name = "Calibri"
            pk.font.size = PPTPt(11)
            pk.font.bold = True
            pk.font.color.rgb = theme.PPT_LIGHT_TEXT

            th = s.shapes.add_textbox(Inches(0.75), Inches(0.45), Inches(11.8), Inches(0.7))
            th.text_frame.word_wrap = True
            ph = th.text_frame.paragraphs[0]
            ph.text = heading[:95]
            ph.font.name = "Calibri"
            ph.font.size = PPTPt(24 if len(heading) <= 58 else 20)
            ph.font.bold = True
            ph.font.color.rgb = theme.PPT_WHITE

            body_height = Inches(3.85) if highlight_box else Inches(5.1)
            bb = s.shapes.add_textbox(Inches(0.85), Inches(1.55), Inches(11.6), body_height)
            bb.text_frame.word_wrap = True
            for idx_b, item in enumerate(bullets[:6]):
                pb = bb.text_frame.paragraphs[0] if idx_b == 0 else bb.text_frame.add_paragraph()
                pb.text = f"▪  {item}"
                pb.space_after = PPTPt(12)
                pb.font.name = "Calibri"
                pb.font.size = PPTPt(18 if len(bullets) <= 5 else 16)
                pb.font.color.rgb = p_text

            if highlight_box:
                card = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.85), Inches(5.55), Inches(11.6), Inches(1.1))
                card.fill.solid()
                card.fill.fore_color.rgb = p_callout
                card.line.color.rgb = p_accent
                tf = card.text_frame
                tf.word_wrap = True
                pc = tf.paragraphs[0]
                pc.text = highlight_box[:220]
                pc.font.name = "Calibri"
                pc.font.size = PPTPt(14)
                pc.font.bold = True
                pc.font.color.rgb = p_dark

            ftr = s.shapes.add_textbox(Inches(0.75), Inches(7.02), Inches(11.8), Inches(0.32))
            pf = ftr.text_frame.paragraphs[0]
            pf.text = f"{company_name}  •  SGI-TRE-SLD Rev. 01  •  Slide {slide_num}"
            pf.font.name = "Calibri"
            pf.font.size = PPTPt(10)
            pf.font.color.rgb = p_muted

            _set_notes(s, notes or f"Slide {slide_num} — {heading}: conduzir exposição dialogada conectando aos exemplos da {company_name}.")

        def add_visual_slide(kicker: str, heading: str, png_bytes: bytes, caption: str, notes: str):
            nonlocal slide_num
            slide_num += 1
            s = prs.slides.add_slide(blank_layout)
            bg = s.background.fill
            bg.solid()
            bg.fore_color.rgb = p_bg

            top_bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.33), Inches(1.15))
            top_bar.fill.solid()
            top_bar.fill.fore_color.rgb = p_primary
            top_bar.line.fill.background()

            tk = s.shapes.add_textbox(Inches(0.75), Inches(0.14), Inches(11.8), Inches(0.3))
            pk = tk.text_frame.paragraphs[0]
            pk.text = kicker.upper()
            pk.font.name = "Calibri"
            pk.font.size = PPTPt(11)
            pk.font.bold = True
            pk.font.color.rgb = theme.PPT_LIGHT_TEXT

            th = s.shapes.add_textbox(Inches(0.75), Inches(0.42), Inches(11.8), Inches(0.6))
            ph = th.text_frame.paragraphs[0]
            ph.text = heading[:95]
            ph.font.name = "Calibri"
            ph.font.size = PPTPt(22)
            ph.font.bold = True
            ph.font.color.rgb = theme.PPT_WHITE

            with PILImage.open(BytesIO(png_bytes)) as visual:
                visual_width, visual_height = visual.size
            max_visual_width = min(11.8, prs.slide_width / 914400 - 1.2)
            max_visual_height = min(5.55, prs.slide_height / 914400 - 1.95)
            scale = min(max_visual_width / visual_width, max_visual_height / visual_height)
            fitted_width = visual_width * scale
            fitted_height = visual_height * scale
            visual_x = (prs.slide_width / 914400 - fitted_width) / 2
            s.shapes.add_picture(
                BytesIO(png_bytes), Inches(visual_x), Inches(1.32),
                width=Inches(fitted_width), height=Inches(fitted_height),
            )

            ftr = s.shapes.add_textbox(Inches(0.75), Inches(7.02), Inches(11.8), Inches(0.32))
            pf = ftr.text_frame.paragraphs[0]
            pf.text = f"{caption}  •  Slide {slide_num}"
            pf.font.name = "Calibri"
            pf.font.size = PPTPt(10)
            pf.font.color.rgb = p_muted
            _set_notes(s, notes)

        add_cover_slide()

        agenda_items = [f"{i:02d}. {m['title']}" for i, m in enumerate(modules, 1)] or ["Programa a desenvolver pelo instrutor."]
        for idx in range(0, len(agenda_items), 6):
            suffix = f" ({idx // 6 + 1})" if len(agenda_items) > 6 else ""
            add_content_slide(
                "Agenda da Formação",
                "Roteiro de Conteúdo" + suffix,
                agenda_items[idx:idx + 6],
                notes=f"Apresentar a sequência dos {len(modules)} módulos, horários de intervalos e critérios da avaliação final.",
            )

        if extra:
            lg_pages = render_learning_graph_pages(learning_graph, title, company_name, brand_palette)
            wl_png = render_workload_chart_png(course_dict, company_name, brand_palette)
            for page_index, lg_png in enumerate(lg_pages, 1):
                add_visual_slide(
                    "Arquitetura Pedagógica",
                    f"Grafo de Aprendizagem (p. {page_index}/{len(lg_pages)})",
                    lg_png,
                    f"{company_name} • Módulos {page_index} de {len(lg_pages)} • Pré-requisitos, práticas e objetivos",
                    "Explique aos participantes como os módulos desta página se conectam aos pré-requisitos e às verificações práticas.",
                )
            add_visual_slide(
                "Planejamento de Tempo",
                "Distribuição de Carga Horária por Unidade",
                wl_png,
                f"{company_name} • Tempo planejado por unidade",
                f"Confira o tempo registrado por unidade e sua soma frente à carga horária declarada de {duration}.",
            )

        for i, m in enumerate(modules, 1):
            parsed = _parse_module_sections(m.get("content") or "")
            bullets = theme.summarize_to_bullets(str(parsed["theory"]), max_bullets=5, max_chars=125)
            takeaway_hint = ""
            if parsed["key_takeaways"]:
                tk_first = [ln.strip().lstrip("-• ") for ln in str(parsed["key_takeaways"]).splitlines() if ln.strip()]
                if tk_first:
                    takeaway_hint = "Ponto-chave: " + tk_first[0]
            est_m = f"{parsed['minutes']} min" if parsed["minutes"] else "conforme plano"
            add_content_slide(
                f"Módulo {i:02d} de {len(modules):02d}",
                m["title"],
                bullets,
                highlight_box=takeaway_hint,
                notes=(
                    f"Módulo {i} ({est_m}): Conduzir exposição com exemplos de {company_name}. "
                    f"Objetivos: {str(parsed['objectives'] or m['title'])[:260]}. "
                    f"Pergunta disparadora: como a equipe registra e evidencia esta etapa hoje?"
                ),
            )

            act_bullets = []
            if parsed["case_study"]:
                act_bullets.extend(theme.summarize_to_bullets(str(parsed["case_study"]), max_bullets=2, max_chars=130))
            if parsed["practical_exercise"]:
                act_bullets.extend(theme.summarize_to_bullets(str(parsed["practical_exercise"]), max_bullets=3, max_chars=130))
            if not act_bullets:
                act_bullets = [
                    f"Analise uma situação real da equipe relacionada a '{m['title']}'.",
                    "Identifique os registros e evidências verificáveis aplicáveis.",
                    "Compartilhe conclusões e oportunidades de melhoria com o grupo.",
                ]
            add_content_slide(
                f"Módulo {i:02d}  •  Aplicação Prática",
                f"Atividade — {m['title']}",
                act_bullets,
                notes=(
                    f"Dinâmica prática do Módulo {i}: organizar em duplas/grupos e usar o Caderno de Exercícios. "
                    f"Critérios esperados pelo instrutor: {str(parsed['exercise_rubric'] or 'Validar aderência às fontes')[:300]}"
                ),
            )

        add_content_slide(
            "Encerramento",
            "Síntese Final e Avaliação",
            [
                "Retomar os objetivos centrais e aprendizados de cada módulo.",
                f"Aplicação da avaliação de aprendizagem ({len(questions)} questão(ões) cadastrada(s)).",
                "Registrar dúvidas em aberto e próximos passos no plano de ação da equipe.",
                "Validar referências, revisões e critérios com o instrutor responsável.",
            ],
            highlight_box="Portal SGI • Revisão técnica obrigatória antes da aplicação oficial.",
            notes=(
                f"Aplicar a avaliação formal ({len(questions)} questões), corrigir com o Gabarito Comentado "
                "e distribuir o Guia Rápido / Checklist pós-treinamento."
            ),
        )

        buff = BytesIO()
        prs.save(buff)
        return buff.getvalue(), MIME_PPTX

    # 5) CADERNO DE EXERCÍCIOS (caderno-exercicios.docx)
    if format == "exercicios":
        doc = Docx()
        theme.configure_docx(doc, doc_code="SGI-TRE-EXE", revision="01", company_name=company_name)
        theme.add_docx_cover(
            doc,
            doc_type="Caderno de Exercícios",
            title=title,
            subtitle="Atividades práticas orientadas por módulo",
            company_name=company_name,
            doc_code="SGI-TRE-EXE",
            revision="01",
            metadata_rows=[
                ("Público-alvo", audience),
                ("Carga horária", duration),
                ("Módulos práticos", str(len(modules))),
            ],
        )
        doc.add_heading("Instruções ao Participante", 1)
        doc.add_paragraph(
            "Consulte o roteiro de cada atividade e use os quadros para registrar suas respostas e justificativas."
            if from_material else
            "Leia atentamente cada estudo de caso hipotético e utilize os quadros abaixo para registrar suas respostas, "
            "evidências propostas e justificativas técnicas. Os casos são simulados para fins didáticos."
        )
        theme.add_styled_table(
            doc,
            ["Identificação do Participante", "Preenchimento"],
            [["Nome completo", ""], ["Cargo / Setor", ""], ["Data", ""]],
            col_widths_cm=[5.5, 11.5],
        )
        doc.add_paragraph()

        for i, m in enumerate(modules, 1):
            parsed = _parse_module_sections(m.get("content") or "")
            doc.add_heading(f"Atividade {i:02d} — {m['title']}", 1)
            case_text = str(parsed["case_study"])
            if not case_text and not from_material:
                case_text = (
                    f"Cenário hipotético: Durante uma revisão interna relacionada a '{m['title']}', a equipe identificou "
                    "registros incompletos e dúvidas sobre responsabilidades operacionais."
                )
            if case_text:
                theme.add_callout_box(doc, case_label, case_text, kind="info")

            ex_text = str(parsed["practical_exercise"] or (
                f"1. Liste os principais riscos ou lacunas associados a '{m['title']}'.\n"
                "2. Defina quais registros e evidências verificáveis devem ser coletados.\n"
                "3. Proponha um encaminhamento objetivo com responsável e prazo sugerido."
            ))
            doc.add_heading("Roteiro da Atividade Prática", 2)
            for line in ex_text.splitlines():
                if line.strip():
                    doc.add_paragraph(line.strip())

            doc.add_heading("Registro da Resposta", 2)
            theme.add_styled_table(
                doc,
                ["Item de Análise", "Resposta / Evidência Proposta pelo Participante"],
                [
                    ["Diagnóstico / Pontos críticos", "\n\n"],
                    ["Registros e evidências necessárias", "\n\n"],
                    ["Plano de ação sugerido", "\n\n"],
                ],
                col_widths_cm=[5.2, 11.8],
            )
            doc.add_paragraph()
            if parsed["exercise_rubric"]:
                theme.add_callout_box(
                    doc, "Conferência da atividade",
                    "Registre a sua decisão e a evidência que a sustenta. O instrutor apresentará os critérios de correção na devolutiva.",
                    kind="info",
                )

        theme.add_technical_appendix(doc, references=refs_lineage)
        buff = BytesIO()
        doc.save(buff)
        return buff.getvalue(), MIME_DOCX

    # 6) AVALIAÇÃO (avaliacao.docx) & 7) GABARITO (gabarito.docx)
    if format in ("avaliacao", "gabarito"):
        is_key = format == "gabarito"
        doc_code = "SGI-TRE-GAB" if is_key else "SGI-TRE-AVA"
        doc_type = "Gabarito do Instrutor" if is_key else "Avaliação de Aprendizagem"
        classification = "Uso exclusivo do instrutor • Revisão obrigatória" if is_key else "Instrumento de avaliação • Revisão profissional obrigatória"

        doc = Docx()
        theme.configure_docx(doc, doc_code=doc_code, revision="01", company_name=company_name, classification=classification)
        theme.add_docx_cover(
            doc,
            doc_type=doc_type,
            title=title,
            subtitle="Respostas fundamentadas e critérios de correção (paridade 1:1 com a avaliação)" if is_key else "Folha de rosto, critérios de pontuação e instrumento avaliativo",
            company_name=company_name,
            doc_code=doc_code,
            revision="01",
            metadata_rows=[
                ("Público-alvo", audience),
                ("Carga horária", duration),
                ("Total de questões", str(len(questions))),
                ("Pontuação máxima", "10,0 pontos" if questions else "A definir"),
            ],
        )

        if not is_key:
            doc.add_heading("Folha de Rosto do Avaliado", 1)
            theme.add_styled_table(
                doc,
                ["Campo", "Preenchimento"],
                [
                    ["Nome Completo", ""],
                    ["Cargo / Setor", ""],
                    ["Data de Aplicação", ""],
                    ["Nota Obtida (0 a 10,0)", ""],
                    ["Assinatura do Participante", ""],
                ],
                col_widths_cm=[5.5, 11.5],
            )
            doc.add_paragraph()

        if not questions:
            doc.add_heading("Avaliação Pendente", 1)
            theme.add_callout_box(
                doc,
                "Pendência de Conteúdo",
                "Nenhuma questão técnica e respectiva resposta foi cadastrada. O instrutor deve preparar e validar o instrumento antes de utilizá-lo.",
                kind="warning",
            )
        else:
            pts_each = round(10.0 / len(questions), 2)
            # Distribute rounding remainder onto the last question so total == 10.00
            points_list = [pts_each] * len(questions)
            points_list[-1] = round(10.0 - sum(points_list[:-1]), 2)

            parsed_qs = []
            for idx, q in enumerate(questions, 1):
                stem, opts, q_type = _parse_question_options(q.get("question", ""))
                parsed_qs.append((idx, stem, opts, q_type, points_list[idx - 1], q))

            doc.add_heading("Quadro de Pontuação" if not is_key else "Tabela Resumo do Gabarito (Paridade 1:1)", 1)
            if not is_key:
                theme.add_styled_table(
                    doc,
                    ["Questão", "Tipo", "Pontuação", "Nota Obtida"],
                    [[f"Questão {idx:02d}", q_type, f"{pts:.2f}".replace(".", ","), ""] for idx, _, _, q_type, pts, _ in parsed_qs],
                    col_widths_cm=[3.5, 4.5, 4.5, 4.5],
                )
            else:
                theme.add_styled_table(
                    doc,
                    ["Questão", "Tipo", "Pontuação", "Resposta Esperada (Resumo)"],
                    [[f"Questão {idx:02d}", q_type, f"{pts:.2f}".replace(".", ","), str(q.get("answer", ""))[:120]] for idx, _, _, q_type, pts, q in parsed_qs],
                    col_widths_cm=[2.5, 3.0, 2.5, 9.0],
                )
            doc.add_paragraph()

            doc.add_heading("Questões" if not is_key else "Detalhamento e Justificativas", 1)
            for idx, stem, opts, q_type, pts, q in parsed_qs:
                pts_str = f"{pts:.2f}".replace(".", ",")
                doc.add_heading(f"Questão {idx}  [{q_type} — {pts_str} pt]", 2)
                doc.add_paragraph(stem)
                if opts:
                    for opt in opts:
                        doc.add_paragraph(f"☐  {opt}")
                elif not is_key:
                    theme.add_styled_table(
                        doc,
                        ["Espaço para Resposta Dissertativa"],
                        [["\n\n\n"]],
                        col_widths_cm=[17.0],
                    )
                    doc.add_paragraph()

                if is_key:
                    rationale_clean = str(q.get("rationale") or "Não cadastrada pelo instrutor.").split("| Fontes candidatas:")[0].strip()
                    p_ans = doc.add_paragraph(f"Resposta esperada: {q.get('answer', '')}")
                    p_ans.runs[0].bold = True
                    theme.add_callout_box(
                        doc,
                        f"Fundamentação — Questão {idx}",
                        f"Justificativa técnica: {rationale_clean}",
                        kind="info",
                    )

        theme.add_callout_box(
            doc,
            "Controle de Revisão",
            "Conferir pertinência das questões, pontuação, alternativas e justificativas antes da aplicação.",
            kind="warning",
        )
        theme.add_technical_appendix(doc, references=refs_lineage)
        buff = BytesIO()
        doc.save(buff)
        return buff.getvalue(), MIME_DOCX

    # 8) FOLDER DE DIVULGAÇÃO (divulgacao.pdf)
    if format == "divulgacao":
        buff = BytesIO()
        st = theme.pdf_styles()
        promo = course.promotional_text or "Descrição de divulgação ainda não cadastrada; revisar antes de publicar."
        blocks = [
            theme.pdf_banner("Programa de Capacitação Corporativa", title, f"Realização: {company_name}  •  Carga horária: {duration}"),
            Spacer(1, 14),
            theme.pdf_callout("Proposta de Valor", promo, kind="info"),
            Spacer(1, 6),
        ]

        # 2-column executive summary grid
        grid_data = [
            [
                [Paragraph("<b>Público-Alvo</b>", st["CalloutTitle"]), Paragraph(escape(audience), st["Body"])],
                [Paragraph("<b>Carga Horária</b>", st["CalloutTitle"]), Paragraph(escape(duration), st["Body"])],
            ],
            [
                [Paragraph("<b>Pré-Requisitos</b>", st["CalloutTitle"]), Paragraph(escape(prerequisites), st["Body"])],
                [Paragraph("<b>Objetivos Principais</b>", st["CalloutTitle"]), Paragraph(escape(objectives[:380]), st["Body"])],
            ],
        ]
        grid = Table(grid_data, colWidths=[238, 238])
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(f"#{theme.BG_LIGHT}")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(f"#{theme.BORDER}")),
            ("INNERGRID", (0, 0), (-1, -1), 0.6, colors.HexColor(f"#{theme.BORDER}")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        blocks.append(grid)
        blocks.append(Spacer(1, 14))

        blocks.append(Paragraph("Conteúdo Programático", st["H1"]))
        if modules:
            blocks.append(theme.pdf_table(
                ["Módulo", "Tema Abordado"],
                [[f"Módulo {i:02d}", m["title"]] for i, m in enumerate(modules, 1)],
                col_widths=[75, 410],
            ))
        else:
            blocks.append(Paragraph("Conteúdo programático em definição.", st["Body"]))

        blocks.append(Spacer(1, 14))
        blocks.append(theme.pdf_callout(
            "Nota Editorial",
            "Material de divulgação preliminar gerado pelo Portal SGI. Revisão editorial, comercial e técnica necessária antes da publicação.",
            kind="warning",
        ))
        on_first, on_later = theme.make_pdf_canvas_callbacks(
            company_name, "SGI-TRE-DIV", "01", skip_first_page=False, footer_note=f"Divulgação de Treinamento • {company_name}"
        )
        SimpleDocTemplate(buff, pagesize=A4, leftMargin=55, rightMargin=55, topMargin=50, bottomMargin=46).build(
            blocks, onFirstPage=on_first, onLaterPages=on_later
        )
        return buff.getvalue(), MIME_PDF

    raise ValueError("Formato inválido")


def validate_office_container(filename: str, data: bytes) -> None:
    """Bound ZIP container metadata before handing OOXML files to parsers.

    Limit exposure to decompression bombs and unexpected archive content. This
    is not a malware scanner, parser sandbox or guarantee of safety.
    """
    from zipfile import ZipFile, BadZipFile
    ext = Path(filename).suffix.lower()
    if ext not in (".docx", ".xlsx", ".pptx"):
        return
    try:
        with ZipFile(BytesIO(data)) as package:
            entries = package.infolist()
            if len(entries) > 3000 or not entries:
                raise ValueError("Documento Office com número excessivo de partes")
            total = 0
            for entry in entries:
                name = entry.filename
                if (name.startswith("/") or "\\" in name or ":" in name or
                        ".." in Path(name).parts or entry.file_size > 35 * 1024 * 1024):
                    raise ValueError("Documento Office com estrutura inválida")
                total += entry.file_size
                if total > 75 * 1024 * 1024:
                    raise ValueError("Documento Office descompactado acima do limite")
                if entry.file_size > 5 * 1024 * 1024 and entry.compress_size and entry.file_size / max(1, entry.compress_size) > 250:
                    raise ValueError("Documento Office com compactação suspeita")
            if "[Content_Types].xml" not in package.namelist():
                raise ValueError("Pacote Office inválido: estrutura ausente")
    except (BadZipFile, OSError) as exc:
        raise ValueError("Arquivo Office inválido ou corrompido") from exc
