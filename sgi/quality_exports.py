"""Corporate editable exports (DOCX, XLSX, PNG-embedded reports) for Agent 01 methodologies."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from docx import Document
from docx.shared import Cm
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import export_theme as theme


def _style_header_row(ws, row_idx: int, styles: dict[str, Any]) -> None:
    for cell in ws[row_idx]:
        cell.fill = styles['header_fill']
        cell.font = styles['header_font']
        cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        cell.border = styles['header_border']
    ws.row_dimensions[row_idx].height = 24


def _style_body_rows(ws, start_row: int, styles: dict[str, Any]) -> None:
    for r_idx in range(start_row, ws.max_row + 1):
        for cell in ws[r_idx]:
            if cell.data_type == 'f':
                cell.data_type = 's'
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if (r_idx - start_row) % 2 == 1:
                cell.fill = styles['zebra_fill']


def implementation_plan_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    """Styled PDCA implementation schedule with visual Gantt grid (weeks) and improvement actions."""
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Cronograma Gantt'

    ws['A1'] = f'CRONOGRAMA DE IMPLANTAÇÃO SGI (PDCA) — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = f"Metodologia: {data.get('methodology', 'PDCA')} | Início de referência: {data.get('start_date', '-')}"
    ws['A2'].font = styles['subtitle_font']

    total_weeks = int(data.get('total_weeks') or 20)
    base_headers = ['Fase', 'Objetivo', 'Entregáveis', 'Responsável', 'Início', 'Fim', 'Status']
    week_headers = [f'S{w:02d}' for w in range(1, total_weeks + 1)]
    headers = base_headers + week_headers

    hrow = 4
    for col_idx, h in enumerate(headers, 1):
        ws.cell(hrow, col_idx, h)
    _style_header_row(ws, hrow, styles)

    gantt_fill = PatternFill('solid', fgColor='0F4C5C')
    gantt_font = Font(name='Calibri', size=9, bold=True, color='FFFFFF')

    for idx, item in enumerate(data.get('schedule') or [], 1):
        r = hrow + idx
        w1 = int(item.get('start_week') or 1)
        w2 = int(item.get('end_week') or w1)
        vals = [
            item.get('phase', ''),
            item.get('objective', ''),
            '\n'.join(f'• {d}' for d in (item.get('deliverables') or [])),
            item.get('owner', ''),
            item.get('start_date', ''),
            item.get('end_date', ''),
            item.get('status', 'planejada'),
        ]
        for c_idx, val in enumerate(vals, 1):
            cell = ws.cell(r, c_idx, theme.safe_excel_value(val))
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if idx % 2 == 0:
                cell.fill = styles['zebra_fill']
        for w in range(1, total_weeks + 1):
            cell = ws.cell(r, len(base_headers) + w, '■' if w1 <= w <= w2 else '')
            cell.border = styles['border']
            cell.alignment = Alignment(horizontal='center', vertical='center')
            if w1 <= w <= w2:
                cell.fill = gantt_fill
                cell.font = gantt_font

    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=12, max_width=40)
    for w in range(1, total_weeks + 1):
        ws.column_dimensions[get_column_letter(len(base_headers) + w)].width = 4.6

    ws_imp = wb.create_sheet('Plano de Melhoria')
    ws_imp.append(['Prioridade', 'Ação de Melhoria / Foco de Evidência', 'Observação'])
    _style_header_row(ws_imp, 1, styles)
    for idx, act in enumerate(data.get('improvement_actions') or [], 1):
        ws_imp.append([idx, theme.safe_excel_value(act), 'Validar responsável e indicador na reunião de kick-off'])
    _style_body_rows(ws_imp, 2, styles)
    theme.autofit_columns(ws_imp, min_width=14, max_width=64)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def implementation_plan_docx(data: dict[str, Any], company_name: str = '', doc_code: str = 'SGI-IMP-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision='01',
        company_name=company_name or 'Organização',
        classification='Plano de Implantação SGI • Revisão técnica obrigatória',
        different_first_page=False,
    )
    doc.add_heading(f'Plano de Implantação e Melhoria do SGI — {company_name or "Organização"}', 0)
    theme.add_callout_box(
        doc,
        'Escopo e Limites Técnicos',
        'Cronograma estruturado em ciclos PDCA. Este documento orienta o trabalho consultivo e não declara conformidade nem certificação.',
        kind='info',
    )
    rows = [
        [
            s.get('phase', ''),
            f"S{s.get('start_week', 1):02d}–S{s.get('end_week', 1):02d}\n({s.get('start_date', '')} a {s.get('end_date', '')})",
            s.get('objective', ''),
            '; '.join(s.get('deliverables') or []),
            s.get('owner', ''),
        ]
        for s in (data.get('schedule') or [])
    ]
    theme.add_styled_table(
        doc,
        ['Fase', 'Janela', 'Objetivo', 'Entregáveis', 'Responsável'],
        rows,
        col_widths_cm=[3.2, 2.7, 3.8, 4.8, 2.5],
    )
    if data.get('improvement_actions'):
        doc.add_heading('Ações Prioritárias de Melhoria', 1)
        for act in data['improvement_actions']:
            doc.add_paragraph(str(act), style='List Bullet')
    if data.get('uncertainties'):
        doc.add_heading('Premissas e Pontos de Validação', 1)
        for u in data['uncertainties']:
            doc.add_paragraph(str(u), style='List Bullet')
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def sipoc_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Matriz SIPOC'

    ws['A1'] = f'MATRIZ SIPOC DE PROCESSOS — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = 'Fornecedores (S), Entradas (I), Processo/Atividades (P), Saídas (O), Clientes (C) e Dono do Processo.'
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = ['Processo', 'Fornecedores (S)', 'Entradas (I)', 'Atividades / Finalidade (P)', 'Saídas (O)', 'Clientes (C)', 'Dono / Responsável', 'Fontes']
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _style_header_row(ws, hrow, styles)

    for row in data.get('sipoc') or []:
        ws.append([
            theme.safe_excel_value(row.get('process', '')),
            theme.safe_excel_value('; '.join(row.get('suppliers') or [])),
            theme.safe_excel_value('; '.join(row.get('inputs') or [])),
            theme.safe_excel_value(row.get('activities', '')),
            theme.safe_excel_value('; '.join(row.get('outputs') or [])),
            theme.safe_excel_value('; '.join(row.get('customers') or [])),
            theme.safe_excel_value(row.get('owner', '')),
            theme.safe_excel_value(', '.join(str(x) for x in (row.get('source_ids') or []))),
        ])
    _style_body_rows(ws, hrow + 1, styles)
    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=14, max_width=44)

    ws_rel = wb.create_sheet('Interdependências')
    ws_rel.append(['Processo Origem', 'Processo Destino', 'Interface / Item Transferido'])
    _style_header_row(ws_rel, 1, styles)
    for rel in data.get('relationships') or []:
        ws_rel.append([
            theme.safe_excel_value(rel.get('from_process', '')),
            theme.safe_excel_value(rel.get('to_process', '')),
            theme.safe_excel_value(rel.get('item', '')),
        ])
    _style_body_rows(ws_rel, 2, styles)
    theme.autofit_columns(ws_rel, min_width=18, max_width=52)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def sipoc_bpmn_docx(data: dict[str, Any], company_name: str = '', flowchart_png: bytes | None = None, doc_code: str = 'SGI-MAP-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision='01',
        company_name=company_name or 'Organização',
        classification='Mapa de Processos SIPOC/BPMN • Rascunho para revisão',
        different_first_page=False,
    )
    doc.add_heading(f'Mapa de Processos (SIPOC e BPMN) — {company_name or "Organização"}', 0)
    if flowchart_png:
        doc.add_heading('1. Macrofluxograma de Processos', 1)
        doc.add_picture(BytesIO(flowchart_png), width=Cm(16.8))
        doc.add_paragraph('Diagrama também exportado em formatos editáveis Mermaid (.mmd) e BPMN 2.0 XML (.bpmn).')

    doc.add_heading('2. Matriz SIPOC', 1)
    rows = [
        [
            r.get('process', ''),
            '; '.join(r.get('suppliers') or []),
            '; '.join(r.get('inputs') or []),
            r.get('activities', ''),
            '; '.join(r.get('outputs') or []),
            '; '.join(r.get('customers') or []),
        ]
        for r in (data.get('sipoc') or [])
    ]
    theme.add_styled_table(
        doc,
        ['Processo', 'Fornecedores (S)', 'Entradas (I)', 'Atividades (P)', 'Saídas (O)', 'Clientes (C)'],
        rows,
        col_widths_cm=[2.6, 2.5, 2.8, 3.6, 2.8, 2.7],
    )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def capa_8d_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'CAPA 8D e Eficácia'

    ws['A1'] = f'INVESTIGAÇÃO DE CAUSAS (8D / 5 PORQUÊS / ISHIKAWA) E CAPA — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = 'Ações corretivas exigem confirmação da causa raiz e verificação formal de eficácia antes do encerramento.'
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = [
        'Caso 8D', 'Não Conformidade', 'Severidade', 'D1 Equipe', 'D3 Contenção',
        'D4 Categoria 6M', 'D5 Ação Permanente', 'D6 Responsável / Prazo',
        'D7 Prevenção', 'D8 Critério de Eficácia', 'Status Eficácia',
    ]
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _style_header_row(ws, hrow, styles)

    for c8 in data.get('cases_8d') or []:
        act = c8.get('d6_implementation_5w2h') or {}
        d4 = c8.get('d4_root_cause') or {}
        d8 = c8.get('d8_effectiveness_verification') or {}
        ws.append([
            theme.safe_excel_value(c8.get('case_id', '')),
            theme.safe_excel_value(c8.get('finding_title', '')),
            theme.safe_excel_value(c8.get('severity', '')),
            theme.safe_excel_value(c8.get('d1_team', '')),
            theme.safe_excel_value(c8.get('d3_containment', '')),
            theme.safe_excel_value(d4.get('ishikawa_category', '')),
            theme.safe_excel_value(c8.get('d5_permanent_actions', '')),
            theme.safe_excel_value(f"{act.get('who', '-')} | {act.get('when', '-')}"),
            theme.safe_excel_value(c8.get('d7_prevention', '')),
            theme.safe_excel_value(d8.get('criteria', '')),
            theme.safe_excel_value(d8.get('status', 'pendente')),
        ])
    _style_body_rows(ws, hrow + 1, styles)
    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=14, max_width=40)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def capa_8d_docx(data: dict[str, Any], company_name: str = '', ishikawa_png: bytes | None = None, doc_code: str = 'SGI-CAPA-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision='01',
        company_name=company_name or 'Organização',
        classification='Relatório CAPA / 8D / Ishikawa • Em investigação',
        different_first_page=False,
    )
    doc.add_heading(f'Relatório de Investigação 8D, 5 Porquês e Ishikawa 6M — {company_name or "Organização"}', 0)
    theme.add_callout_box(
        doc,
        'Governança de Eficácia',
        'Hipóteses de causa raiz e ações corretivas devem ser validadas pela equipe multidisciplinar. A eficácia só pode ser encerrada após verificação objetiva.',
        kind='warning',
    )
    if ishikawa_png:
        doc.add_heading('Diagrama de Ishikawa (6M) Consolidado', 1)
        doc.add_picture(BytesIO(ishikawa_png), width=Cm(16.8))

    for c8 in data.get('cases_8d') or []:
        doc.add_heading(f"{c8.get('case_id', '8D')} — {c8.get('finding_title', '')}", 1)
        d4 = c8.get('d4_root_cause') or {}
        d8 = c8.get('d8_effectiveness_verification') or {}
        act = c8.get('d6_implementation_5w2h') or {}
        theme.add_styled_table(
            doc,
            ['Disciplina', 'Registro'],
            [
                ['D1 — Equipe', c8.get('d1_team', '')],
                ['D2 — Descrição do Problema', c8.get('d2_problem', '')],
                ['D3 — Contenção Imediata', c8.get('d3_containment', '')],
                ['D4 — Categoria 6M (candidata)', d4.get('ishikawa_category', '')],
                ['D5 — Ação Corretiva Permanente', c8.get('d5_permanent_actions', '')],
                ['D6 — Implantação (5W2H)', f"Quem: {act.get('who', '-')} | Quando: {act.get('when', '-')} | Como: {act.get('how', '-')}"],
                ['D7 — Prevenção de Recorrência', c8.get('d7_prevention', '')],
                ['D8 — Verificação de Eficácia', f"Status: {d8.get('status', 'pendente')} | Critério: {d8.get('criteria', '')}"],
            ],
            col_widths_cm=[4.8, 12.2],
        )
        whys = d4.get('five_whys') or []
        if whys:
            doc.add_heading('Análise dos 5 Porquês', 2)
            theme.add_styled_table(
                doc,
                ['Nível', 'Pergunta', 'Hipótese / Evidência'],
                [[f"Por quê {w.get('level')}", w.get('question', ''), w.get('answer', '')] for w in whys],
                col_widths_cm=[2.2, 6.3, 8.5],
            )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def fmea_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Matriz FMEA (AIAG-VDA)'

    ws['A1'] = f'GESTÃO DE RISCOS E FMEA (AIAG-VDA) — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    s = data.get('summary') or {}
    ws['A2'] = f"Itens: {s.get('total_items', 0)} | AP Alta: {s.get('ap_alta', 0)} | AP Média: {s.get('ap_media', 0)} | AP Baixa: {s.get('ap_baixa', 0)} | NPR máx.: {s.get('max_rpn', 0)}"
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = ['Processo / Etapa', 'Modo de Falha / Risco', 'Efeito', 'Causa Potencial', 'Controles Atuais', 'S', 'O', 'D', 'NPR', 'AP (AIAG-VDA)', 'Ação Recomendada', 'Origem Notas']
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _style_header_row(ws, hrow, styles)

    fill_alta = PatternFill('solid', fgColor='FEE2E2')
    font_alta = Font(name='Calibri', size=10, bold=True, color='B91C1C')
    fill_media = PatternFill('solid', fgColor='FEF3C7')
    font_media = Font(name='Calibri', size=10, bold=True, color='B45309')
    fill_baixa = PatternFill('solid', fgColor='DCFCE7')
    font_baixa = Font(name='Calibri', size=10, bold=True, color='15803D')

    for idx, row in enumerate(data.get('fmea') or [], 1):
        r = hrow + idx
        vals = [
            row.get('process_step', ''),
            row.get('failure_mode', ''),
            row.get('effect', ''),
            row.get('cause', ''),
            row.get('current_controls', ''),
            row.get('severity', 0),
            row.get('occurrence', 0),
            row.get('detection', 0),
            row.get('rpn', 0),
            row.get('action_priority', 'Média'),
            row.get('recommended_action', ''),
            'Fonte documental' if row.get('scored_from_source') else 'Triagem inicial (calibrar)',
        ]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c, theme.safe_excel_value(v))
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if c == 10:
                if v == 'Alta':
                    cell.fill, cell.font = fill_alta, font_alta
                elif v == 'Média':
                    cell.fill, cell.font = fill_media, font_media
                else:
                    cell.fill, cell.font = fill_baixa, font_baixa

    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=10, max_width=40)

    ws_opp = wb.create_sheet('Oportunidades (ISO 6.1)')
    ws_opp.append(['Processo', 'Oportunidade de Melhoria', 'Benefício Esperado'])
    _style_header_row(ws_opp, 1, styles)
    for opp in data.get('opportunities') or []:
        ws_opp.append([
            theme.safe_excel_value(opp.get('process', '')),
            theme.safe_excel_value(opp.get('opportunity', '')),
            theme.safe_excel_value(opp.get('expected_benefit', '')),
        ])
    _style_body_rows(ws_opp, 2, styles)
    theme.autofit_columns(ws_opp, min_width=16, max_width=52)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def fmea_docx(data: dict[str, Any], company_name: str = '', fmea_png: bytes | None = None, doc_code: str = 'SGI-FMEA-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision='01',
        company_name=company_name or 'Organização',
        classification='Análise de Riscos e FMEA • AIAG-VDA',
        different_first_page=False,
    )
    doc.add_heading(f'Gestão de Riscos, Oportunidades e FMEA — {company_name or "Organização"}', 0)
    if fmea_png:
        doc.add_picture(BytesIO(fmea_png), width=Cm(16.8))
    rows = [
        [
            r.get('process_step', ''),
            r.get('failure_mode', ''),
            f"S={r.get('severity')} O={r.get('occurrence')} D={r.get('detection')}\nNPR={r.get('rpn')}",
            r.get('action_priority', ''),
            r.get('recommended_action', ''),
        ]
        for r in (data.get('fmea') or [])
    ]
    theme.add_styled_table(
        doc,
        ['Processo', 'Modo de Falha', 'S/O/D e NPR', 'AP', 'Ação Recomendada'],
        rows,
        col_widths_cm=[3.0, 4.2, 2.8, 1.8, 5.2],
    )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def spc_msa_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Resumo SPC'

    ws['A1'] = f'CONTROLE ESTATÍSTICO DE PROCESSO (SPC) E MSA — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = 'Constantes AIAG / ISO 7870-2 (SPC) e AIAG 4ª edição Média e Amplitude (MSA Gauge R&R).'
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    spc_headers = ['Série', 'Carta', 'n', 'Subgrupo', 'Média', 'σ(within)', 'σ(overall)', 'LIC', 'LC', 'LSC', 'Cp', 'Cpk', 'Pp', 'Ppk', 'Estável?', 'Interpretação']
    for c, h in enumerate(spc_headers, 1):
        ws.cell(hrow, c, h)
    _style_header_row(ws, hrow, styles)

    for spc in data.get('spc') or []:
        cap = spc.get('capability') or {}
        ws.append([
            theme.safe_excel_value(spc.get('label', '')),
            spc.get('chart_type', ''),
            spc.get('sample_count', 0),
            spc.get('subgroup_size', 1),
            spc.get('mean', 0),
            spc.get('sigma_within', 0),
            spc.get('sigma_overall', 0),
            spc.get('lcl_x', 0),
            spc.get('cl_x', 0),
            spc.get('ucl_x', 0),
            cap.get('cp') if cap.get('cp') is not None else '-',
            cap.get('cpk') if cap.get('cpk') is not None else '-',
            cap.get('pp') if cap.get('pp') is not None else '-',
            cap.get('ppk') if cap.get('ppk') is not None else '-',
            'Sim' if spc.get('stable') else 'Não',
            theme.safe_excel_value(spc.get('interpretation', '')),
        ])
    _style_body_rows(ws, hrow + 1, styles)
    theme.autofit_columns(ws, min_width=10, max_width=44)

    ws_msa = wb.create_sheet('MSA Gauge R&R')
    ws_msa.append([
        'Estudo', 'Operadores', 'Peças', 'Repetições', 'R̄̄', 'UCL_R', 'EV', 'AV', 'GRR', 'PV', 'TV',
        '%EV', '%AV', '%GRR', '%PV', '%Tolerância', 'ndc', 'Decisão AIAG',
    ])
    _style_header_row(ws_msa, 1, styles)
    for msa in data.get('msa') or []:
        ws_msa.append([
            theme.safe_excel_value(msa.get('label', '')),
            msa.get('appraisers', 0),
            msa.get('parts', 0),
            msa.get('trials', 0),
            msa.get('r_double_bar', 0),
            msa.get('ucl_r', 0),
            msa.get('ev', 0),
            msa.get('av', 0),
            msa.get('grr', 0),
            msa.get('pv', 0),
            msa.get('tv', 0),
            msa.get('pct_ev', 0),
            msa.get('pct_av', 0),
            msa.get('pct_grr', 0),
            msa.get('pct_pv', 0),
            msa.get('pct_tolerance') if msa.get('pct_tolerance') is not None else '-',
            msa.get('ndc', 0),
            theme.safe_excel_value(msa.get('status', '')),
        ])
    _style_body_rows(ws_msa, 2, styles)
    theme.autofit_columns(ws_msa, min_width=10, max_width=44)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def spc_msa_docx(data: dict[str, Any], company_name: str = '', spc_pngs: list[tuple[str, bytes]] | None = None, doc_code: str = 'SGI-SPC-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc,
        doc_code=doc_code,
        revision='01',
        company_name=company_name or 'Organização',
        classification='Relatório Estatístico SPC e MSA • AIAG',
        different_first_page=False,
    )
    doc.add_heading(f'Análise Estatística SPC e MSA (Gauge R&R) — {company_name or "Organização"}', 0)

    if data.get('spc'):
        doc.add_heading('1. Controle Estatístico de Processo (SPC)', 1)
        rows = []
        for spc in data['spc']:
            cap = spc.get('capability') or {}
            rows.append([
                spc.get('label', ''),
                spc.get('chart_type', ''),
                f"LC={spc.get('cl_x')} | LIC={spc.get('lcl_x')} | LSC={spc.get('ucl_x')}",
                f"Cp={cap.get('cp') or '-'} | Cpk={cap.get('cpk') or '-'}",
                'Estável' if spc.get('stable') else 'Causa especial',
            ])
        theme.add_styled_table(
            doc,
            ['Série', 'Carta', 'Limites de Controle', 'Capabilidade', 'Situação'],
            rows,
            col_widths_cm=[4.2, 2.0, 4.6, 3.2, 3.0],
        )
        for title, png in (spc_pngs or []):
            doc.add_heading(title, 2)
            doc.add_picture(BytesIO(png), width=Cm(16.8))

    if data.get('msa'):
        doc.add_heading('2. Análise do Sistema de Medição (MSA — Gauge R&R)', 1)
        rows = [
            [
                m.get('label', ''),
                f"Op={m.get('appraisers')} · Peças={m.get('parts')} · Rep={m.get('trials')}",
                f"EV={m.get('ev')} ({m.get('pct_ev')}%) | AV={m.get('av')} ({m.get('pct_av')}%)",
                f"GRR={m.get('grr')} ({m.get('pct_grr')}%) | %Tol={m.get('pct_tolerance') or '-'} | ndc={m.get('ndc')}",
                m.get('status', ''),
            ]
            for m in data['msa']
        ]
        theme.add_styled_table(
            doc,
            ['Estudo', 'Desenho', 'Repetibilidade / Reprod.', 'GRR / ndc', 'Decisão AIAG'],
            rows,
            col_widths_cm=[3.2, 2.6, 3.8, 3.8, 3.6],
        )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
