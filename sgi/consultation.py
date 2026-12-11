"""Controlled execution: typed model output, source allowlist, cooperative JobContext and durable steps.
No arbitrary shell, network browsing or model-selected database writes.
"""
from __future__ import annotations
import json, os, re, hashlib, difflib, inspect
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, Field, ConfigDict, create_model
from sqlalchemy import select
import httpx
from .models import (
    Document, DocumentPassage, Requirement, AuditPlan, AuditCheck,
    Course, Indicator, Measurement, FormTemplate, AuthorizedCriterion, CriterionAssessment,
)
from .evidence import normalize
from .norms import OFFICIAL
from .analytics import calculate

TOOLS = {
    'normas_fontes': 'Consultar páginas oficiais das NRs',
    'pesquisa_empresa': 'Investigar site institucional público',
    'perfil_dados': 'Perfil de arquivos e planilhas',
    'bi_auto': 'Estatísticas mensais automáticas',
    'pesquisa': 'Capturar fontes oficiais públicas (MTE)',
    'matriz': 'Matriz de critérios autorizados e evidências',
    'analise': 'Análise inteligente de critérios e evidências (IA local)',
    'processos': 'Mapeamento de processos e riscos',
    'diagnostico': 'Diagnóstico documental e plano de investigação',
    'nrs': 'Matriz preliminar de investigação das NRs',
    'auditoria': 'Criar plano de auditoria e checklist de evidências',
    'nc_5w2h': 'Não conformidades e plano de ação 5W2H',
    'procedimento': 'Redigir procedimento personalizado',
    'indicadores': 'Calcular indicador a partir de CSV/XLSX',
    'formulario': 'Criar formulário preenchível',
    'curso': 'Desenvolver curso e materiais',
    'revisoes': 'Comparar duas revisões documentais',
    'implantacao_sgi': 'Plano de implantação SGI, cronograma PDCA e melhoria',
    'sipoc_bpmn': 'Mapa SIPOC, interdependências e fluxograma BPMN 2.0',
    'capa_8d': 'Investigação de causas (5 Porquês, Ishikawa 6M) e CAPA 8D',
    'riscos_fmea': 'Matriz de riscos, oportunidades e FMEA (AIAG-VDA)',
    'spc_msa': 'Análise estatística SPC (CEP) e MSA (Gauge R&R)',
    'gro_pgr': 'Inventário preliminar de riscos (GRO/PGR), controles e capacitação SST',
    'inspecao_sst': 'Roteiro e checklist contextualizado de inspeção SST',
    'incidente_sst': 'Investigação de incidentes/acidentes de trabalho e medidas de controle',
    'cruzamento_dados': 'Cruzamento multi-fonte, validação de chaves, unidades e linhagem celular',
    'consulta_documental': 'Consulta fundamentada, busca híbrida, duplicidades e comparação de documentos',
    'preencher_modelo': 'Preenchimento automático de modelos DOCX editáveis',
    'anonimizacao_lgpd': 'Anonimização LGPD de dados pessoais (PII) com relatório de auditoria',
    'sintese_executiva': 'Síntese executiva consolidada dos agentes',
}
AI_TOOLS = {'procedimento', 'formulario', 'curso', 'analise', 'processos', 'nc_5w2h'}


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class IntentPlan(Strict):
    objectives: list[Literal['qualidade', 'seguranca', 'dados', 'treinamento']] = Field(min_length=1, max_length=4)
    form: bool = False
    procedure: bool = False
    tools: list[Literal[
        'pesquisa_empresa', 'pesquisa', 'normas_fontes', 'diagnostico', 'perfil_dados',
        'bi_auto', 'indicadores', 'matriz', 'processos', 'analise', 'nrs',
        'auditoria', 'nc_5w2h', 'procedimento', 'formulario', 'curso',
        'implantacao_sgi', 'sipoc_bpmn', 'capa_8d', 'riscos_fmea', 'spc_msa',
        'gro_pgr', 'inspecao_sst', 'incidente_sst',
        'cruzamento_dados', 'consulta_documental', 'preencher_modelo', 'anonimizacao_lgpd',
        'sintese_executiva',
    ]] = Field(default_factory=list, max_length=16)
    course_hours: float | None = Field(default=None, gt=0, le=40)
    nc_5w2h: bool = False
    synthesis: bool = False


class CoordinatorPlan(IntentPlan):
    """Structured AI coordinator plan for natural-language multiagent requests."""
    rationale: str = Field(default='', max_length=400)


class Plan(Strict):
    tools: list[Literal[
        'diagnostico', 'nrs', 'auditoria', 'nc_5w2h', 'procedimento', 'indicadores',
        'formulario', 'curso', 'revisoes', 'matriz', 'analise', 'processos', 'pesquisa',
        'implantacao_sgi', 'sipoc_bpmn', 'capa_8d', 'riscos_fmea', 'spc_msa',
        'gro_pgr', 'inspecao_sst', 'incidente_sst',
        'cruzamento_dados', 'consulta_documental', 'preencher_modelo', 'anonimizacao_lgpd', 'sintese_executiva',
    ]] = Field(min_length=1, max_length=16)


class Section(Strict):
    heading: str = Field(min_length=3, max_length=180)
    text: str = Field(min_length=35, max_length=6000)
    source_ids: list[int] = Field(max_length=30)


class Procedure(Strict):
    title: str = Field(min_length=5, max_length=180)
    sections: list[Section] = Field(min_length=4, max_length=12)
    uncertainties: list[str] = Field(max_length=20)


class Module(Strict):
    title: str = Field(min_length=5, max_length=160)
    content: str = Field(min_length=180, max_length=6000)
    source_ids: list[int] = Field(max_length=30)


class Question(Strict):
    question: str = Field(min_length=10, max_length=600)
    answer: str = Field(min_length=1, max_length=1200)
    rationale: str = Field(min_length=25, max_length=1200)
    source_ids: list[int] = Field(max_length=30)


class CourseDraft(Strict):
    title: str = Field(min_length=5, max_length=180)
    audience: str = Field(min_length=3, max_length=180)
    objectives: str = Field(min_length=25, max_length=5000)
    prerequisites: str = Field(min_length=3, max_length=2000)
    duration_hours: float = Field(gt=0, le=1000, allow_inf_nan=False)
    modules: list[Module] = Field(min_length=2, max_length=16)
    questions: list[Question] = Field(min_length=3, max_length=40)
    promotional_text: str = Field(min_length=45, max_length=3000)
    uncertainties: list[str] = Field(max_length=20)


class AssessmentItem(Strict):
    criterion_id: int
    observation: str = Field(min_length=20, max_length=3000)
    source_ids: list[int] = Field(max_length=30)
    next_action: str = Field(min_length=15, max_length=1000)


class AssessmentDraft(Strict):
    items: list[AssessmentItem] = Field(min_length=1, max_length=30)
    uncertainties: list[str] = Field(max_length=30)


def assessment_schema(criterion_ids):
    ids = tuple(criterion_ids)
    item = create_model('AssessmentItem', __base__=AssessmentItem,
                        criterion_id=(Literal[ids], ...),
                        observation=(str, Field(min_length=20, max_length=800)),
                        next_action=(str, Field(min_length=15, max_length=400)))
    return create_model('AssessmentDraft', __base__=AssessmentDraft,
                        items=(list[item], Field(min_length=len(ids), max_length=len(ids))))


class ProcessItem(Strict):
    name: str = Field(min_length=3, max_length=180)
    purpose: str = Field(min_length=20, max_length=1000)
    inputs: list[str] = Field(min_length=1, max_length=15)
    outputs: list[str] = Field(min_length=1, max_length=15)
    responsible_hypothesis: str = Field(min_length=3, max_length=180)
    risk_hypotheses: list[str] = Field(min_length=1, max_length=15)
    indicators_suggested: list[str] = Field(max_length=15)
    source_ids: list[int] = Field(max_length=30)


class ProcessDraft(Strict):
    processes: list[ProcessItem] = Field(min_length=1, max_length=20)
    uncertainties: list[str] = Field(max_length=30)


class Condition(Strict):
    field: str = Field(
        pattern=r'^f_[1-9][0-9]*$',
        description='Identificador posicional f_N de um campo anterior do tipo yesno ou choice.',
    )
    equals: str = Field(min_length=1, max_length=100, description='Uma opção exata do campo anterior, incluindo sim ou não para yesno.')


class FormField(Strict):
    label: str = Field(min_length=2, max_length=90)
    type: Literal['text', 'textarea', 'number', 'date', 'yesno', 'choice', 'document']
    required: bool
    options: list[str] = Field(default_factory=list, max_length=30, description='Use opções apenas para choice. No tipo yesno, sim e não são implícitos.')
    condition: Condition | None = Field(
        default=None,
        description='Use null para um campo sempre visível. Uma condição só pode apontar para outra pergunta anterior.',
    )


class FormDraft(Strict):
    title: str = Field(min_length=5, max_length=150)
    fields: list[FormField] = Field(min_length=1, max_length=50)
    uncertainties: list[str] = Field(max_length=20)


class Action5W2H(Strict):
    what: str = Field(min_length=5, max_length=300)
    why: str = Field(min_length=10, max_length=600)
    where: str = Field(min_length=3, max_length=200)
    when: str = Field(min_length=3, max_length=120)
    who: str = Field(min_length=3, max_length=160)
    how: str = Field(min_length=10, max_length=1000)
    how_much: str = Field(min_length=2, max_length=200)


class FindingDraftItem(Strict):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=20, max_length=2000)
    kind: Literal['não conformidade', 'observação', 'oportunidade de melhoria']
    severity: Literal['alta', 'média', 'baixa']
    criterion: str = Field(min_length=3, max_length=300)
    evidence_summary: str = Field(min_length=10, max_length=1000)
    source_ids: list[int] = Field(max_length=30)
    root_cause_hypothesis: str = Field(min_length=10, max_length=1000)
    action_5w2h: Action5W2H


class NC5W2HDraft(Strict):
    findings: list[FindingDraftItem] = Field(min_length=1, max_length=20)
    uncertainties: list[str] = Field(max_length=20)


class ExecutiveSynthesisDraft(Strict):
    executive_summary: str = Field(min_length=40, max_length=4000)
    agents_covered: list[str] = Field(min_length=1, max_length=8)
    deliverables: list[str] = Field(min_length=1, max_length=25)
    key_findings: list[str] = Field(min_length=1, max_length=25)
    critical_pendencies: list[str] = Field(max_length=25)
    next_steps: list[str] = Field(min_length=1, max_length=20)
    uncertainties: list[str] = Field(max_length=20)


def provider_signature(p):
    fields = [p['base_url'], p['model'], p['local'], p['key_env']]
    if p.get('api_style', 'compatible') != 'compatible':
        fields.append(p['api_style'])
    return fields


def configured_providers(folder=None, *, explicit=None):
    """Administrator-defined providers. No provider/model supplied by the LLM or documents."""
    raw = os.environ.get('SGI_PROVIDERS_JSON', '')
    if explicit is not None:
        providers = explicit
    elif raw:
        providers = json.loads(raw)
    elif os.environ.get('SGI_AI_BASE_URL') and os.environ.get('SGI_AI_MODEL'):
        providers = [{
            'name': 'configurado',
            'base_url': os.environ['SGI_AI_BASE_URL'],
            'model': os.environ['SGI_AI_MODEL'],
            'key_env': 'SGI_AI_API_KEY',
            'local': os.environ.get('SGI_AI_EXTERNAL', '0') != '1',
            'api_style': os.environ.get('SGI_AI_STYLE', 'compatible'),
        }]
    elif folder is not None:
        from .provider_settings import load
        providers = load(folder)
    else:
        providers = []
    if not isinstance(providers, list) or len(providers) > 24:
        raise ValueError('Configuração de provedores inválida')
    if explicit is None and not raw and not os.environ.get('SGI_AI_BASE_URL') and os.environ.get('OPENROUTER_API_KEY'):
        from .cloud_gate import OPENROUTER, official_origin
        if not any(isinstance(p, dict) and official_origin(p.get('base_url', ''), OPENROUTER) for p in providers):
            providers = [*providers, {'name': 'openrouter-env', 'base_url': OPENROUTER,
                'model': 'openrouter/free', 'key_env': 'OPENROUTER_API_KEY', 'local': False}]
    checked = []
    for p in providers:
        if not isinstance(p, dict) or not all(isinstance(p.get(k), str) and p[k] for k in ('name', 'base_url', 'model', 'key_env')) or type(p.get('local')) is not bool:
            raise ValueError('Provedor inválido')
        u = urlparse(p['base_url'])
        loop = u.hostname in ('127.0.0.1', 'localhost', '::1')
        if u.username or u.password or u.query or u.fragment or not u.hostname:
            raise ValueError('URL de provedor inválida')
        if p['local'] and (not loop or u.scheme not in ('http', 'https')):
            raise ValueError('Provedor local deve usar loopback')
        if not p['local'] and (u.scheme != 'https' or loop):
            raise ValueError('Provedor externo exige HTTPS')
        if p.get('api_style', 'compatible') not in ('compatible', 'ollama', 'openai-responses', 'anthropic'):
            raise ValueError('Protocolo de IA inválido')
        if p.get('api_style') == 'ollama' and (not p['local'] or u.path.rstrip('/') not in ('', '/v1')):
            raise ValueError('Ollama nativo exige endereço local raiz ou /v1')
        if p.get('api_style') == 'openai-responses' and (p['local'] or u.hostname != 'api.openai.com'):
            raise ValueError('O protocolo Responses exige o endpoint oficial da OpenAI')
        if any(q['name'] == p['name'] for q in checked):
            raise ValueError('Nome de provedor duplicado')
        checked.append(p)
    return checked


def plan_with_ai(
    objective: str,
    prompt: str,
    *,
    docs=None,
    criteria=None,
    metric: dict | None = None,
    research: bool = False,
    site: str = '',
    folder=None,
    providers: list[dict] | None = None,
    company=None,
    options: dict | None = None,
    call_fn=None,
    client_factory=httpx.Client,
):
    """Run structured AI coordinator planning (CoordinatorPlan) on any natural-language request."""
    prompt_clean = (prompt or '').strip()
    if not prompt_clean:
        return None
    base_opts = dict(options or {})
    if call_fn is None:
        try:
            configured = providers if providers is not None else configured_providers(folder)
        except ValueError:
            return None
        local_only = base_opts.get('local_only')
        if local_only is None:
            can_cloud = bool(
                base_opts.get('allow_external')
                and getattr(company, 'external_ai_allowed', False)
                and all(getattr(d, 'confidentiality', 'local') == 'público' for d in (docs or []))
            )
            local_only = not can_cloud
        usable = [p for p in configured if (p.get('local') or not local_only)]
        if not usable:
            return None
        plan_opts = {
            'providers': [p['name'] for p in usable],
            'provider_snapshot': {p['name']: provider_signature(p) for p in usable},
            '_data_dir': folder,
            'local_only': local_only,
            'allow_external': bool(base_opts.get('allow_external') and not local_only),
            'source_ai_authorized': True,
            'task_profile': 'planning',
        }
    else:
        plan_opts = {**base_opts, 'task_profile': 'planning'}

    from types import SimpleNamespace
    target_company = company if company is not None else SimpleNamespace(external_ai_allowed=False)
    has_sheets = any(str(getattr(d, 'filename', '')).lower().endswith(('.csv', '.xlsx')) for d in (docs or []))
    tools_desc = '\n'.join(f'- {k}: {v}' for k, v in TOOLS.items())
    planner_prompt = (
        'Você é o coordenador de planejamento do Portal SGI. Analise livremente o pedido em linguagem natural '
        'e selecione APENAS os objetivos e ferramentas realmente solicitados como entregáveis '
        '(temas citados apenas como assunto dentro de um treinamento não devem gerar entregas separadas).\n'
        f'Objetivo inicial selecionado na interface: {objective}\n'
        f'Contexto disponível: documentos={len(docs or [])}, planilhas={has_sheets}, '
        f'criterios_iso={len(criteria or [])}, metrica_configurada={bool((metric or {}).get("document_id"))}, '
        f'pesquisa_publica={bool(research)}, site={bool(site)}.\n'
        f'Ferramentas disponíveis:\n{tools_desc}\n'
        'Se o pedido solicitar curso/treinamento/capacitação e mencionar carga horária (mesmo por extenso, '
        'como "quatro horas", "meio período", "um dia inteiro"), preencha course_hours em horas decimais (1 a 40). '
        'Marque nc_5w2h=true quando pedir plano de ação 5W2H/não conformidades e synthesis=true para pedidos '
        'multiagente ou consolidação executiva.\n'
        f'Pedido do consultor: {prompt_clean}'
    )
    runner = call_fn or call_model
    try:
        if call_fn is not None:
            result, _ = runner(CoordinatorPlan, planner_prompt, [], plan_opts, target_company)
        else:
            result, _ = runner(CoordinatorPlan, planner_prompt, [], plan_opts, target_company, client_factory=client_factory)
        return CoordinatorPlan.model_validate(result).model_dump()
    except (ValueError, RuntimeError, httpx.HTTPError, OSError, TypeError):
        return None


def call_model(schema, prompt, sources, options, company, *, client_factory=httpx.Client, profile=None, is_cancelled=None, on_progress=None, vision_image=None):
    """Local-first; external fallback only on explicitly selected, authorized public material.
    A failed/malformed model response is never stored as a successful draft.
    """
    if sources and not options.get('source_ai_authorized'):
        raise ValueError('Confirme a autorização de uso do material por IA')
    providers = configured_providers(options.get('_data_dir'))
    selected = options.get('providers', [])
    if not selected:
        raise ValueError('Nenhum provedor selecionado para este trabalho')
    providers = [p for p in providers if p['name'] in selected]
    snapshot = options.get('provider_snapshot')
    changed = [p for p in providers if snapshot is not None and snapshot.get(p['name']) != provider_signature(p)]
    if options.get('native_context') and snapshot is not None:
        providers = [p for p in providers if p not in changed]
        if not providers:
            raise ValueError('Os modelos autorizados para este trabalho ficaram indisponíveis; prepare um novo trabalho.')
    elif changed:
        raise ValueError('Configuração de provedor mudou; prepare um novo trabalho')
    elif len(providers) != len(set(selected)):
        raise ValueError('Provedor selecionado não existe mais')
    from .ai_router import route_call
    cancel_cb = is_cancelled if is_cancelled is not None else options.get('_is_cancelled')
    progress_cb = on_progress if on_progress is not None else options.get('_on_progress')
    read_timeout = float(options.get('read_timeout') or (240.0 if any(p.get('local') for p in providers) else 45.0))
    call_timeout = httpx.Timeout(connect=10.0, read=read_timeout, write=30.0, pool=10.0)
    return route_call(
        schema,
        prompt,
        sources,
        {**options, 'prefer_cloud': bool(options.get('native_context') and options.get('allow_external'))},
        company,
        providers,
        profile=profile,
        client_factory=client_factory,
        is_cancelled=cancel_cb,
        on_progress=progress_cb,
        timeout=call_timeout,
        vision_image=vision_image,
    )


MAX_JOB_DOCUMENTS = 30


def resolve_docs(db, company_id, ids, folder, *, current=True, scope_id=None):
    if len(ids) > MAX_JOB_DOCUMENTS or len(set(ids)) != len(ids):
        raise ValueError(f'Selecione até {MAX_JOB_DOCUMENTS} documentos distintos')
    docs = []
    for i in ids:
        doc = db.get(Document, i)
        if not doc or doc.company_id != company_id or doc.scope_id != scope_id or (current and not doc.is_current):
            raise ValueError('Documento fora da empresa, do escopo selecionado ou da revisão vigente')
        path = folder / 'uploads' / doc.storage_name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != doc.sha256:
            raise ValueError('Integridade documental não confirmada')
        docs.append(doc)
    return docs


def public_job_authorization(db, company, job, docs):
    """Check current Windows-base consent before each remote dispatch."""
    from sqlalchemy.orm import Session
    from .models import Company, ConsultationJob

    company_id, scope, job_id, token = company.id, job.scope_id, job.id, job.run_token
    revisions = {doc.id: doc.sha256 for doc in docs}

    def check():
        with Session(db.get_bind()) as fresh:
            owner = fresh.get(Company, company_id)
            saved = fresh.get(ConsultationJob, job_id)
            if (not owner or not owner.external_ai_allowed or not saved or saved.company_id != company_id
                    or saved.scope_id != scope or saved.run_token != token or not saved.options.get('allow_external')
                    or set(saved.options.get('document_ids', ())) != revisions.keys()):
                return False
            if not revisions:
                return True
            rows = fresh.scalars(select(Document).where(
                Document.company_id == company_id, Document.scope_id == scope,
                Document.id.in_(revisions), Document.is_current.is_(True),
                Document.confidentiality == 'público',
            ))
            return {doc.id: doc.sha256 for doc in rows} == revisions

    return check


_STOPWORDS = {'para', 'com', 'uma', 'dos', 'das', 'que', 'por', 'sobre', 'este', 'esta', 'como', 'mais', 'pelo', 'pela'}


def _query_terms(text: str) -> set[str]:
    return set(re.findall(r'\w{3,}', normalize(text or ''))) - _STOPWORDS


def _prompt_sources(documents, research, query, *, max_sources=12):
    words = _query_terms(query)
    seen_text = set()
    ranked_research = []
    for source in research:
        normalized = normalize(source['text'])
        if normalized in seen_text:
            continue
        seen_text.add(normalized)
        title = normalize(source['title'])
        relevance = sum(word in normalized for word in words) + sum(word in title for word in words)
        if relevance or not documents:
            ranked_research.append((relevance, source))
    ranked_research.sort(key=lambda row: row[0], reverse=True)
    public = [source for _, source in ranked_research]
    public_reserve = min(len(public), max(1, max_sources // 3))
    private = documents[:max_sources - public_reserve]
    return [dict(source, text=source['text'][:900])
            for source in private + public[:max_sources - len(private)]]


def select_sources(db, docs, query, semantic_model=None, *, query_focus='', excluded_methods=(), required_ids=()):
    """Bounded retrieval, balanced across selected documents and parametrized by tool query_focus."""
    base_words = _query_terms(query)
    focus_words = _query_terms(query_focus)
    effective_query = f'{query_focus} {query}'.strip() if query_focus else (query or '')
    candidates, requested = [], []
    for doc in docs:
        records = db.scalars(
            select(DocumentPassage)
            .where(DocumentPassage.company_id == doc.company_id, DocumentPassage.document_id == doc.id)
            .order_by(DocumentPassage.position)
        ).all()

        def score_passage(p):
            body = normalize(p.body)
            focus_hits = sum(w in body for w in focus_words)
            base_hits = sum(w in body for w in base_words)
            return -(focus_hits * 2 + base_hits)

        if excluded_methods:
            records = [
                p for p in records
                if not p.location.endswith(excluded_methods)
            ]
        scored = sorted(records, key=score_passage)
        limit = max(1, (60 if semantic_model else 30) // max(1, len(docs)))
        for index, p in enumerate(scored):
            target = requested if p.id in required_ids else candidates if index < limit else None
            if target is None:
                continue
            target.append({
                'id': p.id,
                'document_id': doc.id,
                'title': doc.title,
                'location': p.location,
                'text': p.body[:1150],
                'edition': doc.edition,
                'sha256': doc.sha256,
                'confidentiality': doc.confidentiality,
            })
    if semantic_model:
        from .semantic import rerank
        candidates, used = rerank(effective_query, candidates, semantic_model)
        for source in candidates:
            source['retrieval'] = 'semantica local' if used else 'textual (fallback)'
        first = {}
        for source in candidates:
            first.setdefault(source['document_id'], source)
        chosen = list(first.values())[:30]
        ids = {source['id'] for source in chosen}
        chosen.extend(source for source in candidates if source['id'] not in ids)
        return chosen[:30]
    return requested + candidates[:30]


# Independent, cautious semantic rules over explicitly declared or observed activity facts.
ACTIVITY_HINTS = {
    'NR-10': 'eletricidade',
    'NR-11': 'movimentação de materiais',
    'NR-12': 'máquinas',
    'NR-13': 'equipamentos pressurizados',
    'NR-14': 'fornos',
    'NR-18': 'construção',
    'NR-19': 'explosivos',
    'NR-20': 'inflamáveis',
    'NR-21': 'trabalho ao ar livre',
    'NR-22': 'mineração',
    'NR-25': 'resíduos industriais',
    'NR-29': 'porto',
    'NR-30': 'aquaviário',
    'NR-31': 'rural',
    'NR-32': 'saúde',
    'NR-33': 'espaço confinado',
    'NR-34': 'naval',
    'NR-35': 'altura',
    'NR-36': 'abate',
    'NR-37': 'plataforma de petróleo',
    'NR-38': 'limpeza urbana',
}
GENERAL = {'NR-01', 'NR-03', 'NR-04', 'NR-05', 'NR-06', 'NR-07', 'NR-08', 'NR-09', 'NR-15', 'NR-16', 'NR-17', 'NR-23', 'NR-24', 'NR-26', 'NR-28'}

_AGENT_BY_TOOL = {
    'pesquisa_empresa': 'Coordenador',
    'diagnostico': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'matriz': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'processos': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'analise': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'auditoria': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'nc_5w2h': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'procedimento': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'revisoes': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'implantacao_sgi': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'sipoc_bpmn': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'capa_8d': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'riscos_fmea': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'spc_msa': 'Agente 01 (ISO/Qualidade/Auditoria)',
    'pesquisa': 'Agente 02 (SST/NRs)',
    'normas_fontes': 'Agente 02 (SST/NRs)',
    'nrs': 'Agente 02 (SST/NRs)',
    'gro_pgr': 'Agente 02 (SST/NRs)',
    'inspecao_sst': 'Agente 02 (SST/NRs)',
    'incidente_sst': 'Agente 02 (SST/NRs)',
    'perfil_dados': 'Agente 03 (Dados/BI/Formulários)',
    'bi_auto': 'Agente 03 (Dados/BI/Formulários)',
    'indicadores': 'Agente 03 (Dados/BI/Formulários)',
    'formulario': 'Agente 03 (Dados/BI/Formulários)',
    'cruzamento_dados': 'Agente 03 (Dados/BI/Formulários)',
    'consulta_documental': 'Agente 03 (Dados/BI/Formulários)',
    'preencher_modelo': 'Agente 03 (Dados/BI/Formulários)',
    'curso': 'Agente 04 (Ensino/Treinamento)',
    'sintese_executiva': 'Coordenador',
}


def _compact_step_result(tool_name: str, result_entry: dict) -> dict | None:
    data = result_entry.get('data') or {}
    if not isinstance(data, dict):
        return None
    if tool_name == 'pesquisa_empresa':
        captures = [item for item in data.get('captures',()) if not item.get('identity_mismatch')]
        profile = data.get('profile') or {}
        return {
            'captures': [
                {'url': c.get('url', ''), 'title': c.get('title', ''), 'excerpt': str(c.get('text', ''))[:400],
                 'classificação':c.get('kind','declaração institucional')}
                for c in captures[:4]
            ],
            'observações públicas': [{k:x[k] for k in ('topic','value','kind','scope')} for x in profile.get('claims',())
                                     if x['kind'] in ('informação pública cadastral','declaração institucional','informação pública')
                                     and x['scope']!='fonte com identidade divergente'][:10],
            'lacunas': profile.get('questions',[]),
            'limitations': (data.get('limitations') or [])[:4],
        }
    if tool_name == 'diagnostico':
        checks = data.get('checks') or []
        return {
            'profile': data.get('profile') or {},
            'areas_with_hits': [c.get('area') for c in checks if c.get('source_ids')],
            'areas_without_evidence': [c.get('area') for c in checks if not c.get('source_ids')],
        }
    if tool_name == 'perfil_dados':
        rows = data.get('rows') or []
        return {
            'files': [
                {
                    'filename': r.get('filename', ''),
                    'rows': r.get('rows', 0),
                    'period_columns': [c['name'] for c in r.get('columns', []) if c.get('period')],
                    'numeric_columns': [c['name'] for c in r.get('columns', []) if c.get('numeric') and not c.get('period')][:8],
                }
                for r in rows[:6] if 'error' not in r
            ],
        }
    if tool_name == 'bi_auto':
        series = data.get('series') or []
        return {
            'series': [
                {
                    'filename': s.get('filename', ''),
                    'column': s.get('column', ''),
                    'period_column': s.get('period_column', ''),
                    'operation': s.get('operation', ''),
                    'periods': len(s.get('measurements') or []),
                    'latest': (s.get('measurements') or [{}])[-1],
                }
                for s in series[:10]
            ],
            'issues_count': len(data.get('issues') or []),
        }
    if tool_name == 'indicadores':
        return {
            'indicator_id': data.get('indicator_id'),
            'operation': data.get('operation'),
            'measurements_count': len(data.get('measurements') or []),
            'latest': (data.get('measurements') or [{}])[-1],
        }
    if tool_name == 'matriz':
        rows = data.get('rows') or []
        return {
            'criteria': [
                {
                    'criterion_id': r.get('criterion_id'),
                    'reference': r.get('reference', ''),
                    'edition': r.get('edition', ''),
                    'code': r.get('code', ''),
                    'summary': str(r.get('summary', ''))[:180],
                    'state': r.get('state', ''),
                    'human_assessment': r.get('human_assessment', ''),
                }
                for r in rows[:15]
            ],
        }
    if tool_name == 'processos':
        procs = data.get('processes') or []
        return {
            'processes': [
                {
                    'name': p.get('name', ''),
                    'purpose': str(p.get('purpose', ''))[:180],
                    'inputs': (p.get('inputs') or [])[:5],
                    'outputs': (p.get('outputs') or [])[:5],
                    'responsible_hypothesis': p.get('responsible_hypothesis', ''),
                    'risk_hypotheses': (p.get('risk_hypotheses') or [])[:4],
                    'indicators_suggested': (p.get('indicators_suggested') or [])[:4],
                }
                for p in procs[:10]
            ],
        }
    if tool_name == 'analise':
        items = data.get('items') or []
        return {
            'items': [
                {
                    'criterion_id': it.get('criterion_id'),
                    'observation': str(it.get('observation', ''))[:260],
                    'next_action': str(it.get('next_action', ''))[:180],
                    'source_ids': (it.get('source_ids') or [])[:6],
                }
                for it in items[:15]
            ],
            'uncertainties': (data.get('uncertainties') or [])[:5],
        }
    if tool_name in ('normas_fontes', 'pesquisa'):
        captures = data.get('captures') or []
        return {
            'captures': [
                {'nr_code': c.get('nr_code', ''), 'title': c.get('title', ''), 'url': c.get('url', '')}
                for c in captures[:10]
            ],
        }
    if tool_name == 'nrs':
        rows = data.get('rows') or []
        flagged = [
            {
                'code': r.get('code', ''),
                'title': r.get('title', ''),
                'state': r.get('state', ''),
                'declared': r.get('declared', ''),
                'clues': list(dict.fromkeys((r.get('profile_clues') or []) + (r.get('hint_clues') or [])))[:5],
                'documents_to_investigate': (r.get('documents_to_investigate') or [])[:4],
            }
            for r in rows
            if r.get('declared') == 'sim' or r.get('profile_clues') or r.get('hint_clues') or r.get('candidate_source_ids')
        ]
        summary = {'flagged_nrs': flagged[:15], 'total_nrs_evaluated': len(rows)}
        doc_gaps = data.get('document_gaps')
        if isinstance(doc_gaps, dict):
            summary['document_gaps'] = (doc_gaps.get('actionable_gaps') or [])[:10]
            if doc_gaps.get('summary'):
                summary['document_gaps_summary'] = doc_gaps['summary']
        elif isinstance(doc_gaps, list) and doc_gaps:
            summary['document_gaps'] = doc_gaps[:10]
        return summary
    if tool_name == 'auditoria':
        return {
            'plan_id': data.get('plan_id'),
            'checks': data.get('checks'),
            'state': data.get('state', ''),
            'questions_sample': (data.get('questions_sample') or [])[:8],
        }
    if tool_name == 'nc_5w2h':
        findings = data.get('findings') or []
        return {
            'findings': [
                {
                    'title': f.get('title', ''),
                    'kind': f.get('kind', ''),
                    'severity': f.get('severity', ''),
                    'criterion': f.get('criterion', ''),
                    'what': (f.get('action_5w2h') or {}).get('what', ''),
                    'who': (f.get('action_5w2h') or {}).get('who', ''),
                    'when': (f.get('action_5w2h') or {}).get('when', ''),
                }
                for f in findings[:10]
            ],
        }
    if tool_name == 'procedimento':
        return {
            'title': data.get('title', ''),
            'sections': [{'heading': s.get('heading', ''), 'text': (s.get('text') or '')[:320]}
                         for s in (data.get('sections') or [])[:8]],
        }
    if tool_name == 'formulario':
        return {
            'title': data.get('title', ''),
            'fields': [f.get('label', '') for f in (data.get('fields') or [])[:15]],
        }
    if tool_name == 'curso':
        return {
            'title': data.get('title', ''),
            'duration_hours': data.get('duration_hours'),
            'modules': [m.get('title', '') for m in (data.get('modules') or [])[:12]],
            'questions_count': len(data.get('questions') or []),
        }
    if tool_name == 'implantacao_sgi':
        return {
            'total_weeks': data.get('total_weeks'),
            'phases': [s.get('phase', '') for s in (data.get('schedule') or [])[:8]],
            'improvement_actions': (data.get('improvement_actions') or [])[:6],
        }
    if tool_name == 'sipoc_bpmn':
        return {
            'processes_count': len(data.get('sipoc') or []),
            'relationships_count': len(data.get('relationships') or []),
            'processes': [r.get('process', '') for r in (data.get('sipoc') or [])[:10]],
        }
    if tool_name == 'capa_8d':
        return {
            'cases_count': len(data.get('cases_8d') or []),
            'cases': [
                {'case_id': c.get('case_id'), 'finding': c.get('finding_title'), 'status': (c.get('d8_effectiveness_verification') or {}).get('status')}
                for c in (data.get('cases_8d') or [])[:8]
            ],
        }
    if tool_name == 'riscos_fmea':
        return {
            'summary': data.get('summary') or {},
            'top_risks': [
                {'process': r.get('process_step'), 'failure_mode': r.get('failure_mode'), 'ap': r.get('action_priority'), 'rpn': r.get('rpn')}
                for r in (data.get('fmea') or [])[:6]
            ],
        }
    if tool_name == 'spc_msa':
        return {
            'spc_count': len(data.get('spc') or []),
            'msa_count': len(data.get('msa') or []),
            'spc_summary': [{'label': s.get('label'), 'stable': s.get('stable'), 'cpk': (s.get('capability') or {}).get('cpk')} for s in (data.get('spc') or [])[:6]],
            'msa_summary': [{'label': m.get('label'), 'pct_grr': m.get('pct_grr'), 'ndc': m.get('ndc'), 'status': m.get('status')} for m in (data.get('msa') or [])[:4]],
        }
    if tool_name == 'gro_pgr':
        return {
            'establishment': data.get('establishment', ''),
            'summary': data.get('summary') or {},
            'top_risks': [
                {'nr': r.get('nr_code'), 'group': r.get('hazard_group'), 'level': r.get('risk_level'), 'state': r.get('epistemic_state')}
                for r in (data.get('risk_inventory') or [])[:8]
            ],
            'trainings': [t.get('training') for t in (data.get('training_needs') or [])[:8]],
        }
    if tool_name == 'inspecao_sst':
        return {
            'establishment': data.get('establishment', ''),
            'total_items': data.get('total_items', 0),
        }
    if tool_name == 'incidente_sst':
        return {
            'incidents': [
                {'id': x.get('incident_id'), 'title': x.get('title'), 'status': x.get('efficacy_status')}
                for x in (data.get('investigations') or [])[:6]
            ],
        }
    if tool_name == 'cruzamento_dados':
        return {
            'operation': data.get('operation'),
            'cardinality': data.get('cardinality'),
            'matched_keys': data.get('matched_keys'),
            'trend': data.get('trend'),
            'latest': (data.get('measurements') or [{}])[-1],
        }
    if tool_name == 'consulta_documental':
        return {
            'search_mode': data.get('search_mode'),
            'hits_count': len(data.get('evidence_hits') or []),
            'duplicates_count': (data.get('duplicates') or {}).get('total_alerts', 0),
        }
    if tool_name == 'preencher_modelo':
        return {
            'filled_files': [f.get('filename') for f in (data.get('filled_files') or [])[:5]],
        }
    return None


def build_job_context(job, tool: str) -> dict:
    """Cooperative handoff bus: builds compact structured context from upstream job.results for `tool`."""
    from .autonomy import TOOL_METADATA
    results = list(getattr(job, 'results', None) or [])
    planned = getattr(job, 'steps', None) or []
    if tool in planned:
        results = results[:planned.index(tool)]
    if tool == 'sintese_executiva':
        allowed_upstream = None
    else:
        specs = (getattr(job, 'options', None) or {}).get('step_specs') or []
        spec = next((entry for entry in specs if entry.get('tool') == tool), None)
        allowed_upstream = set((spec or TOOL_METADATA.get(tool, {})).get('consumes', []))

    handoff = {}
    upstream_data = {}
    authorized_parts = []
    upstream_warnings = []
    for entry in results:
        if not isinstance(entry, dict):
            continue
        src_tool = entry.get('tool')
        if not src_tool or src_tool == tool:
            continue
        if allowed_upstream is not None and src_tool not in allowed_upstream:
            continue
        if entry.get('review_state') not in ('requer_correcao', 'pendente de insumo'):
            if isinstance(entry.get('data'), dict):
                upstream_data[src_tool] = entry['data']
            compact = _compact_step_result(src_tool, entry)
            if compact is not None:
                handoff[src_tool] = compact
        if src_tool == 'matriz':
            for row in (entry.get('data') or {}).get('rows') or []:
                authorized_parts.append(f"{row.get('reference', '')} {row.get('edition', '')} {row.get('code', '')}")
        elif src_tool == 'nrs':
            for row in (entry.get('data') or {}).get('rows') or []:
                if row.get('candidate') or row.get('declared') == 'sim' or row.get('profile_clues') or row.get('hint_clues') or row.get('candidate_source_ids'):
                    authorized_parts.append(str(row.get('code', '')))
        elif src_tool in ('normas_fontes', 'pesquisa'):
            for cap in (entry.get('data') or {}).get('captures') or []:
                link_titles = ' '.join(
                    str(lnk.get('title', ''))
                    for lnk in (cap.get('candidate_text_links') or [])
                    if isinstance(lnk, dict)
                )
                authorized_parts.append(
                    f"{cap.get('nr_code', '')} {cap.get('title', '')} "
                    f"{cap.get('latest_portaria', '')} {cap.get('official_version', '')} {link_titles}"
                )
        if entry.get('quality_warnings'):
            upstream_warnings.append({
                'tool': src_tool,
                'review_state': entry.get('review_state', ''),
                'warnings': list(entry['quality_warnings']),
            })

    def shrink(value, text_limit, item_limit):
        if isinstance(value, str):
            return value[:text_limit]
        if isinstance(value, list):
            return [shrink(v, text_limit, item_limit) for v in value[:item_limit]]
        if isinstance(value, dict):
            return {k: shrink(v, text_limit, item_limit) for k, v in value.items() if v or v == 0}
        return value

    summary = {}
    if handoff:
        limit = (5900 - sum(len(key) + 5 for key in handoff)) // len(handoff)
        for key, value in handoff.items():
            for text_limit, item_limit in ((900, 12), (300, 6), (140, 3), (72, 2)):
                part = shrink(value, text_limit, item_limit)
                if len(json.dumps(part, ensure_ascii=False)) <= limit:
                    break
            else:
                part = {'resumo': json.dumps(part, ensure_ascii=False)[:limit//2]}
            summary[key] = part

    return {
        'tool': tool,
        'upstream_tools': list(handoff.keys()),
        'handoff': handoff,
        'upstream_data': upstream_data,
        'summary_text': json.dumps(summary, ensure_ascii=False) if summary else '',
        'authorized_hints': '\n'.join(p for p in authorized_parts if p.strip()),
        'upstream_warnings': upstream_warnings,
    }


def _match_hint(phrase: str, text_norm: str) -> bool:
    phrase_norm = normalize(phrase)
    if not phrase_norm or not text_norm:
        return False
    if re.search(r'(?<!\w)' + re.escape(phrase_norm) + r'(?!\w)', text_norm):
        return True
    # Match singular/plural stem for single-word hints (e.g. máquinas -> máquina)
    if ' ' not in phrase_norm and len(phrase_norm) >= 5 and phrase_norm.endswith('s'):
        stem = phrase_norm[:-1]
        if re.search(r'(?<!\w)' + re.escape(stem) + r's?(?!\w)', text_norm):
            return True
    return False


def _call_defensive(fn, *args, **kwargs):
    if not callable(fn):
        return None
    try:
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        filtered_kw = kwargs if has_varkw else {k: v for k, v in kwargs.items() if k in sig.parameters}
        pos_limit = len(args) if has_varargs else sum(
            1 for p in params if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        )
        return fn(*args[:pos_limit], **filtered_kw)
    except Exception:
        return None


def nr_matrix(db, company, options, sources=None, *, job_context=None):
    from . import nr_investigation
    guidance = nr_investigation.guidance
    sources = sources or []
    facts = options.get('facts', {})

    profile_parts = [
        getattr(company, 'sector', ''),
        getattr(company, 'description', ''),
        getattr(company, 'cnae_principal', ''),
        ' '.join(str(x) for x in (getattr(company, 'cnaes_secundarios', None) or [])),
    ]
    if job_context and isinstance(job_context, dict):
        handoff = job_context.get('handoff') or {}
        for cap in (handoff.get('pesquisa_empresa') or {}).get('captures') or []:
            profile_parts.append(cap.get('excerpt', ''))
        for proc in (handoff.get('processos') or {}).get('processes') or []:
            profile_parts.append(f"{proc.get('name', '')} {proc.get('purpose', '')}")
    profile_text = normalize(' '.join(str(x or '') for x in profile_parts))

    discovered_codes = set()
    discover_fn = getattr(nr_investigation, 'discover_candidate_nrs', None)
    if callable(discover_fn):
        passages_text = [str(s.get('text', '')) for s in sources]
        if profile_parts:
            passages_text.append(' '.join(str(x or '') for x in profile_parts))
        discovered = _call_defensive(discover_fn, company, passages_text, facts)
        if isinstance(discovered, (list, tuple, set)):
            for item in discovered:
                if isinstance(item, str):
                    discovered_codes.add(item.upper())
                elif isinstance(item, dict) and item.get('code') and item.get('candidate', True):
                    if item.get('profile_clues') or item.get('text_clues') or item.get('cnae_triggers'):
                        discovered_codes.add(str(item['code']).upper())
        elif isinstance(discovered, dict):
            for k, v in discovered.items():
                if not isinstance(v, dict) or v.get('candidate', True):
                    discovered_codes.add(str(k).upper())

    rows = []
    for r in db.scalars(select(Requirement).order_by(Requirement.code)):
        answer = facts.get(r.code, 'não informado')
        if r.code in GENERAL:
            state = 'investigar contexto e condições'
        elif answer == 'sim':
            state = 'priorizar investigação — atividade declarada'
        elif answer == 'não':
            state = 'atividade negada; confirmar escopo e exceções'
        else:
            state = 'informação insuficiente'
        g = guidance(r.code)
        matches = [t for t in g['topics'] if re.search(r'(?<!\w)' + re.escape(normalize(t)) + r'(?!\w)', profile_text)]
        hint_phrase = ACTIVITY_HINTS.get(r.code, '')
        hint_matches = []
        if hint_phrase:
            if _match_hint(hint_phrase, profile_text):
                hint_matches.append(hint_phrase)
            elif any(_match_hint(hint_phrase, normalize(src.get('text', ''))) for src in sources):
                hint_matches.append(hint_phrase)
        hits = [
            src['id'] for src in sources
            if any(re.search(r'(?<!\w)' + re.escape(normalize(t)) + r'(?!\w)', normalize(src['text'])) for t in g['topics'])
            or (hint_phrase and _match_hint(hint_phrase, normalize(src['text'])))
        ]
        if options.get('native_context') and answer == 'não informado' and r.code not in GENERAL and (matches or hint_matches or hits or r.code.upper() in discovered_codes):
            state = 'pista documental/cadastral — confirmar atividade e exceções'
        rows.append({
            'code': r.code,
            'title': r.title,
            'state': state,
            'question': r.screening_question,
            'declared': answer,
            'source': g['reference'],
            'activity_hint': hint_phrase,
            'profile_clues': matches,
            'hint_clues': hint_matches,
            'candidate_source_ids': hits,
            'documents_to_investigate': g['candidate_documents'],
            'rule_revision': g['review_revision'],
            'review_required': True,
        })
    return rows


def _run_with_quality_gate(schema, prompt, sources, opts, company, *, authorized='', call_fn=None, post_validate=None):
    """Execute model call with blocking quality_gate and 1 automatic corrective retry."""
    from .quality_gate import review_generated
    runner = call_fn or call_model
    result, meta = runner(schema, prompt, sources, opts, company)
    try:
        if post_validate is not None:
            post_validate(result)
        warnings = review_generated(result, sources, authorized)
    except ValueError as exc:
        if not opts.get('native_context'):
            raise
        warnings = [str(exc)]
    if not warnings:
        return result, meta, [], 'aguardando revisão', {
            'attempts': 1,
            'retried': False,
            'initial_warnings': [],
            'resolved_on_retry': False,
        }

    violations_block = '\n'.join(f'- {w}' for w in warnings)
    retry_prompt = (
        f'{prompt}\n\n'
        'CORREÇÃO OBRIGATÓRIA (tentativa 2/2 — Quality Gate bloqueante):\n'
        'A saída anterior foi bloqueada pelas seguintes violações:\n'
        f'{violations_block}\n'
        'Corrija integralmente cada violação mantendo estritamente o esquema JSON exigido. '
        'Não cite normas, portarias ou versões ausentes das fontes autorizadas; '
        'mantenha referências válidas em source_ids, conteúdo substancial sem duplicação, '
        'soma de minutos coerente com duration_hours e paridade 1:1 entre questões e gabarito.'
    )
    # Keep warm local Ollama model on corrective retry instead of cold-swapping to secondary models.
    use_other_provider = bool(opts.get('native_context') and not meta.get('local'))
    retry_options = {**opts, 'retry_after_provider': meta.get('provider'),
                     'retry_after_model': meta.get('model')} if use_other_provider else opts
    retry_result, retry_meta = runner(schema, retry_prompt, sources, retry_options, company)
    if post_validate is not None:
        post_validate(retry_result)
    retry_warnings = review_generated(retry_result, sources, authorized)
    if not retry_warnings:
        return retry_result, retry_meta, [], 'aguardando revisão', {
            'attempts': 2,
            'retried': True,
            'initial_warnings': warnings,
            'resolved_on_retry': True,
        }
    return retry_result, retry_meta, retry_warnings, 'requer_correcao', {
        'attempts': 2,
        'retried': True,
        'initial_warnings': warnings,
        'resolved_on_retry': False,
    }


def _deterministic_executive_synthesis(company, job, job_ctx: dict) -> dict:
    handoff = job_ctx.get('handoff') or {}
    upstream_tools = job_ctx.get('upstream_tools') or []
    agents_covered = list(dict.fromkeys(_AGENT_BY_TOOL.get(t, 'Coordenador') for t in upstream_tools)) or ['Coordenador']
    deliverables = [f'{TOOLS.get(t, t)} ({t})' for t in upstream_tools] or ['Nenhuma entrega anterior registrada']

    key_findings = []
    critical_pendencies = []
    next_steps = []

    if 'diagnostico' in handoff:
        d = handoff['diagnostico']
        missing_areas = d.get('areas_without_evidence') or []
        if missing_areas:
            critical_pendencies.append('Áreas sem evidência localizada na amostra documental: ' + ', '.join(missing_areas))
        if d.get('areas_with_hits'):
            key_findings.append('Áreas com evidências candidatas no diagnóstico: ' + ', '.join(d['areas_with_hits']))

    if 'processos' in handoff:
        procs = [p.get('name', '') for p in (handoff['processos'].get('processes') or []) if p.get('name')]
        if procs:
            key_findings.append(f'Processos mapeados ({len(procs)}): ' + ', '.join(procs[:6]))

    if 'analise' in handoff:
        items = handoff['analise'].get('items') or []
        if items:
            key_findings.append(f'Análise de critérios autorizados concluída para {len(items)} critério(s).')
            for it in items[:3]:
                if it.get('next_action'):
                    next_steps.append(str(it['next_action']))

    if 'auditoria' in handoff:
        a = handoff['auditoria']
        key_findings.append(f"Plano de auditoria #{a.get('plan_id')} criado em rascunho com {a.get('checks', 0)} verificação(ões).")
        next_steps.append('Conduzir verificações presenciais do plano de auditoria e registrar evidências verificadas.')

    if 'nc_5w2h' in handoff:
        ncs = handoff['nc_5w2h'].get('findings') or []
        high = [f for f in ncs if f.get('severity') == 'alta']
        key_findings.append(f'Rascunho de {len(ncs)} registro(s) para revisão com plano de ação 5W2H ({len(high)} de prioridade alta).')
        for f in high[:3]:
            critical_pendencies.append(f"Registro de prioridade alta: {f.get('title')} — responsável sugerido: {f.get('who') or 'a definir'}.")
        next_steps.append('Revisar as observações e os planos de ação 5W2H. Classificar não conformidades somente com evidência e critério confirmados.')

    if 'nrs' in handoff:
        flagged = handoff['nrs'].get('flagged_nrs') or []
        if flagged:
            codes = ', '.join(r.get('code', '') for r in flagged[:8])
            key_findings.append(f'NRs com pistas ou atividade declarada para investigação ({len(flagged)}): {codes}.')
            next_steps.append('Validar aplicabilidade legal, exceções e documentação vigente das NRs priorizadas.')

    if 'bi_auto' in handoff:
        series = handoff['bi_auto'].get('series') or []
        key_findings.append(f'BI automático extraiu {len(series)} série(s) estatística(s) candidata(s) de planilhas.')
        next_steps.append('Confirmar unidades, metas e significado empresarial das séries estatísticas antes de aprovar KPIs.')

    if 'curso' in handoff:
        c = handoff['curso']
        key_findings.append(f"Rascunho de curso '{c.get('title')}' ({c.get('duration_hours')}h, {len(c.get('modules') or [])} módulos, {c.get('questions_count')} questões).")
        next_steps.append('Validar aderência técnica e carga horária do treinamento com instrutor habilitado.')

    for uw in job_ctx.get('upstream_warnings') or []:
        critical_pendencies.append(
            f"Pendência de Quality Gate em {uw['tool']} ({uw.get('review_state') or 'alerta'}): "
            + '; '.join(uw['warnings'][:3])
        )

    if not key_findings:
        key_findings.append('Trabalho executado sem achados estruturados prévios; verificar entregas individuais.')
    if not next_steps:
        next_steps.append('Revisar tecnicamente todos os rascunhos gerados antes de incorporar ou divulgar.')

    return {
        'executive_summary': (
            f"Síntese executiva consolidada para {company.name} cobrindo {len(upstream_tools)} etapa(s) "
            f"e {len(agents_covered)} agente(s) ({', '.join(agents_covered)}). "
            'Todos os resultados permanecem em revisão técnica humana e não comprovam conformidade.'
        ),
        'agents_covered': agents_covered,
        'deliverables': deliverables,
        'key_findings': key_findings,
        'critical_pendencies': critical_pendencies,
        'next_steps': list(dict.fromkeys(next_steps))[:15],
        'uncertainties': ['Consolidação automática de apoio; exige validação profissional dos achados, prazos e prioridades.'],
        'upstream_steps': upstream_tools,
        'upstream_warnings': job_ctx.get('upstream_warnings') or [],
    }


def _resolve_query_focus(opts: dict, tool: str, request_text: str) -> str:
    for spec in (opts.get('step_specs') or []):
        if isinstance(spec, dict) and spec.get('tool') == tool and spec.get('query_focus'):
            return str(spec['query_focus'])
    from .autonomy import query_focus_for
    return query_focus_for(tool, request_text)


def validate_job_goal(db, company, job, folder, *, current=True):
    from .goals import ExecutionProfile, GoalSpec, InputRequired

    opts = job.options
    saved_goal = opts.get('goal_spec')
    goal = GoalSpec.model_validate(saved_goal) if saved_goal is not None else None
    if goal and (goal.company_id != company.id or goal.company_id != job.company_id
                 or goal.request != job.request_text or (goal.version == 1 and goal.deliverables != job.steps)
                 or [d.document_id for d in goal.documents] != opts.get('document_ids', [])):
        raise ValueError('O objetivo salvo diverge do trabalho. Confira a restauração antes de retomar.')
    docs = resolve_docs(db, company.id, opts.get('document_ids', []), folder, current=current,
                        scope_id=getattr(job, 'scope_id', None))
    if goal and any(
        revision.sha256 != doc.sha256 or revision.revision != (doc.revision_index or 1)
        for doc, revision in zip(docs, goal.documents, strict=True)
    ):
        raise ValueError('A revisão documental diverge do objetivo salvo.')
    return goal, docs


def run_tool(db, company, job, tool, folder, *, is_cancelled=None, on_progress=None, save_course_checkpoint=None, strategy=None):
    from .goals import ExecutionProfile, InputRequired
    from .enterprise_memory import scoped_context

    opts = {**job.options, '_data_dir': folder}
    goal, docs = validate_job_goal(db, company, job, folder, current=tool != 'revisoes')
    execution_profile = goal.execution_profile if goal else None
    symbolic = execution_profile == ExecutionProfile.SYMBOLIC
    if goal:
        if not execution_profile.allows_generation:
            opts.update(providers=[], source_ai_authorized=False)
        if not execution_profile.allows_external_ai or opts.get('structured_inputs'):
            opts.update(allow_external=False, local_only=True)
        if symbolic or not goal.public_research:
            opts['research_as_source'] = False
            if tool in ('pesquisa', 'normas_fontes') or (tool == 'pesquisa_empresa' and strategy != 'profile_local'):
                raise InputRequired('O trabalho está configurado para executar sem pesquisa pública.')
    if is_cancelled is not None:
        opts['_is_cancelled'] = is_cancelled
    if on_progress is not None:
        opts['_on_progress'] = on_progress
    if strategy in ('local', 'structured', 'derived'):
        opts.update(providers=[], source_ai_authorized=False, allow_external=False)
    if goal and opts.get('allow_external') and any(doc.confidentiality != 'público' for doc in docs):
        opts.update(allow_external=False, local_only=True)
    from .adaptive_ai import embedding_model
    structured = (opts.get('structured_inputs') or {}).get(tool) if strategy != 'generation' else None
    semantic_model = embedding_model(folder) if tool in AI_TOOLS and opts.get('source_ai_authorized') and structured is None else None
    query_focus = _resolve_query_focus(opts, tool, job.request_text)
    excluded_methods = ()
    if symbolic:
        excluded_methods = ('(OCR, conferir)', '(visão local, conferir)')
    elif execution_profile == ExecutionProfile.SPECIALIZED:
        excluded_methods = ('(visão local, conferir)',)
    required_ids = set()
    if isinstance(structured, dict):
        for key in ('processes', 'findings', 'sections'):
            for row in structured.get(key) or []:
                if isinstance(row, dict) and isinstance(row.get('source_ids'), list):
                    required_ids.update(sid for sid in row['source_ids'] if type(sid) is int)
    sources = select_sources(db, docs, job.request_text, semantic_model, query_focus=query_focus,
                             excluded_methods=excluded_methods, required_ids=required_ids)
    memory = []
    if goal and goal.version == 2 and (opts.get('allow_external') or tool == 'diagnostico'
                                      or (tool in AI_TOOLS and opts.get('source_ai_authorized'))):
        memory = scoped_context(db, job)
    if opts.get('allow_external') and (
        memory or opts.get('facts') or (goal and goal.context.get('guided_answers'))
        or tool in ('analise', 'sintese_executiva')
    ):
        opts.update(allow_external=False, local_only=True)
    if opts.get('allow_external') and goal and goal.version == 2:
        opts['_confirm_public'] = public_job_authorization(db, company, job, docs)
    if tool in AI_TOOLS and opts.get('source_ai_authorized'):
        for entry in memory[:4]:
            sources.insert(0, {'id': -(900000000000 + entry['id']), 'knowledge_id': entry['id'],
                              'document_id': None, 'title': entry['title'], 'edition': str(entry['revision']),
                              'location': 'Memória verificada', 'text': json.dumps(entry['payload'], ensure_ascii=False)[:1100],
                              'sha256': entry['digest'], 'confidentiality': 'local'})
    job_ctx = build_job_context(job, tool)

    research_sources = []
    if opts.get('research_as_source') and tool not in ('pesquisa', 'pesquisa_empresa', 'normas_fontes'):
        words = _query_terms(f'{query_focus} {job.request_text}')
        for ri, r in enumerate(job.results, 1):
            if r.get('tool') not in ('pesquisa', 'pesquisa_empresa', 'normas_fontes'):
                continue
            for i, capture in enumerate(r['data'].get('captures', ()), 1):
                if capture.get('identity_mismatch'):
                    continue
                blocks = []
                for n, line in enumerate(capture['text'].splitlines(), 1):
                    if len(line.strip()) >= 45:
                        blocks.append((n, line[:1150]))
                ranked = sorted(blocks, key=lambda p: -sum(w in normalize(p[1]) for w in words))[:5]
                for n, body in ranked:
                    research_sources.append({
                        'id': -(ri * 10000000 + i * 1000000 + n),
                        'document_id': None,
                        'title': capture['title'],
                        'location': f'linha da captura {n}',
                        'text': body,
                        'edition': capture['retrieved_at'],
                        'sha256': capture['sha256_html'],
                        'confidentiality': 'público',
                        'source_url': capture['url'],
                    })
    if tool in AI_TOOLS and opts.get('native_context') and structured is None:
        sources = _prompt_sources(sources, research_sources, f'{query_focus} {job.request_text}')
    elif research_sources:
        sources = _prompt_sources(sources, research_sources, f'{query_focus} {job.request_text}', max_sources=30)

    base = {
        'tool': tool,
        'label': TOOLS[tool],
        'sources': sources,
        'query_focus': query_focus,
        'context_used': job_ctx['upstream_tools'],
        'disclaimer': 'Rascunho de apoio; requer revisão profissional. Ausência de evidência não prova descumprimento.',
    }

    guided_answers = dict(((opts.get('goal_spec') or {}).get('context') or {}).get('guided_answers') or opts.get('guided_answers') or {})
    if goal and tool in ('processos', 'procedimento', 'formulario', 'nc_5w2h') and (
        strategy in ('structured', 'derived') or structured is not None or not opts.get('source_ai_authorized')
    ):
        from .deterministic_work import MissingStructuredInput, compose_work, derive_work

        try:
            if strategy == 'derived' or (structured is None and strategy != 'structured'):
                base.update(derive_work(
                    tool, docs, folder, sources, company,
                    prompt=job.request_text,
                    job_ctx=job_ctx,
                    enterprise_memory=scoped_context(db, job),
                    guided_answers=guided_answers,
                ))
            else:
                base.update(compose_work(tool, structured, sources, company))
        except MissingStructuredInput as exc:
            raise InputRequired(str(exc)) from exc
        return base
    if goal and tool == 'curso' and (strategy in ('structured', 'derived') or not opts.get('source_ai_authorized')):
        from .course_builder import CourseMaterialError, compose_course_from_corpus, compose_course_from_documents

        try:
            if strategy == 'derived':
                from .quality_gate import review_generated
                data, lineage, missing_q = compose_course_from_corpus(
                    job.request_text, docs, folder,
                    sources=sources, job_ctx=job_ctx, company=company, guided_answers=guided_answers,
                    requested_hours=opts.get('course_hours'),
                )
                qg_warnings = review_generated(data, lineage, job_ctx['authorized_hints'])
                out = {**base, 'data': data, 'sources': lineage,
                       'review_state': 'requer_correcao' if qg_warnings else 'aguardando revisão',
                       'quality_warnings': qg_warnings,
                       'quality_gate': {'method': 'composição didática determinística (sem IA)', 'attempts': 1, 'retried': False}}
                if missing_q:
                    out['missing_questions'] = missing_q
                return out
            data, lineage = compose_course_from_documents(
                job.request_text, docs, folder, requested_hours=opts.get('course_hours'),
                company=company,
            )
        except CourseMaterialError as exc:
            raise InputRequired(str(exc)) from exc
        return {**base, 'data': data, 'sources': lineage, 'context_used': [],
                'review_state': 'aguardando revisão', 'quality_warnings': []}

    scope_info = None
    if getattr(job, 'scope_id', None):
        from .models import EnterpriseScope
        sc = db.get(EnterpriseScope, job.scope_id)
        if sc and sc.company_id == company.id:
            scope_info = {
                'id': sc.id,
                'name': sc.name,
                'identifier': sc.identifier,
                'description': getattr(sc, 'notes', '') or '',
            }
    goal_ctx = dict(((opts.get('goal_spec') or {}).get('context') or {}))
    if any(k in goal_ctx for k in ('establishment_name', 'establishment_cnae', 'establishment_headcount', 'establishment_porte', 'establishment_description')):
        scope_info = {
            **(scope_info or {}),
            **({} if not goal_ctx.get('establishment_name') else {'name': goal_ctx['establishment_name']}),
            **({} if not goal_ctx.get('establishment_cnae') else {'cnae_principal': goal_ctx['establishment_cnae']}),
            **({} if goal_ctx.get('establishment_headcount') is None else {'headcount': goal_ctx['establishment_headcount']}),
            **({} if not goal_ctx.get('establishment_porte') else {'porte': goal_ctx['establishment_porte']}),
            **({} if not goal_ctx.get('establishment_description') else {'description': goal_ctx['establishment_description']}),
        }

    if tool == 'normas_fontes':
        from .official_nr import investigate
        from .nr_rule_packs import evaluate_establishment_nrs
        doc_inputs = [{'id': s.get('id'), 'title': s.get('title', ''), 'text': s.get('text', '')} for s in sources]
        if not excluded_methods:
            for d in docs:
                if d.extracted_text:
                    doc_inputs.append({'id': None, 'title': d.title, 'text': d.extracted_text})
        eval_res = evaluate_establishment_nrs(
            company, doc_inputs, facts=opts.get('facts') or {},
            scope_info=scope_info, data_dir=folder,
        )
        # Dynamic selection strictly driven by context/rules — zero hardcoded preferential NR list
        dynamic_codes = [
            r['code'] for r in eval_res['rows']
            if r.get('candidate') and r.get('epistemic_state') in (
                'condição confirmada', 'contradição detectada', 'requisito pertinente', 'norma candidata',
            )
        ]
        if not dynamic_codes:
            dynamic_codes = ['NR-01']
        base['data'] = investigate(dynamic_codes[:16], cache_dir=folder / 'nr_cache' if folder else None)

    elif tool == 'pesquisa_empresa':
        if strategy in ('profile','profile_local'):
            from .enterprise_research import build_profile, cached_discovery

            identity = opts['company_identity']
            public = (cached_discovery(folder,identity,refresh=opts.get('refresh_research',False)) if strategy == 'profile'
                      else {'registries':[],'captures':[],'issues':[],'candidates':[],'cache':'pesquisa local'})
            base['data'], base['sources'] = build_profile(identity,public,sources,scoped_context(db,job),job.request_text,
                                                         scoped=getattr(job,'scope_id',None) is not None)
            if not any(claim['source_ids'] and claim['scope']!='fonte com identidade divergente'
                       for claim in base['data']['profile']['claims']):
                base['review_state'] = 'pesquisa inconclusiva'
                base['quality_warnings'] = ['Nenhuma afirmação encontrou sustentação. Confira os candidatos, as lacunas e as fontes indisponíveis.']
        else:
            from .autonomy import company_research
            base['data'] = company_research(opts['website'])

    elif tool == 'perfil_dados':
        from .autonomy import profile_data
        base['data'] = profile_data(docs, folder)
        base['documents_examined'] = [d.id for d in docs if Path(d.filename).suffix.lower() in ('.csv', '.xlsx')]

    elif tool == 'bi_auto':
        from .autonomy import auto_bi
        base['data'] = auto_bi(docs, folder)
        base['documents_examined'] = [d.id for d in docs if Path(d.filename).suffix.lower() in ('.csv', '.xlsx')]

    elif tool == 'cruzamento_dados':
        from .data_intelligence import audit_tabular_dataset, discover_candidate_relationships, execute_multisource_join
        from .analytics import profile
        datasets = []
        examined = []
        for d in docs:
            if Path(d.filename).suffix.lower() not in ('.csv', '.xlsx'):
                continue
            raw = (folder / 'uploads' / d.storage_name).read_bytes()
            examined.append(d.id)
            try:
                p = profile(raw, d.filename, auto_detect_header=True)
                tabs = p['sheets'] or ['']
            except ValueError:
                tabs = ['']
            for tab in tabs[:6]:
                try:
                    datasets.append(audit_tabular_dataset(raw, d.filename, tab, document_id=d.id, sha256=d.sha256))
                except ValueError:
                    continue
        if len(datasets) < 2:
            raise InputRequired('cruzamento_dados requer pelo menos duas planilhas ou abas com dados válidos.')
        rel_info = discover_candidate_relationships(datasets)
        join_spec = opts.get('join_spec') or {}
        try:
            res = execute_multisource_join(datasets, join_spec=join_spec, guided_answers=guided_answers)
        except ValueError as exc:
            if rel_info.get('missing_questions') and not guided_answers.get('join_key_pair'):
                base['missing_questions'] = rel_info['missing_questions']
            raise InputRequired(str(exc)) from exc
        base['data'] = res
        base['documents_examined'] = examined
        base['review_state'] = 'aguardando revisão'
        base['quality_warnings'] = []
        base['quality_gate'] = {'method': 'cruzamento determinístico multi-fonte com linhagem celular', 'attempts': 1, 'retried': False}

    elif tool == 'consulta_documental':
        from .data_intelligence import build_grounded_qa
        base['data'] = build_grounded_qa(
            db, company, docs, sources, job.request_text,
            scope_id=getattr(job, 'scope_id', None), semantic_model=semantic_model,
        )
        base['documents_examined'] = [d.id for d in docs]
        base['review_state'] = 'aguardando revisão'
        base['quality_warnings'] = []
        base['quality_gate'] = {'method': 'busca híbrida e resposta fundamentada sem alucinação', 'attempts': 1, 'retried': False}

    elif tool == 'preencher_modelo':
        from .data_intelligence import autofill_docx_template
        docx_docs = [d for d in docs if Path(d.filename).suffix.lower() == '.docx']
        if not docx_docs:
            raise InputRequired('preencher_modelo requer um modelo .docx anexado com marcadores {{campo}} ou [CAMPO].')
        ctx_map = dict(guided_answers or {})
        for d in docs:
            if Path(d.filename).suffix.lower() != '.docx':
                for line in (d.extracted_text or '').splitlines():
                    if ':' in line:
                        k, _, v = line.partition(':')
                        if k.strip() and v.strip() and len(k.strip()) <= 60:
                            ctx_map.setdefault(k.strip(), v.strip()[:300])
        filled_files = []
        missing_questions = []
        for tpl in docx_docs[:4]:
            raw_tpl = (folder / 'uploads' / tpl.storage_name).read_bytes()
            out_bytes, rep = autofill_docx_template(raw_tpl, ctx_map, company=company)
            import base64
            filled_files.append({
                'document_id': tpl.id,
                'filename': f'preenchido-{tpl.filename}',
                'docx_b64': base64.b64encode(out_bytes).decode('ascii'),
                **rep,
            })
            for mp in rep['missing_placeholders'][:8]:
                missing_questions.append({
                    'key': mp,
                    'label': f'Valor para o campo "{mp}" do modelo {tpl.filename}',
                    'reason': 'Campo não encontrado nos dados confirmados da empresa ou nos documentos anexados.',
                    'field_type': 'text',
                    'default': '',
                    'options': [],
                })
        base['data'] = {'filled_files': filled_files, 'company': company.name}
        base['documents_examined'] = [d.id for d in docx_docs[:4]]
        base['review_state'] = 'aguardando revisão'
        base['quality_warnings'] = []
        if missing_questions:
            base['missing_questions'] = missing_questions
        base['quality_gate'] = {'method': 'preenchimento determinístico de modelo DOCX', 'attempts': 1, 'retried': False}

    elif tool == 'anonimizacao_lgpd':
        from .ecosystem_runtime import EcosystemExecutionError, ensure_runtime_store, execute_with_fallback
        from .adaptive_ai import hardware_profile as _hw_profile

        doc_texts = []
        for d in docs:
            txt = (d.extracted_text or '').strip()
            if not txt:
                passages = [
                    p.body for p in db.scalars(
                        select(DocumentPassage)
                        .where(DocumentPassage.document_id == d.id)
                        .order_by(DocumentPassage.position, DocumentPassage.id)
                    )
                ]
                txt = '\n'.join(passages).strip()
            if txt:
                doc_texts.append((d, txt))

        explicit_text = str(opts.get('text') or '').strip()
        if doc_texts:
            combined_text = '\n\n'.join(f'[{d.filename}]\n{txt}' for d, txt in doc_texts)
        elif explicit_text:
            combined_text = explicit_text
        else:
            combined_text = (job.request_text or '').strip()
        if not combined_text:
            raise InputRequired('anonimizacao_lgpd requer texto ou documentos anexados para anonimizar.')

        if docs:
            confidentiality = 'público' if all(getattr(d, 'confidentiality', 'local') == 'público' for d in docs) else 'local'
        else:
            confidentiality = 'público' if opts.get('confidentiality') == 'público' else 'local'

        restrictions = (goal.restrictions if goal else None) or {}
        hw = dict(opts.get('planning_environment') or {})
        if not hw or ('ram_gib' not in hw and 'vram_gib' not in hw):
            try:
                hw = _hw_profile()
            except Exception:
                hw = {'ram_gib': 8.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False}
        policy = {
            'confidentiality': confidentiality,
            'execution_profile': str(execution_profile.value if execution_profile else ExecutionProfile.SPECIALIZED.value),
            'allow_external': bool(opts.get('allow_external') and getattr(company, 'external_ai_allowed', False)),
            'external_ai_allowed': bool(getattr(company, 'external_ai_allowed', False)),
            'source_ai_authorized': bool(opts.get('source_ai_authorized')),
            'max_cost': restrictions.get('max_cost', opts.get('max_cost')),
            'blocked_implementations': list(restrictions.get('blocked_implementations') or ()),
        }
        unavailable = tuple(opts.get('unavailable_implementations') or ())
        store = opts.get('_ecosystem_store') or ensure_runtime_store(folder)
        try:
            exec_res = execute_with_fallback(
                'anonimizacao_lgpd',
                {'text': combined_text},
                registry_store=store,
                hardware_profile=hw,
                policy=policy,
                unavailable=unavailable,
            )
        except EcosystemExecutionError as exc:
            raise InputRequired(str(exc)) from exc

        out_data = dict(exec_res.get('output') or {})
        out_data['implementation_id'] = exec_res.get('selected_id') or out_data.get('implementation_id', '')
        out_data['fallback_used'] = bool(exec_res.get('fallback_used'))
        out_data['ecosystem_trace'] = exec_res.get('decision_trace', {})
        if doc_texts:
            out_data['documents_processed'] = [
                {'document_id': d.id, 'filename': d.filename, 'confidentiality': d.confidentiality}
                for d, _ in doc_texts
            ]
        base['data'] = out_data
        base['documents_examined'] = [d.id for d, _ in doc_texts]
        base['ecosystem_trace'] = exec_res.get('decision_trace', {})
        base['review_state'] = 'aguardando revisão'
        base['quality_warnings'] = []
        base['quality_gate'] = {
            'method': f"ecossistema adaptativo ({exec_res.get('selected_id', 'anonimizacao_lgpd')})",
            'attempts': len(exec_res.get('attempts') or ()),
            'retried': bool(exec_res.get('fallback_used')),
        }

    elif tool == 'pesquisa':
        from .research import capture
        keys = opts.get('research_keys', [])
        if not keys:
            raise ValueError('Selecione as fontes públicas a consultar')
        if opts.get('native_context'):
            captures = []
            issues = []
            for k in keys:
                try:
                    captures.append(capture(k))
                except ValueError as exc:
                    issues.append({'source': k, 'reason': str(exc)})
            if not captures:
                raise ValueError('Nenhuma fonte oficial respondeu; retome quando houver conexão.')
            base['data'] = {'captures': captures, 'issues': issues, 'scope': 'Capturas públicas; conferir vigência, condições e exceções.'}
        else:
            base['data'] = {'captures': [capture(k) for k in keys], 'scope': 'Consulta pública selecionada; nenhuma informação empresarial enviada.'}

    elif tool in ('matriz', 'analise'):
        selected = opts.get('criterion_ids', [])
        criteria = []
        for ident in selected:
            criterion = db.get(AuthorizedCriterion, ident)
            if not criterion or criterion.company_id != company.id:
                raise ValueError('Critério não pertence à empresa')
            criteria.append(criterion)
        if not criteria:
            raise ValueError('Selecione critérios autorizados e versionados')
        if tool == 'matriz':
            rows = []
            for c in criteria:
                terms = set(re.findall(r'\w{4,}', normalize(c.summary)))
                hits = [s['id'] for s in sources if sum(w in normalize(s['text']) for w in terms) >= 2]
                last = db.scalar(
                    select(CriterionAssessment)
                    .where(CriterionAssessment.company_id == company.id, CriterionAssessment.criterion_id == c.id)
                    .order_by(CriterionAssessment.id.desc())
                )
                rows.append({
                    'criterion_id': c.id,
                    'reference': c.reference,
                    'edition': c.edition,
                    'code': c.code,
                    'summary': c.summary,
                    'source_ids': hits,
                    'state': 'candidatos para análise' if hits else 'evidência não localizada na amostra',
                    'human_assessment': (
                        'revisão documental alterada; reavaliar'
                        if last and last.evidence_document_id and (not db.get(Document, last.evidence_document_id) or not db.get(Document, last.evidence_document_id).is_current)
                        else last.outcome
                    ) if last else 'não avaliado',
                    'review_note': last.note if last else '',
                })
            base['data'] = {'rows': rows, 'scope': 'Matriz de apoio baseada nos critérios cadastrados; não substitui avaliação profissional.'}
        else:
            if not sources:
                raise ValueError('Selecione documentos indexados')
            if any(not c.ai_allowed for c in criteria):
                raise ValueError('Há critérios sem autorização de uso por IA')
            payload = [{'id': c.id, 'reference': c.reference, 'edition': c.edition, 'code': c.code, 'summary': c.summary, 'provenance': c.provenance} for c in criteria]
            native = opts.get('native_context')
            ids = [c.id for c in criteria]
            handoff_block = ('\nContexto cooperativo de etapas anteriores (JobContext): ' + job_ctx['summary_text']) if job_ctx['summary_text'] else ''
            prompt = (
                job.request_text
                + '\nAnalise os critérios fornecidos; somente observações, lacunas e ações de investigação, nunca declare conformidade. Critérios: '
                + json.dumps(payload, ensure_ascii=False)
                + handoff_block
            )
            if native:
                prompt += (f'\nEsta etapa trata apenas dos critérios informados. Gere exatamente {len(ids)} '
                           f'item(ns), um para cada ID em {ids}, sem repetições. Use observações e ações concisas.')

            def _validate_assessment(res):
                if {r['criterion_id'] for r in res['items']} != {c.id for c in criteria} or len(res['items']) != len(criteria):
                    raise ValueError('Resposta incompleta ou critérios duplicados/inexistentes')

            authorized_text = json.dumps(payload, ensure_ascii=False) + '\n' + job_ctx['authorized_hints']
            result, meta, warnings, review_state, qg_meta = _run_with_quality_gate(
                assessment_schema(ids) if native else AssessmentDraft,
                prompt,
                sources,
                {**opts, 'local_only': True, **({'max_tokens': max(768, min(4096, len(ids) * 500))} if native else {})},
                company,
                authorized=authorized_text,
                post_validate=_validate_assessment,
            )
            base.update({
                'data': result,
                'model': meta,
                'review_state': review_state,
                'quality_warnings': warnings,
                'quality_gate': qg_meta,
            })

    elif tool == 'diagnostico':
        areas = {
            'Processos e responsabilidades': ['processo', 'responsabilidade', 'fluxo'],
            'Controle documental': ['revisão', 'documento', 'procedimento'],
            'Monitoramento': ['indicador', 'meta', 'medição'],
            'Riscos e prevenção': ['risco', 'perigo', 'controle'],
            'Melhoria e auditoria': ['auditoria', 'ação corretiva', 'não conformidade'],
        }
        rows = []
        for name, terms in areas.items():
            hits = [s['id'] for s in sources if any(normalize(t) in normalize(s['text']) for t in terms)]
            rows.append({
                'area': name,
                'source_ids': hits,
                'state': 'trechos candidatos para verificar' if hits else 'evidência não localizada na amostra',
                'action': f'Confirmar escopo, responsáveis, critérios autorizados e evidências de {name.lower()}.',
            })
        base['data'] = {
            'profile': {'name': company.name, 'sector': company.sector, 'headcount': company.headcount, 'description': company.description},
            'checks': rows,
            'scope': f'{len(docs)} documento(s), {len(sources)} trecho(s) selecionados; não é avaliação ISO integral',
        }
        base['documents_examined'] = [doc.id for doc in docs]
        previous_profile = (goal.context.get('enterprise_profile') if goal and goal.version == 2 else None)
        if previous_profile and 'pesquisa_empresa' not in job_ctx['upstream_tools']:
            from .enterprise_memory import owned_node, public_profile_summary

            saved_profile = owned_node(db,job.company_id,job.scope_id,previous_profile)
            if not saved_profile.stale and (summary := public_profile_summary(saved_profile)):
                base['data']['perfil_empresarial_reutilizado'] = summary
                base['profile_used'] = previous_profile
        if memory:
            base['data']['memoria_verificada'] = [
                {'titulo': entry['title'], 'informação': entry['payload'], 'revisão': entry['revision']}
                for entry in memory
            ]
            base['memory_used'] = [entry['id'] for entry in memory]

    elif tool == 'nrs':
        from .nr_rule_packs import evaluate_establishment_nrs
        from .enterprise_memory import put as mem_put, scope_nodes, invalidate as mem_invalidate
        from .models import KnowledgeNode

        official_meta: dict = {}
        catalog_urls: dict = {}
        captured_by_code: dict = {}
        for prev in job.results:
            if prev.get('tool') == 'normas_fontes':
                catalog_urls = prev['data'].get('catalog') or {}
                for c in (prev['data'].get('captures') or []):
                    code = str(c.get('nr_code') or '').upper()
                    if not code:
                        continue
                    captured_by_code.setdefault(code, c)
                    if code not in official_meta or (not official_meta[code].get('official_version') and c.get('official_version')):
                        official_meta[code] = {
                            'url': (catalog_urls.get(code) or {}).get('url') or c.get('url', ''),
                            'updated_at': c.get('updated_at', ''),
                            'latest_portaria': c.get('latest_portaria', ''),
                            'official_version': c.get('official_version', ''),
                            'vigencia_status': c.get('vigencia_status', 'vigente'),
                            'sha256_html': c.get('sha256_html', ''),
                            'retrieved_at': c.get('retrieved_at', ''),
                        }
        if isinstance(opts.get('official_metadata'), dict):
            official_meta.update(opts['official_metadata'])

        # Load prior official NR snapshot from Evidence Graph to detect normative change impact
        prev_snap_node = db.scalar(
            scope_nodes(company.id, getattr(job, 'scope_id', None))
            .where(KnowledgeNode.identity == 'nr_official_snapshot')
        )
        prev_official_meta = (prev_snap_node.payload or {}).get('official_metadata') if prev_snap_node and isinstance(prev_snap_node.payload, dict) else None
        if isinstance(opts.get('previous_official_metadata'), dict):
            prev_official_meta = opts['previous_official_metadata']

        doc_inputs = [{'id': s.get('id'), 'title': s.get('title', ''), 'text': s.get('text', '')} for s in sources]
        if not excluded_methods:
            for d in docs:
                if d.extracted_text:
                    doc_inputs.append({'id': None, 'title': d.title, 'text': d.extracted_text})

        eval_payload = evaluate_establishment_nrs(
            company,
            doc_inputs,
            facts=opts.get('facts') or {},
            scope_info=scope_info,
            official_metadata=official_meta,
            previous_official_metadata=prev_official_meta,
            data_dir=folder,
        )
        if not opts.get('native_context'):
            # The legacy web endpoint historically lists active rules only.
            eval_payload['rows'] = [
                row for row in eval_payload['rows'] if row['vigencia_status'] != 'revogada'
            ]
        for row in eval_payload['rows']:
            code = row['code']
            if code in catalog_urls:
                row['source'] = catalog_urls[code]['url']
            if code in captured_by_code:
                c = captured_by_code[code]
                row['captured_at'] = c.get('retrieved_at', '')
                row['candidate_text_links'] = c.get('candidate_text_links', [])
                row['source_hash'] = c.get('sha256_html', '')
            if not opts.get('native_context'):
                # Preserve legacy web-API state labels while exposing full `epistemic_state`
                decl = row.get('declared', 'não informado')
                if code in ('NR-01', 'NR-05', 'NR-06', 'NR-07', 'NR-09', 'NR-17', 'NR-23'):
                    row['state'] = 'investigar contexto e condições'
                elif decl == 'sim':
                    row['state'] = 'priorizar investigação — atividade declarada'
                elif decl == 'não':
                    row['state'] = 'atividade negada; confirmar escopo e exceções'
                else:
                    row['state'] = 'informação insuficiente'

        # Persist official snapshot in Evidence Graph and invalidate stale dependent nodes on normative change
        if official_meta:
            snap_node = mem_put(
                db, company.id, getattr(job, 'scope_id', None),
                'nr_official_snapshot', 'referência', 'Snapshot oficial das NRs (MTE)',
                {'official_metadata': official_meta, 'rule_pack': eval_payload['rule_pack']},
                {'origin': 'externa', 'source': OFFICIAL},
                'verificado',
            )
            if eval_payload.get('normative_impact'):
                mem_invalidate(db, snap_node)

        base['data'] = eval_payload

    elif tool in ('gro_pgr', 'inspecao_sst', 'incidente_sst'):
        from . import sst_engineering as seng
        try:
            if tool == 'gro_pgr':
                out_sst = seng.build_gro_pgr(
                    docs, folder, sources, company,
                    job_ctx=job_ctx, scope_info=scope_info, facts=opts.get('facts') or {},
                    guided_answers=guided_answers, data_dir=folder,
                )
            elif tool == 'inspecao_sst':
                out_sst = seng.build_inspecao_sst(
                    docs, folder, sources, company,
                    job_ctx=job_ctx, scope_info=scope_info, facts=opts.get('facts') or {},
                    data_dir=folder,
                )
            else:
                out_sst = seng.build_incidente_sst(
                    docs, folder, sources, company,
                    prompt=job.request_text, job_ctx=job_ctx, guided_answers=guided_answers,
                )
        except ValueError as exc:
            raise InputRequired(str(exc)) from exc
        base.update(out_sst)

    elif tool == 'auditoria':
        plan = AuditPlan(
            company_id=company.id,
            scope_id=getattr(job,'scope_id',None),
            title=('Auditoria preliminar — ' + job.request_text)[:200],
            objective=job.request_text,
            scope=company.sector or 'Escopo a confirmar',
            criteria='Critérios internos/autorizados a validar pelo auditor',
            status='rascunho',
        )
        db.add(plan)
        db.flush()
        questions = [
            'Quais processos e responsabilidades foram definidos?',
            'Os registros apresentados são identificáveis e atuais?',
            'Como são avaliados riscos e controles?',
            'Quais indicadores e ações de melhoria são acompanhados?',
        ]
        handoff = job_ctx.get('handoff') or {}
        if opts.get('native_context') or handoff:
            for item in (handoff.get('processos') or {}).get('processes') or []:
                name = item.get('name', '')
                if name:
                    questions.extend([
                        f'Como o processo {name} recebe e valida seus insumos?',
                        f'Quais registros demonstram a saída e a aceitação de {name}?',
                    ])
            for row in (handoff.get('matriz') or {}).get('criteria') or []:
                questions.append(f"Conferir critério autorizado {row.get('code', '')}: {str(row.get('summary', ''))[:320]}")
            for it in (handoff.get('analise') or {}).get('items') or []:
                if it.get('next_action'):
                    questions.append(f"Verificar lacuna do critério #{it.get('criterion_id')}: {str(it['next_action'])[:320]}")
            for nr_row in (handoff.get('nrs') or {}).get('flagged_nrs') or []:
                questions.append(f"Confirmar aplicabilidade e evidências da {nr_row.get('code')} ({nr_row.get('title', '')[:120]}).")
            upstream_data = job_ctx.get('upstream_data') or {}
            for fmea_item in ((upstream_data.get('riscos_fmea') or {}).get('fmea') or [])[:6]:
                if fmea_item.get('action_priority') in ('Alta', 'Média'):
                    questions.append(
                        f"Verificar controle do risco FMEA ({fmea_item.get('action_priority')}): "
                        f"{fmea_item.get('process_step', '')} — {fmea_item.get('failure_mode', '')[:160]}"
                    )
            for sipoc_item in ((upstream_data.get('sipoc_bpmn') or {}).get('sipoc') or [])[:6]:
                pname = sipoc_item.get('process', '')
                if pname:
                    questions.append(f"Conferir interface SIPOC (entradas/saídas e controles) do processo {pname}.")
        questions = list(dict.fromkeys(questions))
        for question in questions:
            db.add(AuditCheck(company_id=company.id, scope_id=getattr(job,'scope_id',None), plan_id=plan.id, question=question[:500], criterion='Critério a confirmar com auditor'))
        for s in sources[:12]:
            db.add(AuditCheck(
                company_id=company.id,
                scope_id=getattr(job,'scope_id',None),
                plan_id=plan.id,
                question=f'Conferir evidência em {s["title"]}, {s["location"]}'[:500],
                document_id=s['document_id'],
                criterion='Critério a confirmar com auditor',
                evidence_note=f'Trecho candidato #{s["id"]}; não verificado.',
            ))
        base['data'] = {
            'plan_id': plan.id,
            'checks': len(questions) + min(12, len(sources)),
            'state': 'rascunho não avaliado',
            'questions_sample': questions[:10],
        }

    elif tool == 'nc_5w2h':
        if not sources and opts.get('allow_external'):
            opts.update(allow_external=False, local_only=True)
        if not sources and not job_ctx['handoff']:
            raise ValueError('Selecione fontes autorizadas ou execute auditoria/análise antes de gerar NCs 5W2H')
        instructions = (
            'Gere rascunhos objetivos de achados/não conformidades e planos de ação corretiva 5W2H completos '
            '(What, Why, Where, When, Who, How, How much) estritamente ancorados nas evidências, critérios e achados recebidos. '
            'Não invente normas, edições/anos (ex.: ISO 9001:2015), portarias ou não conformidades que não estejam literalmente nas fontes recebidas; marque hipóteses e incertezas explicitamente.'
        )
        context_parts = []
        if opts.get('native_context') and not opts.get('allow_external'):
            context_parts.append(
                'Contexto informado/cadastral (não comprova atividades reais): '
                + json.dumps({'empresa': company.name, 'atividade': company.sector, 'trabalhadores': company.headcount, 'contexto': company.description[:2500]}, ensure_ascii=False)
            )
        if job_ctx['summary_text'] and not opts.get('allow_external'):
            context_parts.append('Contexto cooperativo de etapas anteriores (JobContext): ' + job_ctx['summary_text'])
        full_prompt = job.request_text + '\n' + instructions + (('\n' + '\n'.join(context_parts)) if context_parts else '')
        result, metadata, warnings, review_state, qg_meta = _run_with_quality_gate(
            NC5W2HDraft,
            full_prompt,
            sources,
            opts,
            company,
            authorized=job_ctx['authorized_hints'],
        )
        from .auditing import build_nc_5w2h_drafts
        structured_drafts = build_nc_5w2h_drafts(company, result, sources)
        result = {**result, **structured_drafts}
        base.update({
            'data': result,
            'model': metadata,
            'review_state': review_state,
            'quality_warnings': warnings,
            'quality_gate': qg_meta,
        })

    elif tool == 'sintese_executiva':
        deterministic = _deterministic_executive_synthesis(company, job, job_ctx)
        if opts.get('providers') and opts.get('source_ai_authorized') and job_ctx['summary_text']:
            instructions = (
                'Consolide em síntese executiva clara os achados, entregas, pendências críticas e próximos passos '
                'dos agentes executados (Agente 01 Qualidade/ISO/Auditoria/NCs, Agente 02 SST/NRs, '
                'Agente 03 Dados/BI/Formulários, Agente 04 Ensino/Treinamento). '
                'Não invente normas, versões ou resultados ausentes das etapas anteriores.'
            )
            full_prompt = (
                job.request_text
                + '\n' + instructions
                + '\nContexto cooperativo consolidado (JobContext): ' + job_ctx['summary_text']
            )
            result, metadata, warnings, review_state, qg_meta = _run_with_quality_gate(
                ExecutiveSynthesisDraft,
                full_prompt,
                sources,
                opts,
                company,
                authorized=job_ctx['authorized_hints'],
            )
            result = {
                **result,
                'upstream_steps': deterministic['upstream_steps'],
                'upstream_warnings': deterministic['upstream_warnings'],
            }
            base.update({
                'data': result,
                'model': metadata,
                'review_state': review_state,
                'quality_warnings': warnings,
                'quality_gate': qg_meta,
            })
        else:
            base.update({
                'data': deterministic,
                'review_state': 'aguardando revisão',
                'quality_warnings': [],
            })

    elif tool == 'indicadores':
        cfg = opts.get('metric', {})
        ident = cfg.get('document_id')
        doc = next((d for d in docs if d.id == ident), None)
        if not doc:
            raise ValueError('Selecione o documento de dados no trabalho')
        result = calculate(
            (folder / 'uploads' / doc.storage_name).read_bytes(),
            doc.filename,
            cfg.get('sheet', ''),
            cfg.get('period_col', ''),
            cfg.get('value_col', ''),
            cfg.get('operation', ''),
            cfg.get('denominator_col', ''),
            trace=True,
            auto_detect_header=bool(cfg.get('auto_detect_header', False)),
        )
        ind = Indicator(
            company_id=company.id,
            scope_id=getattr(job,'scope_id',None),
            name=(cfg.get('name') or 'Indicador calculado')[:150],
            unit='%' if cfg['operation'] == 'percentual' else cfg.get('unit', 'unidade')[:40],
            formula_note=f'{cfg["operation"]}: {cfg.get("value_col", "")} / {cfg.get("denominator_col", "")}; período {cfg.get("period_col", "")}. Documento #{doc.id} SHA256 {doc.sha256}',
        )
        db.add(ind)
        db.flush()
        for m in result['measurements']:
            m.update(document_id=doc.id, sheet=cfg.get('sheet',''))
            db.add(Measurement(company_id=company.id, scope_id=getattr(job,'scope_id',None), indicator_id=ind.id, period=m['period'], value=m['value'], source=f'Doc #{doc.id}; {m["rows"]} registros; {doc.sha256[:16]}'))
        base['data'] = {**result, 'indicator_id': ind.id, 'document_id': doc.id, 'sha256': doc.sha256, 'mapping': cfg}

    elif tool == 'revisoes':
        if len(docs) != 2 or docs[0].series_id != docs[1].series_id:
            raise ValueError('Escolha duas revisões da mesma série')
        older, newer = sorted(docs, key=lambda d: d.revision_index)
        a = [p.body for p in db.scalars(select(DocumentPassage).where(DocumentPassage.company_id == company.id, DocumentPassage.document_id == older.id).order_by(DocumentPassage.position, DocumentPassage.id))] or older.extracted_text.splitlines()
        b = [p.body for p in db.scalars(select(DocumentPassage).where(DocumentPassage.company_id == company.id, DocumentPassage.document_id == newer.id).order_by(DocumentPassage.position, DocumentPassage.id))] or newer.extracted_text.splitlines()
        changes = list(difflib.unified_diff(a, b, fromfile=older.edition, tofile=newer.edition, lineterm=''))
        base['data'] = {
            'old': older.id,
            'new': newer.id,
            'diff': changes[:300],
            'partial': len(changes) > 300 or any(d.extraction_status != 'extraído' for d in docs),
            'scope': 'Comparação do texto extraído; imagens e layout não comparados.',
        }

    elif tool in ('implantacao_sgi', 'sipoc_bpmn', 'capa_8d', 'riscos_fmea', 'spc_msa'):
        from . import quality_engineering as qeng
        from .deterministic_work import MissingStructuredInput

        try:
            mem = scoped_context(db, job) if goal and goal.version == 2 else []
            if tool == 'implantacao_sgi':
                out_q = qeng.build_implementation_plan(
                    docs, folder, sources, company,
                    prompt=job.request_text, job_ctx=job_ctx, guided_answers=guided_answers,
                )
            elif tool == 'sipoc_bpmn':
                out_q = qeng.build_sipoc_bpmn(
                    docs, folder, sources, company,
                    job_ctx=job_ctx, enterprise_memory=mem, guided_answers=guided_answers,
                )
            elif tool == 'capa_8d':
                out_q = qeng.build_capa_8d(
                    docs, folder, sources, company,
                    job_ctx=job_ctx, enterprise_memory=mem, guided_answers=guided_answers,
                )
            elif tool == 'riscos_fmea':
                out_q = qeng.build_risks_fmea(
                    docs, folder, sources, company,
                    job_ctx=job_ctx, enterprise_memory=mem, guided_answers=guided_answers,
                )
            else:
                out_q = qeng.build_spc_msa(
                    docs, folder, sources, company, guided_answers=guided_answers,
                )
        except (ValueError, MissingStructuredInput) as exc:
            raise InputRequired(str(exc)) from exc
        base.update(out_q)

    elif tool in AI_TOOLS:
        if not sources and tool != 'formulario':
            raise ValueError('Selecione fontes autorizadas e indexadas antes de redigir')
        schema = {'procedimento': Procedure, 'curso': CourseDraft, 'formulario': FormDraft, 'processos': ProcessDraft}[tool]
        instructions = {
            'procedimento': 'Redija objetivo, escopo, responsabilidades, sequência operacional, registros e critérios de revisão.',
            'curso': 'Desenvolva unidades com explicações, exemplos, exercícios e perguntas fundamentadas. Não declare habilitação ou certificação.',
            'formulario': (
                'Crie campos preenchíveis para registrar os dados solicitados, sem preencher respostas nem afirmar '
                'que uma inspeção foi realizada. Use condição somente quando a coleta exigir visibilidade condicional. '
                'Comece com um campo sem condição. Numere mentalmente os campos na ordem do array: f_1, f_2 etc. '
                'Posicione a pergunta de controle yesno ou choice antes de qualquer pergunta que dependa dela. '
                'Use o identificador da pergunta de controle em condition.field e uma de suas opções exatas em '
                'condition.equals (sim ou não para yesno). Nos demais campos, use condition nula. '
                'Preencha options somente em campos choice.'
            ),
            'processos': 'Para um diagnóstico empresarial amplo, mapeie 3 a 6 processos distintos quando houver base; não confunda temas com processos. Detalhe entradas, saídas, responsáveis hipotéticos, riscos e indicadores sugeridos. Declare as operações anunciadas no site como autodeclarações, nunca como processos internos verificados. Não invente certificados, edições/anos de normas (ex.: ISO 9001:2015) ausentes das fontes, equipamentos instalados ou resultados. Marque informações desconhecidas e hipóteses.',
        }[tool]
        context_parts = []
        if opts.get('native_context') and not opts.get('allow_external'):
            context_parts.append(
                'Contexto informado/cadastral (não comprova atividades reais): '
                + json.dumps({'empresa': company.name, 'atividade': company.sector, 'trabalhadores': company.headcount, 'contexto': company.description[:3500]}, ensure_ascii=False)
            )
        if job_ctx['summary_text'] and not opts.get('allow_external'):
            context_parts.append('Contexto cooperativo de etapas anteriores (JobContext): ' + job_ctx['summary_text'])
        context = ('\n' + '\n'.join(context_parts)) if context_parts else ''

        post_validate = None
        if tool == 'formulario':
            from .form_engine import order_generated_fields

            def post_validate(result):
                result['fields'] = order_generated_fields(result['fields'])

        if tool == 'curso' and opts.get('native_context'):
            from .course_builder import build_course, hours_requested

            course_prompt_text = job.request_text + '\n' + instructions + context
            if opts.get('course_hours') and hours_requested(job.request_text) is None:
                course_prompt_text += f'\nCarga horária solicitada pelo planejamento: {float(opts["course_hours"]):g} horas.'

            def runner(_schema, course_prompt, course_sources, course_opts, course_company):
                fingerprint = hashlib.sha256(json.dumps(
                    [course_prompt, course_sources, course_opts.get('provider_snapshot')],
                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                saved = (course_opts.get('course_checkpoints') or {}).get(fingerprint)
                callback = (lambda state: save_course_checkpoint(fingerprint, state)) if save_course_checkpoint else None
                return build_course(course_prompt, course_sources, course_opts, course_company, call_model,
                                    checkpoint=saved, on_checkpoint=callback)

            result, metadata, warnings, review_state, qg_meta = _run_with_quality_gate(
                schema,
                course_prompt_text,
                sources,
                opts,
                company,
                authorized=job_ctx['authorized_hints'],
                call_fn=runner,
                post_validate=post_validate,
            )
            base.update({
                'data': result,
                'model': metadata,
                'review_state': review_state,
                'quality_warnings': warnings,
                'quality_gate': qg_meta,
            })
            return base
        else:
            runner = call_model

        result, metadata, warnings, review_state, qg_meta = _run_with_quality_gate(
            schema,
            job.request_text + '\n' + instructions + context,
            sources,
            opts,
            company,
            authorized=job_ctx['authorized_hints'],
            call_fn=runner,
            post_validate=post_validate,
        )
        base.update({
            'data': result,
            'model': metadata,
            'review_state': review_state,
            'quality_warnings': warnings,
            'quality_gate': qg_meta,
        })
    else:
        raise ValueError('Ferramenta não autorizada')
    return base


def course_from_result(company, result):
    """Construct an unsaved course from a verified result; exports never approve it."""
    d = result['data']
    core = {k: d[k] for k in CourseDraft.model_fields if k in d}
    verified = CourseDraft.model_validate(core)
    refs = '\n'.join(
        f"Trecho #{s['id']}: {s['title']}, {s['location']}, edição {s['edition']}, SHA-256 {s['sha256']}"
        + (' — ' + s['source_url'] if s.get('source_url') else '')
        for s in result['sources']
    )
    modules = [{'title': m.title, 'content': m.content + '\nFontes candidatas: ' + ', '.join('#' + str(x) for x in m.source_ids)} for m in verified.modules]
    questions = [{'question': q.question, 'answer': q.answer, 'rationale': q.rationale + ' | Fontes candidatas: ' + ', '.join('#' + str(x) for x in q.source_ids)} for q in verified.questions]
    course = Course(
        company_id=company.id,
        title=('[Rascunho] ' + verified.title)[:180],
        audience=verified.audience,
        objectives=verified.objectives,
        prerequisites=verified.prerequisites,
        duration_hours=verified.duration_hours,
        modules=modules,
        questions=questions,
        references=refs + '\nPendente de revisão técnica: ' + '; '.join(verified.uncertainties),
        promotional_text=verified.promotional_text,
    )
    extra_keys = (
        'learning_graph', 'pedagogical_audit', 'visual_theme',
        'instructor_guide', 'support_materials', 'promotional_kit', 'narration_script',
    )
    course._extra = {k: d[k] for k in extra_keys if k in d}
    return course


def materialize_draft(db, company, job, result):
    """Only explicit human approval. AI cannot call this function directly."""
    if result.get('review_state') != 'aguardando revisão':
        raise ValueError('Rascunho já incorporado, bloqueado pelo Quality Gate ou não incorporável')
    d = result['data']
    tool = result['tool']
    if tool == 'curso':
        obj = course_from_result(company, result)
        obj.scope_id = getattr(job, 'scope_id', None)
    elif tool == 'formulario':
        verified = FormDraft.model_validate({
            'title': d.get('title'),
            'fields': [
                {k: v for k, v in f.items() if k in ('label', 'type', 'required', 'options', 'condition') and v != 'calculated'}
                if f.get('type') != 'calculated' else {
                    'label': f.get('label'),
                    'type': 'number',
                    'required': f.get('required', False),
                    'options': [],
                    'condition': f.get('condition'),
                }
                for f in (d.get('fields') or [])
            ],
            'uncertainties': d.get('uncertainties') or [],
        })
        from .form_engine import validate_schema
        raw_fields = list(d.get('fields') or [])
        binding = d.get('indicator_binding')
        if not binding:
            # Suggest safe clean binding only if an explicit date field + numeric/yesno field exist
            date_idx = next((i for i, f in enumerate(raw_fields, 1) if f.get('type') == 'date'), None)
            num_idx = next((i for i, f in enumerate(raw_fields, 1) if f.get('type') in ('number', 'calculated')), None)
            if date_idx and num_idx:
                binding = {
                    'indicator_name': f"Indicador — {verified.title[:100]}",
                    'unit': str(raw_fields[num_idx - 1].get('unit') or 'unidade'),
                    'period_field': f'f_{date_idx}',
                    'value_field': f'f_{num_idx}',
                    'operation': 'média',
                    'higher_is_better': True,
                }
        obj = FormTemplate(
            company_id=company.id,
            scope_id=getattr(job, 'scope_id', None),
            title=('[Rascunho] ' + verified.title)[:150],
            schema=validate_schema(raw_fields or [f.model_dump() for f in verified.fields], indicator_binding=binding),
        )
    elif tool == 'nc_5w2h':
        verified = NC5W2HDraft.model_validate({k: d[k] for k in ('findings', 'uncertainties') if k in d})
        from .auditing import materialize_nc_5w2h
        ids = materialize_nc_5w2h(db, company, verified.model_dump(), result.get('sources') or [],
                                 scope_id=getattr(job,'scope_id',None))
        return ids[0] if ids else None
    elif tool == 'capa_8d':
        cases = d.get('cases_8d') or []
        if not cases:
            raise ValueError('Nenhum caso 8D encontrado para incorporar')
        findings_payload = []
        for c8 in cases:
            act = c8.get('d6_implementation_5w2h') or {}
            d4 = c8.get('d4_root_cause') or {}
            findings_payload.append({
                'title': str(c8.get('finding_title') or c8.get('case_id') or 'Não conformidade 8D')[:160],
                'severity': c8.get('severity') if c8.get('severity') in ('baixa', 'média', 'alta') else 'média',
                'description': str(c8.get('d2_problem') or c8.get('finding_title') or 'Registro 8D')[:1500],
                'evidence_summary': str(c8.get('d3_containment') or 'Evidência registrada no relatório 8D')[:800],
                'root_cause_hypothesis': f"6M: {d4.get('ishikawa_category', 'Método')} — confirmar causa raiz pela equipe"[:600],
                'action_5w2h': {
                    'what': str(act.get('what') or c8.get('d5_permanent_actions') or 'Executar ação corretiva 8D')[:400],
                    'why': str(act.get('why') or 'Eliminar causa raiz e prevenir recorrência')[:400],
                    'where': str(act.get('where') or 'Processo afetado')[:200],
                    'when': str(act.get('when') or '30 dias')[:120],
                    'who': str(act.get('who') or c8.get('d1_team') or 'Responsável da área')[:160],
                    'how': str(act.get('how') or c8.get('d7_prevention') or 'Implantar ação e verificar eficácia')[:600],
                    'how_much': str(act.get('how_much') or 'A estimar')[:160],
                },
                'source_ids': list(c8.get('source_ids') or []),
            })
        from .auditing import materialize_nc_5w2h
        ids = materialize_nc_5w2h(
            db, company,
            {'findings': findings_payload, 'uncertainties': list(d.get('uncertainties') or [])},
            result.get('sources') or [],
            scope_id=getattr(job, 'scope_id', None),
        )
        return ids[0] if ids else None
    elif tool in ('gro_pgr', 'incidente_sst'):
        from .auditing import materialize_nc_5w2h
        findings_payload = []
        if tool == 'gro_pgr':
            for item in (d.get('preliminary_adequacy_plan') or [])[:12]:
                findings_payload.append({
                    'title': f"[{item.get('nr_code', 'SST')}] {str(item.get('action', ''))[:140]}",
                    'severity': 'alta' if item.get('priority') == 'alta' else 'média',
                    'description': str(item.get('action', ''))[:1500],
                    'evidence_summary': f"Plano preliminar de adequação GRO/PGR ({item.get('kind', '')})",
                    'root_cause_hypothesis': 'Lacuna documental ou pendência normativa SST — validar em campo',
                    'action_5w2h': {
                        'what': str(item.get('action', ''))[:400],
                        'why': f"Atendimento aos requisitos da {item.get('nr_code', 'NR')} / GRO",
                        'where': str(d.get('establishment') or company.name)[:200],
                        'when': f"{int(item.get('deadline_days') or 30)} dias",
                        'who': str(item.get('owner') or 'Responsável SST')[:160],
                        'how': 'Elaborar/evidenciar controle técnico e validar por profissional habilitado',
                        'how_much': 'A estimar',
                    },
                    'source_ids': [],
                })
        else:
            for inv in (d.get('investigations') or [])[:8]:
                findings_payload.append({
                    'title': f"[{inv.get('incident_id', 'INC')}] {str(inv.get('title', ''))[:140]}",
                    'severity': 'alta',
                    'description': str(inv.get('description', ''))[:1500],
                    'evidence_summary': str(inv.get('immediate_containment', ''))[:800],
                    'root_cause_hypothesis': '; '.join(inv.get('systemic_factors') or [])[:600],
                    'action_5w2h': {
                        'what': '; '.join(inv.get('corrective_controls') or ['Implantar controles preventivos SST'])[:400],
                        'why': 'Eliminar causas de incidente ocupacional e prevenir recorrência',
                        'where': str(company.name)[:200],
                        'when': '30 dias',
                        'who': 'SESMT / CIPA / Liderança da Área',
                        'how': 'Aplicar hierarquia de controles e verificar eficácia em campo',
                        'how_much': 'A estimar',
                    },
                    'source_ids': list(inv.get('source_ids') or []),
                })
        if not findings_payload:
            raise ValueError('Nenhuma pendência ou ação corretiva SST encontrada para incorporar')
        ids = materialize_nc_5w2h(
            db, company,
            {'findings': findings_payload, 'uncertainties': list(d.get('uncertainties') or [])},
            result.get('sources') or [],
            scope_id=getattr(job, 'scope_id', None),
        )
        return ids[0] if ids else None
    else:
        raise ValueError('Tipo de rascunho não incorporável')
    db.add(obj)
    db.flush()
    return obj.id
