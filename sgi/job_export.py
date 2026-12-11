"""Corporate export of jobs, individual results and portable review bundles."""
from __future__ import annotations
from io import BytesIO
from types import SimpleNamespace
from docx import Document

from . import export_theme as theme

LABELS = {
    'state': 'Situação',
    'source': 'Fonte',
    'source_ids': 'Trechos de referência',
    'sources': 'Referências',
    'data': 'Resultados',
    'title': 'Título',
    'heading': 'Seção',
    'text': 'Conteúdo',
    'content': 'Conteúdo',
    'question': 'Pergunta',
    'answer': 'Resposta',
    'rationale': 'Justificativa',
    'uncertainties': 'Incertezas',
    'scope': 'Escopo',
    'profile': 'Perfil',
    'checks': 'Verificações',
    'action': 'Ação sugerida',
    'area': 'Área',
    'rows': 'Registros',
    'code': 'Código',
    'declared': 'Informado',
    'measurements': 'Medições',
    'period': 'Período',
    'value': 'Valor',
    'diff': 'Diferenças',
    'modules': 'Módulos',
    'questions': 'Questões',
    'fields': 'Campos',
    'sha256': 'SHA-256',
    'name': 'Nome', 'sector': 'Setor', 'headcount': 'Total de trabalhadores',
    'description': 'Descrição das operações', 'establishment': 'Estabelecimento',
    'identifier': 'Identificador', 'risk_grade': 'Grau de risco',
    'company': 'Empresa', 'company_id': 'Empresa', 'scope_id': 'Unidade',
    'document_id': 'Documento', 'filename': 'Arquivo', 'sheet': 'Aba',
    'header_row': 'Linha de cabeçalho', 'sample_size': 'Amostras',
    'missing_count': 'Dados ausentes', 'columns': 'Colunas',
    'operation': 'Operação', 'denominator': 'Denominador', 'numerator': 'Numerador',
    'summary': 'Resumo', 'source_url': 'Endereço da fonte',
    'source_title': 'Título da fonte', 'edition': 'Edição',
    'vigencia_status': 'Situação de vigência', 'source_date': 'Data da fonte',
    'applicability': 'Aplicabilidade preliminar', 'priority': 'Prioridade',
    'actions': 'Ações', 'risks': 'Riscos', 'evidence': 'Evidência',
    'owner': 'Responsável', 'due_date': 'Prazo', 'status': 'Estado',
    'learning_objectives': 'Objetivos de aprendizagem',
    'duration_hours': 'Carga horária (h)', 'minutes': 'Minutos',
    'case_study': 'Estudo de caso', 'practical_exercise': 'Exercício prático',
    'exercise_rubric': 'Critérios de correção', 'promotional_text': 'Divulgação',
    'prerequisites': 'Pré-requisitos', 'audience': 'Público-alvo',
    'question_count': 'Total de questões', 'objective_questions': 'Questões objetivas',
    'depth_status': 'Profundidade pedagógica', 'issues': 'Pontos a revisar',
    'quality_issues': 'Problemas de qualidade dos dados',
    'executive_summary': 'Síntese executiva',
    'agents_covered': 'Especialidades envolvidas',
    'deliverables': 'Entregáveis',
    'key_findings': 'Principais observações',
    'critical_pendencies': 'Pendências prioritárias',
    'next_steps': 'Próximos passos',
    'upstream_steps': 'Etapas de origem',
}

TECHNICAL_KEYS = {'sha256', 'sha256_html', 'source_hash', 'source_ids', 'candidate_source_ids'}

COURSE_BUNDLE_FORMATS = {
    'plano-de-aula.docx': 'plano',
    'apostila.docx': 'docx',
    'apostila.pdf': 'pdf',
    'slides.pptx': 'pptx',
    'caderno-exercicios.docx': 'exercicios',
    'avaliacao.docx': 'avaliacao',
    'gabarito.docx': 'gabarito',
    'divulgacao.pdf': 'divulgacao',
}


def export_job(job, company):
    doc = Document()
    doc_code = f"SGI-JOB-{getattr(job, 'id', 0):04d}"
    theme.configure_docx(doc, doc_code=doc_code, revision="01", company_name=company.name)
    theme.add_docx_cover(
        doc,
        doc_type="Relatório Técnico de Consultoria SGI",
        title=f"Trabalho de Consultoria #{getattr(job, 'id', '-')}",
        subtitle=str(getattr(job, 'request_text', ''))[:200],
        company_name=company.name,
        doc_code=doc_code,
        revision="01",
        metadata_rows=[
            ("Status do trabalho", str(getattr(job, 'status', 'rascunho'))),
            ("Etapas concluídas", f"{getattr(job, 'cursor', 0)}/{len(getattr(job, 'steps', []) or [])}"),
            ("Entregáveis gerados", str(len(getattr(job, 'results', []) or []))),
        ],
        notice="RASCUNHO — revisão profissional obrigatória. Não constitui parecer técnico, laudo ou certificação.",
    )

    doc.add_heading('Solicitação', 1)
    doc.add_paragraph(job.request_text)

    if getattr(job, 'options', {}).get('planning_notes'):
        doc.add_heading('Limites e pré-requisitos', 1)
        for note in job.options['planning_notes']:
            doc.add_paragraph(note, style='List Bullet')

    appendix_sources: list[dict] = []
    appendix_extra: list[tuple[str, str]] = []

    def show(data, depth=0):
        if isinstance(data, dict):
            for k, v in data.items():
                if k in TECHNICAL_KEYS:
                    if v:
                        appendix_extra.append((f"{LABELS.get(k, k)}", str(v)[:200]))
                    continue
                if k == 'text' and isinstance(v, str) and len(v) > 2000 and ('sha256_html' in data or 'retrieved_at' in data):
                    v = v[:1400] + ' … Consulte captura integral disponível no pacote.'
                title = LABELS.get(k, k.replace('_', ' ').capitalize())
                if isinstance(v, (dict, list)):
                    if v:
                        doc.add_heading(title, min(4, depth + 2))
                        show(v, depth + 1)
                elif v is not None:
                    display = ('Sim' if v else 'Não') if isinstance(v, bool) else str(v)
                    doc.add_paragraph(f'{title}: {display}')
        elif isinstance(data, list):
            for v in data:
                if isinstance(v, (dict, list)):
                    show(v, depth)
                else:
                    doc.add_paragraph(str(v), style='List Bullet')
        else:
            doc.add_paragraph(str(data))

    for r in job.results:
        doc.add_heading(r['label'], 1)
        data = r.get('data', {})
        if r['tool'] in ('pesquisa', 'pesquisa_empresa', 'normas_fontes'):
            data = {k: v for k, v in data.items() if k != 'catalog'}
        show(data)
        if r.get('quality_warnings'):
            theme.add_callout_box(
                doc,
                'Alertas de Revisão Técnica',
                '\n'.join(f'• {w}' for w in r['quality_warnings']),
                kind='warning',
            )
        if r.get('sources'):
            appendix_sources.extend(r['sources'])
        if r.get('model'):
            m = r['model']
            appendix_extra.append((f"Modelo ({r['label']})", f"{m.get('provider', '-')} / {m.get('model', '-')} (local={m.get('local', '-')})"))
        if r.get('disclaimer'):
            p = doc.add_paragraph(r['disclaimer'])
            p.runs[0].italic = True

    if job.cursor < len(job.steps):
        theme.add_callout_box(doc, 'Atenção — Trabalho Incompleto', 'Etapas restantes não foram executadas.', kind='warning')

    if appendix_sources or appendix_extra:
        # Deduplicate sources by id
        seen = set()
        unique_sources = []
        for s in appendix_sources:
            sid = s.get('id')
            if sid not in seen:
                seen.add(sid)
                unique_sources.append(s)
        theme.add_technical_appendix(doc, sources=unique_sources, extra_rows=appendix_extra)

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def export_result(result, company, job_id):
    if result['tool'] != 'procedimento' or result.get('review_state') == 'pendente de insumo':
        return export_job(
            SimpleNamespace(
                id=job_id,
                status='rascunho',
                request_text=result['label'],
                results=[result],
                cursor=1,
                steps=[result['tool']],
                options={},
            ),
            company,
        )
    data = result['data']
    doc = Document()
    doc_code = f"SGI-POP-{int(job_id):04d}"
    theme.configure_docx(doc, doc_code=doc_code, revision="00 (Preliminar)", company_name=company.name)
    theme.add_docx_cover(
        doc,
        doc_type="RASCUNHO DE PROCEDIMENTO",
        title=data['title'],
        subtitle="Minuta técnica estruturada para revisão, validação e aprovação formal",
        company_name=company.name,
        doc_code=doc_code,
        revision="00 (Preliminar)",
        metadata_rows=[
            ("Trabalho de origem", f"#{job_id}"),
            ("Situação", "Preliminar — aguardando revisão e aprovação"),
            ("Seções", str(len(data.get('sections', [])))),
        ],
        notice="Revisão: preliminar. Responsável, vigência, aprovação e código documental definitivo a confirmar.",
    )
    extra_lineage: list[tuple[str, str]] = []
    for section in data['sections']:
        doc.add_heading(section['heading'], 1)
        for p in section['text'].splitlines():
            if p.strip():
                doc.add_paragraph(p)
        refs = ', '.join('#' + str(i) for i in section.get('source_ids', [])) or 'a confirmar'
        extra_lineage.append((f"Seção: {section['heading']}", f"Trechos de referência: {refs}"))

    if data.get('uncertainties'):
        theme.add_callout_box(
            doc,
            'Pendências de Revisão',
            '\n'.join(f'• {u}' for u in data['uncertainties']),
            kind='warning',
        )
    if result.get('disclaimer'):
        p = doc.add_paragraph(result['disclaimer'])
        p.runs[0].italic = True

    theme.add_technical_appendix(doc, sources=result.get('sources', []), extra_rows=extra_lineage)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def export_bundle(job, company):
    """Portable review package with individual outputs and all 8 corporate course artifacts."""
    from zipfile import ZipFile, ZIP_DEFLATED
    import json
    from .consultation import course_from_result
    from .documents import course_package

    out = BytesIO()
    with ZipFile(out, 'w', ZIP_DEFLATED) as z:
        z.writestr(
            'LEIA-ME.txt',
            (
                f'Trabalho #{job.id} — {company.name}\n'
                f'Estado: {job.status}\n'
                f'Etapas realizadas: {job.cursor}/{len(job.steps)}\n'
                'Todos os resultados são rascunhos para revisão profissional. '
                'Não são pareceres, certificados ou aprovações.\n'
            ).encode('utf-8'),
        )
        z.writestr('relatorio-geral.docx', export_job(job, company))
        z.writestr(
            'resultados.json',
            json.dumps(
                {
                    'empresa': company.name,
                    'pedido': job.request_text,
                    'estado': job.status,
                    'etapas': job.steps,
                    'objetivo_estruturado': job.options.get('goal_spec'),
                    'plano_restante': job.options.get('execution_plan'),
                    'dependencias': job.options.get('step_specs', []),
                    'decisoes_de_replanejamento': job.options.get('decision_log', []),
                    'objetivo_atendido': job.options.get('goal_met'),
                    'resultados': job.results,
                },
                ensure_ascii=False,
                indent=2,
            ).encode('utf-8'),
        )
        for i, r in enumerate(job.results, 1):
            prefix = f'{i:02d}-{r["tool"]}'
            if r['tool'] in ('pesquisa', 'pesquisa_empresa', 'normas_fontes'):
                for n, c in enumerate(r['data'].get('captures', []), 1):
                    z.writestr(
                        f'{prefix}/fontes/fonte-{n:02d}.txt',
                        ('\n'.join(str(c.get(k, '')) for k in ('title', 'url', 'retrieved_at', 'sha256_html', 'notes', 'text'))).encode('utf-8'),
                    )

            z.writestr(f'{prefix}/relatorio.docx', export_result(r, company, job.id))
            if r['tool'] == 'curso' and r.get('review_state') != 'pendente de insumo':
                course = course_from_result(company, r)
                for filename, fmt in COURSE_BUNDLE_FORMATS.items():
                    raw, _ = course_package(course, company, fmt)
                    z.writestr(f'{prefix}/{filename}', raw)
    return out.getvalue()
