"""Corporate editable exports (XLSX/DOCX) for Agent 02 (SST / NRs / GRO-PGR / Inspections / Incidents)."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from . import export_theme as theme


def _hdr(ws, row_idx: int, styles: dict[str, Any]) -> None:
    for cell in ws[row_idx]:
        cell.fill = styles['header_fill']
        cell.font = styles['header_font']
        cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        cell.border = styles['header_border']
    ws.row_dimensions[row_idx].height = 24


def _body(ws, start_row: int, styles: dict[str, Any]) -> None:
    for r_idx in range(start_row, ws.max_row + 1):
        for cell in ws[r_idx]:
            if cell.data_type == 'f':
                cell.data_type = 's'
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if (r_idx - start_row) % 2 == 1:
                cell.fill = styles['zebra_fill']


def nrs_matrix_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    """Multi-sheet corporate workbook for NR investigation, enquadramento, evidence, training and alerts."""
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Matriz NRs'

    enq = data.get('enquadramento') or {}
    ws['A1'] = f'MATRIZ DE INVESTIGAÇÃO NORMATIVA (SST / NRs) — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = (
        f"Estabelecimento: {enq.get('establishment', company_name or '-')} | "
        f"Grau de Risco: {enq.get('risk_grade') or 'A confirmar'} | "
        f"Efetivo: {enq.get('headcount') or 'A informar'} | "
        f"Rule Pack: {(data.get('rule_pack') or {}).get('pack_id', 'br-nrs-mte')}@{(data.get('rule_pack') or {}).get('version', '-')}"
    )
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = [
        'NR', 'Tema', 'Estado Epistêmico', 'Prioridade', 'Declarado', 'Vigência',
        'Motivos / Condições Observadas', 'Exceções', 'Documentos Candidatos',
        'Versão Oficial / Portaria', 'Fonte', 'Decisão Profissional',
    ]
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _hdr(ws, hrow, styles)

    fill_contra = PatternFill('solid', fgColor='FEE2E2')
    font_contra = Font(name='Calibri', size=10, bold=True, color='B91C1C')
    fill_exc = PatternFill('solid', fgColor='FEF3C7')
    font_exc = Font(name='Calibri', size=10, bold=True, color='B45309')
    fill_conf = PatternFill('solid', fgColor='DCFCE7')
    font_conf = Font(name='Calibri', size=10, bold=True, color='15803D')

    for idx, row in enumerate(data.get('rows') or [], 1):
        r = hrow + idx
        state = row.get('epistemic_state') or row.get('state') or ''
        vals = [
            row.get('code', ''),
            row.get('title', ''),
            state,
            row.get('priority', ''),
            row.get('declared', ''),
            row.get('vigencia_status', 'vigente'),
            '; '.join(row.get('reasons') or []),
            '; '.join(row.get('exceptions') or []),
            '; '.join(row.get('documents_to_investigate') or []),
            row.get('official_version') or row.get('latest_portaria') or '-',
            row.get('source', ''),
            row.get('professional_decision', 'pendente'),
        ]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c, theme.safe_excel_value(v))
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if c == 3:
                if 'contradição' in state:
                    cell.fill, cell.font = fill_contra, font_contra
                elif 'exceção' in state:
                    cell.fill, cell.font = fill_exc, font_exc
                elif 'confirmada' in state or 'pertinente' in state:
                    cell.fill, cell.font = fill_conf, font_conf

    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=12, max_width=44)
    ws.print_title_rows = f'1:{hrow}'
    ws.print_options.horizontalCentered = True
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    # Sheet 2: Enquadramento (SESMT, CIPA, PGR, PCMSO)
    ws_enq = wb.create_sheet('Enquadramento SST')
    ws_enq.append(['Item de Enquadramento', 'Resultado Preliminar / Regra Aplicada'])
    _hdr(ws_enq, 1, styles)
    enq_rows = [
        ['Estabelecimento / Unidade', enq.get('establishment', '-')],
        ['CNPJ / Identificador', enq.get('identifier', '-')],
        ['CNAEs Considerados', '; '.join(enq.get('cnaes') or []) or 'Não informado'],
        ['Grau de Risco (NR-04 Anexo I)', str(enq.get('risk_grade') or 'Não determinado')],
        ['Efetivo do Estabelecimento', str(enq.get('headcount') or 'Não informado')],
        ['Porte', str(enq.get('porte') or 'Não informado')],
        ['SESMT (NR-04 Anexo II)', (enq.get('sesmt') or {}).get('summary', '-')],
        ['CIPA (NR-05 Quadro I)', (enq.get('cipa') or {}).get('summary', '-')],
        ['Dispensa PGR (NR-01)', enq.get('pgr_exemption') or 'Não enquadrado em dispensa automática; elaborar/manter PGR.'],
        ['Dispensa PCMSO (NR-07)', enq.get('pcmso_exemption') or 'Não enquadrado em dispensa automática; manter PCMSO.'],
    ]
    for er in enq_rows:
        ws_enq.append([theme.safe_excel_value(x) for x in er])
    _body(ws_enq, 2, styles)
    theme.autofit_columns(ws_enq, min_width=24, max_width=76)

    # Sheet 3: Capacitações & Plano Preliminar de Adequação
    ws_plan = wb.create_sheet('Adequação e Capacitação')
    ws_plan.append(['Tipo', 'NR', 'Prioridade / Periodicidade', 'Ação / Treinamento', 'Público / Responsável'])
    _hdr(ws_plan, 1, styles)
    for act in (data.get('preliminary_adequacy_plan') or []):
        ws_plan.append([
            'Plano de Adequação',
            act.get('nr_code', ''),
            f"{act.get('priority', '')} ({act.get('deadline_days', 30)} dias)",
            theme.safe_excel_value(act.get('action', '')),
            theme.safe_excel_value(act.get('owner', '')),
        ])
    for tr in (data.get('training_needs') or []):
        ws_plan.append([
            'Capacitação SST',
            tr.get('nr_code', ''),
            f"Reciclagem: {tr.get('periodicity_months', 24)} meses",
            theme.safe_excel_value(tr.get('training', '')),
            theme.safe_excel_value(tr.get('audience', '')),
        ])
    _body(ws_plan, 2, styles)
    theme.autofit_columns(ws_plan, min_width=16, max_width=56)

    # Sheet 4: Alertas de Revogação e Impacto Normativo
    ws_rev = wb.create_sheet('Revogações e Impacto')
    ws_rev.append(['Tipo de Alerta', 'Referência', 'Documento / Escopo', 'Detalhes / Ação Recomendada'])
    _hdr(ws_rev, 1, styles)
    for ra in (data.get('revoked_alerts') or []):
        ws_rev.append([
            ra.get('kind', ''),
            ra.get('code', ''),
            theme.safe_excel_value(ra.get('document_title', '')),
            theme.safe_excel_value(ra.get('guidance', '')),
        ])
    for imp in (data.get('normative_impact') or []):
        ws_rev.append([
            'Impacto Normativo',
            imp.get('code', ''),
            f"{imp.get('previous_version', '')} -> {imp.get('current_version', '')}",
            theme.safe_excel_value('; '.join(imp.get('changes') or []) + ' | ' + imp.get('recommended_action', '')),
        ])
    if not (data.get('revoked_alerts') or data.get('normative_impact')):
        ws_rev.append([
            'Análise preliminar', '-', '-',
            'Nenhum alerta de revogação/impacto foi identificado no contexto fornecido; confirme fontes e vigências antes de aprovar.',
        ])
    _body(ws_rev, 2, styles)
    theme.autofit_columns(ws_rev, min_width=18, max_width=64)

    # Keep all workbook tabs printable as coherent tables. Without a shared
    # fit-to-width policy, Calc/Excel may split the two-column establishment
    # summary and the wide action/impact tabs horizontally across pages.
    for sheet in wb.worksheets:
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.page_margins.left = 0.25
        sheet.page_margins.right = 0.25
        sheet.page_margins.top = 0.35
        sheet.page_margins.bottom = 0.35
        sheet.print_options.horizontalCentered = True
        sheet.print_title_rows = f'1:{hrow}' if sheet is ws else '1:1'

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def gro_pgr_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Inventário GRO-PGR'

    s = data.get('summary') or {}
    risks = data.get('risk_inventory') or []
    unclassified = sum(
        1 for risk in risks
        if risk.get('probability') is None or risk.get('severity') is None or risk.get('risk_score') is None
    )
    if unclassified:
        summary = f"Total de itens: {len(risks)} | Classificados: {len(risks) - unclassified} | Não classificados: {unclassified} (validação de campo pendente)"
    elif risks:
        summary = f"Total de itens: {len(risks)} | Crítico: {s.get('critico', 0)} | Alto: {s.get('alto', 0)} | Moderado: {s.get('moderado', 0)}"
    else:
        summary = 'Nenhum item de risco foi identificado neste escopo.'
    ws['A1'] = f'INVENTÁRIO PRELIMINAR DE RISCOS OCUPACIONAIS (GRO/PGR — NR-01) — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = f"Estabelecimento: {data.get('establishment', '-')} | {summary}"
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = [
        'ID', 'NR', 'Estado Epistêmico', 'Grupo de Risco', 'Perigo / Fonte Geradora',
        'P', 'S', 'Nível', 'Eliminação / Substituição', 'Controles de Engenharia',
        'Controles Administrativos', 'EPIs (NR-06)', 'Lacunas Documentais',
    ]
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _hdr(ws, hrow, styles)

    fill_crit = PatternFill('solid', fgColor='FEE2E2')
    font_crit = Font(name='Calibri', size=10, bold=True, color='B91C1C')
    fill_alto = PatternFill('solid', fgColor='FEF3C7')
    font_alto = Font(name='Calibri', size=10, bold=True, color='B45309')

    for idx, item in enumerate(data.get('risk_inventory') or [], 1):
        r = hrow + idx
        ctrl = item.get('controls_hierarchy') or {}
        vals = [
            item.get('risk_id', ''),
            item.get('nr_code', ''),
            item.get('epistemic_state', ''),
            item.get('hazard_group', ''),
            item.get('hazard_and_source', ''),
            item.get('probability', 0),
            item.get('severity', 0),
            item.get('risk_level', ''),
            ctrl.get('eliminacao_substituicao', ''),
            ctrl.get('engenharia', ''),
            ctrl.get('administrativo', ''),
            ctrl.get('epi', ''),
            '; '.join(item.get('missing_documents') or []),
        ]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(r, c, theme.safe_excel_value(v))
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if c == 8:
                if v == 'Crítico':
                    cell.fill, cell.font = fill_crit, font_crit
                elif v == 'Alto':
                    cell.fill, cell.font = fill_alto, font_alto

    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=10, max_width=40)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def gro_pgr_docx(data: dict[str, Any], company_name: str = '', doc_code: str = 'SGI-PGR-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc, doc_code=doc_code, revision='01', company_name=company_name or 'Organização',
        classification='Apoio ao GRO/PGR (NR-01) • Requer validação de profissional habilitado',
        different_first_page=False,
    )
    doc.add_heading(f'Inventário Preliminar de Riscos (GRO/PGR) — {data.get("establishment") or company_name}', 0)
    risks = data.get('risk_inventory') or []
    unclassified = sum(
        1 for risk in risks
        if risk.get('probability') is None or risk.get('severity') is None or risk.get('risk_score') is None
    )
    theme.add_callout_box(
        doc, 'Responsabilidade Técnica',
        'Os perigos listados são hipóteses de investigação sustentadas pelas fontes indicadas; CNAE e menções documentais não comprovam exposição real no estabelecimento. '
        f'Não classificados: {unclassified}. Confirme exposição, frequência, controles existentes e dano possível em campo. '
        'A aprovação formal do PGR (NR-01) requer levantamento de campo e assinatura de profissional habilitado.',
        kind='warning',
    )
    rows = [
        [
            r.get('risk_id', ''),
            r.get('nr_code', ''),
            r.get('hazard_group', ''),
            r.get('hazard_and_source', ''),
            (
                f"P={r.get('probability')} x S={r.get('severity')} ({r.get('risk_level')})"
                if r.get('probability') is not None and r.get('severity') is not None
                and r.get('risk_score') is not None
                else 'Não classificado'
            ),
            (r.get('controls_hierarchy') or {}).get('engenharia', ''),
        ]
        for r in risks
    ]
    if rows:
        theme.add_styled_table(
            doc, ['ID', 'NR', 'Grupo', 'Perigo / Fonte', 'Risco', 'Controle Prioritário'],
            rows, col_widths_cm=[1.6, 1.6, 2.8, 4.0, 2.4, 4.6],
        )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def inspecao_sst_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Roteiro Inspeção SST'
    ws['A1'] = f'ROTEIRO E CHECKLIST DE INSPEÇÃO SST — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = f"Estabelecimento: {data.get('establishment', '-')} | Total de itens: {data.get('total_items', 0)}"
    ws['A2'].font = styles['subtitle_font']
    hrow = 4
    headers = ['Item', 'NR', 'Estado Epistêmico', 'Verificação em Campo', 'Método', 'Evidência Esperada', 'Resultado', 'Responsável']
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _hdr(ws, hrow, styles)
    for it in (data.get('checklist') or []):
        ws.append([
            it.get('item_id', ''), it.get('nr_code', ''), it.get('epistemic_state', ''),
            theme.safe_excel_value(it.get('question', '')),
            theme.safe_excel_value(it.get('verification_method', '')),
            theme.safe_excel_value(it.get('evidence_required', '')),
            it.get('result', 'não verificado'),
            it.get('reviewer', ''),
        ])
    _body(ws, hrow + 1, styles)
    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=12, max_width=46)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def incidente_sst_docx(data: dict[str, Any], company_name: str = '', doc_code: str = 'SGI-INC-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc, doc_code=doc_code, revision='01', company_name=company_name or 'Organização',
        classification='Investigação Preliminar de Incidentes SST • CIPA/SESMT',
        different_first_page=False,
    )
    doc.add_heading(f'Relatório de Investigação de Incidentes SST — {company_name or "Organização"}', 0)
    for inv in (data.get('investigations') or []):
        doc.add_heading(f"{inv.get('incident_id', 'INC')} — {inv.get('title', '')}", 1)
        theme.add_styled_table(
            doc, ['Campo', 'Registro'],
            [
                ['Descrição da Ocorrência', inv.get('description', '')],
                ['Contenção Imediata', inv.get('immediate_containment', '')],
                ['Fatores Imediatos (confirmar)', '; '.join(inv.get('immediate_factors') or [])],
                ['Fatores Sistêmicos (confirmar)', '; '.join(inv.get('systemic_factors') or [])],
                ['Medidas de Controle', '; '.join(inv.get('corrective_controls') or [])],
                ['Governança Legal (CAT/eSocial)', inv.get('legal_governance_note', '')],
                ['Verificação de Eficácia', inv.get('efficacy_status', 'pendente')],
            ],
            col_widths_cm=[4.8, 12.2],
        )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
