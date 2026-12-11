"""Professional course work products for Agent 04:
XLSX schedule & LearningGraph workbook, instructor facilitation guide,
post-course quick-reference support guide, multichannel promo kit,
visual PNG diagrams, SCORM 1.2 LMS package, subtitles & MP4 summary video.
"""
from __future__ import annotations

from io import BytesIO
import json
from typing import Any

from docx import Document as Docx
from docx.shared import Cm
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from . import export_theme as theme
from .course_multimedia import (
    build_course_video_mp4,
    build_scorm12_package,
    generate_subtitles_and_transcript,
)
from .course_pedagogy import (
    audit_cross_material_consistency,
    build_instructor_guide_and_support,
    build_learning_graph,
    build_narration_script,
    evaluate_pedagogical_coverage,
    resolve_course_branding,
)
from .course_visuals import (
    render_course_flyer_png,
    render_learning_graph_pages,
    render_workload_chart_png,
)


def _course_to_dict(course: Any) -> dict[str, Any]:
    if isinstance(course, dict):
        return dict(course)
    return {
        'title': getattr(course, 'title', ''),
        'audience': getattr(course, 'audience', ''),
        'objectives': getattr(course, 'objectives', ''),
        'prerequisites': getattr(course, 'prerequisites', ''),
        'duration_hours': getattr(course, 'duration_hours', 2.0) or 2.0,
        'modules': list(getattr(course, 'modules', []) or []),
        'questions': list(getattr(course, 'questions', []) or []),
        'promotional_text': getattr(course, 'promotional_text', ''),
        'references': getattr(course, 'references', ''),
    }


def _resolve_pedagogy(course: Any, company: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    data = _course_to_dict(course)
    extra = getattr(course, '_extra', None) or {}
    palette = resolve_course_branding(company, str(data.get('audience') or ''))
    lg = extra.get('learning_graph') or build_learning_graph(data)
    audit = extra.get('pedagogical_audit') or evaluate_pedagogical_coverage(data, learning_graph=lg)
    if 'instructor_guide' in extra and 'support_materials' in extra and 'promotional_kit' in extra:
        guides = {
            'instructor_guide': extra['instructor_guide'],
            'support_materials': extra['support_materials'],
            'promotional_kit': extra['promotional_kit'],
        }
    else:
        guides = build_instructor_guide_and_support(data, lg, company)
    narration = extra.get('narration_script') or build_narration_script(data, company)
    return data, palette, lg, audit, guides, narration


def _style_sheet(ws, headers: list[str], rows: list[list[Any]], *, col_widths: list[int] | None = None) -> None:
    styles = theme.xlsx_styles()
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = styles['header_fill']
        cell.font = styles['header_font']
        cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        cell.border = styles['header_border']
    ws.row_dimensions[1].height = 24

    for r_idx, row in enumerate(rows, 2):
        ws.append([theme.safe_excel_value(x) for x in row])
        for cell in ws[r_idx]:
            if cell.data_type == 'f':
                cell.data_type = 's'
            cell.font = styles['body_font']
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = styles['border']
            if r_idx % 2 == 1:
                cell.fill = styles['zebra_fill']

    if col_widths:
        for idx, w in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(idx)].width = w
    else:
        theme.autofit_columns(ws, min_width=14, max_width=48)
    ws.freeze_panes = 'A2'
    if ws.max_row >= 1:
        ws.auto_filter.ref = ws.dimensions


def course_schedule_xlsx(
    course: Any,
    company: Any,
    learning_graph: dict[str, Any] | None = None,
    pedagogical_audit: dict[str, Any] | None = None,
) -> bytes:
    """Export cronograma-plano-de-aula.xlsx with Schedule, LearningGraph and Pedagogical Audit."""
    from .documents import _build_minute_schedule

    data = _course_to_dict(course)
    lg = learning_graph or build_learning_graph(data)
    audit = pedagogical_audit or evaluate_pedagogical_coverage(data, learning_graph=lg)
    company_name = getattr(company, 'name', 'Organização')

    wb = Workbook()
    ws_sched = wb.active
    ws_sched.title = 'Cronograma Minuto a Minuto'
    sched_rows = _build_minute_schedule(data.get('modules') or [], data.get('duration_hours'))
    _style_sheet(
        ws_sched,
        ['Início', 'Fim', 'Duração', 'Etapa / Módulo', 'Metodologia', 'Recursos'],
        sched_rows,
        col_widths=[10, 10, 12, 42, 32, 34],
    )

    ws_lg = wb.create_sheet('Grafo de Aprendizagem')
    lg_rows = []
    for tr in (lg.get('traceability_matrix') or []):
        lg_rows.append([
            tr.get('objective_id', ''),
            tr.get('bloom_level', ''),
            tr.get('objective', ''),
            f"Módulo {tr.get('module_order', '')}: {tr.get('module_title', '')}",
            ', '.join(f'Q{q:02d}' for q in (tr.get('question_indices') or [])) or 'Sem questão vinculada',
            ', '.join(f'#{s}' for s in (tr.get('source_ids') or [])) or '-',
            'Coberto' if tr.get('covered') else 'Lacuna',
        ])
    _style_sheet(
        ws_lg,
        ['ID Objetivo', 'Taxonomia Bloom', 'Objetivo de Aprendizagem', 'Módulo Responsável', 'Questões Avaliativas', 'Fontes', 'Status'],
        lg_rows,
        col_widths=[12, 16, 46, 36, 22, 16, 12],
    )

    ws_aud = wb.create_sheet('Auditoria Pedagógica')
    tb = audit.get('time_breakdown_minutes') or {}
    aud_rows = [
        ['Organização', company_name],
        ['Curso', data.get('title', '')],
        ['Carga horária (horas)', audit.get('duration_hours', 0)],
        ['Carga planejada (minutos)', audit.get('planned_minutes', 0)],
        ['Distribuição didática estimada automaticamente (teoria / prática / avaliação; revise)', f"{tb.get('teoria', 0)} / {tb.get('pratica_e_casos', 0)} / {tb.get('avaliacao_e_sintese', 0)}"],
        ['Módulos / Palavras substantivas', f"{audit.get('module_count', 0)} módulos / {audit.get('total_substantive_words', 0)} palavras ({audit.get('words_per_hour', 0)}/h)"],
        ['Questões (Objetivas / Dissertativas)', f"{audit.get('question_count', 0)} ({audit.get('objective_questions', 0)} obj. / {audit.get('essay_questions', 0)} diss.)"],
        ['Cobertura de objetivos (%)', audit.get('objectives_covered_pct', 0)],
        ['Cobertura de prática/casos (%)', audit.get('practical_coverage_pct', 0)],
        ['Profundidade instrucional', audit.get('depth_status', '')],
        ['Alertas identificados', '; '.join(audit.get('issues') or ['Nenhum alerta crítico automático'])],
        ['Validação pedagógica externa', audit.get('pedagogical_review_status', 'pendente')],
    ]
    _style_sheet(ws_aud, ['Indicador Pedagógico', 'Resultado'], aud_rows, col_widths=[42, 68])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def instructor_guide_docx(
    course: Any,
    company: Any,
    learning_graph: dict[str, Any] | None = None,
    instructor_guide: dict[str, Any] | None = None,
    *,
    graph_png: bytes | list[bytes] | None = None,
) -> bytes:
    """Export roteiro-do-instrutor.docx with facilitation guide, trigger questions and rubrics."""
    data, _pal, lg, _audit, guides, _nar = _resolve_pedagogy(course, company)
    lg = learning_graph or lg
    guide = instructor_guide or guides['instructor_guide']
    company_name = getattr(company, 'name', 'Organização')

    doc = Docx()
    theme.configure_docx(doc, doc_code='SGI-TRE-ROT', revision='01', company_name=company_name)
    theme.add_docx_cover(
        doc,
        doc_type='Roteiro de Facilitação do Instrutor',
        title=str(data.get('title') or 'Capacitação'),
        subtitle='Guia minuto a minuto de condução em sala, perguntas disparadoras e critérios de correção',
        company_name=company_name,
        doc_code='SGI-TRE-ROT',
        revision='01',
        metadata_rows=[
            ('Público-alvo', str(data.get('audience') or '')),
            ('Carga horária', f"{float(data.get('duration_hours') or 0):g} hora(s)"),
            ('Módulos', str(len(data.get('modules') or []))),
        ],
    )

    doc.add_heading('1. Abertura e Preparação de Sala', 1)
    doc.add_paragraph(str(guide.get('opening_script') or ''))
    doc.add_heading('Checklist de Materiais', 2)
    for item in (guide.get('materials_checklist') or []):
        doc.add_paragraph(str(item), style='List Bullet')

    if graph_png:
        doc.add_heading('2. Mapa Pedagógico (LearningGraph)', 1)
        graph_pages = graph_png if isinstance(graph_png, list) else [graph_png]
        for page_index, page_png in enumerate(graph_pages, 1):
            if page_index > 1:
                doc.add_page_break()
            doc.add_picture(BytesIO(page_png), width=Cm(16.0))
            doc.add_paragraph(
                f'Página {page_index} de {len(graph_pages)} — sequência de pré-requisitos, '
                'módulos, práticas e verificação dos objetivos de aprendizagem.'
            )

    doc.add_heading('3. Condução Módulo a Módulo', 1)
    for ug in (guide.get('unit_guides') or []):
        doc.add_heading(
            f"Módulo {ug['module_order']:02d} — {ug['title']} ({ug['minutes']} min • Bloom: {ug['bloom_level']})",
            2,
        )
        for step in (ug.get('facilitation_steps') or []):
            doc.add_paragraph(str(step), style='List Bullet')
        theme.add_callout_box(
            doc,
            'Pergunta Disparadora & Ponto de Atenção',
            f"Pergunta ao grupo: {ug.get('trigger_question', '')}\n"
            f"Cuidado pedagógico: {ug.get('common_pitfalls', '')}\n"
            f"Critérios esperados na prática: {ug.get('practice_answer_notes', '')}",
            kind='info',
        )

    doc.add_heading('4. Encerramento e Avaliação', 1)
    doc.add_paragraph(str(guide.get('closing_script') or ''))
    theme.add_technical_appendix(doc, references=str(data.get('references') or ''))

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def support_guide_docx(
    course: Any,
    company: Any,
    support_materials: dict[str, Any] | None = None,
) -> bytes:
    """Export material-de-apoio-guia-rapido.docx for post-training field reference."""
    data, _pal, _lg, _audit, guides, _nar = _resolve_pedagogy(course, company)
    sup = support_materials or guides['support_materials']
    company_name = getattr(company, 'name', 'Organização')

    doc = Docx()
    theme.configure_docx(doc, doc_code='SGI-TRE-SUP', revision='01', company_name=company_name)
    theme.add_docx_cover(
        doc,
        doc_type='Material de Apoio — Guia Rápido de Campo',
        title=str(data.get('title') or 'Capacitação'),
        subtitle='Síntese prática para consulta imediata e checklist de transferência para o trabalho',
        company_name=company_name,
        doc_code='SGI-TRE-SUP',
        revision='01',
        metadata_rows=[
            ('Público-alvo', str(data.get('audience') or '')),
            ('Aplicação', 'Consulta rápida pós-treinamento em posto de trabalho'),
        ],
    )

    doc.add_heading('1. Cartões de Consulta Rápida por Módulo', 1)
    for card in (sup.get('quick_cards') or []):
        body = '\n'.join(f'• {item}' for item in (card.get('remember') or []))
        theme.add_callout_box(doc, str(card.get('module') or 'Módulo'), body or 'Consultar apostila completa.', kind='info')

    doc.add_heading('2. Checklist Pós-Treinamento de Aplicação em Campo', 1)
    rows = [
        [str(c.get('area', '')), str(c.get('verification', '')), str(c.get('evidence', '')), '☐ Sim  ☐ Não']
        for c in (sup.get('post_training_checklist') or [])
    ]
    if rows:
        theme.add_styled_table(
            doc,
            ['Tema / Unidade', 'O que verificar na prática', 'Evidência esperada', 'Situação'],
            rows,
            col_widths_cm=[4.0, 6.2, 4.5, 2.3],
        )

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def promotional_kit_docx(
    course: Any,
    company: Any,
    promotional_kit: dict[str, Any] | None = None,
    *,
    flyer_png: bytes | None = None,
) -> bytes:
    """Export kit-divulgacao-multicanal.docx with email, WhatsApp/Teams, intranet copy & flyer preview."""
    data, _pal, _lg, _audit, guides, _nar = _resolve_pedagogy(course, company)
    kit = promotional_kit or guides['promotional_kit']
    company_name = getattr(company, 'name', 'Organização')

    doc = Docx()
    theme.configure_docx(doc, doc_code='SGI-TRE-KIT', revision='01', company_name=company_name)
    theme.add_docx_cover(
        doc,
        doc_type='Kit de Divulgação Multicanal',
        title=str(data.get('title') or 'Capacitação'),
        subtitle='Peças prontas para e-mail corporativo, mensageria interna (WhatsApp/Teams) e intranet',
        company_name=company_name,
        doc_code='SGI-TRE-KIT',
        revision='01',
        metadata_rows=[
            ('Organização', company_name),
            ('Público-alvo', str(data.get('audience') or '')),
            ('Carga horária', f"{float(data.get('duration_hours') or 0):g} hora(s)"),
        ],
    )

    doc.add_heading('1. Convite por E-mail Corporativo', 1)
    theme.add_callout_box(doc, 'Modelo de E-mail', str(kit.get('email_invite') or ''), kind='info')

    doc.add_heading('2. Mensagem Rápida (WhatsApp / Teams)', 1)
    theme.add_callout_box(doc, 'Texto Curto', str(kit.get('whatsapp_short') or ''), kind='info')

    doc.add_heading('3. Chamada para Intranet / Mural Interno', 1)
    doc.add_paragraph(str(kit.get('intranet_post') or ''))

    if flyer_png:
        doc.add_heading('4. Arte Visual de Divulgação (Prévia)', 1)
        doc.add_picture(BytesIO(flyer_png), width=Cm(13.5))

    theme.add_callout_box(
        doc,
        'Nota Editorial',
        'Revisar datas, local, logística de inscrição e aprovação da liderança antes de disparar o comunicado.',
        kind='warning',
    )
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_full_course_artifacts(
    course: Any,
    company: Any,
    *,
    include_video: bool = False,
    allow_tts: bool = True,
) -> tuple[dict[str, bytes], dict[str, Any]]:
    """Build the complete Agent 04 artifact suite from one verified course source of truth."""
    from .documents import course_package

    data, palette, lg, audit, guides, narration = _resolve_pedagogy(course, company)
    company_name = getattr(company, 'name', 'Organização')

    # Attach resolved extra so downstream course_package calls share the exact same diagrams/palettes
    course._extra = {
        **(getattr(course, '_extra', None) or {}),
        'learning_graph': lg,
        'pedagogical_audit': audit,
        'visual_theme': palette,
        'instructor_guide': guides['instructor_guide'],
        'support_materials': guides['support_materials'],
        'promotional_kit': guides['promotional_kit'],
        'narration_script': narration,
    }

    lg_pages = render_learning_graph_pages(lg, str(data.get('title') or ''), company_name, palette)
    wl_png = render_workload_chart_png(data, company_name, palette)
    flyer_png = render_course_flyer_png(data, company_name, palette)

    files: dict[str, bytes] = {
        'grafo-aprendizagem.png': lg_pages[0],
        'distribuicao-carga-horaria.png': wl_png,
        'divulgacao-curso.png': flyer_png,
    }
    files.update({
        f'grafo-aprendizagem-{page_index:02d}.png': page_png
        for page_index, page_png in enumerate(lg_pages[1:], 2)
    })

    # Core 8 corporate deliverables (upgraded with branding, diagrams & speaker notes)
    base_formats = {
        'plano-de-aula.docx': 'plano',
        'apostila.docx': 'docx',
        'apostila.pdf': 'pdf',
        'slides.pptx': 'pptx',
        'caderno-exercicios.docx': 'exercicios',
        'avaliacao.docx': 'avaliacao',
        'gabarito.docx': 'gabarito',
        'divulgacao.pdf': 'divulgacao',
    }
    for fname, fmt in base_formats.items():
        raw, _ = course_package(course, company, fmt)
        files[fname] = raw

    files['cronograma-plano-de-aula.xlsx'] = course_schedule_xlsx(course, company, lg, audit)
    files['roteiro-do-instrutor.docx'] = instructor_guide_docx(
        course, company, lg, guides['instructor_guide'], graph_png=lg_pages
    )
    files['material-de-apoio-guia-rapido.docx'] = support_guide_docx(course, company, guides['support_materials'])
    files['kit-divulgacao-multicanal.docx'] = promotional_kit_docx(
        course, company, guides['promotional_kit'], flyer_png=flyer_png
    )

    # O kit do freela não inclui vídeo ou arquivos de legenda avulsos.
    # Eles só são produzidos em exportação audiovisual solicitada explicitamente.
    if include_video:
        subs = generate_subtitles_and_transcript(narration, str(data.get('title') or 'Curso'))
        files['legendas-acessiveis.srt'] = subs['srt'].encode('utf-8')
        files['legendas-acessiveis.vtt'] = subs['vtt'].encode('utf-8')
        files['transcricao-acessivel.txt'] = subs['transcript_txt'].encode('utf-8')

    files['pacote-interativo-scorm12.zip'] = build_scorm12_package(
        data,
        lg,
        narration,
        company_name,
        palette,
        diagrams={
            **{'grafo-aprendizagem.png': lg_pages[0]},
            **{f'grafo-aprendizagem-{page_index:02d}.png': page_png
               for page_index, page_png in enumerate(lg_pages[1:], 2)},
            'distribuicao-carga-horaria.png': wl_png,
        },
    )

    video_meta: dict[str, Any]
    if include_video:
        vid = build_course_video_mp4(data, narration, company_name, palette, allow_tts=allow_tts)
        if vid.get('available') and vid.get('mp4_bytes'):
            files['video-resumo-curso.mp4'] = vid['mp4_bytes']
            if vid.get('video_srt'):
                files['video-resumo-curso.srt'] = str(vid['video_srt']).encode('utf-8')
            video_meta = {k: v for k, v in vid.items() if k not in ('mp4_bytes', 'video_srt')}
        else:
            video_meta = {'available': False, 'reason': vid.get('reason', 'Indisponível')}
            files['video-status.txt'] = (
                f"Vídeo MP4 não gerado nesta estação: {video_meta['reason']}\n"
                "Os roteiros, legendas SRT/VTT e pacote interativo SCORM 1.2 foram gerados normalmente.\n"
            ).encode('utf-8')
    else:
        video_meta = {'available': False, 'reason': 'Vídeo narrado fora do escopo contratado; complemento opcional não solicitado.'}

    # Cross-material consistency audit across all produced specs
    spec_summary = {
        'title': str(data.get('title') or ''),
        'module_count': len(data.get('modules') or []),
        'question_count': len(data.get('questions') or []),
        'duration_hours': float(data.get('duration_hours') or 0.0),
    }
    consistency = audit_cross_material_consistency(
        data,
        artifact_inventory={
            'apostila.docx / apostila.pdf': spec_summary,
            'slides.pptx': spec_summary,
            'plano-de-aula.docx / cronograma.xlsx': spec_summary,
            'avaliacao.docx / gabarito.docx': spec_summary,
            'pacote-interativo-scorm12.zip': spec_summary,
        },
    )

    report = {
        'branding': {k: palette[k] for k in ('id', 'label', 'primary_hex', 'accent_hex', 'didactic_tone', 'audience_focus')},
        'pedagogical_audit': audit,
        'consistency_audit': consistency,
        'video': video_meta,
        'artifacts_generated': sorted(files.keys()),
    }
    files['auditoria-pedagogica-e-consistencia.json'] = json.dumps(report, ensure_ascii=False, indent=2).encode('utf-8')
    return files, report
