"""Bounded planning, source discovery and transparent analytics for desktop jobs."""
from __future__ import annotations
import re, socket, ipaddress
from urllib.parse import urlsplit, urlunsplit, urljoin
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
import httpx
from .evidence import normalize
from .analytics import profile, table, decimal, period
from .research import VisibleText


def public_url(url):
    u = urlsplit(url.strip())
    if u.scheme != 'https' or not u.hostname or u.username or u.password or u.port not in (None, 443) or u.query or u.fragment:
        raise ValueError('Use endereço HTTPS público, sem credenciais ou parâmetros.')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', u.hostname) or '.' not in u.hostname:
        raise ValueError('Domínio inválido')
    if any(not ipaddress.ip_address(r[4][0]).is_global for r in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)):
        raise ValueError('Endereço de rede privada bloqueado')
    return urlunsplit(('https', u.hostname, u.path or '/', '', ''))


def _canonical_host(hostname: str | None) -> str:
    host = (hostname or '').strip().lower().rstrip('.')
    return host[4:] if host.startswith('www.') else host


def _same_domain(host_a: str | None, host_b: str | None) -> bool:
    if not host_a or not host_b:
        return False
    return _canonical_host(host_a) == _canonical_host(host_b)


class Page(VisibleText):
    def __init__(self):
        super().__init__()
        self.meta = []
        self.links = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        a = dict(attrs)
        if tag == 'meta' and a.get('name', '').lower() in ('description', 'keywords', 'author'):
            self.meta.append(a['name'] + ': ' + a.get('content', ''))
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])


def fetch_public(url, *, client_factory=httpx.Client, max_redirects=3):
    current_url = public_url(url)
    initial_host = urlsplit(current_url).hostname
    raw = bytearray()
    encoding = 'utf-8'
    with client_factory(timeout=httpx.Timeout(18, connect=5), follow_redirects=False, trust_env=False) as c:
        for hop in range(max_redirects + 1):
            with c.stream('GET', current_url, headers={'Accept': 'text/html', 'User-Agent': 'PortalSGI'}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                    if hop >= max_redirects:
                        raise ValueError('Limite de redirecionamentos seguros excedido.')
                    target_raw = urljoin(current_url, r.headers['location'].strip())
                    next_url = public_url(target_raw)
                    if not _same_domain(urlsplit(next_url).hostname, initial_host):
                        raise ValueError('Redirecionamento fora do domínio bloqueado.')
                    current_url = next_url
                    continue
                r.raise_for_status()
                if 'text/html' not in r.headers.get('content-type', '').lower():
                    raise ValueError('Fonte não é HTML')
                raw = bytearray()
                for chunk in r.iter_bytes():
                    if len(raw) + len(chunk) > 2_000_000:
                        raise ValueError('Fonte excede limite')
                    raw.extend(chunk)
                encoding = r.encoding or 'utf-8'
                break
        else:
            raise ValueError('Limite de redirecionamentos seguros excedido.')
    p = Page()
    p.feed(raw.decode(encoding, errors='replace'))
    text = '\n'.join(dict.fromkeys(' '.join(x.split()) for x in p.meta + ''.join(p.parts).splitlines() if len(x.strip()) > 25))
    if len(text) < 100:
        raise ValueError('Página sem informação útil')
    return {
        'title': 'Site público: ' + urlsplit(current_url).hostname,
        'url': current_url,
        'retrieved_at': datetime.now(timezone.utc).isoformat(),
        'sha256_html': sha256(raw).hexdigest(),
        'text': text[:25000],
        'partial': len(text) > 25000 or b'id="root"' in raw,
        'notes': 'Autodeclaração pública, metadados e HTML visível; conteúdo dinâmico pode estar ausente. Não comprova conformidade.',
    }, p.links


def company_research(url, *, client_factory=httpx.Client, max_pages=8):
    u = public_url(url)
    root, links = fetch_public(u, client_factory=client_factory)
    root_url = root['url']
    root_host = urlsplit(root_url).hostname
    captures = [root]
    errors = []
    seen_urls = {u, root_url}
    for link in links:
        candidate = urljoin(root_url, link)
        p = urlsplit(candidate)
        if len(captures) >= max_pages:
            break
        if not _same_domain(p.hostname, root_host) or p.query or p.fragment:
            continue
        if not re.search(r'(sobre|empresa|produto|soluco|servic|qualidade|about|quem-somos|institucional|politica|certific|seguranca|sustentabilidade|segmento|atuacao|linha|fabrica|contato)', p.path, re.I):
            continue
        if candidate in seen_urls:
            continue
        seen_urls.add(candidate)
        try:
            item, _ = fetch_public(candidate, client_factory=client_factory)
            seen_urls.add(item['url'])
            if item['text'] not in [x['text'] for x in captures]:
                captures.append(item)
        except (httpx.HTTPError, ValueError, OSError) as exc:
            errors.append(type(exc).__name__)
    try:
        from .site_render import render_site
        rendered = render_site(root_url)
        if rendered:
            captures.extend(rendered)
        elif root['partial']:
            errors.append('Conteúdo dinâmico não capturado; somente HTML/metadados.')
    except Exception as exc:
        errors.append('Renderização opcional: ' + type(exc).__name__)
    return {'captures': captures, 'limitations': errors + ['Informações institucionais públicas; confirmar estabelecimento, operações, registros e escopo real.']}


TOOL_METADATA = {
    'pesquisa_empresa': {
        'agent': 'coordenador',
        'depends_on': [],
        'consumes': [],
        'query_focus': 'empresa produtos servicos unidades escopo institucional processos',
    },
    'pesquisa': {
        'agent': 'agente_02_sst',
        'depends_on': ['pesquisa_empresa'],
        'consumes': ['pesquisa_empresa'],
        'query_focus': 'normas oficiais portarias mte requisitos legais aplicaveis',
    },
    'normas_fontes': {
        'agent': 'agente_02_sst',
        'depends_on': ['pesquisa_empresa'],
        'consumes': ['pesquisa_empresa'],
        'query_focus': 'normas regulamentadoras nr seguranca saude trabalho mte',
    },
    'diagnostico': {
        'agent': 'agente_01_iso',
        'depends_on': ['pesquisa_empresa'],
        'consumes': ['pesquisa_empresa'],
        'query_focus': 'processos responsabilidades controle documental riscos indicadores auditoria',
    },
    'perfil_dados': {
        'agent': 'agente_03_dados',
        'depends_on': [],
        'consumes': [],
        'query_focus': 'planilhas colunas periodos medicoes registros quantitativos',
    },
    'bi_auto': {
        'agent': 'agente_03_dados',
        'depends_on': ['perfil_dados'],
        'consumes': ['perfil_dados', 'diagnostico'],
        'query_focus': 'indicadores series mensais metas medicoes desempenho',
    },
    'indicadores': {
        'agent': 'agente_03_dados',
        'depends_on': ['perfil_dados'],
        'consumes': ['perfil_dados', 'diagnostico'],
        'query_focus': 'indicador formula meta medicao desempenho periodo',
    },
    'cruzamento_dados': {
        'agent': 'agente_03_dados',
        'depends_on': ['perfil_dados'],
        'consumes': ['perfil_dados', 'bi_auto'],
        'query_focus': 'cruzamento multi fonte chave cardinalidade unidades metas tendencias linhagem celular',
    },
    'consulta_documental': {
        'agent': 'agente_03_dados',
        'depends_on': [],
        'consumes': ['diagnostico'],
        'query_focus': 'consulta documental busca hibrida classificacao duplicidades comparacao revisoes',
    },
    'preencher_modelo': {
        'agent': 'agente_03_dados',
        'depends_on': ['pesquisa_empresa', 'diagnostico'],
        'consumes': ['pesquisa_empresa', 'diagnostico'],
        'query_focus': 'preenchimento automatico modelo docx template campos empresa',
    },
    'anonimizacao_lgpd': {
        'agent': 'agente_03_dados',
        'depends_on': [],
        'consumes': [],
        'query_focus': 'lgpd anonimizacao dados pessoais cpf cnpj rg telefone email cep privacidade pii',
    },
    'matriz': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'pesquisa_empresa'],
        'consumes': ['pesquisa_empresa', 'diagnostico'],
        'query_focus': 'criterios autorizados requisitos iso evidencias rastreabilidade',
    },
    'processos': {
        'agent': 'agente_01_iso',
        'depends_on': ['pesquisa_empresa', 'diagnostico', 'perfil_dados', 'bi_auto'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'perfil_dados', 'bi_auto'],
        'query_focus': 'processos entradas saidas responsaveis riscos controles indicadores',
    },
    'analise': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'matriz', 'processos'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'matriz', 'processos', 'perfil_dados', 'bi_auto'],
        'query_focus': 'criterios autorizados lacunas evidencias nao conformidades riscos',
    },
    'nrs': {
        'agent': 'agente_02_sst',
        'depends_on': ['pesquisa_empresa', 'diagnostico', 'normas_fontes', 'pesquisa', 'processos'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'normas_fontes', 'pesquisa', 'processos'],
        'query_focus': 'seguranca saude ocupacional nr maquinas eletricidade altura epi pgr pcmso',
    },
    'gro_pgr': {
        'agent': 'agente_02_sst',
        'depends_on': ['nrs'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'nrs', 'processos'],
        'query_focus': 'gro pgr inventario de riscos perigos exposicoes hierarquia de controles capacitacao sst',
    },
    'inspecao_sst': {
        'agent': 'agente_02_sst',
        'depends_on': ['nrs'],
        'consumes': ['nrs', 'gro_pgr'],
        'query_focus': 'inspecao sst checklist campo equipamentos protecoes sinalizacao condicoes reais',
    },
    'incidente_sst': {
        'agent': 'agente_02_sst',
        'depends_on': ['nrs'],
        'consumes': ['nrs', 'gro_pgr'],
        'query_focus': 'acidente incidente quase acidente arvore de causas cat contencao controles sst',
    },
    'auditoria': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'matriz', 'processos', 'sipoc_bpmn', 'riscos_fmea', 'analise', 'nrs'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'matriz', 'processos', 'sipoc_bpmn', 'riscos_fmea', 'analise', 'nrs'],
        'query_focus': 'auditoria checklist criterios evidencias registros verificacao conformidade',
    },
    'nc_5w2h': {
        'agent': 'agente_01_iso',
        'depends_on': ['auditoria', 'analise', 'matriz', 'nrs', 'gro_pgr', 'inspecao_sst', 'incidente_sst', 'bi_auto', 'indicadores'],
        'consumes': ['diagnostico', 'processos', 'matriz', 'analise', 'auditoria', 'nrs', 'gro_pgr', 'inspecao_sst', 'incidente_sst', 'bi_auto', 'indicadores'],
        'query_focus': 'nao conformidade achados lacunas causa raiz acao corretiva prazo responsavel 5w2h',
    },
    'procedimento': {
        'agent': 'agente_01_iso',
        'depends_on': ['processos', 'matriz', 'analise', 'nrs'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'processos', 'matriz', 'analise', 'nrs'],
        'query_focus': 'procedimento operacional instrucao responsabilidades sequencia registros revisao',
    },
    'formulario': {
        'agent': 'agente_03_dados',
        'depends_on': ['diagnostico', 'processos', 'auditoria', 'nrs', 'perfil_dados', 'bi_auto', 'indicadores', 'procedimento'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'processos', 'matriz', 'analise', 'auditoria', 'nrs', 'perfil_dados', 'bi_auto', 'indicadores', 'procedimento'],
        'query_focus': 'formulario checklist campos coleta inspecao registro evidencias',
    },
    'curso': {
        'agent': 'agente_04_ensino',
        'depends_on': ['diagnostico', 'processos', 'matriz', 'analise', 'nrs', 'gro_pgr', 'procedimento', 'nc_5w2h', 'formulario', 'bi_auto', 'indicadores'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'processos', 'matriz', 'analise', 'nrs', 'gro_pgr', 'procedimento', 'perfil_dados', 'bi_auto', 'indicadores', 'nc_5w2h', 'formulario'],
        'query_focus': 'treinamento capacitacao objetivos modulos pratica avaliacao competencias',
    },
    'revisoes': {
        'agent': 'agente_01_iso',
        'depends_on': [],
        'consumes': [],
        'query_focus': 'revisao alteracoes versao documento controle documental',
    },
    'implantacao_sgi': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'matriz', 'processos'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'matriz', 'processos'],
        'query_focus': 'implantacao cronograma pdca plano de melhoria metas fases responsaveis',
    },
    'sipoc_bpmn': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'processos'],
        'consumes': ['pesquisa_empresa', 'diagnostico', 'processos'],
        'query_focus': 'sipoc bpmn fluxograma fornecedores entradas saidas clientes interdependencias',
    },
    'capa_8d': {
        'agent': 'agente_01_iso',
        'depends_on': ['auditoria', 'nc_5w2h'],
        'consumes': ['diagnostico', 'processos', 'auditoria', 'nc_5w2h'],
        'query_focus': '8d capa ishikawa 5 porques causa raiz contencao acao corretiva eficacia',
    },
    'riscos_fmea': {
        'agent': 'agente_01_iso',
        'depends_on': ['diagnostico', 'processos', 'nc_5w2h'],
        'consumes': ['diagnostico', 'processos', 'auditoria', 'nc_5w2h'],
        'query_focus': 'fmea riscos oportunidades severidade ocorrencia deteccao modo de falha controles',
    },
    'spc_msa': {
        'agent': 'agente_01_iso',
        'depends_on': ['perfil_dados'],
        'consumes': ['perfil_dados'],
        'query_focus': 'spc cep carta de controle cpk capabilidade msa gauge r&r repetibilidade medicao',
    },
    'sintese_executiva': {
        'agent': 'coordenador',
        'depends_on': [],
        'consumes': [],
        'query_focus': 'sintese executiva achados entregas pendencias criticas plano de acao',
    },
}


def query_focus_for(tool: str, prompt: str = '') -> str:
    base_focus = TOOL_METADATA.get(tool, {}).get('query_focus', '')
    prompt_clean = ' '.join((prompt or '').split())
    if base_focus and prompt_clean:
        return f'{base_focus} {prompt_clean[:240]}'.strip()
    return base_focus or prompt_clean


def build_step_specs(steps, prompt='', objective='qualidade', groups=None):
    """Build structured step specifications with dependencies, retrieval focus and handoff inputs."""
    specs = []
    seen = []
    for tool in steps:
        meta = TOOL_METADATA.get(tool, {'agent': 'coordenador', 'depends_on': [], 'consumes': [], 'query_focus': ''})
        if tool == 'sintese_executiva':
            depends_on = list(seen)
            consumes = list(seen)
        else:
            depends_on = [t for t in meta['depends_on'] if t in seen]
            consumes = [t for t in meta['consumes'] if t in seen]
        specs.append({
            'tool': tool,
            'agent': meta['agent'],
            'depends_on': depends_on,
            'consumes': consumes,
            'query_focus': query_focus_for(tool, prompt),
        })
        seen.append(tool)
    return specs


def _normalize_intent_payload(intent) -> dict | None:
    if intent is None:
        return None
    if hasattr(intent, 'model_dump'):
        return intent.model_dump()
    if isinstance(intent, dict):
        return dict(intent)
    return None


def plan(
    objective,
    prompt,
    docs,
    criteria,
    ai,
    metric,
    form,
    procedure,
    research,
    site,
    auto=True,
    intent=None,
    *,
    planner_fn=None,
    folder=None,
    providers=None,
    company=None,
    include_structured=False,
    supplied_tools=(),
):
    """Plan executable steps via AI coordinator (CoordinatorPlan/IntentPlan) when ai=True & auto=True,
    with clean deterministic fallback only when ai=False or AI planning is unavailable/fails.
    """
    q = normalize(prompt)
    has_docs = bool(docs)
    sources = has_docs or bool(site) or research

    def match(*terms):
        return any(re.search(r'(?<!\w)' + re.escape(t) + r'\w*', q) for t in terms)

    if auto and ai and intent is None:
        if callable(planner_fn):
            try:
                intent = planner_fn(objective, prompt, docs, criteria)
            except (ValueError, RuntimeError, TypeError):
                intent = None
        elif folder is not None or providers is not None:
            from .consultation import plan_with_ai
            intent = plan_with_ai(
                objective,
                prompt,
                docs=docs,
                criteria=criteria,
                metric=metric,
                research=research,
                site=site,
                folder=folder,
                providers=providers,
                company=company,
            )

    intent_data = _normalize_intent_payload(intent)
    groups = {objective}
    explicit_nc = match('5w2h', 'nao conformidade', 'acao corretiva', 'plano de acao', 'achado')
    explicit_synthesis = match('sintese', 'resumo executivo', 'relatorio executivo', 'consolidado', 'consolidacao')
    requested_tools: set[str] = set()

    if auto and intent_data is not None:
        ai_groups = {
            g for g in (intent_data.get('objectives') or [])
            if g in ('qualidade', 'seguranca', 'dados', 'treinamento')
        }
        if ai_groups:
            groups = ai_groups
            if objective == 'treinamento':
                groups.add('treinamento')
        form = form or bool(intent_data.get('form'))
        procedure = procedure or bool(intent_data.get('procedure'))
        explicit_nc = explicit_nc or bool(intent_data.get('nc_5w2h'))
        explicit_synthesis = explicit_synthesis or bool(intent_data.get('synthesis'))
        requested_tools = {str(t) for t in (intent_data.get('tools') or []) if str(t) in TOOL_METADATA}
        if 'nc_5w2h' in requested_tools:
            explicit_nc = True
        if 'sintese_executiva' in requested_tools:
            explicit_synthesis = True
        if 'formulario' in requested_tools:
            form = True
        if 'procedimento' in requested_tools:
            procedure = True
        if 'curso' in requested_tools:
            groups.add('treinamento')
        if requested_tools & {'nrs', 'normas_fontes'}:
            groups.add('seguranca')
        if requested_tools & {'perfil_dados', 'bi_auto', 'indicadores'}:
            groups.add('dados')
        if requested_tools & {'diagnostico', 'matriz', 'processos', 'analise', 'auditoria'}:
            groups.add('qualidade')
    if auto:
        # Complement with explicit keyword signals from prompt (also acts as clean fallback when ai=False or intent=None).
        if objective != 'treinamento' and match('auditoria', 'iso', 'qualidade', 'processos', '5w2h', 'corretiva', 'conformidade'):
            groups.add('qualidade')
        if objective != 'treinamento' and match('nr', 'seguranca', 'sst', 'ocupacional'):
            groups.add('seguranca')
        if match('indicador', 'planilha', 'formulario', 'dashboard', 'estatistica'):
            groups.add('dados')
        if match('curso', 'treinamento', 'apostila', 'slides'):
            groups.add('treinamento')

    steps = []
    missing = []
    if site:
        steps.append('pesquisa_empresa')
    if research:
        steps.append('normas_fontes' if auto and 'seguranca' in groups else 'pesquisa')
    if 'qualidade' in groups:
        steps += ['diagnostico']
        if criteria:
            steps += ['matriz']
        else:
            missing.append('Critérios ISO autorizados não cadastrados; não será emitida avaliação normativa.')
        if (ai and sources) or (include_structured and auto and match('processo', 'sipoc', 'bpmn', 'fluxograma')):
            steps += ['processos']
            if criteria and ai and sources:
                steps += ['analise']
        elif auto and not include_structured:
            missing.append('Mapeamento inteligente requer IA e fontes autorizadas.')
        steps += ['auditoria']
        if (ai and sources and ('auditoria' in steps or 'analise' in steps)) or (include_structured and explicit_nc):
            steps += ['nc_5w2h']
        elif explicit_nc and not (ai and sources):
            missing.append('Plano de ação 5W2H / NCs requer IA e fontes autorizadas.')
    elif explicit_nc:
        if (ai and sources) or include_structured:
            steps += ['nc_5w2h']
        else:
            missing.append('Plano de ação 5W2H / NCs requer IA e fontes autorizadas.')
    if 'seguranca' in groups:
        steps += ['nrs']
    if 'dados' in groups:
        if has_docs:
            steps += ['diagnostico', 'perfil_dados']
        if metric.get('document_id'):
            steps += ['indicadores']
        elif any(Path(d.filename).suffix.lower() in ('.csv', '.xlsx') for d in docs):
            steps += ['bi_auto']
        else:
            missing.append('Sem planilha selecionada: valores de indicadores não serão inventados.')
    if form or (auto and 'dados' in groups and match('formulario', 'checklist', 'registro', 'ficha')):
        if ai or include_structured:
            steps += ['formulario']
        else:
            missing.append('Formulário solicitado requer IA autorizada.')
    if procedure or (auto and match('procedimento', 'instrucao', 'pop')):
        if (ai and sources) or include_structured:
            steps += ['procedimento']
        else:
            missing.append('Procedimento solicitado requer fontes e IA autorizadas.')
    if 'treinamento' in groups:
        if (ai and sources) or include_structured:
            steps += ['curso']
        else:
            missing.append('Curso requer IA e material de referência autorizado.')
    pending = dict.fromkeys([*steps, *supplied_tools])
    steps = []
    while pending:
        tool = next((tool for tool in pending if not pending.keys() & set(TOOL_METADATA[tool]['depends_on'])), None)
        if tool is None:
            raise ValueError('O plano contém dependências incompatíveis entre as etapas.')
        steps.append(tool)
        del pending[tool]
    if not steps:
        raise ValueError('Não há etapas executáveis: ' + '; '.join(missing))
    if (len(groups) >= 2 and len(steps) >= 2) or (explicit_synthesis and len(steps) >= 1):
        if 'sintese_executiva' not in steps:
            steps.append('sintese_executiva')
    return steps, missing


def profile_data(docs, folder):
    from .data_intelligence import audit_tabular_dataset
    rows = []
    for d in docs:
        if Path(d.filename).suffix.lower() not in ('.csv', '.xlsx'):
            continue
        raw = (folder / 'uploads' / d.storage_name).read_bytes()
        try:
            # First detect sheets if XLSX, fallback cleanly to strict profile on single CSV/XLSX
            try:
                p_base = profile(raw, d.filename, auto_detect_header=True)
            except ValueError:
                p_base = profile(raw, d.filename)
            audit = audit_tabular_dataset(raw, d.filename, p_base.get('sheet', ''), document_id=d.id, sha256=d.sha256)
            rows.append({
                'document_id': d.id,
                'filename': d.filename,
                'sha256': d.sha256,
                'header_row': audit['header_row'],
                'quality_issues': audit['quality_issues'],
                **p_base,
            })
        except (ValueError, TypeError, KeyError) as exc:
            rows.append({'document_id': d.id, 'filename': d.filename, 'error': str(exc)})
    return {'rows': rows, 'scope': 'Perfil descritivo de planilhas com detecção de cabeçalho deslocado, unidades e qualidade. Nenhum significado empresarial presumido.'}


def _date_column_score(col: dict, idx: int) -> tuple[int, int, int, int]:
    name = normalize(col['name'])
    score = 0
    if name in ('competencia', 'periodo', 'mes', 'referencia', 'mes_referencia', 'mes referencia'):
        score += 40
    elif name in ('data', 'dt', 'date'):
        score += 30
    elif re.search(r'(competencia|periodo|referencia|emissao|registro|lancamento|movimento|venda|pedido|producao|inspecao|ocorrencia|medicao|auditoria)', name):
        score += 25
    elif name.startswith('data') or name.startswith('dt'):
        score += 10
    if re.search(r'(nascimento|validade|vencimento|atualizacao|alteracao|criacao|cadastro|ultima|previsao|entrega|prazo|termino|fim)', name):
        score -= 25
    return (score, int(col.get('sample_count', 0)), -int(col.get('missing_in_sample', 0)), -idx)


def _select_primary_date_column(columns: list[dict]) -> tuple[str | None, dict | None]:
    candidates = [(idx, col) for idx, col in enumerate(columns) if col.get('period')]
    if not candidates:
        return None, None
    if len(candidates) == 1:
        return candidates[0][1]['name'], None
    ranked = sorted(candidates, key=lambda pair: _date_column_score(pair[1], pair[0]), reverse=True)
    chosen = ranked[0][1]['name']
    return chosen, {
        'selected_period_column': chosen,
        'candidate_period_columns': [col['name'] for _, col in candidates],
        'reason': f'Múltiplas colunas de data detectadas ({", ".join(col["name"] for _, col in candidates)}); selecionada "{chosen}" como período principal.',
    }


def auto_bi(docs, folder):
    """Describe all numeric columns by period (supports shifted headers & multiple sheets); no invented ratios or joins."""
    from .analytics import calculate
    out = []
    errors = []
    for d in docs:
        if Path(d.filename).suffix.lower() not in ('.csv', '.xlsx'):
            continue
        raw = (folder / 'uploads' / d.storage_name).read_bytes()
        try:
            p = profile(raw, d.filename, auto_detect_header=True)
            tabs = p['sheets'] or ['']
            for tab in tabs[:12]:
                p = profile(raw, d.filename, tab, auto_detect_header=True)
                primary_date, disambiguation = _select_primary_date_column(p['columns'])
                nums = [
                    x['name'] for x in p['columns']
                    if x['numeric'] and not x['period']
                    and not re.search(r'(^id$|codigo|cnpj|cpf|matricula|cep|telefone)', normalize(x['name']))
                ]
                if not primary_date:
                    errors.append({'file': d.filename, 'sheet': tab, 'reason': 'Período ausente; configurar manualmente.'})
                    continue
                if disambiguation:
                    errors.append({'file': d.filename, 'sheet': tab, 'kind': 'info', **disambiguation})
                for col in nums[:8]:
                    for op in ('soma', 'média'):
                        try:
                            out.append({
                                'document_id': d.id,
                                'filename': d.filename,
                                'sheet': tab,
                                'sha256': d.sha256,
                                'column': col,
                                'period_column': primary_date,
                                **calculate(raw, d.filename, tab, primary_date, col, op, trace=True, auto_detect_header=True),
                            })
                        except ValueError as exc:
                            errors.append({'file': d.filename, 'column': col, 'reason': str(exc)})
        except (ValueError, TypeError, KeyError) as exc:
            errors.append({'file': d.filename, 'reason': str(exc)})
    return {
        'series': out[:32],
        'issues': errors,
        'scope': 'Estatísticas candidatas com linhagem por célula/linha/coluna. Não agrega empresas nem infere denominadores. Limite 32 séries; valide unidades e significado.',
    }
