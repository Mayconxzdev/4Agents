"""Corporate editable exports (XLSX/DOCX with embedded dashboards) for Agent 03."""
from __future__ import annotations

import base64
from io import BytesIO
from typing import Any

from docx import Document
from docx.shared import Cm
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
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


def bi_report_docx(
    series_list: list[dict[str, Any]],
    *,
    company_name: str = '',
    dashboard_pngs: list[tuple[str, bytes]] | None = None,
    doc_code: str = 'SGI-BI-001',
    issue_rows: list[tuple[str, str, str, str, str]] | None = None,
) -> bytes:
    """Generate editable Word BI report embedding KPI tables and PNG trend charts."""
    doc = Document()
    theme.configure_docx(
        doc, doc_code=doc_code, revision='01', company_name=company_name or 'Organização',
        classification='Relatório de Indicadores (BI) • Rastreável por célula',
        different_first_page=False,
    )
    doc.add_heading(f'Painel de Indicadores e Tendências — {company_name or "Organização"}', 0)
    rows = []
    for s in series_list:
        meas = s.get('measurements') or []
        last = meas[-1] if meas else {}
        rows.append([
            s.get('name', s.get('column', 'Indicador')),
            s.get('filename', '-'),
            str(last.get('period', '-')),
            str(last.get('value', '-')),
            f"{last['mom_pct']:+.2f}%" if last.get('mom_pct') is not None else '-',
            str(last.get('target_status', '-')),
        ])
    if rows:
        theme.add_styled_table(
            doc, ['Indicador / Série', 'Fonte', 'Último Período', 'Valor', 'MoM (%)', 'Meta'],
            rows, col_widths_cm=[4.2, 3.6, 2.4, 2.2, 2.2, 2.4],
        )
    if issue_rows:
        doc.add_heading('Pendências dos dados', 1)
        if not rows:
            doc.add_paragraph('Nenhuma série foi calculada. Revise as fontes indicadas antes de usar o relatório.')
        theme.add_styled_table(
            doc, ['Tipo', 'Arquivo', 'Aba', 'Coluna', 'Motivo'], [list(row) for row in issue_rows],
            col_widths_cm=[2.1, 3.2, 1.8, 2.4, 7.3],
        )
    for title, png in (dashboard_pngs or []):
        doc.add_heading(title, 1)
        doc.add_picture(BytesIO(png), width=Cm(16.8))
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def cruzamento_dados_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    """Multi-sheet workbook for cross-source calculations, cardinality, quality audit and cell lineage."""
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Série Calculada'

    sa = data.get('source_a') or {}
    sb = data.get('source_b') or {}
    ws['A1'] = f'CRUZAMENTO MULTI-FONTE DE DADOS — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    trend_label = (
        'não aplicável (comparação por categoria)'
        if data.get('join_mode') == 'key'
        else data.get('trend') or 'não calculável'
    )
    ws['A2'] = (
        f"Fonte A: {sa.get('filename')} ({sa.get('key_col')} / {sa.get('value_col')}) × "
        f"Fonte B: {sb.get('filename')} ({sb.get('key_col')} / {sb.get('value_col')}) | "
        f"Op: {data.get('operation')} | Cardinalidade: {data.get('cardinality')} | Tendência: {trend_label}"
    )
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    headers = ['Chave / Período', f"Resultado ({data.get('unit', '')})", 'Numerador (A)', 'Denominador (B)', 'Registros', 'Variação MoM (%)', 'Meta', 'Status Meta']
    for c, h in enumerate(headers, 1):
        ws.cell(hrow, c, h)
    _hdr(ws, hrow, styles)

    for m in (data.get('measurements') or []):
        ws.append([
            m.get('key') or m.get('period'),
            m.get('value'),
            float(m['numerator']) if m.get('numerator') is not None else '',
            float(m['denominator']) if m.get('denominator') is not None else '',
            m.get('rows', 0),
            m.get('mom_pct') if m.get('mom_pct') is not None else '',
            m.get('target') if m.get('target') is not None else '',
            m.get('target_status', '-'),
        ])
    _body(ws, hrow + 1, styles)
    ws.freeze_panes = f'A{hrow + 1}'
    theme.autofit_columns(ws, min_width=13, max_width=40)

    if len(data.get('measurements') or []) >= 2:
        ch = LineChart()
        ch.title = 'Evolução do Indicador Cruzado'
        ch.style = 10
        ch.width = 16
        ch.height = 9
        ch.add_data(Reference(ws, min_col=2, min_row=hrow, max_row=ws.max_row), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=hrow + 1, max_row=ws.max_row))
        ws.add_chart(ch, 'J4')

    # Sheet 2: Relacionamentos Candidatos e Cardinalidade
    ws_rel = wb.create_sheet('Relacionamentos')
    ws_rel.append(['Fonte A', 'Coluna Chave A', 'Fonte B', 'Coluna Chave B', 'Modo', 'Cardinalidade', 'Chaves Comuns', 'Overlap (%)'])
    _hdr(ws_rel, 1, styles)
    for rel in (data.get('relationships') or []):
        ws_rel.append([
            theme.safe_excel_value(rel.get('dataset_a', '')),
            theme.safe_excel_value(rel.get('key_col_a', '')),
            theme.safe_excel_value(rel.get('dataset_b', '')),
            theme.safe_excel_value(rel.get('key_col_b', '')),
            rel.get('join_mode', ''),
            rel.get('cardinality', ''),
            rel.get('matched_keys', 0),
            rel.get('overlap_pct', 0),
        ])
    _body(ws_rel, 2, styles)
    theme.autofit_columns(ws_rel, min_width=14, max_width=44)

    # Sheet 3: Qualidade e Inconsistências
    ws_q = wb.create_sheet('Qualidade das Fontes')
    ws_q.append(['Arquivo', 'Aba', 'Linha Cabeçalho', 'Linhas Dados', 'Faltantes', 'Linhas Duplicadas', 'Conflitos de Unidade', 'Registros Contraditórios'])
    _hdr(ws_q, 1, styles)
    for ds in (data.get('datasets_quality') or []):
        qi = ds.get('quality_issues') or {}
        ws_q.append([
            theme.safe_excel_value(ds.get('filename', '')),
            theme.safe_excel_value(ds.get('sheet') or 'principal'),
            ds.get('header_row', 1),
            ds.get('rows_count', 0),
            qi.get('missing_count', 0),
            len(qi.get('duplicate_rows') or []),
            '; '.join(u.get('message', '') for u in (qi.get('unit_conflicts') or [])),
            '; '.join(f"{c.get('key_value')} ({','.join(c.get('cells') or [])})" for c in (qi.get('contradictory_records') or [])),
        ])
    _body(ws_q, 2, styles)
    theme.autofit_columns(ws_q, min_width=14, max_width=52)

    # Sheet 4: Linhagem Celular (Linha, Coluna e Célula Física)
    ws_lin = wb.create_sheet('Linhagem Celular')
    ws_lin.append(['Chave', 'Valor A', 'Células Origem A', 'Linhas A', 'Valor B', 'Células Origem B', 'Linhas B', 'Resultado'])
    _hdr(ws_lin, 1, styles)
    for lr in (data.get('lineage') or []):
        ws_lin.append([
            theme.safe_excel_value(lr.get('key', '')),
            lr.get('value_a', ''),
            ', '.join(lr.get('source_a_cells') or []),
            ', '.join(str(x) for x in (lr.get('source_a_rows') or [])),
            lr.get('value_b', ''),
            ', '.join(lr.get('source_b_cells') or []),
            ', '.join(str(x) for x in (lr.get('source_b_rows') or [])),
            lr.get('result', ''),
        ])
    _body(ws_lin, 2, styles)
    theme.autofit_columns(ws_lin, min_width=14, max_width=46)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def cruzamento_dados_docx(
    data: dict[str, Any],
    company_name: str = '',
    dashboard_png: bytes | None = None,
    quality_png: bytes | None = None,
    doc_code: str = 'SGI-CRZ-001',
) -> bytes:
    doc = Document()
    theme.configure_docx(
        doc, doc_code=doc_code, revision='01', company_name=company_name or 'Organização',
        classification='Análise Cruzada de Dados e Qualidade ETL • Linhagem Celular',
        different_first_page=False,
    )
    doc.add_heading(f'Relatório de Cruzamento de Dados e BI — {company_name or "Organização"}', 0)
    sa = data.get('source_a') or {}
    sb = data.get('source_b') or {}
    trend_label = (
        'não aplicável (comparação por categoria)'
        if data.get('join_mode') == 'key'
        else data.get('trend') or 'não calculável'
    )
    theme.add_callout_box(
        doc,
        'Configuração do Cruzamento Verificado',
        f"Fonte A: {sa.get('filename')} (cabeçalho linha {sa.get('header_row', 1)}, chave '{sa.get('key_col')}', valor '{sa.get('value_col')}')\n"
        f"Fonte B: {sb.get('filename')} (cabeçalho linha {sb.get('header_row', 1)}, chave '{sb.get('key_col')}', valor '{sb.get('value_col')}')\n"
        f"Operação: {data.get('operation')} | Cardinalidade: {data.get('cardinality')} | Tendência: {trend_label}",
        kind='info',
    )
    if dashboard_png:
        heading = '1. Comparação Executiva por Categoria' if data.get('join_mode') == 'key' else '1. Painel Executivo de Tendências'
        doc.add_heading(heading, 1)
        doc.add_picture(BytesIO(dashboard_png), width=Cm(16.8))
    if quality_png:
        doc.add_heading('2. Auditoria de Qualidade das Fontes', 1)
        doc.add_picture(BytesIO(quality_png), width=Cm(16.8))
    rows = [
        [str(m.get('key') or m.get('period')), str(m.get('value')), str(m.get('numerator')), str(m.get('denominator')), f"{m['mom_pct']:+.2f}%" if m.get('mom_pct') is not None else '-']
        for m in (data.get('measurements') or [])
    ]
    if rows:
        doc.add_heading('3. Memória de Cálculo e Linhagem', 1)
        theme.add_styled_table(doc, ['Chave', 'Resultado', 'A', 'B', 'MoM (%)'], rows, col_widths_cm=[3.2, 3.2, 3.4, 3.4, 3.8])
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def consulta_documental_xlsx(data: dict[str, Any], company_name: str = '') -> bytes:
    wb = Workbook()
    styles = theme.xlsx_styles()
    ws = wb.active
    ws.title = 'Trechos Fundamentados'
    ws['A1'] = f'CONSULTA DOCUMENTAL FUNDAMENTADA — {company_name or "Portal SGI"}'
    ws['A1'].font = styles['title_font']
    ws['A2'] = f"Consulta: {data.get('query', '-')} | Modo: {data.get('search_mode', '-')}"
    ws['A2'].font = styles['subtitle_font']

    hrow = 4
    for c, h in enumerate(['Documento', 'Localização', 'Edição', 'Relevância', 'Trecho / Evidência', 'SHA-256'], 1):
        ws.cell(hrow, c, h)
    _hdr(ws, hrow, styles)
    for hit in (data.get('evidence_hits') or []):
        ws.append([
            theme.safe_excel_value(hit.get('title', '')),
            theme.safe_excel_value(hit.get('location', '')),
            hit.get('edition', ''),
            hit.get('score', ''),
            theme.safe_excel_value(hit.get('snippet', '')),
            hit.get('sha256', ''),
        ])
    _body(ws, hrow + 1, styles)
    theme.autofit_columns(ws, min_width=14, max_width=52)

    ws_cls = wb.create_sheet('Classificação e Duplicidades')
    ws_cls.append(['Documento', 'Categoria Detectada', 'Confiança', 'Alertas de Duplicidade'])
    _hdr(ws_cls, 1, styles)
    dups = data.get('duplicates') or {}
    dup_titles = {
        x.get('title', '')
        for g in (dups.get('exact_duplicates') or [])
        for x in (g.get('documents') or [])
    }
    for nd in (dups.get('near_duplicates') or []):
        dup_titles.add(nd.get('doc_a', {}).get('title', ''))
        dup_titles.add(nd.get('doc_b', {}).get('title', ''))
    for cls_item in (data.get('classifications') or []):
        t = cls_item.get('title', '')
        ws_cls.append([
            theme.safe_excel_value(t),
            cls_item.get('label', cls_item.get('category', '')),
            cls_item.get('confidence', ''),
            'Possível duplicidade detectada' if t in dup_titles else 'Único',
        ])
    _body(ws_cls, 2, styles)
    theme.autofit_columns(ws_cls, min_width=18, max_width=52)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def consulta_documental_docx(data: dict[str, Any], company_name: str = '', doc_code: str = 'SGI-DOC-001') -> bytes:
    doc = Document()
    theme.configure_docx(
        doc, doc_code=doc_code, revision='01', company_name=company_name or 'Organização',
        classification='Consulta Documental Fundamentada', different_first_page=False,
    )
    doc.add_heading(f'Consulta Documental e Classificação do Acervo — {company_name or "Organização"}', 0)
    theme.add_callout_box(doc, 'Resposta Fundamentada', str(data.get('grounded_answer') or ''), kind='info')
    if data.get('comparison'):
        comp = data['comparison']
        doc.add_heading('Comparação de Documentos / Revisões', 1)
        doc.add_paragraph(
            f"Comparado: {comp['doc_a']['title']} (ed. {comp['doc_a']['edition']}) vs "
            f"{comp['doc_b']['title']} (ed. {comp['doc_b']['edition']}) | "
            f"Similaridade: {comp['similarity_ratio']:.1%} | Adições: {comp['added_count']} | Remoções: {comp['removed_count']}"
        )
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def filled_templates_entries(data: dict[str, Any]) -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    for idx, item in enumerate(data.get('filled_files') or [], 1):
        b64 = item.get('docx_b64')
        if b64:
            fname = item.get('filename') or f'modelo-preenchido-{idx:02d}.docx'
            entries.append((fname, base64.b64decode(b64)))
    return entries
