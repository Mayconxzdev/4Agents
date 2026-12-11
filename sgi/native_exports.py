"""Editable corporate work products for the desktop. Keep candidate evidence distinct from decisions."""
from __future__ import annotations
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select

from .analytics import enrich_measurements
from . import export_theme as theme
from .job_export import export_bundle
from .models import AuditCheck


def sheet_file(title, headers, rows, chart=False):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    styles = theme.xlsx_styles()
    ws.append(headers)
    for row in rows:
        ws.append([theme.safe_excel_value(x) for x in row])

    for cell in ws[1]:
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = styles["header_border"]
    ws.row_dimensions[1].height = 24

    for r_idx in range(2, ws.max_row + 1):
        for cell in ws[r_idx]:
            if cell.data_type == "f":
                cell.data_type = "s"
            cell.font = styles["body_font"]
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = styles["border"]
            if r_idx % 2 == 1:
                cell.fill = styles["zebra_fill"]
            if isinstance(cell.value, float):
                cell.number_format = theme.FMT_NUMBER_BR

    theme.autofit_columns(ws, min_width=14, max_width=50)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    if chart and ws.max_row >= 2:
        ch = LineChart()
        ch.title = "Evolução do indicador"
        ch.style = 10
        ch.y_axis.title = "Valor"
        ch.x_axis.title = "Período"
        ch.width = 16
        ch.height = 9
        ch.add_data(Reference(ws, min_col=2, min_row=1, max_row=ws.max_row), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
        anchor_col = get_column_letter(max(len(headers) + 2, 7))
        ws.add_chart(ch, f"{anchor_col}2")

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def plan_5w2h_xlsx(data: dict, company_name: str = "") -> bytes:
    """Generate formatted plano-5w2h.xlsx from an nc_5w2h result payload."""
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = "Plano 5W2H"

    ws["A1"] = f"PLANO DE AÇÃO 5W2H — {company_name or 'Portal SGI'}"
    ws["A1"].font = styles["title_font"]
    ws["A2"] = "Rascunho técnico para revisão e validação profissional. Confirme responsáveis, prazos, custos e verificação de eficácia."
    ws["A2"].font = styles["subtitle_font"]

    headers = [
        "Item",
        "Não Conformidade / Achado",
        "Causa Raiz",
        "O quê (What)",
        "Por quê (Why)",
        "Onde (Where)",
        "Quando (When)",
        "Quem (Who)",
        "Como (How)",
        "Quanto (How Much)",
        "Status",
        "Verificação de Eficácia",
    ]
    header_row = 4
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(header_row, col_idx, h)
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = styles["header_border"]
    ws.row_dimensions[header_row].height = 26

    items = (
        data.get("actions")
        or data.get("items")
        or data.get("plan")
        or data.get("rows")
        or []
    )
    if not isinstance(items, list):
        items = []

    def _pick(item: dict, *keys: str, default: str = "") -> object:
        for k in keys:
            val = item.get(k)
            if val is not None and str(val).strip() != "":
                return val
        return default

    for idx, item in enumerate(items, 1):
        if not isinstance(item, dict):
            continue
        r = header_row + idx
        row_vals = [
            _pick(item, "code", "item", "id", default=f"AC-{idx:02d}"),
            _pick(item, "nonconformity", "nc", "finding", "achado", "nao_conformidade", default=data.get("nonconformity", "")),
            _pick(item, "root_cause", "causa_raiz", default=data.get("root_cause", "")),
            _pick(item, "what", "o_que", "action", "title", default=""),
            _pick(item, "why", "por_que", "justification", default=""),
            _pick(item, "where", "onde", "area", "local", default=""),
            _pick(item, "when", "quando", "due_date", "prazo", default=""),
            _pick(item, "who", "quem", "owner", "responsavel", default=""),
            _pick(item, "how", "como", "method", default=""),
            _pick(item, "how_much", "quanto", "cost", "custo", default="A estimar"),
            _pick(item, "status", default="planejada"),
            _pick(item, "efficacy", "efficacy_criteria", "eficacia", "verificacao_eficacia", default="A verificar"),
        ]
        for c_idx, val in enumerate(row_vals, 1):
            cell = ws.cell(r, c_idx, theme.safe_excel_value(val))
            cell.font = styles["body_font"]
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = styles["border"]
            if idx % 2 == 0:
                cell.fill = styles["zebra_fill"]
            if c_idx == 10 and isinstance(val, (int, float)):
                cell.number_format = theme.FMT_CURRENCY_BR

    last_row = max(header_row + 1, header_row + len(items))
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{last_row}"
    theme.autofit_columns(ws, min_width=14, max_width=42)

    # Lineage sheet
    ws_lin = wb.create_sheet("Linhagem")
    lin_headers = ["Campo", "Registro / Referência"]
    ws_lin.append(lin_headers)
    for cell in ws_lin[1]:
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.border = styles["header_border"]
    lin_rows = [
        ["Organização", company_name or "-"],
        ["Escopo / Origem", str(data.get("scope") or "Plano 5W2H gerado pelo Portal SGI")],
        ["Total de Ações", len(items)],
    ]
    for src in (data.get("sources") or []):
        if isinstance(src, dict):
            lin_rows.append([
                f"Fonte #{src.get('id', '-')}",
                f"{src.get('title', '-')} | {src.get('location', '-')} | SHA-256: {src.get('sha256', '-')}",
            ])
    for idx_l, lr in enumerate(lin_rows, 2):
        ws_lin.append([theme.safe_excel_value(x) for x in lr])
        for cell in ws_lin[idx_l]:
            cell.font = styles["body_font"]
            cell.border = styles["border"]
    theme.autofit_columns(ws_lin, min_width=18, max_width=70)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _normalize_bi_series(result: dict) -> list[dict]:
    """Normalize both 'bi_auto' and 'indicadores' tool results into a uniform list of series."""
    data = result.get("data", result) if isinstance(result, dict) else {}
    tool = result.get("tool", "") if isinstance(result, dict) else ""

    normalized: list[dict] = []
    if "series" in data and isinstance(data["series"], list):
        for s in data["series"]:
            meas = enrich_measurements(
                s.get("measurements") or [],
                target=s.get("target"),
                higher_is_better=s.get("higher_is_better", True),
            )
            name = f"{s.get('column', 'Série')} ({s.get('operation', '')})".strip()
            normalized.append({
                "name": name,
                "filename": s.get("filename", ""),
                "sheet": s.get("sheet", ""),
                "column": s.get("column", ""),
                "operation": s.get("operation", ""),
                "document_id": s.get("document_id", ""),
                "sha256": s.get("sha256", ""),
                "target": s.get("target"),
                "measurements": meas,
            })
    elif "measurements" in data and isinstance(data["measurements"], list):
        mapping = data.get("mapping") or {}
        target = data.get("target", mapping.get("target"))
        higher = data.get("higher_is_better", mapping.get("higher_is_better", True))
        meas = enrich_measurements(data["measurements"], target=target, higher_is_better=higher)
        name = mapping.get("name") or mapping.get("value_col") or ("Indicador" if tool == "indicadores" else "Série")
        normalized.append({
            "name": f"{name} ({data.get('operation', '')})".strip(),
            "filename": mapping.get("filename", f"Doc #{data.get('document_id', '-')}"),
            "sheet": mapping.get("sheet", ""),
            "column": mapping.get("value_col", name),
            "operation": data.get("operation", ""),
            "document_id": data.get("document_id", ""),
            "sha256": data.get("sha256", ""),
            "target": target,
            "measurements": meas,
        })
    return normalized


def _bi_issue_rows(data: dict) -> list[tuple[str, str, str, str, str]]:
    return list(dict.fromkeys(
        (
            "Observação" if issue.get("kind") == "info" else "Pendência",
            str(issue.get("file") or "-"), str(issue.get("sheet") or "-"),
            str(issue.get("column") or "-"), str(issue["reason"]),
        )
        for issue in data.get("issues") or []
        if isinstance(issue, dict) and issue.get("reason")
    ))


def bi_dashboard_xlsx(result: dict, company_name: str = "") -> bytes:
    """Generate corporate painel-bi.xlsx with Resumo Executivo, Séries Mensais, non-overlapping charts and Linhagem."""
    series_list = _normalize_bi_series(result)
    wb = Workbook()
    styles = theme.xlsx_styles()

    # ------------------------------------------------------------------
    # Sheet 1: Resumo Executivo (KPIs, MoM %, Meta, Desvio, Status + BarChart)
    # ------------------------------------------------------------------
    ws_exec = wb.active
    ws_exec.title = "Resumo Executivo"

    ws_exec["A1"] = f"PAINEL EXECUTIVO DE INDICADORES (BI) — {company_name or 'Portal SGI'}"
    ws_exec["A1"].font = styles["title_font"]
    ws_exec["A2"] = "Consolidação de séries mensais, variação MoM (%) e comparação com meta. Valide unidades e critérios antes da decisão."
    ws_exec["A2"].font = styles["subtitle_font"]

    kpi_headers = [
        "Indicador / Série",
        "Operação",
        "Último Período",
        "Último Valor",
        "Variação MoM (%)",
        "Média",
        "Meta",
        "Desvio vs Meta",
        "Status Meta",
    ]
    hdr_row = 4
    for c_idx, h in enumerate(kpi_headers, 1):
        cell = ws_exec.cell(hdr_row, c_idx, h)
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = styles["header_border"]
    ws_exec.row_dimensions[hdr_row].height = 25

    for idx, s in enumerate(series_list, 1):
        r = hdr_row + idx
        meas = s["measurements"]
        latest = meas[-1] if meas else {}
        vals = [m["value"] for m in meas if isinstance(m.get("value"), (int, float))]
        avg_val = sum(vals) / len(vals) if vals else None
        target = s.get("target")
        status = latest.get("target_status") if target is not None else "sem meta"

        row_values = [
            s["name"],
            s["operation"],
            latest.get("period", "-"),
            latest.get("value"),
            latest.get("mom_pct"),
            round(avg_val, 4) if avg_val is not None else None,
            float(target) if target is not None else None,
            latest.get("target_deviation"),
            status,
        ]
        for c_idx, val in enumerate(row_values, 1):
            cell = ws_exec.cell(r, c_idx, theme.safe_excel_value(val) if isinstance(val, str) else val)
            cell.font = styles["body_font"]
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            cell.border = styles["border"]
            if idx % 2 == 0:
                cell.fill = styles["zebra_fill"]
            if c_idx in (4, 6, 7, 8) and isinstance(val, (int, float)):
                cell.number_format = theme.FMT_NUMBER_BR
            elif c_idx == 5 and isinstance(val, (int, float)):
                cell.number_format = theme.FMT_PCT_NUM
            elif c_idx == 9:
                if status == "atingida":
                    cell.fill = styles["success_fill"]
                    cell.font = styles["success_font"]
                elif status in ("abaixo da meta", "acima da meta"):
                    cell.fill = styles["danger_fill"]
                    cell.font = styles["danger_font"]

    last_kpi_row = hdr_row + len(series_list)
    ws_exec.freeze_panes = f"A{hdr_row + 1}"
    if series_list:
        ws_exec.auto_filter.ref = f"A{hdr_row}:I{last_kpi_row}"

    # BarChart placed cleanly BELOW the KPI table (2 empty rows of breathing room => zero overlap)
    if series_list:
        bar = BarChart()
        bar.type = "col"
        bar.style = 10
        bar.title = "Último Valor por Indicador / Série"
        bar.y_axis.title = "Valor"
        bar.x_axis.title = "Indicador"
        bar.width = 20
        bar.height = 11
        bar.add_data(Reference(ws_exec, min_col=4, min_row=hdr_row, max_row=last_kpi_row), titles_from_data=True)
        bar.set_categories(Reference(ws_exec, min_col=1, min_row=hdr_row + 1, max_row=last_kpi_row))
        chart_row = last_kpi_row + 3
        ws_exec.add_chart(bar, f"A{chart_row}")

    theme.autofit_columns(ws_exec, min_width=14, max_width=40)

    # ------------------------------------------------------------------
    # Sheet 2: Séries Mensais (Detailed table + non-overlapping LineCharts)
    # ------------------------------------------------------------------
    ws_data = wb.create_sheet("Séries Mensais")
    data_headers = ["Série", "Período", "Valor", "Registros", "Variação MoM (%)", "Meta", "Status Meta"]
    ws_data.append(data_headers)
    for cell in ws_data[1]:
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = styles["header_border"]
    ws_data.row_dimensions[1].height = 24

    series_row_ranges: list[tuple[str, int, int]] = []
    cur_row = 2
    for s in series_list:
        start_row = cur_row
        for m in s["measurements"]:
            row_vals = [
                s["name"],
                m.get("period", ""),
                m.get("value"),
                m.get("rows", 0),
                m.get("mom_pct"),
                m.get("target"),
                m.get("target_status", "sem meta"),
            ]
            for c_idx, val in enumerate(row_vals, 1):
                cell = ws_data.cell(cur_row, c_idx, theme.safe_excel_value(val) if isinstance(val, str) else val)
                cell.font = styles["body_font"]
                cell.border = styles["border"]
                if cur_row % 2 == 1:
                    cell.fill = styles["zebra_fill"]
                if c_idx in (3, 6) and isinstance(val, (int, float)):
                    cell.number_format = theme.FMT_NUMBER_BR
                elif c_idx == 4 and isinstance(val, (int, float)):
                    cell.number_format = theme.FMT_INT_BR
                elif c_idx == 5 and isinstance(val, (int, float)):
                    cell.number_format = theme.FMT_PCT_NUM
            cur_row += 1
        end_row = cur_row - 1
        if end_row >= start_row:
            series_row_ranges.append((s["name"], start_row, end_row))

    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = ws_data.dimensions
    theme.autofit_columns(ws_data, min_width=13, max_width=38)

    # LineCharts stacked cleanly in column I (2 cols right of data col G) spaced 18 rows apart => zero overlap
    for chart_idx, (s_name, r_start, r_end) in enumerate(series_row_ranges[:4]):
        lc = LineChart()
        lc.title = f"Evolução Mensal — {s_name[:42]}"
        lc.style = 10
        lc.y_axis.title = "Valor"
        lc.x_axis.title = "Período"
        lc.width = 18
        lc.height = 9
        lc.add_data(Reference(ws_data, min_col=3, min_row=r_start, max_row=r_end), titles_from_data=False)
        lc.series[0].tx = None
        lc.set_categories(Reference(ws_data, min_col=2, min_row=r_start, max_row=r_end))
        lc.legend = None
        anchor_row = 2 + chart_idx * 19
        ws_data.add_chart(lc, f"I{anchor_row}")

    # ------------------------------------------------------------------
    # Sheet 3: Linhagem (Audit trail & SHA-256 hashes separated)
    # ------------------------------------------------------------------
    ws_lin = wb.create_sheet("Linhagem")
    lin_headers = ["Série / Indicador", "Arquivo", "Aba", "Coluna", "Operação", "Documento ID", "SHA-256"]
    ws_lin.append(lin_headers)
    for cell in ws_lin[1]:
        cell.fill = styles["header_fill"]
        cell.font = styles["header_font"]
        cell.border = styles["header_border"]
    ws_lin.row_dimensions[1].height = 24

    for idx_l, s in enumerate(series_list, 2):
        row_vals = [s["name"], s["filename"], s["sheet"] or "-", s["column"], s["operation"], s["document_id"] or "-", s["sha256"] or "-"]
        ws_lin.append([theme.safe_excel_value(x) for x in row_vals])
        for cell in ws_lin[idx_l]:
            cell.font = styles["body_font"]
            cell.border = styles["border"]
            if idx_l % 2 == 1:
                cell.fill = styles["zebra_fill"]

    ws_lin.freeze_panes = "A2"
    ws_lin.auto_filter.ref = ws_lin.dimensions
    theme.autofit_columns(ws_lin, min_width=14, max_width=68)

    issue_rows = _bi_issue_rows(result.get("data", result))
    if issue_rows:
        ws_exec["A3"] = (
            "Nenhuma série calculada. Consulte «Pendências dos dados»."
            if not series_list else "Confira avisos e séries não calculadas em «Pendências dos dados»."
        )
        ws_issues = wb.create_sheet("Pendências dos dados")
        ws_issues.append(["Tipo", "Arquivo", "Aba", "Coluna", "Motivo"])
        for cell in ws_issues[1]:
            cell.fill = styles["header_fill"]
            cell.font = styles["header_font"]
            cell.border = styles["header_border"]
        for row in issue_rows:
            ws_issues.append([theme.safe_excel_value(v) for v in row])
            for cell in ws_issues[ws_issues.max_row]:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.font = styles["body_font"]
        theme.autofit_columns(ws_issues, min_width=14, max_width=78)
        ws_issues.freeze_panes = "A2"
        ws_issues.auto_filter.ref = ws_issues.dimensions

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def form_doc(data: dict, *, company_name: str = "Organização", doc_code: str = "SGI-FRM-001", revision: str = "01") -> bytes:
    """Generate a tabular, printable corporate fillable form DOCX with sections, doc code/revision and signature block."""
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision=revision,
        company_name=company_name,
        classification="Formulário operacional • Revisão profissional obrigatória",
        different_first_page=False,
    )

    title = data.get("title") or "Formulário de Registro SGI"
    doc.add_heading(title, 0)
    theme.add_styled_table(
        doc,
        ["Identificação Documental", "Valor"],
        [
            ["Organização", company_name],
            ["Código / Revisão", f"{doc_code}  |  Rev. {revision}"],
            ["Data de Preenchimento", "____/____/________"],
            ["Local / Setor", ""],
        ],
        col_widths_cm=[5.2, 11.8],
    )
    doc.add_paragraph()
    theme.add_callout_box(
        doc,
        "Instruções de Preenchimento",
        "Campos marcados com (*) são obrigatórios. Confirme regras condicionais e evidências antes de encerrar o registro.",
        kind="info",
    )

    fields = data.get("fields", []) or []
    labels_by_key = {f"f_{n}": field.get("label") for n, field in enumerate(fields, 1)}
    regular_fields = [f for f in fields if f.get("type") != "signature"]
    sig_fields = [f for f in fields if f.get("type") == "signature"]

    # Group regular fields by section preserving order
    grouped: list[tuple[str, list[dict]]] = []
    sec_index: dict[str, int] = {}
    for f in regular_fields:
        sec_name = (f.get("section") or "").strip() or "Dados do Registro"
        if sec_name not in sec_index:
            sec_index[sec_name] = len(grouped)
            grouped.append((sec_name, []))
        grouped[sec_index[sec_name]][1].append(f)

    for sec_idx, (sec_name, sec_fields) in enumerate(grouped, 1):
        doc.add_heading(f"{sec_idx}. {sec_name}", 1)
        rows = []
        for f in sec_fields:
            label = f["label"] + (" *" if f.get("required") else "")
            condition = f.get("condition")
            if condition:
                controller_label = labels_by_key.get(condition.get("field"))
                if controller_label:
                    label += f"\nPreencha se a resposta para “{controller_label}” for “{condition['equals']}”."
                else:
                    label += "\nReferência da condição indisponível. Revise a regra antes de preencher."
            typ = f.get("type", "text")
            if f.get("options"):
                answer_area = "   ".join(f"☐ {opt}" for opt in f["options"])
            elif typ == "yesno":
                answer_area = "☐ Sim       ☐ Não"
            elif typ == "date":
                answer_area = "____ / ____ / ________"
            elif typ == "textarea":
                answer_area = "\n\n\n"
            elif typ == "document":
                answer_area = "Código / Ref. do Documento: _______________________"
            else:
                answer_area = ""
            rows.append([label, answer_area])
        theme.add_styled_table(doc, ["Campo / Requisito", "Preenchimento / Resposta"], rows, col_widths_cm=[6.4, 10.6])
        doc.add_paragraph()

    # Dedicated Signatures Block
    doc.add_heading("Assinaturas e Validação", 1)
    sig_rows: list[list[str]] = []
    if sig_fields:
        for sf in sig_fields:
            lbl = sf["label"] + (" *" if sf.get("required") else "")
            sig_rows.append([lbl, "", "", "____/____/____", ""])
    else:
        sig_rows.append(["Responsável pelo Preenchimento", "", "", "____/____/____", ""])
        sig_rows.append(["Revisor / Aprovador Técnico", "", "", "____/____/____", ""])

    theme.add_styled_table(
        doc,
        ["Papel / Assinatura", "Nome Completo", "Cargo / Registro", "Data", "Assinatura"],
        sig_rows,
        col_widths_cm=[3.8, 3.8, 3.2, 2.2, 4.0],
    )

    out = BytesIO()
    doc.save(out)
    return out.getvalue()



def professional_delivery_package(raw: bytes, job, company) -> bytes:
    """Reduz o ZIP comercial sem eliminar a trilha técnica do banco.

    O pacote completo ainda pode ser exportado explicitamente em modo técnico.
    Esta rotina não muda nem valida o conteúdo do trabalho: só seleciona
    entregáveis e identifica claramente os rascunhos e as lacunas.
    """
    from pathlib import PurePosixPath

    auxiliary_tools = {"perfil_dados", "pesquisa", "pesquisa_empresa", "normas_fontes"}
    redundant_names = {
        "resultados.json", "rastreabilidade.json", "relatorio-geral.docx",
        "estatisticas.xlsx", "kit-divulgacao-multicanal.docx",
        "grafo-aprendizagem.png", "distribuicao-carga-horaria.png",
        "divulgacao-curso.png", "pacote-interativo-scorm12.zip",
    }
    output = BytesIO()
    with ZipFile(BytesIO(raw), "r") as source:
        available = set(source.namelist())
        selected = []
        for entry in source.infolist():
            name = entry.filename
            if entry.is_dir() or name == "LEIA-ME.txt":
                continue
            path = PurePosixPath(name)
            if path.name in redundant_names or path.name.startswith("serie-") and path.suffix == ".xlsx":
                continue
            if path.suffix.lower() in (".json", ".mmd", ".bpmn", ".txt", ".zip"):
                continue
            if len(path.parts) >= 2 and path.parts[0].split("-", 1)[-1] in auxiliary_tools:
                continue
            if len(path.parts) >= 2 and path.name == "relatorio.docx":
                prefix = str(path.parent) + "/"
                specific = any(
                    candidate != name and candidate.startswith(prefix)
                    and candidate.lower().endswith((".docx", ".xlsx", ".pptx", ".pdf"))
                    for candidate in available
                )
                if specific:
                    continue
            selected.append(name)

        summary = Document()
        section = summary.sections[0]
        section.header.paragraphs[0].text = "PORTAL SGI  |  CONSULTORIA E CAPACITAÇÃO"
        summary.add_heading("Resumo dos materiais para revisão", 0)
        summary.add_paragraph(f"Empresa: {company.name}")
        summary.add_paragraph(f"Trabalho: #{job.id}  |  Situação: {job.status}")
        summary.add_paragraph(
            "DOCUMENTO PRELIMINAR. Os arquivos deste pacote exigem conferência "
            "técnica e aprovação da profissional responsável. "
            "Não constituem certificação, laudo nem declaração de conformidade."
        )
        summary.add_heading("Pedido de origem", level=1)
        summary.add_paragraph(str(getattr(job, "request_text", "") or "Não informado.")[:2000])
        summary.add_heading("Materiais incluídos", level=1)
        for name in selected:
            summary.add_paragraph(name, style="List Bullet")

        warnings = []
        for result in getattr(job, "results", ()) or ():
            tool = str(result.get("tool") or "Etapa")
            for value in result.get("quality_warnings") or ():
                warnings.append(f"{tool}: {str(value)[:280]}")
            for item in result.get("missing_questions") or ():
                key = item.get("key") if isinstance(item, dict) else str(item)
                warnings.append(f"{tool}: resposta pendente ({str(key)[:80]})")
            audit = result.get("pedagogical_audit") or (result.get("data") or {}).get("pedagogical_audit") or {}
            if tool == "curso" and "insuficiente" in str(audit.get("depth_status", "")).lower():
                warnings.append("Capacitação: profundidade pedagógica insuficiente. Revisar antes de utilizar.")
        if (getattr(job, "options", {}) or {}).get("goal_met") is not True:
            warnings.append("Conclusão técnica do objetivo ainda não confirmada.")
        if warnings:
            summary.add_heading("Pendências e alertas", level=1)
            for msg in list(dict.fromkeys(warnings))[:30]:
                summary.add_paragraph(msg, style="List Bullet")
        summary.add_heading("Revisão profissional", level=1)
        summary.add_paragraph("Responsável: ____________________________________")
        summary.add_paragraph("Data: ____/____/________    Decisão: [  ] corrigir  [  ] validar")
        summary.add_paragraph("Observações: _______________________________________________")
        data = BytesIO()
        summary.save(data)

        with ZipFile(output, "w", ZIP_DEFLATED) as destination:
            destination.writestr("00-RESUMO-PARA-REVISAO.docx", data.getvalue())
            destination.writestr(
                "LEIA-ME.txt",
                f"Portal SGI — Trabalho #{job.id} — {company.name}\n"
                "Materiais para revisão pela consultora. Não enviar sem conferir "
                "as fontes, cálculos, aplicabilidade e pendências.\n"
                "Para auditoria interna, use o pacote técnico separado.\n",
            )
            for name in selected:
                destination.writestr(name, source.read(name))
    return output.getvalue()


def export_desktop(db, job, company, *, professional=False):
    from .enterprise_memory import artifacts

    nodes = artifacts(db, job)
    base = export_bundle(job, company)
    out = BytesIO()
    with ZipFile(BytesIO(base)) as src, ZipFile(out, "w", ZIP_DEFLATED) as z:
        for name in src.namelist():
            z.writestr(name, src.read(name))
        if nodes:
            import json

            trace = [{'tool': result['tool'], 'artifact_id': node.id, 'revision': node.revision,
                      'stale': node.stale, 'stale_parts': [path for path, ident in result.get('evidence_parts', {}).items()
                                                         if ident in nodes and nodes[ident].stale]}
                     for result in job.results if (node := nodes.get(result.get('artifact_id'))) is not None]
            z.writestr('rastreabilidade.json', json.dumps(trace, ensure_ascii=False, indent=2))
        for i, r in enumerate(job.results, 1):
            if r.get('review_state') == 'pendente de insumo':
                continue
            prefix = f"{i:02d}-{r['tool']}"
            data = r.get("data", {})
            if r["tool"] == "auditoria" and data.get("plan_id"):
                checks = db.scalars(
                    select(AuditCheck)
                    .where(AuditCheck.company_id == company.id, AuditCheck.plan_id == data["plan_id"])
                    .order_by(AuditCheck.id)
                )
                z.writestr(
                    prefix + "/checklist-auditoria.xlsx",
                    sheet_file(
                        "Checklist",
                        ["Pergunta", "Critério", "Resultado", "Evidência", "Responsável"],
                        [[c.question, c.criterion, c.outcome, c.evidence_note, c.reviewed_by] for c in checks],
                    ),
                )
            if r["tool"] == "nrs":
                from . import sst_exports as sexp
                z.writestr(prefix + "/matriz-nrs.xlsx", sexp.nrs_matrix_xlsx(data, company_name=company.name))
            if r["tool"] == "gro_pgr":
                from . import sst_exports as sexp
                z.writestr(prefix + "/inventario-gro-pgr.xlsx", sexp.gro_pgr_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/relatorio-gro-pgr.docx", sexp.gro_pgr_docx(data, company_name=company.name, doc_code=f"SGI-PGR-{job.id:03d}"))
            if r["tool"] == "inspecao_sst":
                from . import sst_exports as sexp
                z.writestr(prefix + "/roteiro-inspecao-sst.xlsx", sexp.inspecao_sst_xlsx(data, company_name=company.name))
            if r["tool"] == "incidente_sst":
                from . import sst_exports as sexp
                z.writestr(prefix + "/investigacao-incidente-sst.docx", sexp.incidente_sst_docx(data, company_name=company.name, doc_code=f"SGI-INC-{job.id:03d}"))
            if r["tool"] == "indicadores":
                from . import data_exports as dexp, data_visuals as dvis
                rows = [[x["period"], x["value"], x["rows"], x.get("numerator"), x.get("denominator")] for x in data["measurements"]]
                z.writestr(
                    prefix + "/indicadores.xlsx",
                    sheet_file("Indicadores", ["Período", "Valor", "Registros", "Numerador", "Denominador"], rows, True),
                )
                z.writestr(prefix + "/painel-bi.xlsx", bi_dashboard_xlsx(r, company_name=company.name))
                dash_png = dvis.render_bi_dashboard_png(
                    data.get("measurements") or [],
                    title=(data.get("mapping") or {}).get("name") or "Indicador",
                    company_name=company.name,
                    unit=(data.get("mapping") or {}).get("unit", ""),
                    target=data.get("target"),
                )
                z.writestr(prefix + "/dashboard-bi.png", dash_png)
                z.writestr(
                    prefix + "/relatorio-bi.docx",
                    dexp.bi_report_docx(
                        _normalize_bi_series(r),
                        company_name=company.name,
                        dashboard_pngs=[("Evolução do Indicador", dash_png)],
                        doc_code=f"SGI-IND-{job.id:03d}",
                    ),
                )
            if r["tool"] == "bi_auto":
                from . import data_exports as dexp, data_visuals as dvis
                rows = [
                    [a["filename"], a["sheet"], a["column"], a["operation"], m["period"], m["value"], m["rows"], a["sha256"]]
                    for a in data["series"]
                    for m in a["measurements"]
                ]
                z.writestr(
                    prefix + "/estatisticas.xlsx",
                    sheet_file("Estatísticas", ["Arquivo", "Aba", "Coluna", "Operação", "Período", "Valor", "Registros", "SHA256"], rows),
                )
                for n, a in enumerate(data["series"][:16], 1):
                    z.writestr(
                        prefix + f"/serie-{n:02d}.xlsx",
                        sheet_file("Série", ["Período", "Valor", "Registros"], [[m["period"], m["value"], m["rows"]] for m in a["measurements"]], True),
                    )
                z.writestr(prefix + "/painel-bi.xlsx", bi_dashboard_xlsx(r, company_name=company.name))
                pngs = []
                for idx_s, a in enumerate(data.get("series", [])[:4], 1):
                    png = dvis.render_bi_dashboard_png(
                        a.get("measurements") or [],
                        title=f"{a.get('column', 'Série')} ({a.get('operation', '')})",
                        company_name=company.name,
                    )
                    if idx_s == 1:
                        z.writestr(prefix + "/dashboard-bi.png", png)
                    pngs.append((f"{a.get('filename', '')} — {a.get('column', '')}", png))
                issue_rows = _bi_issue_rows(data)
                if pngs or issue_rows:
                    z.writestr(
                        prefix + "/relatorio-bi.docx",
                        dexp.bi_report_docx(
                            _normalize_bi_series(r),
                            company_name=company.name,
                            dashboard_pngs=pngs,
                            doc_code=f"SGI-BI-{job.id:03d}",
                            issue_rows=issue_rows,
                        ),
                    )
            if r["tool"] == "cruzamento_dados":
                from . import data_exports as dexp, data_visuals as dvis
                dash_png = dvis.render_bi_dashboard_png(
                    data.get("measurements") or [],
                    title=f"Cruzamento ({data.get('operation', '')})",
                    company_name=company.name,
                    unit=data.get("unit", ""),
                    target=data.get("target"),
                    higher_is_better=data.get("higher_is_better", True),
                    join_mode=data.get("join_mode", "period"),
                )
                qual_png = dvis.render_data_quality_png(data.get("datasets_quality") or [], company_name=company.name)
                z.writestr(prefix + "/cruzamento-dados.xlsx", dexp.cruzamento_dados_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/dashboard-cruzamento.png", dash_png)
                z.writestr(prefix + "/qualidade-dados.png", qual_png)
                z.writestr(prefix + "/relatorio-cruzamento.docx", dexp.cruzamento_dados_docx(data, company_name=company.name, dashboard_png=dash_png, quality_png=qual_png, doc_code=f"SGI-CRZ-{job.id:03d}"))
            if r["tool"] == "consulta_documental":
                from . import data_exports as dexp
                z.writestr(prefix + "/consulta-documental.xlsx", dexp.consulta_documental_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/consulta-documental.docx", dexp.consulta_documental_docx(data, company_name=company.name, doc_code=f"SGI-DOC-{job.id:03d}"))
            if r["tool"] == "preencher_modelo":
                from . import data_exports as dexp
                for fname, raw_docx in dexp.filled_templates_entries(data):
                    z.writestr(prefix + "/" + fname, raw_docx)
            if r["tool"] == "nc_5w2h":
                z.writestr(prefix + "/plano-5w2h.xlsx", plan_5w2h_xlsx(data, company_name=company.name))
            if r["tool"] == "formulario":
                z.writestr(
                    prefix + "/formulario-preenchivel.docx",
                    form_doc(data, company_name=company.name, doc_code=f"SGI-FRM-{job.id:03d}", revision="01"),
                )
            if r["tool"] == "implantacao_sgi":
                from . import quality_exports as qexp
                z.writestr(prefix + "/cronograma-implantacao.xlsx", qexp.implementation_plan_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/plano-implantacao.docx", qexp.implementation_plan_docx(data, company_name=company.name, doc_code=f"SGI-IMP-{job.id:03d}"))
            if r["tool"] == "sipoc_bpmn":
                from . import quality_exports as qexp, quality_visuals as qvis
                flow_png = qvis.render_process_flowchart_png(data.get("sipoc") or [], data.get("relationships") or [], company_name=company.name)
                z.writestr(prefix + "/sipoc-processos.xlsx", qexp.sipoc_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/fluxograma-processos.png", flow_png)
                if data.get("mermaid"):
                    z.writestr(prefix + "/fluxograma-processos.mmd", str(data["mermaid"]).encode("utf-8"))
                if data.get("bpmn_xml"):
                    z.writestr(prefix + "/processos.bpmn", str(data["bpmn_xml"]).encode("utf-8"))
                z.writestr(prefix + "/mapa-sipoc-bpmn.docx", qexp.sipoc_bpmn_docx(data, company_name=company.name, flowchart_png=flow_png, doc_code=f"SGI-MAP-{job.id:03d}"))
            if r["tool"] == "capa_8d":
                from . import quality_exports as qexp, quality_visuals as qvis
                first_title = (data.get("cases_8d") or [{}])[0].get("finding_title", "Não conformidades analisadas")
                ishi_png = qvis.render_ishikawa_png(first_title, data.get("ishikawa_6m") or {}, company_name=company.name)
                z.writestr(prefix + "/ishikawa-6m.png", ishi_png)
                z.writestr(prefix + "/capa-eficacia.xlsx", qexp.capa_8d_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/capa-8d-ishikawa.docx", qexp.capa_8d_docx(data, company_name=company.name, ishikawa_png=ishi_png, doc_code=f"SGI-CAPA-{job.id:03d}"))
            if r["tool"] == "riscos_fmea":
                from . import quality_exports as qexp, quality_visuals as qvis
                fmea_png = qvis.render_fmea_summary_png(data.get("fmea") or [], company_name=company.name)
                z.writestr(prefix + "/fmea-prioridades.png", fmea_png)
                z.writestr(prefix + "/matriz-riscos-fmea.xlsx", qexp.fmea_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/relatorio-fmea.docx", qexp.fmea_docx(data, company_name=company.name, fmea_png=fmea_png, doc_code=f"SGI-FMEA-{job.id:03d}"))
            if r["tool"] == "curso":
                from .consultation import course_from_result
                from .course_exports import build_full_course_artifacts
                course_obj = course_from_result(company, r)
                # Escopo comercial: materiais pedagógicos sim, vídeo narrado não.
                artifacts, _report = build_full_course_artifacts(course_obj, company, include_video=False)
                for fname, raw_bytes in artifacts.items():
                    # Core 8 COURSE_BUNDLE_FORMATS are already written by job_export.export_bundle; avoid duplicate zip entries
                    if fname in (
                        "plano-de-aula.docx", "apostila.docx", "apostila.pdf", "slides.pptx",
                        "caderno-exercicios.docx", "avaliacao.docx", "gabarito.docx", "divulgacao.pdf",
                    ):
                        continue
                    z.writestr(prefix + "/" + fname, raw_bytes)
            if r["tool"] == "spc_msa":
                from . import quality_exports as qexp, quality_visuals as qvis
                spc_pngs: list[tuple[str, bytes]] = []
                for idx_s, spc in enumerate(data.get("spc") or [], 1):
                    png = qvis.render_spc_chart_png(spc, company_name=company.name)
                    z.writestr(prefix + f"/carta-spc-{idx_s:02d}.png", png)
                    spc_pngs.append((str(spc.get("label") or f"Série {idx_s}"), png))
                z.writestr(prefix + "/analise-spc-msa.xlsx", qexp.spc_msa_xlsx(data, company_name=company.name))
                z.writestr(prefix + "/relatorio-spc-msa.docx", qexp.spc_msa_docx(data, company_name=company.name, spc_pngs=spc_pngs, doc_code=f"SGI-SPC-{job.id:03d}"))
    full_package = out.getvalue()
    return professional_delivery_package(full_package, job, company) if professional else full_package
