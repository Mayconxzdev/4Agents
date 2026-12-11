"""Local desktop service. No HTTP listener and no user password."""
from pathlib import Path
from hashlib import sha256
import os, uuid, mimetypes, sqlite3, tempfile, zipfile, inspect, re
from io import BytesIO
from contextlib import closing
from urllib.parse import urlparse
from sqlalchemy import select, func, delete, update
from .models import (
    Company,
    Document,
    DocumentPassage,
    IndexRun,
    ConsultationJob,
    Event,
    AuthorizedCriterion,
    EvidenceLink,
    AuditCheck,
    Finding,
    CriterionAssessment,
)
from .documents import MAX_UPLOAD, ALLOWED_EXTENSIONS, validate_office_container
from .indexing import extended_index
from .consultation import configured_providers, provider_signature, resolve_docs, AI_TOOLS, TOOLS, MAX_JOB_DOCUMENTS
from .job_runner import lock, find_scoped, Worker
from .storage import initialize_storage, next_document_id
from .native_exports import export_desktop
from .analytics import profile
from .goals import DocumentRevision, ExecutionProfile, GoalSpec, RequestedDeliverables
from .capabilities import artifact_key, plan_goal
from .capability_adapters import builtin_registry, configured_approvals, normalize_request, planning_facts, step_specs
from .universal_queue import update_plan
from .enterprise_memory import (
    artifacts, connect, document_node, event, invalidate, latest_enterprise_profile, node_dict, require_scope, same_scope, verified_context,
)
from .memory_service import MemoryService
from .company_lookup import valid_cnpj, normalize_cnpj, _normalize_website
from .provider_settings import save, environment_override
from . import adaptive_ai as _adaptive
from .adaptive_ai import KNOWN_CLOUD_PROVIDERS, configure_cloud, list_cloud_models, test_provider_connection

CLOUD_DISPLAY_NAMES = {
    'gemini': 'Google Gemini (Free)',
    'groq': 'Groq Cloud (Free)',
    'openrouter': 'OpenRouter (:free)',
    'cloudflare': 'Cloudflare Workers AI',
    'huggingface': 'Hugging Face Inference',
    'nvidia': 'NVIDIA NIM (Trial)',
    'sambanova': 'SambaNova Cloud',
    'cohere': 'Cohere (Trial)',
    'cerebras': 'Cerebras',
    'mistral': 'Mistral AI',
    'chutes': 'Chutes AI',
    'together': 'Together AI',
    'deepseek': 'DeepSeek',
    'openai': 'OpenAI',
    'anthropic': 'Anthropic',
    'xai': 'xAI',
}
DEFAULT_CLOUD_PRESETS = [
    {'id': 'gemini', 'name': 'Google Gemini (Free)', 'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai', 'api_style': 'compatible'},
    {'id': 'groq', 'name': 'Groq Cloud (Free)', 'base_url': 'https://api.groq.com/openai/v1', 'api_style': 'compatible'},
    {'id': 'openrouter', 'name': 'OpenRouter (:free)', 'base_url': 'https://openrouter.ai/api/v1', 'api_style': 'compatible'},
    {'id': 'huggingface', 'name': 'Hugging Face Inference', 'base_url': 'https://router.huggingface.co/v1', 'api_style': 'compatible'},
    {'id': 'nvidia', 'name': 'NVIDIA NIM (Trial)', 'base_url': 'https://integrate.api.nvidia.com/v1', 'api_style': 'compatible'},
    {'id': 'sambanova', 'name': 'SambaNova Cloud', 'base_url': 'https://api.sambanova.ai/v1', 'api_style': 'compatible'},
    {'id': 'cohere', 'name': 'Cohere (Trial)', 'base_url': 'https://api.cohere.ai/compatibility/v1', 'api_style': 'compatible'},
    {'id': 'cerebras', 'name': 'Cerebras', 'base_url': 'https://api.cerebras.ai/v1', 'api_style': 'compatible'},
    {'id': 'mistral', 'name': 'Mistral AI', 'base_url': 'https://api.mistral.ai/v1', 'api_style': 'compatible'},
    {'id': 'chutes', 'name': 'Chutes AI', 'base_url': 'https://llm.chutes.ai/v1', 'api_style': 'compatible'},
    {'id': 'openai', 'name': 'OpenAI', 'base_url': 'https://api.openai.com/v1', 'api_style': 'openai-responses'},
    {'id': 'anthropic', 'name': 'Anthropic', 'base_url': 'https://api.anthropic.com/v1', 'api_style': 'anthropic'},
    {'id': 'deepseek', 'name': 'DeepSeek', 'base_url': 'https://api.deepseek.com/v1', 'api_style': 'compatible'},
    {'id': 'xai', 'name': 'xAI', 'base_url': 'https://api.x.ai/v1', 'api_style': 'compatible'},
    {'id': 'together', 'name': 'Together AI', 'base_url': 'https://api.together.xyz/v1', 'api_style': 'compatible'},
]


def _resolve_explicit_rate_mapping(request_text, documents, data_dir):
    """Resolve an explicitly named numerator/denominator from scoped spreadsheets.

    Ambiguous files, sheets, headers or period columns require clarification;
    this helper never guesses a mapping from similarity or column order.
    """
    from .analytics import calculate
    from .data_intelligence import audit_tabular_dataset
    from .evidence import normalize

    request = normalize(request_text or '')
    calculation_verbs = {
        'calcule', 'calcular', 'calculo', 'apure', 'apurar', 'meca', 'medir',
        'mensure', 'estime', 'estimar', 'determine', 'determinar', 'obtenha', 'obter',
        'gere', 'gerar', 'produza', 'produzir', 'crie', 'criar', 'monte', 'montar',
        'prepare', 'preparar', 'elabore', 'elaborar',
    }
    other_actions = {
        'atualize', 'atualizar', 'avalie', 'avaliar', 'analise', 'analisar',
        'compare', 'comparar', 'construa', 'construir', 'faca', 'fazer',
        'desenvolva', 'desenvolver', 'audite', 'auditar', 'revise', 'revisar',
        'verifique', 'verificar', 'inspecione', 'inspecionar',
    }
    all_actions = calculation_verbs | other_actions
    action = r'(?:' + '|'.join(re.escape(verb) for verb in sorted(all_actions, key=len, reverse=True)) + r')'
    boundary = rf'(?=(?:[.!?;]\s*|,\s*(?:(?:e|tambem)\s+)?{action}\b|\s+(?:(?:e|tambem)\s+)?{action}\b|\s+(?:(?:e(?:\s+tambem)?|tambem)\s+)?(?:a\s+)?taxa\s+de\b|$))'
    rate_pattern = re.compile(rf'\btaxa\s+de\s+(.+?)\s+sobre\s+(.+?){boundary}')
    directive = re.compile(r'\b(?P<verb>' + action[3:-1] + r')\b')
    mentions = list(re.finditer(r'\btaxa\s+de\b', request))
    matches_by_start = {}
    for mention in mentions:
        match = rate_pattern.match(request, mention.start())
        if match:
            matches_by_start[mention.start()] = match

    intended_rates = []
    for mention in mentions:
        clause_start = max(request.rfind(mark, 0, mention.start()) for mark in '.!?;\n') + 1
        preceding = request[clause_start:mention.start()]
        directives = list(directive.finditer(preceding))
        if directives:
            last = directives[-1]
            action_end = clause_start + last.end()
            linking_words = set(re.findall(r'[a-z0-9]+', request[action_end:mention.start()]))
            allowed_linking_words = {
                'a', 'o', 'as', 'os', 'da', 'do', 'das', 'dos', 'na', 'no', 'nas', 'nos',
                'em', 'para', 'por', 'de', 'tambem', 'mensalmente', 'semanalmente', 'anualmente',
            }
            linked_to_current_rate = (
                last.group('verb') in calculation_verbs
                and linking_words <= allowed_linking_words
            )
            if last.group('verb') in calculation_verbs and not linked_to_current_rate:
                previous_formulas = [
                    (start, match) for start, match in matches_by_start.items()
                    if action_end <= start < mention.start() and match.end() < mention.start()
                ]
                if previous_formulas:
                    previous_start, previous_match = max(previous_formulas, key=lambda item: item[0])
                    before_previous = set(re.findall(r'[a-z0-9]+', request[action_end:previous_start]))
                    connector = request[previous_match.end():mention.start()]
                    linked_to_current_rate = (
                        before_previous <= allowed_linking_words
                        and bool(re.fullmatch(r'\s+(?:e(?:\s+tambem)?|tambem)\s+(?:a\s+)?', connector))
                    )
            if linked_to_current_rate:
                intended_rates.append(mention)
        elif mention.start() in matches_by_start:
            # Formula explicitamente delimitada também é utilizável sem verbo no pedido.
            intended_rates.append(mention)

    if not intended_rates:
        return None
    if len(intended_rates) > 1:
        return {
            'question_key': 'multiple_rate_requests',
            'question': 'O pedido contém mais de uma taxa. Confirme cada numerador e denominador separadamente para não omitir nem misturar cálculos.',
        }
    matches = [matches_by_start[item.start()] for item in intended_rates if item.start() in matches_by_start]
    if not matches:
        return {
            'question': 'Para calcular essa taxa, indique as colunas do numerador e do denominador e confirme o período quando houver mais de uma opção.',
        }
    match = matches[0]

    numerator_name, denominator_name = (part.strip() for part in match.groups())
    if not numerator_name or not denominator_name:
        return {'question': 'Indique os nomes exatos do numerador e do denominador da taxa.'}

    datasets = []
    for document in documents:
        extension = Path(document.filename).suffix.lower()
        if extension not in ('.csv', '.xlsx'):
            continue
        try:
            raw = (Path(data_dir) / 'uploads' / document.storage_name).read_bytes()
        except OSError:
            continue
        if extension == '.xlsx':
            from openpyxl import load_workbook

            try:
                workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
                try:
                    sheets = list(workbook.sheetnames)
                finally:
                    workbook.close()
            except (ValueError, OSError, zipfile.BadZipFile):
                continue
        else:
            sheets = ['']
        for sheet in sheets:
            try:
                dataset = audit_tabular_dataset(
                    raw, document.filename, sheet,
                    document_id=document.id, sha256=document.sha256,
                )
            except (ValueError, OSError, zipfile.BadZipFile):
                continue
            dataset['_document'] = document
            datasets.append(dataset)

    candidates = []
    wanted_num = normalize(numerator_name)
    wanted_den = normalize(denominator_name)
    for dataset in datasets:
        if dataset.get('header_deduplicated'):
            continue
        columns = dataset.get('columns', [])
        numerator = [c for c in columns if normalize(c['name']) == wanted_num and c.get('numeric')]
        denominator = [c for c in columns if normalize(c['name']) == wanted_den and c.get('numeric')]
        periods = [c for c in columns if c.get('period')]
        if len(numerator) == len(denominator) == 1 and len(periods) == 1 and numerator[0]['name'] != denominator[0]['name']:
            candidates.append((dataset, numerator[0], denominator[0], periods[0]))

    if len(candidates) != 1:
        reason = (
            'Não encontrei uma única planilha com essas duas colunas numéricas e um período inequívoco.'
            if not candidates else
            'As mesmas colunas aparecem em mais de uma planilha ou aba elegível.'
        )
        return {'question': reason}

    dataset, numerator, denominator, period_column = candidates[0]
    issues = dataset.get('quality_issues', {})
    if issues.get('duplicate_rows'):
        return {'question': 'Há linhas duplicadas na planilha; confirme se devem entrar no cálculo.'}
    relevant_columns = {numerator['name'], denominator['name']}
    if any(conflict.get('column') in relevant_columns for conflict in issues.get('unit_conflicts', [])):
        return {'question': 'As colunas da taxa contêm unidades inconsistentes; padronize-as antes do cálculo.'}

    document = dataset['_document']
    mapping = {
        'document_id': document.id,
        'name': f"{numerator['name']} sobre {denominator['name']}",
        'sheet': dataset.get('sheet', ''),
        'period_col': period_column['name'],
        'value_col': numerator['name'],
        'operation': 'percentual',
        'denominator_col': denominator['name'],
        'unit': '%',
        'auto_detect_header': True,
    }
    try:
        calculate(
            (Path(data_dir) / 'uploads' / document.storage_name).read_bytes(),
            document.filename,
            mapping['sheet'],
            mapping['period_col'],
            mapping['value_col'],
            mapping['operation'],
            mapping['denominator_col'],
            trace=True,
            auto_detect_header=True,
        )
    except ValueError as exc:
        return {'question': f'O mapeamento é identificável, mas os dados não permitem calcular a taxa com segurança: {exc}'}

    prefix = request[:match.start()].strip()
    trailing = request[match.end():].strip(' .!?;')
    simple_request = (
        not trailing
        and bool(re.fullmatch(
            r'(?:por favor\s+)?(?:calcular|calcule|calculo(?:\s+de)?)(?:\s+tambem)?(?:\s+a)?',
            prefix,
        ))
    )
    return {'mapping': mapping, 'single_rate_request': simple_request}

class Service(MemoryService):
    def __init__(self,folder,*,registry=None,approved_extensions=None):
        self.folder=Path(folder).resolve()
        self.engine,self.factory,_=initialize_storage(self.folder)
        self._approved_extensions = configured_approvals() if approved_extensions is None else approved_extensions
        self.registry=registry if registry is not None else builtin_registry(
            self._approved_extensions,
            data_dir=self.folder,
        )
        self.worker=Worker(self.factory,self.folder,registry=self.registry)
        self.worker.start()
    def close(self):
        self.worker.shutdown()
        self.engine.dispose()
    def companies(self):
        with self.factory() as db:
            return [
                dict(
                    id=x.id,
                    name=x.name,
                    cnpj=x.cnpj,
                    sector=x.sector,
                    description=x.description,
                    website=getattr(x, 'website', '') or '',
                    cnae_principal=getattr(x, 'cnae_principal', '') or '',
                    cnaes_secundarios=list(getattr(x, 'cnaes_secundarios', None) or []),
                    uf=getattr(x, 'uf', '') or '',
                    headcount=getattr(x, 'headcount', None),
                )
                for x in db.scalars(select(Company).order_by(Company.name))
            ]

    def intake_answers(self, cid, *, scope_id=None):
        """Respostas ATIVAS da unidade. Dados locais, nunca enviados à nuvem."""
        from .models import KnowledgeNode
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            nodes = db.scalars(
                select(KnowledgeNode).where(
                    KnowledgeNode.company_id == cid,
                    KnowledgeNode.scope_key == (scope_id or 0),
                    KnowledgeNode.kind == 'contexto',
                    KnowledgeNode.stale.is_(False),
                ).order_by(KnowledgeNode.id.desc())
            )
            answers = {}
            for node in nodes:
                if not node.title.startswith('Triagem: '):
                    continue
                payload = node.payload or {}
                key = payload.get('key')
                if not key or key in answers:
                    continue
                answers[key] = {
                    'id': node.id, 'answer': payload.get('answer', ''),
                    'state': node.state, 'revision': node.revision,
                    'actor': (node.provenance or {}).get('actor', ''),
                }
            return answers

    def record_intake_answer(self, cid, key, answer, actor, *, scope_id=None):
        """Registra declaração com revisão; nunca a promove a fato verificado."""
        if not isinstance(key, str) or not re.fullmatch(r'[a-z0-9_]{1,80}', key):
            raise ValueError('Identificador da pergunta inválido.')
        if not isinstance(answer, str) or not answer.strip() or len(answer) > 1800:
            raise ValueError('Informe uma resposta com até 1800 caracteres.')
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 120:
            raise ValueError('Informe o responsável pelo registro.')
        report = self.enterprise_readiness(cid, scope_id=scope_id)
        allowed = {
            q['key'] for area in report['areas'].values()
            for q in area['questions']
        }
        if key not in allowed:
            raise ValueError('Pergunta não faz parte da triagem desta empresa/unidade.')
        return self.record_memory(
            cid, scope_id, 'contexto', 'Triagem: ' + key,
            {'key': key, 'answer': answer.strip()},
            state='declaração', actor=actor.strip(),
            provenance={'origin': 'interna', 'reference': 'declaração na entrevista',
                        'source': 'triagem_operacional'},
        )

    def verify_intake_answer(self, cid, key, document_id, reviewer, justification, *,
                             scope_id=None):
        """Promoção EXPLÍCITA da declaração a contexto verificado, com fonte vigente.

        A automação nunca certifica conformidade; profissional assume a
        responsabilidade por ter conferido o conteúdo da evidência escolhida.
        """
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer)>120:
            raise ValueError('Informe quem conferiu a declaração.')
        if not isinstance(justification, str) or len(justification.strip())<15 or len(justification)>1500:
            raise ValueError('Descreva a conferência da evidência em pelo menos 15 caracteres.')
        if type(document_id) is not int or document_id <= 0:
            raise ValueError('Selecione uma evidência documental vigente da empresa.')
        previous = self.intake_answers(cid,scope_id=scope_id).get(key)
        if not previous:
            raise ValueError('Responda a pergunta antes de tentar validá-la.')
        with self.factory() as db:
            require_scope(db,cid,scope_id)
            doc = db.get(Document,document_id)
            if not same_scope(doc,cid,scope_id) or not doc.is_current:
                raise ValueError('Documento não pertence ao escopo vigente da empresa.')
            if str(doc.extraction_status or '').strip().lower() not in (
                'extraído','extraido','indexado','ok'):
                raise ValueError('Documento ainda não possui extração/estrutura legível.')
            doc_label = f'{doc.title}, revisão {doc.revision_index}, SHA-256 {doc.sha256[:12]}'
        # Conservar a trilha de origem e a revisão documental existente.
        source = self.document_evidence(cid,document_id,scope_id=scope_id)
        return self.record_memory(
            cid, scope_id, 'contexto', 'Triagem: ' + key,
            {'key':key, 'answer':previous['answer']},
            state='verificado',actor=reviewer.strip(),
            provenance={
                'origin':'interna',
                'reference':'validação da consultora com documento vigente',
                'document_id':document_id,
                'document_label':doc_label,
                'justification':justification.strip(),
            },source_ids=[source['id']],
        )

    def enterprise_readiness(self, cid, *, scope_id=None, as_of=None):
        """Triagem offline por empresa/unidade; não cruza clientes nem usa IA."""
        from .enterprise_readiness import build_enterprise_readiness
        with self.factory() as db:
            company = db.get(Company, cid)
            scope = require_scope(db, cid, scope_id)
            docs = db.scalars(
                select(Document).where(
                    Document.company_id == cid,
                    Document.scope_id == scope_id,
                    Document.is_current.is_(True),
                ).order_by(Document.id)
            )
            doc_inventory = [
                {
                    'id': d.id, 'filename': d.filename, 'title': d.title,
                    'status': d.extraction_status,
                    'revision_index': d.revision_index,
                    'confidentiality': d.confidentiality,
                }
                for d in docs
            ]
            profile = {
                'name': company.name,
                'sector': company.sector,
                'description': company.description,
                'cnae_principal': company.cnae_principal,
                'uf': company.uf,
                'headcount': company.headcount,
            }
            scope_info = {'name': scope.name} if scope else None
            # Critérios licenciados e cadastrados são da própria empresa.
            # Exportar só identificadores (sem textos normativos protegidos).
            authorized = [
                {'reference': item.reference, 'edition': item.edition, 'code': item.code}
                for item in db.scalars(
                    select(AuthorizedCriterion).where(
                        AuthorizedCriterion.company_id == cid
                    ).order_by(AuthorizedCriterion.id)
                )
            ]
        report = build_enterprise_readiness(
            profile, doc_inventory, scope=scope_info, as_of=as_of,
            criteria=authorized,
        )
        # Manter respostas locais e confidenciais. A exportação do resumo
        # contém somente situação/revisão, nunca o texto respondido.
        answers = self.intake_answers(cid, scope_id=scope_id)
        keys = set()
        for area in report['areas'].values():
            for question in area['questions']:
                key = question['key']
                keys.add(key)
                record = answers.get(key)
                question['answered'] = bool(record)
                question['answer_state'] = record['state'] if record else 'pendente'
                if record:
                    question['answer_revision'] = record['revision']
        relevant = {key: answers[key] for key in keys if key in answers}
        report['intake_answer_summary'] = {
            'recorded': len(relevant),
            'total_questions': len(keys),
            'verified': sum(x['state'] == 'verificado' for x in relevant.values()),
            'pending_review': sum(x['state'] != 'verificado' for x in relevant.values()),
            'missing': len(keys) - len(relevant),
        }
        return report

    def update_company_website(self,cid,website):
        website=(website or '').strip()
        if website:
            from .autonomy import public_url
            try:
                website=public_url(website)
            except OSError as exc:
                raise ValueError('Não foi possível resolver o domínio do site informado.') from exc
        with self.factory() as db:
            lock(db)
            company=db.get(Company,cid)
            if not company:raise ValueError('Empresa inexistente')
            if hasattr(company,'website'):
                setattr(company,'website',website)
            db.add(Event(company_id=cid,action='atualizar site',entity='empresa',entity_id=cid,details=website))
            db.commit()
            return getattr(company,'website',website)
    def delivery_acceptance(self, cid, job_id, *, scope_id=None, as_of=None):
        """Pré-aceite: nenhuma aprovação comercial automática ou envio externo.

        Reconstrói estado diretamente do banco: um job antigo não desaparece
        apenas porque a lista visual mostra somente os últimos 100.
        """
        from .delivery_acceptance import review_delivery
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            job = find_scoped(db, cid, job_id, scope_id)
            company = db.get(Company, cid)
            options = dict(job.options or {})
            reference_ids = list(dict.fromkeys(options.get('document_ids') or []))
            referenced = [
                d for d in db.scalars(
                    select(Document).where(
                        Document.company_id == cid,
                        Document.scope_id == scope_id,
                        Document.id.in_(reference_ids),
                    )
                )
            ] if reference_ids else []
            source_docs = [
                {'id': d.id, 'status': d.extraction_status, 'is_current': d.is_current}
                for d in referenced
            ]
            nodes = artifacts(db, job)
            sanitized = []
            questions = []
            seen = set()
            for result in (job.results or []):
                ident = result.get('artifact_id')
                node = nodes.get(ident)
                warnings = list(result.get('quality_warnings') or [])
                data = result.get('data') or {}
                pedagogic = data.get('pedagogical_audit') if isinstance(data, dict) else None
                entry = {
                    'tool': result.get('tool'), 'review_state': result.get('review_state'),
                    'quality_warnings': warnings,
                    'pedagogical_audit': {
                        'depth_status': pedagogic.get('depth_status'),
                        'issues_count': len(pedagogic.get('issues') or ()),
                        'duration_hours': pedagogic.get('duration_hours'),
                        'objective_questions': pedagogic.get('objective_questions'),
                    } if isinstance(pedagogic, dict) else None,
                    'stale': bool(node and node.stale),
                    'stale_parts': [
                        path for path, node_id in result.get('evidence_parts', {}).items()
                        if node_id in nodes and nodes[node_id].stale
                    ],
                }
                sanitized.append(entry)
                for question in result.get('missing_questions') or []:
                    key = question.get('key')
                    if key and key not in seen:
                        seen.add(key)
                        questions.append({'key': key})
            job_view = {
                'id': job.id, 'status': job.status,
                'goal_met': options.get('goal_met'), 'steps': job.steps,
                'results': sanitized, 'missing_questions': questions,
            }
            summary = {'id': company.id, 'name': company.name}
        return review_delivery(
            company=summary, job=job_view, source_documents=source_docs,
            expected_document_ids=reference_ids, as_of=as_of,
        )

    def add_company(self,name,cnpj='',sector='',description='',headcount=None,website='',cnae_principal='',cnaes_secundarios=None,uf=''):
        name=name.strip();cnpj=normalize_cnpj(cnpj)
        if not name or len(name)>180:raise ValueError('Informe o nome da empresa.')
        if cnpj and not valid_cnpj(cnpj):raise ValueError('CNPJ inválido.')
        if headcount is not None and not 0<=headcount<=10000000:raise ValueError('Quantidade inválida.')
        clean_website=_normalize_website(website) if (website or '').strip() else ''
        if isinstance(cnae_principal,dict):
            code=str(cnae_principal.get('codigo') or '').strip()
            desc=str(cnae_principal.get('descricao') or '').strip()
            clean_cnae=f'{code} - {desc}' if (code and desc) else (code or desc)
        else:
            clean_cnae=str(cnae_principal or '').strip()
        clean_cnae=clean_cnae[:120]
        clean_sec=[]
        for item in (cnaes_secundarios or [])[:30]:
            if isinstance(item,dict):
                code=str(item.get('codigo') or '').strip()
                desc=str(item.get('descricao') or '').strip()[:180]
                if code or desc:
                    clean_sec.append({'codigo':code,'descricao':desc})
            elif isinstance(item,str) and item.strip():
                clean_sec.append({'codigo':'','descricao':item.strip()[:180]})
        clean_uf=str(uf or '').strip().upper()[:4]
        with self.factory() as db:
            lock(db)
            if cnpj:
                for c in db.scalars(select(Company)):
                    if normalize_cnpj(c.cnpj)==cnpj:
                        updated=False
                        if clean_website and not (getattr(c,'website','') or '').strip():
                            c.website=clean_website;updated=True
                        if clean_cnae and not (getattr(c,'cnae_principal','') or '').strip():
                            c.cnae_principal=clean_cnae;updated=True
                        if clean_sec and not (getattr(c,'cnaes_secundarios',None) or []):
                            c.cnaes_secundarios=clean_sec;updated=True
                        if clean_uf and not (getattr(c,'uf','') or '').strip():
                            c.uf=clean_uf;updated=True
                        if updated:
                            db.commit()
                        return c.id
            c=Company(
                name=name,
                cnpj=cnpj,
                website=clean_website[:255],
                cnae_principal=clean_cnae,
                cnaes_secundarios=clean_sec,
                uf=clean_uf,
                sector=sector[:180],
                description=description[:12000],
                headcount=headcount,
                external_ai_allowed=False,
            )
            db.add(c);db.flush();db.add(Event(company_id=c.id,action='cadastrar',entity='empresa',entity_id=c.id,details='Desktop local'));db.commit();return c.id
    def docs(self,cid,*,scope_id=None):
        with self.factory() as db:
            if cid is not None:
                require_scope(db, cid, scope_id)
            return [
                dict(
                    id=d.id,
                    title=d.title,
                    filename=d.filename,
                    status=d.extraction_status,
                    confidentiality=d.confidentiality,
                    revision_index=d.revision_index,
                    series_id=d.series_id,
                    size_bytes=d.size_bytes,
                    scope_id=d.scope_id,
                )
                for d in db.scalars(select(Document).where(Document.company_id==cid,Document.scope_id==scope_id,Document.is_current==True).order_by(Document.id.desc()))
            ]
    def set_document_confidentiality(self,cid,did,level,*,scope_id=None):
        if level not in ('local','público'):
            raise ValueError("Confidencialidade inválida. Use 'local' ou 'público'.")
        with self.factory() as db:
            lock(db)
            d=db.get(Document,did)
            if not same_scope(d,cid,scope_id) or not d.is_current:
                raise ValueError('Documento não encontrado ou não está vigente.')
            d.confidentiality=level
            event(db,cid,scope_id,'alterar confidencialidade','documento',d.id,level)
            db.commit()
            return dict(id=d.id,confidentiality=d.confidentiality)
    def delete_document(self,cid,did,*,scope_id=None):
        with self.factory() as db:
            lock(db)
            d=db.get(Document,did)
            if not same_scope(d,cid,scope_id):
                raise ValueError('Documento não encontrado.')
            invalidate(db, document_node(db,d))
            storage_name=d.storage_name
            filename=d.filename
            db.execute(delete(DocumentPassage).where(DocumentPassage.document_id==d.id))
            db.execute(delete(IndexRun).where(IndexRun.document_id==d.id))
            db.execute(delete(EvidenceLink).where(EvidenceLink.document_id==d.id))
            db.execute(update(AuditCheck).where(AuditCheck.document_id==d.id).values(document_id=None))
            db.execute(update(Finding).where(Finding.document_id==d.id).values(document_id=None))
            db.execute(update(CriterionAssessment).where(CriterionAssessment.evidence_document_id==d.id).values(evidence_document_id=None))
            db.delete(d)
            db.flush()
            still_used=db.scalar(select(func.count(Document.id)).where(Document.storage_name==storage_name))
            event(db,cid,scope_id,'excluir','documento',did,filename)
            db.commit()
        if storage_name and not still_used:
            (self.folder/'uploads'/storage_name).unlink(missing_ok=True)
        return True
    def replace_document(self,cid,did,path,*,execution_profile=None,scope_id=None):
        path=Path(path); ext=path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS or path.stat().st_size>MAX_UPLOAD:
            raise ValueError('Formato não aceito ou arquivo acima de 15 MB: '+path.name)
        raw=path.read_bytes()
        if not raw or len(raw)>MAX_UPLOAD:
            raise ValueError('Arquivo vazio ou grande demais')
        validate_office_container(path.name,raw)
        digest=sha256(raw).hexdigest()
        with self.factory() as db:
            old=db.get(Document,did)
            if not same_scope(old,cid,scope_id) or not old.is_current:
                raise ValueError('Documento original não encontrado ou não está vigente.')
            if old.sha256 == digest:
                return old.id
        passages,report=self._index_attachment(path.name,raw,execution_profile)
        stored=uuid.uuid4().hex+ext;target=self.folder/'uploads'/stored
        target.write_bytes(raw)
        try:
            with self.factory() as db:
                lock(db)
                old=db.get(Document,did)
                if not same_scope(old,cid,scope_id) or not old.is_current:
                    raise ValueError('Documento original não encontrado ou não está vigente.')
                series_id=old.series_id or old.id
                old.series_id=series_id
                old.is_current=False
                next_rev=(old.revision_index or 1)+1
                d=Document(
                    id=next_document_id(db),
                    company_id=cid,
                    scope_id=scope_id,
                    title=path.name[:200],
                    filename=path.name[:255],
                    storage_name=stored,
                    mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream',
                    sha256=digest,
                    size_bytes=len(raw),
                    category=old.category,
                    edition=str(next_rev),
                    confidentiality=old.confidentiality,
                    extracted_text='\n'.join(p['body'] for p in passages)[:200000],
                    extraction_status='extraído' if report['status']=='indexado' else 'parcial: indexação ampliada',
                    series_id=series_id,
                    revision_index=next_rev,
                    is_current=True,
                )
                db.add(d);db.flush()
                for p in passages:db.add(DocumentPassage(company_id=cid,document_id=d.id,**p))
                db.add(IndexRun(company_id=cid,document_id=d.id,report=report))
                previous = document_node(db, old)
                connect(db, document_node(db, d), previous, 'supersedes')
                affected = invalidate(db, previous)
                event(db,cid,scope_id,'substituir','documento',d.id,
                      f'Revisão {next_rev} (anterior #{old.id}), {len(affected)-1} vínculo(s) afetado(s)')
                db.commit();return d.id
        except Exception:target.unlink(missing_ok=True);raise
    def _index_attachment(self, filename, raw, execution_profile):
        selected = ExecutionProfile(execution_profile or ExecutionProfile.SPECIALIZED)
        return extended_index(
            filename, raw, selected != ExecutionProfile.SYMBOLIC,
            use_vision=selected.allows_generation, data_dir=self.folder,
        )

    def import_file(self,cid,path,*,execution_profile=None,scope_id=None):
        path=Path(path); ext=path.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS or path.stat().st_size>MAX_UPLOAD:raise ValueError('Formato não aceito ou arquivo acima de 15 MB: '+path.name)
        raw=path.read_bytes()
        if not raw or len(raw)>MAX_UPLOAD:raise ValueError('Arquivo vazio ou grande demais')
        validate_office_container(path.name,raw)
        digest=sha256(raw).hexdigest()
        duplicate=select(Document).where(Document.company_id==cid,Document.scope_id==scope_id,
                                         Document.sha256==digest,Document.is_current.is_(True))
        with self.factory() as db:
            require_scope(db,cid,scope_id)
            existing=db.scalar(duplicate)
            if existing:return existing.id
        passages,report=self._index_attachment(path.name,raw,execution_profile)
        stored=uuid.uuid4().hex+ext;target=self.folder/'uploads'/stored
        target.write_bytes(raw)
        try:
            with self.factory() as db:
                lock(db)
                existing=db.scalar(duplicate)
                if existing:
                    target.unlink(missing_ok=True)
                    return existing.id
                extracted_text='\n'.join(p['body'] for p in passages)[:200000]
                from .data_intelligence import classify_document
                cls_info = classify_document(path.name, extracted_text)
                d=Document(company_id=cid,scope_id=scope_id,title=path.name[:200],filename=path.name[:255],storage_name=stored,mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream',sha256=digest,size_bytes=len(raw),category=cls_info['category'],confidentiality='local',extracted_text=extracted_text,extraction_status='extraído' if report['status']=='indexado' else 'parcial: indexação ampliada')
                d.id=next_document_id(db)
                db.add(d);db.flush();d.series_id=d.id
                for p in passages:db.add(DocumentPassage(company_id=cid,document_id=d.id,**p))
                db.add(IndexRun(company_id=cid,document_id=d.id,report=report))
                document_node(db, d)
                event(db,cid,scope_id,'importar','documento',d.id,cls_info['label'])
                db.commit();return d.id
        except Exception:target.unlink(missing_ok=True);raise

    def import_files(self, cid, paths, *, execution_profile=None, scope_id=None):
        """Batch import multiple documents, returning imported IDs, duplicates and errors."""
        imported = []
        duplicates = []
        errors = []
        with self.factory() as db:
            existing_hashes = {
                d.sha256: d.id
                for d in db.scalars(
                    select(Document).where(Document.company_id == cid, Document.scope_id == scope_id, Document.is_current.is_(True))
                )
            }
        for raw_path in paths:
            p = Path(raw_path)
            try:
                digest = sha256(p.read_bytes()).hexdigest() if p.is_file() else ''
                did = self.import_file(cid, str(p), execution_profile=execution_profile, scope_id=scope_id)
                if digest and digest in existing_hashes and existing_hashes[digest] == did:
                    duplicates.append({'path': str(p), 'document_id': did, 'filename': p.name})
                else:
                    if digest:
                        existing_hashes[digest] = did
                    imported.append({'path': str(p), 'document_id': did, 'filename': p.name})
            except Exception as exc:
                errors.append({'path': str(p), 'filename': p.name, 'error': str(exc)})
        return {'imported': imported, 'duplicates': duplicates, 'errors': errors}

    def search_documents(self, cid, query, *, scope_id=None, limit=25, use_semantic=True):
        from .data_intelligence import hybrid_search_documents
        from .adaptive_ai import embedding_model
        sem = embedding_model(self.folder) if use_semantic else None
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            return hybrid_search_documents(db, cid, query, scope_id=scope_id, limit=limit, semantic_model=sem)

    def compare_company_documents(self, cid, doc_a_id, doc_b_id, *, scope_id=None):
        from .data_intelligence import compare_documents
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            da = db.get(Document, doc_a_id)
            db_ = db.get(Document, doc_b_id)
            if not same_scope(da, cid, scope_id) or not same_scope(db_, cid, scope_id):
                raise ValueError('Documento não encontrado no escopo selecionado.')
            la = [p.body for p in db.scalars(select(DocumentPassage).where(DocumentPassage.document_id == da.id).order_by(DocumentPassage.position, DocumentPassage.id))] or None
            lb = [p.body for p in db.scalars(select(DocumentPassage).where(DocumentPassage.document_id == db_.id).order_by(DocumentPassage.position, DocumentPassage.id))] or None
            return compare_documents(da, db_, la, lb)

    def find_company_duplicates(self, cid, *, scope_id=None):
        from .data_intelligence import find_document_duplicates
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            docs = list(db.scalars(
                select(Document).where(Document.company_id == cid, Document.scope_id == scope_id, Document.is_current.is_(True))
            ))
            return find_document_duplicates(docs)

    def fill_docx_template(self, cid, template_path, output_path, *, extra_values=None, scope_id=None):
        from .data_intelligence import autofill_docx_template
        tpl_bytes = Path(template_path).read_bytes()
        with self.factory() as db:
            require_scope(db, cid, scope_id)
            comp = db.get(Company, cid)
            if not comp:
                raise ValueError('Empresa inexistente')
            ctx = dict(extra_values or {})
            for entry in verified_context(db, cid, scope_id, ''):
                val = entry.get('value')
                if isinstance(val, dict):
                    for k, v in val.items():
                        ctx.setdefault(str(k), str(v))
                elif val is not None:
                    ctx.setdefault(entry['title'], str(val))
            out_bytes, report = autofill_docx_template(tpl_bytes, ctx, company=comp)
            Path(output_path).write_bytes(out_bytes)
            return report
    def sheet_profile(self,cid,did,sheet='',*,scope_id=None):
        with self.factory() as db:
            d=resolve_docs(db,cid,[did],self.folder,scope_id=scope_id)[0]
            return profile((self.folder/'uploads'/d.storage_name).read_bytes(),d.filename,sheet)
    def discover_ai(self, inventory=None):
        from .adaptive_ai import detect
        return detect(self.folder, inventory=inventory)
    def hardware_profile(self):
        fn = getattr(_adaptive, 'hardware_profile', None)
        if callable(fn):
            return fn()
        ram = float(_adaptive.ram_gib() or 0.0)
        return {
            'ram_gib': ram,
            'gpus': [],
            'vram_gib': 0.0,
            'effective_budget_gib': round(max(1.4, ram * 0.35), 2),
        }
    def local_inventory(self):
        return _adaptive.model_inventory()
    def local_mode(self):
        fn = getattr(_adaptive, 'get_local_mode', None)
        if callable(fn):
            res = fn(self.folder)
            if isinstance(res, dict):
                return {'mode': res.get('mode', 'auto'), 'preferred_model': res.get('preferred_model', '')}
            return {'mode': str(res or 'auto'), 'preferred_model': ''}
        providers = [p for p in configured_providers(self.folder) if p.get('local')]
        pinned = next((p['model'] for p in providers if p.get('preferred') or p.get('pinned') or p.get('mode') == 'pinned'), '')
        return {'mode': 'pinned' if pinned else 'auto', 'preferred_model': pinned}
    def set_local_mode(self, mode='auto', preferred_model=''):
        fn = getattr(_adaptive, 'set_local_mode', None)
        if callable(fn):
            try:
                return fn(self.folder, mode=mode, preferred_model=preferred_model)
            except TypeError:
                return fn(self.folder, mode, preferred_model)
        mode = 'pinned' if mode == 'pinned' else 'auto'
        preferred_model = (preferred_model or '').strip()
        providers = list(configured_providers(self.folder))
        updated = []
        for p in providers:
            item = dict(p)
            if item.get('local'):
                if mode == 'pinned' and preferred_model:
                    is_pref = (item.get('model') == preferred_model)
                    item['preferred'] = is_pref
                    item['mode'] = 'pinned' if is_pref else 'fallback'
                else:
                    item.pop('preferred', None)
                    item['mode'] = 'auto'
            updated.append(item)
        if mode == 'pinned' and preferred_model:
            updated.sort(key=lambda p: (not p.get('local'), not p.get('preferred')))
        configured_providers(explicit=updated)
        save(self.folder, updated)
        return {'mode': mode, 'preferred_model': preferred_model if mode == 'pinned' else ''}
    def search_ollama_catalog(self, query='', sort='popular'):
        fn = getattr(_adaptive, 'search_ollama_catalog', None)
        if not callable(fn):
            raise ValueError('Busca ao vivo no catálogo Ollama indisponível.')
        return fn(query=query, sort=sort)
    def configured_ai_summary(self):
        from .cloud_gate import chat_eligible
        from .cloud_ocr import configured as has_cloud_ocr
        from .provider_settings import get_secret
        providers = configured_providers(self.folder)
        local = [p['model'] for p in providers if p.get('local')]
        cloud = [f"{p['name']}: {p['model']}" for p in providers if not p.get('local')
                 and chat_eligible(p) and get_secret(self.folder, p['key_env'], False)]
        mode_info = self.local_mode()
        return {
            'local':local,
            'cloud':cloud,
            'providers':providers,
            'has_local':bool(local),
            'has_cloud':bool(cloud),
            'has_cloud_ocr':has_cloud_ocr(self.folder),
            'has_any':bool(local or cloud),
            'local_mode': mode_info.get('mode', 'auto'),
            'preferred_model': mode_info.get('preferred_model', ''),
        }
    def cloud_catalog(self, *, refresh=False):
        from .cloud_hybrid import load_cloud_catalog, refresh_cloud_catalog
        snap = refresh_cloud_catalog(self.folder) if refresh else load_cloud_catalog(self.folder)
        return snap.model_dump(mode='json')
    def guided_cloud_catalog(self):
        from .cloud_hybrid import guided_free_cloud_catalog
        return guided_free_cloud_catalog(self.folder)
    def save_free_cloud_bundle(self, credentials, *, model_overrides=None, validate_live=False):
        from .cloud_hybrid import configure_free_cloud_bundle
        return configure_free_cloud_bundle(
            self.folder,
            credentials,
            model_overrides=model_overrides,
            validate_live=validate_live,
        )
    def cloud_test_synthetic(self, modality, *, confirmed=False):
        from .cloud_probe import run_synthetic_probe
        return run_synthetic_probe(self.folder, modality, confirmed=confirmed)

    def modality_matrix(self):
        from .cloud_hybrid import modality_status
        return modality_status(self.folder)

    def worker_status(self):
        from .pdf_worker import health
        return health(self.folder, self.factory)

    def render_document_pages(self, cid, did, *, job_id, scope_id=None, authorized=False,
                              mode='auto', dpi=144, max_pages=30):
        from .models import Document
        from .pdf_worker import render_authorized
        with self.factory() as db:
            doc = db.get(Document, did)
            if doc is None or doc.company_id != cid:
                raise ValueError('Documento inexistente nesta empresa.')
            if scope_id is not None and doc.scope_id != scope_id:
                raise ValueError('Documento fora do escopo selecionado.')
            source = self.folder / 'uploads' / doc.storage_name
            confidentiality = doc.confidentiality
        if confidentiality == 'local' and mode != 'local':
            raise ValueError('Documento privado nao pode ser processado pelo worker.')
        if mode != 'local' and not authorized:
            raise ValueError('Processamento pelo worker exige autorizacao do trabalho.')
        privacy = 'public' if confidentiality in ('público', 'public') else 'internal'
        return render_authorized(self.folder, self.factory, company_id=cid, job_id=job_id,
                                 node='renderizar_paginas', source=source, scope_id=scope_id,
                                 authorized=authorized, privacy=privacy, dpi=dpi,
                                 max_pages=max_pages, mode=mode)

    def cloud_diagnostics(self, *, live=False):
        from .cloud_hybrid import cloud_availability_diagnostics
        return cloud_availability_diagnostics(self.folder, live=live)
    def benchmark_cloud(self, providers=None):
        from .cloud_hybrid import benchmark_cloud_agents
        return benchmark_cloud_agents(self.folder, providers=providers)
    def cloud_providers(self):
        presets = getattr(_adaptive, 'CLOUD_PRESETS', None)
        out = []
        seen_urls = set()
        if isinstance(presets, dict):
            for key, item in presets.items():
                if isinstance(item, dict):
                    base = str(item.get('base_url') or '').rstrip('/')
                    pid = str(item.get('id') or key)
                    name = str(item.get('name') or CLOUD_DISPLAY_NAMES.get(pid, pid.title()))
                    style = str(item.get('api_style') or self._infer_api_style(base))
                else:
                    base = str(key).rstrip('/')
                    pid = str(item)
                    name = CLOUD_DISPLAY_NAMES.get(pid, pid.title())
                    style = self._infer_api_style(base)
                if base and base not in seen_urls:
                    seen_urls.add(base)
                    out.append({'id': pid, 'name': name, 'base_url': base, 'api_style': style})
        elif isinstance(presets, list):
            for item in presets:
                if not isinstance(item, dict):
                    continue
                base = str(item.get('base_url') or '').rstrip('/')
                pid = str(item.get('id') or item.get('name') or '').lower()
                name = str(item.get('name') or CLOUD_DISPLAY_NAMES.get(pid, pid.title()))
                style = str(item.get('api_style') or self._infer_api_style(base))
                if base and base not in seen_urls:
                    seen_urls.add(base)
                    out.append({'id': pid, 'name': name, 'base_url': base, 'api_style': style})
        if not out:
            for item in DEFAULT_CLOUD_PRESETS:
                base = item['base_url'].rstrip('/')
                seen_urls.add(base)
                out.append(dict(item))
            for base, pid in KNOWN_CLOUD_PROVIDERS.items():
                norm = base.rstrip('/')
                if norm not in seen_urls:
                    seen_urls.add(norm)
                    out.append({
                        'id': pid,
                        'name': CLOUD_DISPLAY_NAMES.get(pid, pid.title()),
                        'base_url': norm,
                        'api_style': self._infer_api_style(norm),
                    })
        return out
    @staticmethod
    def _infer_api_style(base, api_style=None):
        if api_style:
            return api_style
        b = (base or '').strip().rstrip('/').lower()
        if 'api.anthropic.com' in b:
            return 'anthropic'
        return 'compatible'
    def _cloud_credentials(self, base, key, name=None):
        from .provider_settings import get_secret
        norm = (base or '').strip().rstrip('/')
        candidates = [p for p in configured_providers(self.folder)
                      if p['base_url'].rstrip('/') == norm]
        saved = next((p for p in candidates if p['name'] == name), None)
        if saved is None and not name:
            saved = next(iter(candidates), None)
        resolved_key = (key or '').strip() or (get_secret(self.folder, saved['key_env'], False) if saved else '')
        resolved_name = (name or '').strip() or (saved['name'] if saved else None)
        return resolved_key, resolved_name
    def cloud_models(self, base, key=''):
        base = (base or '').strip().rstrip('/')
        key, _ = self._cloud_credentials(base, key)
        return list_cloud_models(base, key)
    def save_cloud_provider(self, base, model, key='', name=None, api_style=None):
        base = (base or '').strip().rstrip('/')
        key, resolved_name = self._cloud_credentials(base, key, name=name)
        kwargs = {'name': resolved_name}
        try:
            sig = inspect.signature(configure_cloud)
            if 'api_style' in sig.parameters and api_style:
                kwargs['api_style'] = api_style
        except (TypeError, ValueError):
            pass
        return configure_cloud(self.folder, base, model, key, **kwargs)
    def remove_provider(self, name):
        name = (name or '').strip()
        if not name:
            raise ValueError('Informe o nome do provedor a remover.')
        fn = getattr(_adaptive, 'remove_provider', None)
        if callable(fn):
            return fn(self.folder, name)
        existing = list(configured_providers(self.folder))
        updated = [p for p in existing if p.get('name') != name]
        if len(updated) == len(existing):
            raise ValueError('Provedor não encontrado.')
        configured_providers(explicit=updated)
        save(self.folder, updated)
        return True
    def test_cloud_connection(self, base, model, key='', api_style=None):
        base=(base or '').strip().rstrip('/')
        model=(model or '').strip()
        key=(key or '').strip()
        u = urlparse(base)
        loop = u.hostname in ('127.0.0.1', 'localhost', '::1')
        if not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError('URL de provedor inválida.')
        if not loop and u.scheme != 'https':
            raise ValueError('Provedor externo exige HTTPS.')
        key, _ = self._cloud_credentials(base, key)
        if len(key)>4096:
            raise ValueError('Informe uma chave de API válida.')
        style = self._infer_api_style(base, api_style)
        res=test_provider_connection(base,model,key,api_style=style)
        return {
            **res,
            'ok':True,
            'base_url':base,
            'model':res.get('model') or model,
            'latency_ms':res.get('latency_ms',0),
            'reply':res.get('reply',''),
        }
    def enterprise_profile(self,cid,*,scope_id=None):
        with self.factory() as db:
            require_scope(db,cid,scope_id)
            profile = latest_enterprise_profile(db,cid,scope_id,include_stale=True)
            return node_dict(profile) if profile else None

    def create_job(self,cid,objective,prompt,ids,ai=False,metric=None,form=False,procedure=False,research=False,facts=None,website='',auto=False,cloud=False,*,execution_profile=None,structured_inputs=None,deliverables=None,goal_context=None,restrictions=None,requirements=None,quality_criteria=None,completion=None,scope_id=None,evidence_links=None,refresh_research=False,authorized_urls=(),city_hint='',company_research=None):
        prompt=prompt.strip()
        if not 10<=len(prompt)<=8000:raise ValueError('Descreva o trabalho em pelo menos 10 caracteres.')
        if deliverables is None and objective not in ('qualidade','seguranca','dados','treinamento'):raise ValueError('Objetivo inválido')
        ids=list(dict.fromkeys(ids));metric=metric or {}
        compare_history = bool(deliverables) and {artifact_key(key) for key in deliverables} == {'revisoes'} and not requirements
        if metric.get('document_id') and metric['document_id'] not in ids:ids.append(metric['document_id'])
        explicit_profile = execution_profile is not None
        selected = ExecutionProfile(execution_profile) if explicit_profile else (
            ExecutionProfile.EXTERNAL_AI if ai and cloud else
            ExecutionProfile.LOCAL_AI if ai else ExecutionProfile.SPECIALIZED
        )
        if explicit_profile:
            ai = selected.allows_generation
            cloud = selected.allows_external_ai and cloud
            research = bool(research and selected != ExecutionProfile.SYMBOLIC)
            if selected.allows_external_ai and not cloud:
                raise ValueError('Confirme o envio do pedido e dos materiais públicos ao provedor externo.')
        if structured_inputs is not None and not isinstance(structured_inputs, dict):
            raise ValueError('Os insumos estruturados devem ser um objeto JSON.')
        if set(structured_inputs or {}) - {'processos', 'formulario', 'nc_5w2h', 'procedimento'}:
            raise ValueError('Use somente as seções processos, formulario, nc_5w2h e procedimento nos insumos estruturados.')
        if structured_inputs and cloud:
            raise ValueError('Os insumos estruturados ficam no computador. Selecione um modo local para usá-los.')
        from .cloud_gate import chat_eligible
        config = {p['name']: p for p in configured_providers(self.folder)
                  if p['local'] or (cloud and chat_eligible(p))} if ai else {}
        providers=list(config)
        if ai and not providers and not explicit_profile and not cloud:raise ValueError('IA local não configurada. Abra Configurações.')
        with self.factory() as db:
            company=db.get(Company,cid)
            if not company:raise ValueError('Empresa inexistente')
            scope = require_scope(db,cid,scope_id)
            docs=resolve_docs(db,cid,ids,self.folder,current=not compare_history,scope_id=scope_id)
            if procedure and not docs and not explicit_profile:raise ValueError('Selecione referências para gerar o procedimento.')
            criterion_query = select(AuthorizedCriterion).where(AuthorizedCriterion.company_id==cid)
            if ai or not explicit_profile:
                criterion_query = criterion_query.where(AuthorizedCriterion.ai_allowed.is_(True))
            criteria=[x.id for x in db.scalars(criterion_query.order_by(AuthorizedCriterion.id).limit(30))]
            explicit_research = company_research if company_research is not None else (
                research and 'pesquisa_empresa' in (deliverables or ())
            )
            discovery = bool(explicit_research and selected != ExecutionProfile.SYMBOLIC)
            if research or discovery or not explicit_profile:
                website=(website or '').strip() or (getattr(company,'website','') or '').strip()
            else:
                website=''
            if website and not (website := _normalize_website(website)):
                raise ValueError('Informe um endereço HTTPS institucional válido.')
            public_sources = list(dict.fromkeys(_normalize_website(value) for value in authorized_urls))
            if len(public_sources)>3 or '' in public_sources:
                raise ValueError('Informe até três endereços públicos HTTPS válidos.')
            code, branch = company.cnpj, scope
            if scope and scope.parent_id and not valid_cnpj(scope.identifier):
                branch = require_scope(db,cid,scope.parent_id)
            if branch and valid_cnpj(branch.identifier):
                code = normalize_cnpj(branch.identifier)
            identity = {'name':company.name,'cnpj':code,'website':website or company.website,'uf':company.uf,
                        'city':str(city_hint).strip()[:100],
                        'cnpj_context':'grupo; estabelecimento local sem vínculo cadastral informado' if scope and
                        not valid_cnpj(getattr(branch,'identifier','')) else 'cadastro indicado para o escopo',
                        'authorized_urls':public_sources if discovery else []}
            previous_profile = latest_enterprise_profile(db,cid,scope_id)
            keys=['mte_catalogo'] if research else []
            intent=[];planning_notice=[]
            if ai and not providers:
                planning_notice.append('Nenhum modelo autorizado disponível. O Portal usará os insumos e as ferramentas locais disponíveis.')
            if cloud and ai and any(d.confidentiality!='público' for d in docs):
                raise ValueError('Nuvem bloqueada: há documentos locais/privados selecionados.')
            if auto and ai and deliverables is None:
                local_config={n:p for n,p in config.items() if p['local']}
                if local_config:
                    from .consultation import call_model
                    outputs = self.registry.outputs()
                    catalog = '\n'.join(f'{tool}: {specs[0].label}' for tool,specs in outputs.items())
                    try:
                        parsed,_=call_model(RequestedDeliverables,'Identifique apenas os entregáveis explicitamente solicitados pelo seu identificador no catálogo.\n'+catalog+'\nPedido: '+prompt,[],{'providers':list(local_config),'provider_snapshot':{n:provider_signature(p) for n,p in local_config.items()},'_data_dir':self.folder,'local_only':True,'source_ai_authorized':True},company)
                        intent=[item for item in parsed['deliverables'] if item in outputs]
                    except ValueError:planning_notice.append('Interpretação por IA indisponível. O pedido foi interpretado localmente.')
            if cloud and ai:
                if criteria:raise ValueError('Critérios autorizados só podem ser processados localmente; selecione o perfil local.')
                company.external_ai_allowed=True
            options={'native_context':True,'objective':objective,'document_ids':ids,'scope_id':scope_id,'max_cost_usd':0.0,'providers':providers,'provider_snapshot':{n:provider_signature(config[n]) for n in providers},'source_ai_authorized':bool(providers),'allow_external':bool(cloud and ai),'facts':{k:v for k,v in (facts or {}).items() if v in ('sim','não')},'metric':metric,'criterion_ids':criteria,'research_keys':keys,'website':website,'research_as_source':bool(keys or website),'planning_notes':planning_notice,'structured_inputs':structured_inputs or {}}
            options.update(company_identity=identity,company_discovery=discovery,refresh_research=bool(refresh_research),
                           research_as_source=bool(keys or website or discovery))
            targets = deliverables if deliverables is not None else normalize_request(
                objective, prompt, options, self.registry, auto=auto, form=form, procedure=procedure, intent=intent)
            goal = GoalSpec(
                version=2, company_id=cid, objective=objective, request=prompt,
                deliverables=list(dict.fromkeys(artifact_key(t) for t in targets)),
                documents=[DocumentRevision(document_id=d.id, revision=d.revision_index or 1, sha256=d.sha256) for d in docs],
                execution_profile=selected, public_research=bool(keys or website or discovery),
                context={**(goal_context or {}), 'enterprise_memory': verified_context(db,cid,scope_id,prompt),
                         'enterprise_profile': previous_profile.id if previous_profile else None},
                restrictions=restrictions or {},
                requirements=[artifact_key(t) for t in requirements or ()],
                quality_criteria={artifact_key(k): v for k,v in (quality_criteria or {}).items()}, completion=completion or [],
            )
            environment = planning_facts(goal, options, docs, self.hardware_profile(), external_allowed=company.external_ai_allowed)
            graph = plan_goal(goal, self.registry, environment)
            # Record abstract capability gaps only; never send job text or company context.
            from .ecosystem_metadata import DiscoveryCache
            import sqlite3
            for node in graph.nodes:
                if node.capability is None and not self.registry.candidates(node.target):
                    try:
                        DiscoveryCache(self.folder).record_gap(node.target)
                    except (OSError,sqlite3.Error,ValueError):
                        pass
            steps = [node.target for node in graph.nodes]
            options['goal_spec'] = goal.model_dump(mode='json')
            options['evidence_links'] = evidence_links or {}
            options['planning_environment'] = {k:environment[k] for k in ('ram_gib','vram_gib')}
            options['execution_plan'] = graph.model_dump(mode='json')
            options['step_specs'] = step_specs(graph, prompt)
            job=ConsultationJob(company_id=cid,scope_id=scope_id,request_text=prompt,options=options,steps=steps,results=[],status='na fila',automatic=True)
            db.add(job);db.flush();event(db,cid,scope_id,'enfileirar','trabalho',job.id,'Desktop local');db.commit();jid=job.id
        self.worker.wake.set();return jid
    def jobs(self,cid=None,*,scope_id=None):
        with self.factory() as db:
            if scope_id is not None:
                require_scope(db,cid,scope_id)
            q=select(ConsultationJob).where(ConsultationJob.scope_id==scope_id).order_by(ConsultationJob.id.desc())
            if cid is not None:q=q.where(ConsultationJob.company_id==cid)
            out=[]
            for j in db.scalars(q.limit(100)):
                nodes=artifacts(db,j)
                job_notes=list((j.options or {}).get('planning_notes') or [])
                goal_version = (j.options.get('goal_spec') or {}).get('version')
                can_replay = goal_version == 2 and j.status in ('pausado','aguardando revisão') and any(
                    node.stale for node in nodes.values() if node.kind == 'artefato'
                )
                pending = set(j.steps[j.cursor:]) - {'revisoes'}
                if not can_replay and goal_version == 2 and j.status == 'pausado' and pending:
                    can_replay = db.scalar(select(Document.id).where(
                        Document.company_id==j.company_id, Document.scope_id==j.scope_id,
                        Document.id.in_(j.options.get('document_ids', ())), Document.is_current.is_(False),
                    ).limit(1)) is not None
                results=[
                    {
                        'tool':r.get('tool',''),
                        'label':r.get('label',''),
                        'data':r.get('data',{}),
                        'review_state':r.get('review_state',''),
                        'capability':r.get('capability'),
                        'planning_reason':r.get('planning_reason'),
                        'artifact_id':r.get('artifact_id'),
                        'artifact_revision':r.get('artifact_revision'),
                        'stale':bool(nodes.get(r.get('artifact_id')) and nodes[r['artifact_id']].stale),
                        'stale_parts':[path for path,nid in r.get('evidence_parts',{}).items() if nid in nodes and nodes[nid].stale],
                        'quality_warnings':list(r.get('quality_warnings') or []),
                        'planning_notes':list(r.get('planning_notes') or []),
                        'missing_questions':list(r.get('missing_questions') or []),
                        'models_used':list(dict.fromkeys(m for m in (
                            (r.get('model') or {}).get('models') or [(r.get('model') or {}).get('model')]) if m)),
                    }
                    for r in (j.results or [])
                ]
                seen_q = set()
                job_questions = []
                for item in results:
                    for q in item.get('missing_questions') or []:
                        qk = q.get('key')
                        if qk and qk not in seen_q:
                            seen_q.add(qk)
                            job_questions.append({**q, 'tool': item.get('tool', '')})
                out.append(dict(
                    id=j.id,
                    company_id=j.company_id,
                    scope_id=j.scope_id,
                    request=j.request_text,
                    status=j.status,
                    cursor=j.cursor,
                    steps=j.steps,
                    error=j.last_error,
                    progress=getattr(j,'progress',None) or {},
                    planning_notes=job_notes,
                    decision_log=(j.options or {}).get('decision_log', []),
                    execution_plan=(j.options or {}).get('execution_plan', {}),
                    goal_met=(j.options or {}).get('goal_met'),
                    can_replay=can_replay,
                    missing_questions=job_questions,
                    guided_answers=dict(((j.options or {}).get('goal_spec') or {}).get('context', {}).get('guided_answers') or (j.options or {}).get('guided_answers') or {}),
                    results=results,
                ))
            return out
    def apply_guided_answers(self, cid, jid, answers, *, scope_id=None):
        """Apply simple consultant answers for missing gaps and re-run only affected/pending steps."""
        if not isinstance(answers, dict):
            raise ValueError('Informe respostas válidas para complementar as lacunas.')
        cleaned = {str(k).strip()[:80]: str(v).strip()[:4000] for k, v in answers.items() if str(k).strip() and str(v).strip()}
        if not cleaned:
            raise ValueError('Preencha ao menos uma informação complementar antes de reprocessar.')
        with self.factory() as db:
            lock(db); j = find_scoped(db, cid, jid, scope_id)
            if j.status in ('executando', 'cancelado'):
                raise ValueError('Aguarde a conclusão ou retome um trabalho ativo para complementar lacunas.')
            opts = dict(j.options or {})
            goal_dict = dict(opts.get('goal_spec') or {})
            ctx = dict(goal_dict.get('context') or {})
            merged = {**(ctx.get('guided_answers') or {}), **(opts.get('guided_answers') or {}), **cleaned}
            ctx['guided_answers'] = merged
            opts['guided_answers'] = merged
            if goal_dict:
                goal_dict['context'] = ctx
                opts['goal_spec'] = goal_dict

            # Keep unaffected fulfilled results; re-queue only pending steps or steps that asked these questions
            answered_keys = set(cleaned)
            results = j.results or []
            affected = set()
            for r in results:
                asked = {q.get('key') for q in (r.get('missing_questions') or []) if isinstance(q, dict)}
                if r.get('review_state') == 'pendente de insumo' or (asked & answered_keys):
                    if r.get('tool'):
                        affected.add(r['tool'])
            # A result that consumed revised material also needs to be recomputed.
            # Iterate to a fixed point, even for migrated jobs whose order differs.
            while True:
                consumers = {
                    r['tool'] for r in results
                    if r.get('tool') and affected.intersection(r.get('context_used') or ())
                }
                if consumers <= affected:
                    break
                affected.update(consumers)
            requeue_tools = list(dict.fromkeys(r['tool'] for r in results if r.get('tool') in affected))
            kept_results = [r for r in results if r.get('tool') not in affected]

            if not requeue_tools:
                opts['planning_notes'] = [*opts.get('planning_notes', ()), 'Informações complementares registradas no trabalho.']
                j.options = opts
                event(db, cid, scope_id, 'complementar lacunas', 'trabalho', jid, ', '.join(sorted(answered_keys)))
                db.commit()
                return {'requeued': []}

            j.results = kept_results
            j.cursor = len(kept_results)
            j.steps = [r['tool'] for r in kept_results]
            # Clear prior failure decisions for requeued tools so they can run with the new guided answers
            opts['decision_log'] = [d for d in (opts.get('decision_log') or []) if d.get('target') not in requeue_tools]
            j.options = opts
            if goal_dict.get('version') == 2:
                from .consultation import validate_job_goal
                company = db.get(Company, cid)
                goal, docs = validate_job_goal(db, company, j, self.folder, current=True)
                hardware = self.hardware_profile()
                environment = planning_facts(goal, j.options, docs, hardware, external_allowed=company.external_ai_allowed)
                update_plan(j, self.registry, environment)
            else:
                j.steps = [*j.steps, *dict.fromkeys(requeue_tools)]
            j.status = 'na fila'
            j.last_error = ''
            event(db, cid, scope_id, 'complementar lacunas', 'trabalho', jid, ', '.join(requeue_tools))
            db.commit()
        self.worker.wake.set()
        return {'requeued': requeue_tools}
    def has_active_jobs(self):
        with self.factory() as db:
            return db.scalar(select(ConsultationJob.id).where(
                ConsultationJob.status.in_(('na fila','executando'))).limit(1)) is not None
    def resume(self,cid,jid,*,scope_id=None):
        with self.factory() as db:
            lock(db);j=find_scoped(db,cid,jid,scope_id)
            if j.status not in ('pausado','aguardando aprovação','em andamento'):raise ValueError('Trabalho não pode ser retomado.')
            saved = j.options.get('goal_spec') or {}
            if saved.get('version') == 2:
                from .consultation import validate_job_goal

                company=db.get(Company,cid)
                goal, docs = validate_job_goal(db, company, j, self.folder, current='revisoes' not in j.steps[j.cursor:])
                hardware=self.hardware_profile()
                j.options={**j.options, 'planning_environment': {k: hardware.get(k, 0) for k in ('ram_gib','vram_gib')}}
                environment=planning_facts(goal,j.options,docs,hardware,external_allowed=company.external_ai_allowed)
                update_plan(j,self.registry,environment)
                if j.cursor == len(j.steps):
                    j.status='aguardando revisão';db.commit();return
            j.status='na fila';j.last_error=''
            event(db,cid,scope_id,'retomar','trabalho',jid)
            db.commit()
        self.worker.wake.set()
    def stop_job(self, cid, jid, *, cancel=False, scope_id=None):
        with self.factory() as db:
            lock(db)
            job = find_scoped(db, cid, jid, scope_id)
            states = {'executando', 'na fila'}
            if cancel:
                states.update({'pausado', 'aguardando aprovação', 'em andamento'})
            if job.status not in states:
                raise ValueError('O trabalho já concluiu ou mudou de estado. Atualize a tela.')
            job.status = 'cancelado' if cancel else 'pausado'
            job.run_token = None
            job.last_error = ''
            job.progress = {'stage': job.status, 'percent': 0}
            if cancel and 'course_checkpoints' in job.options:
                job.options = {k: v for k, v in job.options.items() if k != 'course_checkpoints'}
            event(db,cid,scope_id,'cancelar' if cancel else 'pausar','trabalho',jid,'Etapas concluídas preservadas')
            db.commit()
    def export(self,cid,jid,path,*,scope_id=None,technical=True):
        with self.factory() as db:
            j=find_scoped(db,cid,jid,scope_id)
            if not j.results:raise ValueError('Ainda não há resultados.')
            raw=export_desktop(db,j,db.get(Company,cid),professional=not technical)
        dest=Path(path);tmp=dest.with_name(dest.name+'.'+uuid.uuid4().hex+'.tmp')
        try:tmp.write_bytes(raw);os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    def export_job_to_folder(self,cid,jid,target_dir=None,*,scope_id=None,technical=True):
        with self.factory() as db:
            j=find_scoped(db,cid,jid,scope_id)
            if not j.results:raise ValueError('Ainda não há resultados.')
            raw=export_desktop(db,j,db.get(Company,cid),professional=not technical)
        dest_dir=(Path(target_dir).resolve() if target_dir else
                  (self.folder/'exports'/f'Trabalho-SGI-{jid}-{uuid.uuid4().hex[:8]}').resolve())
        # Nunca misturar arquivos de versões antigas com os resultados novos.
        # A pasta explícita só é reutilizada se estiver vazia; não apagar edições do usuário.
        if dest_dir.exists() and any(dest_dir.iterdir()):
            raise ValueError('A pasta de destino não está vazia. Escolha uma pasta nova para não misturar revisões.')
        dest_dir.mkdir(parents=True,exist_ok=True)
        extracted=[]
        editable=[]
        editable_exts={'.docx','.xlsx','.pptx','.pdf'}
        with zipfile.ZipFile(BytesIO(raw),'r') as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts=[p for p in Path(info.filename).parts if p not in ('','.','..')]
                if not parts:
                    continue
                out_path=(dest_dir.joinpath(*parts)).resolve()
                try:
                    out_path.relative_to(dest_dir)
                except ValueError:
                    continue
                out_path.parent.mkdir(parents=True,exist_ok=True)
                data=zf.read(info)
                tmp=out_path.with_name(out_path.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    tmp.write_bytes(data)
                    os.replace(tmp,out_path)
                finally:
                    tmp.unlink(missing_ok=True)
                rel=out_path.relative_to(dest_dir).as_posix()
                extracted.append(rel)
                if out_path.suffix.lower() in editable_exts:
                    editable.append(rel)
        return {'folder':str(dest_dir),'files':extracted,'editable_files':editable}
    def backup(self,path):
        from scripts.restore_backup import MAX_BACKUP_UNCOMPRESSED
        dest = Path(path)
        pending = dest.with_name(dest.name + '.' + uuid.uuid4().hex + '.tmp')
        try:
            with tempfile.TemporaryDirectory() as td:
                snapshot = Path(td) / 'portal_sgi.sqlite3'
                with closing(sqlite3.connect(self.folder / snapshot.name)) as src, closing(sqlite3.connect(snapshot)) as dst:
                    src.backup(dst)
                    files = dst.execute('SELECT DISTINCT storage_name, sha256 FROM documents').fetchall()
                size = snapshot.stat().st_size
                if size > MAX_BACKUP_UNCOMPRESSED:
                    raise ValueError('O backup excede o limite de restauração de 2 GB.')
                with zipfile.ZipFile(pending, 'w', zipfile.ZIP_DEFLATED) as archive:
                    archive.write(snapshot, snapshot.name)
                    for name, digest in files:
                        item = self.folder / 'uploads' / name
                        if Path(name).name != name or item.suffix.lower() not in ALLOWED_EXTENSIONS or not item.is_file():
                            raise ValueError('Existe um anexo ausente ou inválido. O backup anterior foi preservado.')
                        if item.stat().st_size > MAX_UPLOAD:
                            raise ValueError('Um anexo excede o limite de restauração.')
                        payload = item.read_bytes()
                        if sha256(payload).hexdigest() != digest:
                            raise ValueError('Existe um anexo alterado. O backup anterior foi preservado.')
                        size += len(payload)
                        if size > MAX_BACKUP_UNCOMPRESSED:
                            raise ValueError('O backup excede o limite de restauração de 2 GB.')
                        archive.writestr('uploads/' + name, payload)
            os.replace(pending, dest)
        finally:
            pending.unlink(missing_ok=True)

    def restore_backup_copy(self, archive, target):
        from scripts.restore_backup import restore
        target = Path(target).resolve()
        if target == self.folder or self.folder in target.parents or target.exists():
            raise ValueError('Escolha uma pasta nova fora da base em uso.')
        with tempfile.TemporaryDirectory(dir=target.parent, prefix='.sgi-restore-') as stage:
            prepared = Path(stage) / 'base'
            restore(Path(archive), prepared, confirm=True, check_server=False)
            if target.exists():
                raise ValueError('A pasta de destino passou a existir durante a restauração.')
            prepared.rename(target)
        return target

    # ── Adaptive Technology Ecosystem & Discovery Lab ─────────────────────────
    def discovery_lab(self, *, policy=None):
        from .discovery_lab import DiscoveryLab
        from .ecosystem_runtime import ensure_runtime_store
        store = ensure_runtime_store(self.folder, bootstrap=True)
        return DiscoveryLab(store, policy=policy)

    def _refresh_ecosystem_registry(self):
        self.registry = builtin_registry(self._approved_extensions, data_dir=self.folder)
        self.worker.registry = self.registry

    def ecosystem_status(self, *, include_ollama=False):
        lab = self.discovery_lab()
        st = lab.status(include_ollama=include_ollama)
        st['revisions'] = lab.store.list_revisions()
        st['audit_log'] = lab.store.audit_log()[-20:]
        st['approved_models'] = lab.store.list_approved_models()
        from .ecosystem_metadata import DiscoveryCache
        st['gaps'] = DiscoveryCache(self.folder).gaps()
        st['registered_capabilities'] = [r for r in lab.store.snapshot().get('approved_candidates',{}).values()
                                         if r.get('candidate',{}).get('artifact_class')=='executable_capability']
        return st

    def run_discovery_lab(self, query='', *, ecosystems=None, allow_network=False, limit_per_ecosystem=10, compact=False, refresh=False):
        from .ecosystem_catalog import classify_artifact, is_runtime_executable
        lab = self.discovery_lab()
        from .ecosystem_metadata import DiscoveryCache, digest, shortlist, summary
        from .ecosystem_catalog import CandidateArtifact
        if len(query)>120 or not 1<=limit_per_ecosystem<=20:
            raise ValueError('Consulta ou limite invalido.')
        cache = DiscoveryCache(self.folder)
        key = digest([query.casefold().strip(), sorted(ecosystems or []), bool(allow_network), limit_per_ecosystem])
        cached = cache.lookup(key) if allow_network and not refresh else None
        if cached is not None:
            candidates = [CandidateArtifact.model_validate(c) for c in cached]
        else:
            candidates = lab.discover(query if allow_network or not compact else '', ecosystems=ecosystems, allow_network=allow_network,
                                      limit_per_ecosystem=limit_per_ecosystem)
            if allow_network:
                cache.put(key, [c.to_dict() for c in candidates])
        if compact:
            candidates = shortlist(candidates, query, limit=min(20,limit_per_ecosystem))
        taxonomy_counts = {}
        rows = []
        for c in candidates:
            cls = classify_artifact(c)
            taxonomy_counts[cls] = taxonomy_counts.get(cls, 0) + 1
            d = summary(c) if compact else c.to_dict()
            d['executable_in_product'] = is_runtime_executable(c)
            rows.append(d)
        return {
            'query': query,
            'cached': cached is not None,
            'total': len(rows),
            'taxonomy_counts': taxonomy_counts,
            'candidates': rows,
        }

    def ecosystem_candidate_state(self, candidate_id, state, *, reason=''):
        if self.has_active_jobs():
            raise ValueError('Conclua os trabalhos ativos antes de alterar o registro.')
        lab = self.discovery_lab()
        result = lab.store.set_candidate_state(candidate_id, state, reason=reason)
        self._refresh_ecosystem_registry()
        return result

    def qualify_ecosystem_candidate(
        self,
        candidate,
        *,
        impl_fn=None,
        benchmark_suite=None,
        env=None,
        policy=None,
        approve=True,
        enable=True,
        actor='consultor',
        note='',
    ):
        from .ecosystem_catalog import CandidateArtifact, get_builtin_candidate
        lab = self.discovery_lab(policy=policy)
        cand = get_builtin_candidate(candidate) if isinstance(candidate, str) else candidate
        if isinstance(cand, dict):
            cand = CandidateArtifact.model_validate(cand)
        if cand is not None and (cand.origin_ecosystem != 'builtin' or get_builtin_candidate(cand.id) != cand):
            lab.store.quarantine_discovered(cand, reason='Origem ou identidade nao aprovada para execucao.')
            raise ValueError('Apenas componentes empacotados e conferidos podem ser qualificados pela interface.')
        if impl_fn is not None or benchmark_suite is not None:
            raise ValueError('Benchmarks personalizados sao exclusivos da ferramenta de desenvolvimento.')
        if approve and self.has_active_jobs():
            raise ValueError('Conclua trabalhos ativos antes de qualificar o registro.')
        if cand is None:
            raise ValueError(f'Candidato não encontrado: {candidate}')
        lab.store.record_qualification_attempt(cand,'qualifying')
        qual = lab.qualify(cand, env=env, policy=policy)
        lab.store.record_qualification_attempt(cand,'qualified' if qual.qualified else 'rejected')
        revision = None
        if approve and qual.qualified:
            snap = lab.store.approve_and_record(cand, qual, actor=actor, enable=enable, note=note or 'qualificação via Discovery Lab')
            revision = snap.get('revision')
            self._refresh_ecosystem_registry()
        return {
            'candidate_id': cand.id,
            'qualified': qual.qualified,
            'revision': revision,
            'qualification': qual.model_dump(mode='json'),
        }

    def update_ecosystem_candidate(
        self,
        candidate_id,
        new_candidate,
        *,
        impl_fn=None,
        benchmark_suite=None,
        env=None,
        policy=None,
        actor='consultor',
    ):
        if self.has_active_jobs():
            raise ValueError('Conclua trabalhos ativos antes de atualizar o registro.')
        from .ecosystem_catalog import get_builtin_candidate
        if get_builtin_candidate(new_candidate.id) != new_candidate or impl_fn is not None or benchmark_suite is not None:
            raise ValueError('Atualizacao do runtime exige componente empacotado e qualificado.')
        lab = self.discovery_lab(policy=policy)
        res = lab.store.safe_update(
            candidate_id,
            new_candidate,
            impl_fn=impl_fn,
            benchmark_suite=benchmark_suite,
            env=env,
            policy=policy,
            actor=actor,
        )
        if res.get('promoted'):
            self._refresh_ecosystem_registry()
        return res

    def rollback_ecosystem(self, target_revision=None, *, actor='consultor', reason='reversão solicitada pelo usuário'):
        if self.has_active_jobs():
            raise ValueError('Conclua trabalhos ativos antes de reverter o registro.')
        lab = self.discovery_lab()
        res = lab.store.rollback(target_revision=target_revision, actor=actor, reason=reason)
        self._refresh_ecosystem_registry()
        return res

    def monitor_ecosystem(self, available_catalog=None, advisory_feed=None):
        lab = self.discovery_lab()
        catalog = available_catalog if available_catalog is not None else lab.discover('', allow_network=False)
        return lab.store.monitor_updates_and_vulnerabilities(catalog, advisory_feed=advisory_feed)

    def execute_adaptive_capability(self, capability, payload, *, hardware_profile=None, policy=None, unavailable=()):
        from .ecosystem_runtime import ensure_runtime_store, execute_with_fallback
        store = ensure_runtime_store(self.folder, bootstrap=True)
        return execute_with_fallback(
            capability,
            payload,
            registry_store=store,
            hardware_profile=hardware_profile,
            policy=policy,
            unavailable=unavailable,
        ).to_dict()

    # ── Routine Automation & 4-Domain Cooperative Orchestration ──────────────
    def plan_cooperative_work(self, cid, request_text, doc_ids=None, *, scope_id=None, ai=False, trigger=None):
        from .routine_coordinator import analyze_work_request
        from .evidence import normalize
        unselected = 0
        with self.factory() as db:
            company = db.get(Company, cid)
            if not company:
                raise ValueError('Empresa inexistente')
            # A unidade deve pertencer à empresa ANTES de consultar documentos ou memória.
            require_scope(db, cid, scope_id)
            if doc_ids is None:
                docs = list(db.scalars(
                    select(Document).where(
                        Document.company_id == cid,
                        Document.scope_id == scope_id,
                        Document.is_current.is_(True),
                    ).order_by(Document.id)
                ))
                if len(docs) > MAX_JOB_DOCUMENTS:
                    from .data_intelligence import hybrid_search_documents

                    by_id = {doc.id: doc for doc in docs}
                    hits = hybrid_search_documents(db, cid, request_text, scope_id=scope_id,
                                                   limit=MAX_JOB_DOCUMENTS * 2, allowed_doc_ids=set(by_id))['hits']
                    ranked_ids = dict.fromkeys(hit['document_id'] for hit in hits)
                    ranked_ids.update(dict.fromkeys(reversed(by_id)))
                    selected_ids = list(ranked_ids)[:MAX_JOB_DOCUMENTS]
                    # Preserve the data route even if all the best lexical matches are text.
                    def is_table(doc_id):
                        return Path(by_id[doc_id].filename).suffix.lower() in ('.csv', '.xlsx')

                    if not any(map(is_table, selected_ids)):
                        table_id = next((doc_id for doc_id in ranked_ids if is_table(doc_id)), None)
                        if table_id is not None:
                            selected_ids[-1] = table_id
                    unselected = len(docs) - len(selected_ids)
                    docs = [by_id[doc_id] for doc_id in selected_ids]
            else:
                docs = resolve_docs(db, cid, list(doc_ids), self.folder, current=True, scope_id=scope_id)
            mem = verified_context(db, cid, scope_id, request_text)
            plan = analyze_work_request(
                request_text,
                company,
                docs,
                memory_context=mem,
                trigger=trigger,
                ai_enabled=bool(ai),
            )
            rate = _resolve_explicit_rate_mapping(request_text, docs, self.folder)
            if rate:
                plan['indispensable_questions'] = [
                    question for question in plan.get('indispensable_questions', [])
                    if question.get('key') != 'spreadsheet_input'
                ]
                if rate.get('question'):
                    plan['indispensable_questions'].append({
                        'key': 'indicator_mapping',
                        'label': 'Confirme a fonte, o período, o numerador e o denominador da taxa',
                        'reason': rate['question'],
                        'field_type': 'indicator_mapping',
                    })
                else:
                    metric = rate['mapping']
                    plan['metric'] = metric
                    plan['indispensable_questions'] = [
                        question for question in plan.get('indispensable_questions', [])
                        if question.get('key') != 'indicator_mapping'
                    ]
                    steps = list(plan.get('deliverables') or [])
                    if rate.get('single_rate_request'):
                        steps = ['indicadores']
                    else:
                        # Em pedidos compostos, preserve entregáveis escolhidos pelo planejador;
                        # a formulação do segundo objetivo não precisa citar literalmente "BI".
                        if 'indicadores' not in steps:
                            steps.append('indicadores')
                    plan['deliverables'] = steps
                    from .autonomy import TOOL_METADATA
                    from .routine_coordinator import DOMAIN_LABELS
                    agents = list(dict.fromkeys(
                        (TOOL_METADATA.get(step) or {}).get('agent', 'coordenador')
                        for step in steps
                    ))
                    plan['agents_sequence'] = agents
                    plan['agents_labels'] = [DOMAIN_LABELS.get(agent, agent) for agent in agents]
                    plan['multi_domain'] = len([agent for agent in agents if agent != 'coordenador']) >= 2
                    plan['rationale'] = [
                        reason for reason in plan.get('rationale', [])
                        if not reason.startswith(('perfil_dados:', 'nc_5w2h:', 'sintese_executiva:'))
                    ]
                    plan['rationale'].append(
                        'indicadores: taxa mapeada pelas colunas e período explicitamente identificados na fonte selecionada'
                    )
            plan['selected_document_ids'] = [d.id for d in docs]
            plan['unselected_document_count'] = unselected
            return plan

    def start_cooperative_work(
        self,
        cid,
        request_text,
        doc_ids=None,
        *,
        scope_id=None,
        ai=False,
        cloud=False,
        execution_profile=None,
        guided_answers=None,
        trigger=None,
        facts=None,
        allow_blocking_questions=True,
    ):
        effective_ai = bool(ai or (ExecutionProfile(execution_profile).allows_generation if execution_profile is not None else False))
        plan = self.plan_cooperative_work(cid, request_text, doc_ids=doc_ids, scope_id=scope_id, ai=effective_ai, trigger=trigger)
        # Uma entrega de fallback ("diagnóstico") não substitui a planilha
        # ou os materiais indispensáveis à solicitação principal. Bloqueie
        # ANTES de criar o trabalho: não produzir "concluído" enganoso.
        if allow_blocking_questions and plan.get('indispensable_questions'):
            return {'job_id': None, 'needs_input': True, 'plan': plan}
        goal_ctx = {'cooperative_plan': plan}
        if guided_answers:
            goal_ctx['guided_answers'] = dict(guided_answers)
        jid = self.create_job(
            cid,
            plan['lead_objective'],
            request_text,
            plan['selected_document_ids'],
            ai=ai,
            cloud=cloud,
            execution_profile=execution_profile,
            deliverables=plan['deliverables'],
            metric=plan.get('metric'),
            goal_context=goal_ctx,
            facts=facts,
            scope_id=scope_id,
        )
        return {'job_id': jid, 'needs_input': bool(plan.get('indispensable_questions')), 'plan': plan}

    def consolidated_review(self, cid, jid, *, scope_id=None):
        from .routine_coordinator import build_consolidated_review, persist_cross_domain_links
        with self.factory() as db:
            lock(db)
            company = db.get(Company, cid)
            job = find_scoped(db, cid, jid, scope_id)
            if job.results:
                persist_cross_domain_links(db, cid, scope_id, job)
                db.commit()
            return build_consolidated_review(db, company, job)

    def batch_incorporate(self, cid, jid, reviewer, *, indices=None, scope_id=None):
        from . import native_review as _rev
        if not (reviewer or '').strip():
            raise ValueError('Informe o responsável pela revisão consolidada.')
        rev = self.consolidated_review(cid, jid, scope_id=scope_id)
        pending = rev.get('pending_incorporations') or []
        chosen = pending if indices is None else [p for p in pending if p['index'] in set(indices)]
        incorporated = []
        skipped = []
        for item in chosen:
            try:
                eid = _rev.incorporate(self, cid, jid, item['index'], reviewer, scope_id=scope_id)
                incorporated.append({**item, 'entity_id': eid})
            except Exception as exc:
                skipped.append({**item, 'reason': str(exc)})
        return {'incorporated': incorporated, 'skipped': skipped}

    def register_watch_folder(self, cid, folder_path, *, scope_id=None, auto_trigger_impact=True, authorized_by='consultor'):
        from .routine_automation import register_watch_folder as _reg
        return _reg(self.folder, cid, folder_path, scope_id=scope_id, auto_trigger_impact=auto_trigger_impact, authorized_by=authorized_by)

    def list_watch_folders(self, cid, *, scope_id=None):
        from .routine_automation import list_watch_folders as _lst
        return _lst(self.folder, cid, scope_id=scope_id)

    def sync_watch_folders(self, cid, *, scope_id=None):
        from .routine_automation import sync_watch_folders as _sync
        return _sync(self, cid, scope_id=scope_id)

    def analyze_document_impacts(self, cid, doc_id, *, scope_id=None):
        from .routine_automation import analyze_document_impacts_service
        return analyze_document_impacts_service(self, cid, doc_id, scope_id=scope_id)

    def routine_radar(self, cid, *, scope_id=None, reference_date=None):
        from .routine_automation import build_routine_radar
        with self.factory() as db:
            return build_routine_radar(db, self.folder, cid, scope_id=scope_id, reference_date=reference_date)

    def add_recurring_routine(self, cid, title, request_text, cadence_days, next_due_date, *, scope_id=None):
        from .routine_automation import add_recurring_routine as _add
        return _add(self.folder, cid, title, request_text, cadence_days, next_due_date, scope_id=scope_id)

    def list_recurring_routines(self, cid, *, scope_id=None):
        from .routine_automation import list_recurring_routines as _lst
        return _lst(self.folder, cid, scope_id=scope_id)

    def prepare_recurring_routine(self, cid, routine_id, *, scope_id=None, ai=False):
        from .routine_automation import list_recurring_routines as _lst, mark_routine_prepared
        routine = next((r for r in _lst(self.folder, cid, scope_id=scope_id) if r['id'] == routine_id), None)
        if not routine:
            raise ValueError('Rotina recorrente não encontrada.')
        started = self.start_cooperative_work(cid, routine['request_text'], scope_id=routine.get('scope_id'), ai=ai)
        if started.get('job_id'):
            mark_routine_prepared(self.folder, routine_id, started['job_id'])
        return started

    def organize_job_deliverables(self, cid, jid, target_dir=None, *, scope_id=None, include_ics=True, include_eml_draft=True):
        from .routine_automation import organize_job_deliverables as _org
        return _org(self, cid, jid, target_dir=target_dir, scope_id=scope_id, include_ics=include_ics, include_eml_draft=include_eml_draft)

    def export_deadlines_ics(self, cid, out_path=None, *, scope_id=None):
        from .routine_automation import generate_deadlines_ics
        radar = self.routine_radar(cid, scope_id=scope_id)
        with self.factory() as db:
            comp = db.get(Company, cid)
            cname = comp.name if comp else f'Empresa #{cid}'
        ics = generate_deadlines_ics(cname, radar.get('calendar_items') or [])
        if out_path:
            Path(out_path).write_text(ics, encoding='utf-8')
        return ics

    def diagnose_job_failure(self, cid, jid, *, scope_id=None):
        from .routine_automation import diagnose_job_failure as _diag
        return _diag(self, cid, jid, scope_id=scope_id)

    def recover_job(self, cid, jid, *, scope_id=None):
        from .routine_automation import recover_job as _rec
        return _rec(self, cid, jid, scope_id=scope_id)

    def assisted_company_onboarding(
        self,
        name_or_cnpj,
        *,
        sector='',
        description='',
        website='',
        cnae_principal='',
        uf='',
        headcount=None,
        watch_folder='',
        lookup_fn=None,
    ):
        from .company_lookup import lookup as _lookup, normalize_cnpj, valid_cnpj
        raw_id = (name_or_cnpj or '').strip()
        if not raw_id:
            raise ValueError('Informe nome empresarial ou CNPJ para cadastro assistido.')
        enriched = {}
        digits = normalize_cnpj(raw_id)
        if valid_cnpj(digits):
            fn = lookup_fn or _lookup
            try:
                enriched = fn(digits) or {}
            except Exception:
                enriched = {}
        final_name = (enriched.get('name') or raw_id).strip()
        final_cnpj = digits if valid_cnpj(digits) else str(enriched.get('cnpj') or '')
        final_sector = (sector or enriched.get('sector') or '').strip()
        final_cnae = (cnae_principal or enriched.get('cnae_principal') or '').strip()
        final_uf = (uf or enriched.get('uf') or '').strip()
        final_desc = (description or enriched.get('description') or '').strip()
        cid = self.add_company(
            final_name,
            cnpj=final_cnpj,
            sector=final_sector,
            description=final_desc,
            headcount=headcount,
            website=website,
            cnae_principal=final_cnae,
            uf=final_uf,
        )
        watch_entry = None
        sync_report = None
        if watch_folder:
            watch_entry = self.register_watch_folder(cid, watch_folder)
            sync_report = self.sync_watch_folders(cid)
        return {
            'company_id': cid,
            'name': final_name,
            'enriched_from_lookup': bool(enriched),
            'watch_folder': watch_entry,
            'initial_sync': sync_report,
        }

    def external_integrations(self):
        from .routine_automation import external_integrations_catalog
        return external_integrations_catalog()

    # -----------------------------------------------------------------------
    # Desktop UX, Diagnostics, Adaptive Editorial & Windows Distribution
    # -----------------------------------------------------------------------

    def hardware_diagnostics(self):
        from .windows_distribution import detect_hardware_and_environment
        return detect_hardware_and_environment(self.folder)

    def ux_preferences(self):
        from .windows_distribution import load_ux_preferences
        return load_ux_preferences(self.folder)

    def save_ux_preferences(self, updates):
        from .windows_distribution import save_ux_preferences as _save
        return _save(self.folder, updates)

    def global_search(self, cid, query, *, scope_id=None):
        from .windows_distribution import global_workspace_search
        return global_workspace_search(self, cid, query, scope_id=scope_id)

    def create_snapshot(self, *, reason='backup_manual', target_zip=None):
        from .windows_distribution import create_versioned_snapshot
        return create_versioned_snapshot(self.folder, reason=reason, target_zip=target_zip)

    def list_snapshots(self):
        from .windows_distribution import list_snapshots as _list
        return _list(self.folder)

    def restore_snapshot_with_rollback(self, snapshot_path, *, confirm=False):
        from .windows_distribution import restore_snapshot_with_rollback as _restore
        return _restore(self.folder, snapshot_path, confirm=confirm)

    def prepare_upgrade(self, *, target_version=None):
        from .windows_distribution import APP_VERSION, prepare_upgrade as _prep
        return _prep(self.folder, target_version=target_version or APP_VERSION)

    def rollback_last_upgrade(self, *, confirm=False):
        from .windows_distribution import rollback_last_upgrade as _rb
        return _rb(self.folder, confirm=confirm)

    def generate_sbom_and_licenses(self, output_dir, *, payload_dir=None, installer_path=None):
        from .windows_distribution import generate_sbom_and_licenses as _gen
        return _gen(output_dir, payload_dir=payload_dir, installer_path=installer_path)

    def verify_distribution_integrity(self, payload_dir, manifest_path):
        from .windows_distribution import verify_distribution_integrity as _ver
        return _ver(payload_dir, manifest_path)

    def export_editorial_suite(self, cid, jid, output_dir, *, audience='diretoria', brand_hex=None, scope_id=None):
        """Render an adaptive editorial deliverables package (PDF report, PPTX slides, HTML dashboard, SVG process diagram & operational form) from a completed job."""
        from .editorial_design import (
            render_adaptive_dashboard_html,
            render_editorial_form_pdf,
            render_editorial_handbook_pdf,
            render_editorial_report_pdf,
            render_editorial_slides_pptx,
            render_process_diagram_svg,
        )
        out = Path(output_dir).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        review = self.consolidated_review(cid, jid, scope_id=scope_id)
        company = next((c for c in self.companies() if c['id'] == cid), {'name': 'Organização'})
        job = next((j for j in self.jobs(cid, scope_id=scope_id) if j['id'] == jid), {})
        results = list(job.get('results') or [])

        sections = []
        slides_data = []
        process_steps = []
        form_items = []
        course_payload = None
        for r in results:
            lbl = r.get('label') or r.get('tool') or 'Entrega'
            data = r.get('data') or {}
            summary = str(data.get('summary') or data.get('rationale') or '').strip()
            bullets = []
            if isinstance(data.get('actions'), list):
                bullets.extend(str(a.get('what') or a.get('title') or a)[:110] for a in data['actions'][:5])
            if isinstance(data.get('checks'), list):
                bullets.extend(str(c.get('question') or c.get('title') or c)[:110] for c in data['checks'][:5])
                form_items.extend(str(c.get('question') or c.get('title') or c)[:95] for c in data['checks'][:6])
            if isinstance(data.get('steps'), list):
                for st_i in data['steps'][:6]:
                    if isinstance(st_i, dict):
                        process_steps.append({'name': str(st_i.get('name') or st_i.get('title') or st_i), 'owner': str(st_i.get('owner') or 'Responsável')})
                    else:
                        process_steps.append({'name': str(st_i), 'owner': 'Operação'})
            if r.get('tool') == 'curso' and isinstance(data, dict):
                course_payload = data
            if not bullets:
                bullets = [f'Etapa {lbl} concluída com status "{r.get("review_state") or "aguardando revisão"}".']
            sections.append({
                'title': lbl,
                'paragraphs': [summary] if summary else [f'Síntese estruturada gerada a partir do acervo verificado da empresa {company.get("name")}.'],
                'bullets': bullets[:5],
            })
            slides_data.append({
                'title': lbl,
                'bullets': bullets[:4],
                'takeaway': summary[:145] if summary else f'Validar entregas de {lbl} na revisão consolidada.',
            })

        kpis = [
            {'label': 'Entregas geradas', 'value': str(len(results)), 'status': 'ok', 'status_label': 'Concluído'},
            {'label': 'Domínios integrados', 'value': str(len(review.get('domains_involved') or [])), 'status': 'ok', 'status_label': 'Cooperativo'},
            {'label': 'Vínculos cruzados', 'value': str(len(review.get('cross_domain_links') or [])), 'status': 'ok', 'status_label': 'Rastreável'},
            {'label': 'Alertas de revisão', 'value': str(len(review.get('warnings') or [])), 'status': 'warn' if review.get('warnings') else 'ok', 'status_label': 'Revisar' if review.get('warnings') else 'Sem alertas'},
        ]

        created: dict[str, str] = {}
        report_pdf, rep_profile = render_editorial_report_pdf(
            company=company,
            title=f"Relatório Consolidado — {(job.get('prompt') or 'Trabalho SGI')[:68]}",
            subtitle=f"{company.get('name')} · Trabalho #{jid}",
            doc_code=f'SGI-REL-{jid:03d}',
            audience=audience,
            brand_hex=brand_hex,
            kpis=kpis,
            executive_summary=f"Consolidado automático com {len(results)} entregas em {len(review.get('domains_involved') or [])} domínios cooperando.",
            sections=sections,
            chart_spec={
                'title': 'Entregas por Etapa Executada',
                'labels': [str(r.get('tool') or f'E{i}') for i, r in enumerate(results, 1)],
                'values': [max(1, len(r.get('data') or {})) for r in results],
            },
            traceability_rows=[[f'#{i}', str(r.get('label') or r.get('tool')), str(r.get('review_state') or 'rascunho')] for i, r in enumerate(results, 1)],
        )
        p_rep = out / f'Relatorio-Executivo-Trabalho-{jid}.pdf'
        p_rep.write_bytes(report_pdf)
        created['report_pdf'] = str(p_rep)

        slides_pptx, sld_profile = render_editorial_slides_pptx(
            company=company,
            title=f"Apresentação Executiva — {company.get('name')}",
            subtitle=(job.get('prompt') or 'Síntese de resultados SGI')[:100],
            audience=audience,
            brand_hex=brand_hex,
            slides_data=slides_data,
        )
        p_sld = out / f'Apresentacao-Trabalho-{jid}.pptx'
        p_sld.write_bytes(slides_pptx)
        created['slides_pptx'] = str(p_sld)

        form_pdf, frm_profile = render_editorial_form_pdf(
            company=company,
            title=f"Formulário de Verificação Operacional — Trabalho #{jid}",
            doc_code=f'FQ-SGI-{jid:03d}',
            fields=['Data da Verificação', 'Unidade / Área', 'Responsável pela Conferência', 'Turno / Referência'],
            checklist_items=form_items or [s['title'] for s in sections],
            instructions='Marque C (Conforme), NC (Não Conforme) ou N/A e registre evidências objetivas.',
            brand_hex=brand_hex,
        )
        p_frm = out / f'Formulario-Verificacao-Trabalho-{jid}.pdf'
        p_frm.write_bytes(form_pdf)
        created['form_pdf'] = str(p_frm)

        dash_html, dash_profile = render_adaptive_dashboard_html(
            company=company,
            title=f"Painel Executivo — {company.get('name')}",
            period_label=f'Trabalho #{jid}',
            kpis=kpis,
            series=[{
                'name': 'Cobertura de Dados por Entrega',
                'points': [{'label': str(r.get('tool') or f'E{i}'), 'value': max(1, len(r.get('data') or {}))} for i, r in enumerate(results, 1)],
            }],
            alerts=list(review.get('warnings') or [])[:6],
            brand_hex=brand_hex,
        )
        p_dash = out / f'Dashboard-Executivo-Trabalho-{jid}.html'
        p_dash.write_text(dash_html, encoding='utf-8')
        created['dashboard_html'] = str(p_dash)

        proc_svg, proc_profile = render_process_diagram_svg(
            company=company,
            process_title=f"Fluxo Integrado — Trabalho #{jid}",
            steps=process_steps or [{'name': s['title'], 'owner': 'SGI'} for s in sections[:5]],
            brand_hex=brand_hex,
        )
        p_svg = out / f'Diagrama-Processo-Trabalho-{jid}.svg'
        p_svg.write_text(proc_svg, encoding='utf-8')
        created['process_svg'] = str(p_svg)

        if course_payload:
            hb_pdf, _ = render_editorial_handbook_pdf(
                company=company,
                course=course_payload,
                doc_code=f'SGI-APO-{jid:03d}',
                brand_hex=brand_hex,
            )
            p_hb = out / f'Apostila-Capacitacao-Trabalho-{jid}.pdf'
            p_hb.write_bytes(hb_pdf)
            created['handbook_pdf'] = str(p_hb)

        return {
            'output_dir': str(out),
            'files': created,
            'profiles': {
                'report': rep_profile.as_dict(),
                'slides': sld_profile.as_dict(),
                'form': frm_profile.as_dict(),
                'dashboard': dash_profile.as_dict(),
                'process': proc_profile.as_dict(),
            },
        }
