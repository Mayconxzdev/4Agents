"""Portal integrations for the universal registry and the Windows request form."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re

from .capabilities import CapabilityRegistry, CapabilitySpec
from .evidence import normalize
from .goals import Condition, GoalSpec


@dataclass(frozen=True)
class Invocation:
    target: str
    goal: GoalSpec
    inputs: dict
    facts: dict
    native: object = None


def configured_approvals():
    path = os.environ.get('PORTAL_SGI_CAPABILITY_APPROVALS')
    if not path:
        return ()
    with Path(path).open(encoding='utf-8') as stream:
        approved = json.load(stream)
    if not isinstance(approved, list) or any(
        not isinstance(entry, list) or len(entry) != 3 or any(not isinstance(value, str) or not value for value in entry)
        for entry in approved
    ):
        raise ValueError('Informe distribuição, versão e ponto de entrada de cada extensão aprovada.')
    return tuple(map(tuple, approved))


def builtin_registry(approvals=(), *, ecosystem_store=None, data_dir=None):
    from .autonomy import TOOL_METADATA
    from .consultation import TOOLS, run_tool

    registry = CapabilityRegistry()
    required = {
        'auditoria': ('diagnostico',), 'matriz': ('diagnostico',),
        'bi_auto': ('perfil_dados',), 'indicadores': ('perfil_dados',), 'analise': ('matriz',),
    }
    outputs = {
        'pesquisa_empresa': 'captures', 'pesquisa': 'captures', 'normas_fontes': 'catalog',
        'diagnostico': 'checks', 'perfil_dados': 'rows', 'bi_auto': 'series',
        'indicadores': 'measurements', 'matriz': 'rows', 'processos': 'processes', 'analise': 'items',
        'nrs': 'rows', 'auditoria': 'plan_id', 'nc_5w2h': 'findings', 'procedimento': 'sections',
        'formulario': 'fields', 'curso': 'modules', 'revisoes': 'diff',
        'implantacao_sgi': 'schedule', 'sipoc_bpmn': 'sipoc', 'capa_8d': 'cases_8d',
        'riscos_fmea': 'fmea', 'spc_msa': 'company',
        'gro_pgr': 'risk_inventory', 'inspecao_sst': 'checklist', 'incidente_sst': 'investigations',
        'cruzamento_dados': 'measurements', 'consulta_documental': 'grounded_answer', 'preencher_modelo': 'filled_files',
        'anonimizacao_lgpd': 'anonymized_text',
    }
    web = {'pesquisa_empresa', 'pesquisa', 'normas_fontes'}
    composable = {'processos', 'formulario', 'procedimento', 'nc_5w2h', 'curso'}
    conditions = {
        'pesquisa_empresa': 'website', 'pesquisa': 'public_sources', 'normas_fontes': 'public_sources',
        'matriz': 'criteria', 'analise': 'criteria', 'indicadores': 'metric',
        'perfil_dados': 'spreadsheets', 'bi_auto': 'spreadsheets', 'revisoes': 'documents',
        'cruzamento_dados': 'spreadsheets', 'consulta_documental': 'documents', 'preencher_modelo': 'documents',
        'sipoc_bpmn': 'derivable_context', 'capa_8d': 'derivable_context',
        'riscos_fmea': 'derivable_context', 'spc_msa': 'spreadsheets',
    }

    def bind(mode):
        def execute(invocation):
            db, company, job, folder, callbacks = invocation.native
            return run_tool(db, company, job, invocation.target, folder, strategy=mode, **callbacks)
        return execute

    def register(tool, mode, *, quality=70, permissions=(), prerequisites=(), contract=None):
        meta = TOOL_METADATA[tool]
        path, field = contract if contract is not None else (conditions.get(tool), outputs.get(tool))
        pre = tuple(Condition(path=p, operation='nonempty') for p in (*((path,) if path else ()), *prerequisites))
        post = (Condition(path=field, operation='present' if tool == 'revisoes' else 'nonempty'),) if field else ()
        registry.register(CapabilitySpec(
            key=f'portal.{tool}.{mode}', output=tool, requires=required.get(tool, ()),
            consumes=tuple(meta['consumes']), preconditions=pre, postconditions=post,
            permissions=frozenset(permissions), quality=quality, label=TOOLS[tool],
            aliases=_TERMS.get(tool, ()),
            domain=meta['agent'], focus=meta['query_focus'], aggregate=tool == 'sintese_executiva',
            transaction='write' if tool in ('auditoria', 'indicadores') else 'read',
            checkpoint_option='course_checkpoints' if tool == 'curso' and mode == 'generation' else None,
        ), bind(mode))

    for tool in TOOLS:
        if tool in composable | {'analise', 'sintese_executiva'}:
            register(tool, 'generation', quality=80, permissions=('generation',))
        if tool in composable:
            available = ('documents',) if tool == 'curso' else (f'structured.{tool}',)
            register(tool, 'structured', quality=90, prerequisites=available)
            derived_pre = ('documents',) if tool == 'procedimento' else ('derivable_context',)
            register(tool, 'derived', quality=75, prerequisites=derived_pre)
        elif tool != 'analise':
            register(tool, 'local', permissions=('public_web',) if tool in web else ())
    register('pesquisa_empresa', 'profile', quality=95, permissions=('public_web',),
             contract=('company_discovery', 'profile'))
    register('pesquisa_empresa', 'profile_local', quality=75, contract=('company_profile_local', 'profile'))
    from .cloud_ocr import run_ocr
    for mode, quality, requirements in (
        ('cloud', 85, ('external_data',)), ('local', 75, ()),
    ):
        registry.register(CapabilitySpec(
            key=f'portal.ocr_documental.{mode}', output='ocr_documental', quality=quality,
            preconditions=(Condition(path='ocr_documents', operation='nonempty'),),
            postconditions=(Condition(path='pages', operation='nonempty'),),
            permissions=frozenset(requirements), label='OCR documental para revisão',
            aliases=('ocr documental', 'reconhecer texto digitalizado'), domain='Dados e documentos',
            focus='texto em documentos digitalizados',
        ), (lambda invocation: run_ocr(invocation, remote=True)) if mode == 'cloud' else run_ocr)
    from .cloud_vision import run_visual
    for mode, quality, permissions in (
        ('cloud', 90, ('external_data',)), ('local', 70, ()),
    ):
        registry.register(CapabilitySpec(
            key=f'portal.visual_imagem.{mode}', output='visual_imagem', quality=quality,
            preconditions=(Condition(path='visual_documents', operation='nonempty'),),
            postconditions=(Condition(path='pages', operation='nonempty'),),
            permissions=frozenset(permissions), label='Analise visual para revisao',
            aliases=('analise visual', 'interprete a imagem', 'interpretar imagem', 'analise a imagem', 'descreva a imagem'),
            domain='Dados e documentos', focus='observacoes visuais com revisao humana',
        ), (lambda invocation: run_visual(invocation, remote=True)) if mode == 'cloud' else run_visual)
    store_target = ecosystem_store
    if store_target is None and data_dir is not None:
        reg_file = Path(data_dir) / 'ecosystem_registry.json'
        if reg_file.is_file():
            store_target = reg_file
    if store_target is not None:
        try:
            from .ecosystem_runtime import register_ecosystem_capabilities
            register_ecosystem_capabilities(registry, store_target)
        except Exception as exc:
            registry.discovery_notes.append(f'ecosystem: {type(exc).__name__}')
    registry.discover(approvals)
    return registry


_TERMS = {
    'pesquisa_empresa': ('pesquisa empresarial', 'perfil empresarial', 'perfil da empresa'),
    'diagnostico': ('diagnostico', 'qualidade'), 'matriz': ('iso', 'criterios'), 'processos': ('processo', 'mapeamento'),
    'auditoria': ('auditoria', 'auditar'), 'nrs': ('nr', 'nrs', 'seguranca', 'sst', 'ocupacional'),
    'bi_auto': ('indicador', 'planilha', 'dashboard', 'estatistica'),
    'curso': ('curso', 'treinamento', 'apostila', 'slides'), 'formulario': ('formulario', 'ficha'),
    'procedimento': ('procedimento', 'instrucao', 'pop'),
    'nc_5w2h': ('5w2h', 'nao conformidade', 'acao corretiva', 'plano de acao'),
    'implantacao_sgi': ('implantacao', 'cronograma', 'roadmap', 'plano de melhoria', 'pdca'),
    'sipoc_bpmn': ('sipoc', 'bpmn', 'fluxograma', 'interdependencia'),
    'capa_8d': ('8d', 'ishikawa', '5 porques', 'cinco porques', 'capa', 'causa raiz'),
    'riscos_fmea': ('fmea', 'matriz de risco', 'riscos e oportunidades', 'modo de falha'),
    'spc_msa': ('spc', 'cep', 'carta de controle', 'cpk', 'msa', 'gauge r&r', 'gage r&r', 'repetibilidade'),
    'gro_pgr': ('gro', 'pgr', 'inventario de riscos', 'gerenciamento de riscos ocupacionais'),
    'inspecao_sst': ('inspecao sst', 'checklist sst', 'roteiro de inspecao', 'vistoria sst'),
    'incidente_sst': ('incidente', 'acidente de trabalho', 'quase acidente', 'arvore de causas', 'near miss'),
    'cruzamento_dados': ('cruzamento', 'cruzar planilhas', 'relacionar dados', 'unificar planilhas', 'join'),
    'consulta_documental': ('consulta documental', 'pesquisar documentos', 'duplicidade', 'comparar documentos', 'classificar documentos'),
    'preencher_modelo': ('preencher modelo', 'template docx', 'auto preenchimento'),
    'anonimizacao_lgpd': ('lgpd', 'anonimizacao', 'anonimizar', 'pii', 'dados pessoais', 'mascarar cpf'),
    'sintese_executiva': ('sintese', 'resumo executivo', 'relatorio executivo', 'consolidacao'),
}
_DEFAULT = {
    'qualidade': ('diagnostico', 'auditoria'), 'seguranca': ('nrs',),
    'dados': ('diagnostico', 'bi_auto'), 'treinamento': ('curso',),
}


def normalize_request(objective, request, options, registry, *, auto, form, procedure, intent=()):
    """Interpret the legacy form into expected products. It never orders implementations."""
    targets = list(_DEFAULT.get(objective, ()))
    if auto:
        message = normalize(request)
        for target, specs in registry.outputs().items():
            if objective == 'treinamento' and target in ('auditoria', 'nrs', 'matriz', 'processos', 'diagnostico'):
                continue
            aliases = {normalize(alias) for spec in specs for alias in spec.aliases if alias.strip()}
            if any(re.search(r'(?<!\w)' + re.escape(alias) + r'\w*', message) for alias in aliases):
                targets.append(target)
        targets.extend(intent)
    if (options.get('metric') or {}).get('document_id'):
        targets = [t for t in targets if t != 'bi_auto']
        targets.append('indicadores')
    if form:
        targets.append('formulario')
    if procedure:
        targets.append('procedimento')
    targets.extend(options.get('structured_inputs') or ())
    if objective == 'qualidade' and options.get('criterion_ids'):
        targets.append('matriz')
    if options.get('company_discovery') or options.get('website'):
        targets.insert(0, 'pesquisa_empresa')
    if options.get('research_keys'):
        targets.insert(0, 'normas_fontes' if auto and 'nrs' in targets else 'pesquisa')
    return list(dict.fromkeys(targets))


def planning_facts(goal, options, docs, hardware, *, external_allowed):
    from .cloud_ocr import supported
    from .cloud_vision import supported as visual_supported
    from .goals import ExecutionProfile
    has_memory = bool(goal.context.get('enterprise_memory') or goal.context.get('guided_answers'))
    return {
        'context': goal.context,
        'documents': bool(docs),
        'ocr_documents': (goal.execution_profile != ExecutionProfile.SYMBOLIC
                          and bool(docs) and all(supported(doc.filename) for doc in docs)),
        'visual_documents': (goal.execution_profile != ExecutionProfile.SYMBOLIC and bool(docs)
                             and all(visual_supported(doc.filename) for doc in docs)),
        'derivable_context': bool(docs or options.get('criterion_ids') or has_memory or options.get('facts')),
        'spreadsheets': any(Path(d.filename).suffix.lower() in ('.xlsx', '.csv') for d in docs),
        'criteria': bool(options.get('criterion_ids')),
        'metric': bool((options.get('metric') or {}).get('document_id')),
        'website': bool(options.get('website')),
        'company_discovery': bool(options.get('company_discovery')),
        'company_profile_local': bool(options.get('company_identity') and (not options.get('website') or options.get('company_discovery'))),
        'public_sources': bool(options.get('research_keys')),
        'generation': bool(options.get('source_ai_authorized') and options.get('providers')),
        'external_data': bool(external_allowed and options.get('allow_external') and not options.get('structured_inputs')
                              and all(d.confidentiality == 'público' for d in docs)),
        'structured': {k: v is not None for k, v in (options.get('structured_inputs') or {}).items()},
        'ram_gib': float(hardware.get('ram_gib') or 0),
        'vram_gib': float(hardware.get('vram_gib') or 0),
        'max_cost': goal.restrictions.get('max_cost', options.get('max_cost')),
        'unavailable_implementations': list(options.get('unavailable_implementations') or ()),
    }


def step_specs(plan, request):
    return [{
        'tool': node.target, 'agent': node.contract.domain if node.contract else '',
        'depends_on': list(node.requires), 'consumes': list(node.consumes),
        'query_focus': f'{node.contract.focus} {request[:240]}'.strip() if node.contract else '',
    } for node in plan.nodes]
