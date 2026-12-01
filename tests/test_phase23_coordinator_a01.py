from __future__ import annotations
import hashlib
import json
from types import SimpleNamespace
import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from sgi.models import (
    Base, Company, Document, DocumentPassage, Requirement,
    ConsultationJob, Finding, CorrectiveAction, AuditPlan, AuditCheck,
)
from sgi.norms import SCREENING, OFFICIAL
from sgi.autonomy import (
    plan, build_step_specs, fetch_public, company_research, auto_bi,
)
from sgi.quality_gate import (
    check_reference_versions, check_unversioned_references, review_generated,
)
from sgi.auditing import build_nc_5w2h_drafts, format_5w2h_note, audit_export
from sgi import consultation
from sgi.consultation import (
    TOOLS, build_job_context, select_sources, nr_matrix, run_tool, materialize_draft,
)


def _setup_db(tmp_path):
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    for code, title, question in SCREENING:
        db.add(Requirement(code=code, title=title, screening_question=question, source_url=OFFICIAL))
    db.commit()
    (tmp_path / 'uploads').mkdir(parents=True, exist_ok=True)
    return db


def _add_doc(db, tmp_path, company_id, title, filename, text, passages=None):
    raw = text.encode('utf-8')
    digest = hashlib.sha256(raw).hexdigest()
    storage_name = f'{digest[:12]}_{filename}'
    (tmp_path / 'uploads' / storage_name).write_bytes(raw)
    doc = Document(
        company_id=company_id,
        title=title,
        filename=filename,
        storage_name=storage_name,
        mime='text/plain',
        sha256=digest,
        size_bytes=len(raw),
        edition='1',
        confidentiality='local',
        extraction_status='extraído',
        extracted_text=text,
        is_current=True,
    )
    db.add(doc)
    db.flush()
    for idx, body in enumerate(passages or [text], 1):
        db.add(DocumentPassage(
            company_id=company_id,
            document_id=doc.id,
            location=f'parágrafo {idx}',
            position=idx,
            body=body,
        ))
    db.commit()
    return doc


def _mock_model(monkeypatch, responses):
    """Patch consultation.call_model to replay structured responses and record prompts."""
    calls = []
    it = iter(responses)

    def fake_call(schema, prompt, sources, options, company, **kwargs):
        calls.append({'schema': schema.__name__, 'prompt': prompt, 'sources': sources})
        item = next(it)
        data = item(prompt, sources) if callable(item) else item
        return schema.model_validate(data).model_dump(), {'model': 'mock-local', 'local': True}

    monkeypatch.setattr(consultation, 'call_model', fake_call)
    return calls


# ---------------------------------------------------------------------------
# 1. sgi/autonomy.py: plan, build_step_specs, redirects, 8-page coverage, auto_bi
# ---------------------------------------------------------------------------

def test_plan_and_build_step_specs_multiagent_and_nc_5w2h():
    doc = SimpleNamespace(filename='indicadores.csv')
    steps, missing = plan(
        'qualidade',
        'Auditoria interna, NRs de segurança, indicadores e curso de capacitação.',
        [doc],
        [1],
        True,
        {},
        False,
        True,
        True,
        'https://empresa.example/',
        True,
    )
    assert 'nc_5w2h' in steps
    assert steps.index('auditoria') < steps.index('nc_5w2h')
    assert steps[-1] == 'sintese_executiva'

    specs = build_step_specs(steps, prompt='Auditoria interna e NRs')
    assert [s['tool'] for s in specs] == steps
    spec_map = {s['tool']: s for s in specs}
    assert 'auditoria' in spec_map['nc_5w2h']['depends_on']
    assert 'analise' in spec_map['nc_5w2h']['consumes']
    assert 'pesquisa_empresa' in spec_map['processos']['consumes']
    assert spec_map['sintese_executiva']['depends_on'] == steps[:-1]
    assert spec_map['sintese_executiva']['consumes'] == steps[:-1]
    assert spec_map['nrs']['query_focus'] != spec_map['auditoria']['query_focus']

    # Single-agent NR request must not inject sintese_executiva
    nr_steps, _ = plan('seguranca', 'Investigue as NRs.', [], [], False, {}, False, False, True, '', True)
    assert nr_steps == ['normas_fontes', 'nrs']


def test_fetch_public_safe_redirects_and_8_page_coverage(monkeypatch):
    monkeypatch.setattr('sgi.autonomy.public_url', lambda u: u)

    html_body = (
        '<html><head><meta name="description" content="Empresa industrial especializada em engenharia, qualidade e manufatura de precisão."></head>'
        '<body><p>Produzimos equipamentos industriais com rastreabilidade completa, controle dimensional e gestão de processos fabris.</p>'
        + ''.join(f'<a href="/sobre-{i}">Sobre {i}</a>' for i in range(1, 12))
        + '</body></html>'
    )

    def make_client_factory(handler):
        real_client = httpx.Client
        return lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)

    # 2 safe same-domain redirects (apex -> www -> /institucional)
    def redirect_handler(req: httpx.Request):
        url = str(req.url)
        if url == 'https://empresa.example/':
            return httpx.Response(301, headers={'location': 'https://www.empresa.example/'})
        if url == 'https://www.empresa.example/':
            return httpx.Response(302, headers={'location': '/institucional'})
        if url == 'https://www.empresa.example/institucional':
            return httpx.Response(200, headers={'content-type': 'text/html; charset=utf-8'}, text=html_body)
        if '/sobre-' in url:
            slug = url.rsplit('/', 1)[-1]
            page_html = f'<html><body><p>Página institucional {slug}: detalhamento exclusivo de processos, produtos e controles da unidade {slug} com mais de cem caracteres úteis.</p></body></html>'
            return httpx.Response(200, headers={'content-type': 'text/html; charset=utf-8'}, text=page_html)
        return httpx.Response(404)

    root, links = fetch_public('https://empresa.example/', client_factory=make_client_factory(redirect_handler))
    assert root['url'] == 'https://www.empresa.example/institucional'
    assert len(links) == 11

    # company_research must capture up to 8 distinct pages
    monkeypatch.setattr('sgi.site_render.render_site', lambda u: [])
    res = company_research('https://empresa.example/', client_factory=make_client_factory(redirect_handler))
    assert len(res['captures']) == 8

    # Cross-domain redirect must be blocked
    def cross_domain_handler(req: httpx.Request):
        return httpx.Response(302, headers={'location': 'https://outro-dominio.example/evil'})

    with pytest.raises(ValueError, match='fora do domínio'):
        fetch_public('https://empresa.example/', client_factory=make_client_factory(cross_domain_handler))

    # More than 3 redirect hops must be rejected
    def loop_handler(req: httpx.Request):
        return httpx.Response(302, headers={'location': '/hop'})

    with pytest.raises(ValueError, match='Limite de redirecionamentos'):
        fetch_public('https://empresa.example/', client_factory=make_client_factory(loop_handler))


def test_auto_bi_disambiguates_multiple_date_columns(tmp_path):
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    csv_text = (
        'Data Validade;Competencia;Data Cadastro;Producao\n'
        '31/12/2027;01/10/2026;01/01/2025;100\n'
        '31/12/2027;15/10/2026;02/01/2025;50\n'
        '31/12/2027;05/11/2026;03/01/2025;80\n'
    )
    (uploads / 'multi_dates.csv').write_text(csv_text, encoding='utf-8')
    doc = SimpleNamespace(filename='multi_dates.csv', storage_name='multi_dates.csv', sha256='abc123', id=1)
    result = auto_bi([doc], tmp_path)
    assert len(result['series']) == 2
    soma = next(s for s in result['series'] if s['operation'] == 'soma')
    assert soma['period_column'] == 'Competencia'
    assert [(m['period'], m['value']) for m in soma['measurements']] == [('2026-10', 150.0), ('2026-11', 80.0)]
    assert any(i.get('selected_period_column') == 'Competencia' for i in result['issues'])


# ---------------------------------------------------------------------------
# 2. sgi/quality_gate.py: all 5 rule families
# ---------------------------------------------------------------------------

def test_quality_gate_all_rules():
    sources = [{'id': 1, 'text': 'Documento interno cita ISO 9001:2015 e NR-06 para controle de EPI.'}]

    # (a) Versioned references absent from sources
    assert check_reference_versions({'text': 'ISO 9001:2015 e INMETRO 115:2026 e NR-12:2025'}, sources) == ['INMETRO 115:2026', 'NR-12:2025']

    # (b) Unversioned references absent from sources vs allowed
    unver = check_unversioned_references(
        {'text': 'Conforme ISO 9001, NR-6, NR-12, ISO 14001 e Portaria INMETRO 115.'},
        sources,
    )
    assert 'ISO 9001' not in unver  # authorized by ISO 9001:2015 in sources
    assert 'NR-6' not in unver      # authorized by NR-06 in sources
    assert {'ISO 14001', 'NR-12', 'Portaria INMETRO 115'} <= set(unver)

    # (c) < 3 distinct processes (including duplicate names)
    proc_warnings = review_generated(
        {'processes': [{'name': 'Compras'}, {'name': 'Compras'}, {'name': 'Produção'}]},
        sources,
    )
    assert any('menos de três processos distintos' in w for w in proc_warnings)

    # (d) Modules without source_ids, superficial content, duplicated content
    # (e) Planned minutes vs duration_hours mismatch, and 1:1 question/gabarito parity
    dup_body = ' '.join(['Procedimento operacional padrão para inspeção de recebimento e rastreabilidade documental.'] * 8)
    course_data = {
        'duration_hours': 3.0,
        'modules': [
            {'title': 'Módulo A', 'content': f'Plano de tempo: 30 min.\n{dup_body}', 'source_ids': []},
            {'title': 'Módulo B', 'content': f'Plano de tempo: 30 min.\n{dup_body}', 'source_ids': [1]},
            {'title': 'Módulo C', 'content': 'Plano de tempo: 30 min.\nTexto curto demais.', 'source_ids': [1]},
        ],
        'questions': [
            {'question': 'Qual é o critério de identificação?', 'answer': 'Código e revisão.'},
            {'question': 'Como registrar uma ausência?', 'answer': ''},
        ],
        'answer_key': ['Código e revisão.'],
    }
    c_warnings = review_generated(course_data, sources)
    assert any('sem referência localizada' in w for w in c_warnings)
    assert any('conteúdo superficial' in w for w in c_warnings)
    assert any('conteúdo duplicado' in w for w in c_warnings)
    assert any('Divergência entre soma dos minutos planejados' in w for w in c_warnings)
    assert any('paridade 1:1' in w for w in c_warnings)


# ---------------------------------------------------------------------------
# 3. JobContext handoff, query_focus, ACTIVITY_HINTS, nc_5w2h, sintese_executiva,
#    and blocking quality_gate with corrective retry
# ---------------------------------------------------------------------------

def test_query_focus_and_activity_hints_in_nr_matrix(tmp_path):
    db = _setup_db(tmp_path)
    try:
        comp = Company(
            name='Metalúrgica Exemplo',
            sector='Fabricação industrial com máquinas e eletricidade',
            headcount=45,
            description='Operações de corte em prensa, manutenção elétrica e trabalho em altura no telhado.',
        )
        db.add(comp)
        db.commit()
        doc = _add_doc(
            db, tmp_path, comp.id, 'Manual Integrado', 'manual.txt',
            'Manual completo',
            passages=[
                'Indicadores mensais de faturamento, volume expedido e meta comercial de vendas.',
                'Segurança em máquinas, proteção de prensa, eletricidade de alta tensão e trabalho em altura com EPI.',
                'Auditoria interna, checklist de registros, não conformidade e plano de ação corretiva 5W2H.',
            ],
        )

        # query_focus prioritizes relevant passages differently per tool
        sst_sources = select_sources(db, [doc], 'Análise geral', query_focus='seguranca nr maquinas eletricidade altura epi')
        audit_sources = select_sources(db, [doc], 'Análise geral', query_focus='auditoria checklist nao conformidade 5w2h')
        assert 'Segurança em máquinas' in sst_sources[0]['text']
        assert 'Auditoria interna' in audit_sources[0]['text']

        # ACTIVITY_HINTS active in nr_matrix
        rows = nr_matrix(db, comp, {'native_context': True, 'facts': {}}, sst_sources)
        nr10 = next(r for r in rows if r['code'] == 'NR-10')
        nr12 = next(r for r in rows if r['code'] == 'NR-12')
        nr35 = next(r for r in rows if r['code'] == 'NR-35')
        assert 'eletricidade' in nr10['hint_clues']
        assert 'máquinas' in nr12['hint_clues']
        assert 'altura' in nr35['hint_clues']
        assert nr10['state'].startswith('pista documental/cadastral')
        assert nr12['state'].startswith('pista documental/cadastral')
        assert nr35['state'].startswith('pista documental/cadastral')
    finally:
        db.close()


def test_handoff_nc_5w2h_sintese_executiva_and_blocking_quality_gate(tmp_path, monkeypatch):
    db = _setup_db(tmp_path)
    try:
        comp = Company(
            name='Indústria Alfa',
            sector='Manufatura de equipamentos',
            headcount=60,
            description='Linha de montagem com máquinas, inspeção da qualidade e controle documental.',
        )
        db.add(comp)
        db.commit()
        doc = _add_doc(
            db, tmp_path, comp.id, 'Procedimento de Qualidade', 'procedimento.txt',
            'Controle documental, revisão de registros, auditoria interna, máquinas e ações corretivas conforme ISO 9001:2015.',
        )

        job = ConsultationJob(
            company_id=comp.id,
            request_text='Executar diagnóstico, NRs, auditoria, NCs 5W2H e síntese executiva.',
            options={
                'native_context': True,
                'document_ids': [doc.id],
                'providers': ['local'],
                'source_ai_authorized': True,
                'facts': {'NR-12': 'sim'},
            },
            steps=['diagnostico', 'nrs', 'auditoria', 'nc_5w2h', 'sintese_executiva'],
            results=[],
            status='em execução',
        )
        db.add(job)
        db.commit()

        # Step 1: diagnostico
        r_diag = run_tool(db, comp, job, 'diagnostico', tmp_path)
        job.results = [*job.results, r_diag]

        # Step 2: nrs (consumes diagnostico)
        r_nrs = run_tool(db, comp, job, 'nrs', tmp_path)
        assert 'diagnostico' in r_nrs['context_used']
        assert 'document_gaps' in r_nrs['data']
        job.results = [*job.results, r_nrs]

        # Step 3: auditoria (consumes diagnostico + nrs via JobContext)
        r_aud = run_tool(db, comp, job, 'auditoria', tmp_path)
        assert {'diagnostico', 'nrs'} <= set(r_aud['context_used'])
        assert any('NR-12' in q for q in r_aud['data']['questions_sample'])
        job.results = [*job.results, r_aud]

        # Step 4: nc_5w2h with blocking quality_gate retry!
        # Attempt 1 invents 'Portaria INMETRO 999:2026' (blocked!) -> Attempt 2 fixes it -> 'aguardando revisão'
        bad_nc = {
            'findings': [{
                'title': 'Ausência de registro de inspeção periódica',
                'description': 'Não foram localizados registros atualizados de inspeção conforme Portaria INMETRO 999:2026.',
                'kind': 'não conformidade',
                'severity': 'alta',
                'criterion': 'ISO 9001:2015',
                'evidence_summary': 'Amostra documental sem formulário preenchido de inspeção.',
                'source_ids': [1],
                'root_cause_hypothesis': 'Ausência de rotina padronizada de arquivamento de inspeções.',
                'action_5w2h': {
                    'what': 'Implantar checklist digital de inspeção periódica',
                    'why': 'Garantir rastreabilidade e retenção de evidências de controle documental',
                    'where': 'Linha de montagem e setor da qualidade',
                    'when': '2026-12-20',
                    'who': 'Coordenação de Qualidade',
                    'how': 'Definir modelo padrão, treinar inspetores e auditar aderência semanalmente',
                    'how_much': 'R$ 0 (recurso interno)',
                },
            }],
            'uncertainties': ['Confirmar se há registros em arquivo físico fora da amostra.'],
        }
        good_nc = json.loads(json.dumps(bad_nc))
        good_nc['findings'][0]['description'] = 'Não foram localizados registros atualizados de inspeção conforme ISO 9001:2015.'

        calls = _mock_model(monkeypatch, [bad_nc, good_nc])
        r_nc = run_tool(db, comp, job, 'nc_5w2h', tmp_path)
        assert len(calls) == 2
        assert 'JobContext' in calls[0]['prompt']
        assert 'CORREÇÃO OBRIGATÓRIA' in calls[1]['prompt']
        assert 'INMETRO 999:2026' in calls[1]['prompt']
        assert r_nc['review_state'] == 'aguardando revisão'
        assert r_nc['quality_warnings'] == []
        assert r_nc['quality_gate']['retried'] is True
        assert r_nc['quality_gate']['resolved_on_retry'] is True
        assert len(r_nc['data']['finding_drafts']) == 1
        assert len(r_nc['data']['corrective_action_drafts']) == 1
        assert r_nc['data']['finding_drafts'][0]['document_id'] == doc.id
        assert 'What (O quê):' in r_nc['data']['corrective_action_drafts'][0]['evidence_note']
        assert 'How much (Quanto custa):' in r_nc['data']['corrective_action_drafts'][0]['evidence_note']

        # Materialize approved nc_5w2h draft into real Finding & CorrectiveAction rows and export audit DOCX/PDF
        fid = materialize_draft(db, comp, job, r_nc)
        db.commit()
        finding = db.get(Finding, fid)
        actions = db.scalars(select(CorrectiveAction).where(CorrectiveAction.finding_id == fid)).all()
        assert finding is not None and len(actions) == 1
        assert actions[0].due_date == '2026-12-20'

        plan_obj = db.get(AuditPlan, r_aud['data']['plan_id'])
        checks = db.scalars(select(AuditCheck).where(AuditCheck.plan_id == plan_obj.id)).all()
        docx_bytes, docx_mime = audit_export(comp, plan_obj, checks, [doc], 'docx', findings=[finding], actions=actions)
        pdf_bytes, pdf_mime = audit_export(comp, plan_obj, checks, [doc], 'pdf', findings=[finding], actions=actions)
        assert len(docx_bytes) > 500 and 'wordprocessingml' in docx_mime
        assert len(pdf_bytes) > 500 and pdf_mime == 'application/pdf'

        job.results = [*job.results, r_nc]

        # Step 5: sintese_executiva (deterministic mode when providers empty)
        job_det = ConsultationJob(
            company_id=comp.id,
            request_text=job.request_text,
            options={**job.options, 'providers': []},
            steps=job.steps,
            results=job.results,
            status='em execução',
        )
        r_syn = run_tool(db, comp, job_det, 'sintese_executiva', tmp_path)
        assert set(r_syn['context_used']) == {'diagnostico', 'nrs', 'auditoria', 'nc_5w2h'}
        assert r_syn['data']['deliverables']
        assert r_syn['data']['key_findings']
        assert r_syn['data']['next_steps']
        assert any('Agente 01' in a for a in r_syn['data']['agents_covered'])
        assert any('Agente 02' in a for a in r_syn['data']['agents_covered'])

        # Persistent quality gate violation after retry -> review_state='requer_correcao' and blocks materialize_draft
        _mock_model(monkeypatch, [bad_nc, bad_nc])
        r_nc_blocked = run_tool(db, comp, job, 'nc_5w2h', tmp_path)
        assert r_nc_blocked['review_state'] == 'requer_correcao'
        assert r_nc_blocked['quality_warnings']
        assert r_nc_blocked['quality_gate']['attempts'] == 2
        assert r_nc_blocked['quality_gate']['resolved_on_retry'] is False
        with pytest.raises(ValueError, match='bloqueado pelo Quality Gate'):
            materialize_draft(db, comp, job, r_nc_blocked)
    finally:
        db.close()


def test_quality_gate_keeps_warm_local_provider_on_retry():
    from sgi.consultation import ProcessDraft, _run_with_quality_gate

    seen_opts = []
    bad_proc = {
        'processes': [{
            'name': 'Controle de Qualidade',
            'purpose': 'Garantir conformidade segundo ISO 9001:2015 nos registros internos.',
            'inputs': ['Pedido'],
            'outputs': ['Registro'],
            'responsible_hypothesis': 'Coordenação',
            'risk_hypotheses': ['Falha de registro'],
            'indicators_suggested': ['Conformidade'],
            'source_ids': [],
        }],
        'uncertainties': ['Confirmar rotina'],
    }
    good_proc = {
        'processes': [
            {**bad_proc['processes'][0], 'name': 'Processo 1', 'purpose': 'Garantir conformidade dos registros operacionais conforme documento.'},
            {**bad_proc['processes'][0], 'name': 'Processo 2', 'purpose': 'Controlar inspeção em máquinas conforme manual interno.'},
            {**bad_proc['processes'][0], 'name': 'Processo 3', 'purpose': 'Monitorar indicadores mensais de produção e manutenção.'},
        ],
        'uncertainties': [],
    }

    def local_runner(schema, prompt, sources, opts, company):
        seen_opts.append(dict(opts))
        payload = bad_proc if len(seen_opts) == 1 else good_proc
        return payload, {'provider': 'ollama-primary', 'model': 'qwen3.5:4b', 'local': True}

    _, _, warnings, state, qg = _run_with_quality_gate(
        ProcessDraft, 'Mapeie processos', [], {'native_context': True}, None, call_fn=local_runner
    )
    assert state == 'aguardando revisão' and not warnings and qg['resolved_on_retry']
    assert 'retry_after_provider' not in seen_opts[1]

    cloud_opts = []

    def cloud_runner(schema, prompt, sources, opts, company):
        cloud_opts.append(dict(opts))
        payload = bad_proc if len(cloud_opts) == 1 else good_proc
        return payload, {'provider': 'cloud-primary', 'model': 'gpt-x', 'local': False}

    _run_with_quality_gate(
        ProcessDraft, 'Mapeie processos', [], {'native_context': True}, None, call_fn=cloud_runner
    )
    assert cloud_opts[1].get('retry_after_provider') == 'cloud-primary'
