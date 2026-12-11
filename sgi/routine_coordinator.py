"""Dynamic 4-domain cooperative coordinator, consolidated review and operational telemetry.

Understands a consultant's plain-language work request, selects only the required domains
in the order dictated by the real trigger (never a hardcoded 1->2->3->4 sequence), reuses
verified enterprise memory and indexed evidence, links cross-domain outputs, builds a single
consolidated review package, and measures real effort vs manual baseline.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any

from sqlalchemy import select

from .autonomy import TOOL_METADATA
from .consultation import TOOLS
from .enterprise_memory import connect, put, scope_nodes
from .evidence import normalize
from .models import ConsultationJob, KnowledgeNode


DOMAIN_LABELS: dict[str, str] = {
    'coordenador': 'Coordenação e Síntese Executiva',
    'agente_01_iso': 'Agente 01 — Qualidade, ISO, Processos e Auditorias',
    'agente_02_sst': 'Agente 02 — Segurança do Trabalho e NRs',
    'agente_03_dados': 'Agente 03 — Documentos, Formulários, Dados e BI',
    'agente_04_ensino': 'Agente 04 — Capacitação, Cursos e Treinamentos',
}

COURSE_REQUEST = (
    r'\bcursos?\b', r'\btreinamentos?\b', r'\bcapacitac(?:ao|oes)\b',
    r'\bapostilas?\b', r'\bslides?\b', r'\breciclagem\b',
)
# Transparent manual consulting baseline estimates (in minutes) per deliverable/task
# representing reading sources, structuring, formatting Office/PDF files and cross-checking.
MANUAL_BASELINE_MINUTES: dict[str, tuple[float, int]] = {
    'pesquisa_empresa': (25.0, 12),
    'diagnostico': (35.0, 14),
    'auditoria': (55.0, 22),
    'nc_5w2h': (40.0, 18),
    'capa_8d': (65.0, 25),
    'sipoc_bpmn': (60.0, 24),
    'riscos_fmea': (70.0, 26),
    'implantacao_sgi': (50.0, 20),
    'spc_msa': (55.0, 20),
    'procedimento': (60.0, 22),
    'revisoes': (25.0, 10),
    'nrs': (50.0, 20),
    'normas_fontes': (30.0, 14),
    'gro_pgr': (80.0, 30),
    'inspecao_sst': (45.0, 18),
    'incidente_sst': (65.0, 24),
    'perfil_dados': (20.0, 10),
    'bi_auto': (55.0, 24),
    'indicadores': (45.0, 18),
    'cruzamento_dados': (60.0, 24),
    'consulta_documental': (35.0, 16),
    'preencher_modelo': (30.0, 15),
    'formulario': (40.0, 18),
    'anonimizacao_lgpd': (45.0, 20),
    'curso': (180.0, 45),
    'sintese_executiva': (30.0, 12),
}


def _has_any(norm_text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pat, norm_text) for pat in patterns)


def _detect_trigger(norm_text: str, *, has_spreadsheets: bool, has_docs: bool, explicit_trigger: str | None = None) -> str:
    if explicit_trigger:
        return explicit_trigger
    scores: dict[str, int] = {
        'auditoria': 0,
        'alteracao_normativa': 0,
        'indicador': 0,
        'treinamento': 0,
        'documento': 0,
    }
    if _has_any(norm_text, (r'\bauditoria\b', r'\bauditar\b', r'\baudite\b', r'\bnao conformidade\b', r'\b5w2h\b', r'\b8d\b', r'\bcapa\b', r'\bishikawa\b', r'\bfmea\b', r'\bsipoc\b', r'\bbpmn\b', r'\biso\b')):
        scores['auditoria'] += 4
        if re.search(r'^(?:a partir d[aeo] |apos |iniciar por |com base na )?(?:uma )?auditoria|auditoria\b|^audite\b', norm_text):
            scores['auditoria'] += 3
    if _has_any(norm_text, (r'\bnr[-\s]?\d+', r'\bnrs?\b', r'\balteracao normativa\b', r'\batualizacao normativa\b', r'\bmudanca normativa\b', r'\bportaria\b', r'\bnova redacao\b', r'\bgro\b', r'\bpgr\b', r'\bseguranca do trabalho\b', r'\bsst\b', r'\bincidente\b', r'\bacidente\b')):
        scores['alteracao_normativa'] += 4
        if re.search(r'alteracao normativa|atualizacao normativa|mudanca normativa|portaria|nova nr|atualizacao da nr|vigencia|requisitos nr', norm_text):
            scores['alteracao_normativa'] += 5
    if _has_any(norm_text, (r'\bindicador', r'\bplanilha', r'\bmedicao', r'\bmeta\b', r'\bdesvio de indicador', r'\bqueda de indicador', r'\bcruzamento', r'\bbi\b', r'\bspc\b', r'\bcpk\b', r'\btaxa de\b')):
        scores['indicador'] += 4
        if has_spreadsheets:
            scores['indicador'] += 2
        if re.search(r'indicador|planilha|desvio|queda|taxa|meta', norm_text[:90]):
            scores['indicador'] += 2
    if _has_any(norm_text, COURSE_REQUEST + (r'\bformacao\b',)):
        scores['treinamento'] += 4
        if re.search(r'^(?:criar|preparar|desenvolver|montar|necessidade de )?(?:um )?(?:curso|treinamento|capacitacao)', norm_text):
            scores['treinamento'] += 4
    if _has_any(norm_text, (r'\bdocumento revisado\b', r'\bnova revisao\b', r'\bprocedimento\b', r'\bpop\b', r'\bconsulta documental\b', r'\bpreencher modelo\b', r'\banonimiz', r'\blgpd\b', r'\bcomparar revisoes\b')):
        scores['documento'] += 4
        if has_docs and re.search(r'documento|revisao|pop|procedimento|modelo|lgpd', norm_text[:90]):
            scores['documento'] += 3

    best = max(scores.items(), key=lambda kv: kv[1])
    return best[0] if best[1] > 0 else ('documento' if has_docs else 'auditoria')


def analyze_work_request(
    request_text: str,
    company: Any,
    docs: list[Any],
    *,
    memory_context: list[dict[str, Any]] | None = None,
    trigger: str | None = None,
    ai_enabled: bool = False,
) -> dict[str, Any]:
    """Analyze a plain-language consulting work request and produce a dynamic cooperative plan.

    Never hardcodes a single 1->2->3->4 sequence: the trigger domain leads and feeds downstream
    domains only when genuinely relevant to the request and backed by available evidence.
    """
    norm = normalize(request_text or '')
    doc_list = list(docs or [])
    mem = list(memory_context or [])

    spreadsheets = [d for d in doc_list if Path(getattr(d, 'filename', '') or '').suffix.lower() in ('.xlsx', '.csv')]
    has_spreadsheets = bool(spreadsheets)
    has_docs = bool(doc_list)
    has_context = bool(has_docs or mem or getattr(company, 'description', ''))

    trigger_kind = _detect_trigger(norm, has_spreadsheets=has_spreadsheets, has_docs=has_docs, explicit_trigger=trigger)

    wants_audit = _has_any(norm, (r'\bauditoria\b', r'\bauditar\b', r'\baudite\b', r'\bchecklist de auditoria\b', r'\bconformidade\b'))
    wants_nc = _has_any(norm, (r'\bnao conformidade\b', r'\b5w2h\b', r'\bplano de acao\b', r'\bacao corretiva\b', r'\bacoes corretivas\b', r'\bdesvio\b', r'\badequacao\b', r'\btratar\b'))
    wants_capa = _has_any(norm, (r'\b8d\b', r'\bcapa\b', r'\bishikawa\b', r'\bcausa raiz\b', r'\b5 porques\b'))
    wants_sipoc = _has_any(norm, (
        r'\bsipoc\b', r'\bbpmn\b', r'\bfluxogramas?\b', r'\bmapeamento de processos?\b',
        r'\bmapeie\b', r'\bmapear (?:o |os )?processos?\b',
    ))
    wants_fmea = _has_any(norm, (r'\bfmea\b', r'\briscos e oportunidades\b', r'\bmatri(?:z|zes) de riscos?\b'))
    wants_implementation = _has_any(norm, (
        r'\bplano de implantacao\b',
        r'\bimplant(?:ar|acao d[aeo]) (?:um |uma )?(?:sg[qi]|sistema de gestao)\b',
    ))
    wants_proc = _has_any(norm, (r'\bprocedimento\b', r'\bpop\b', r'\binstrucao de trabalho\b', r'\batualizar procedimento\b'))
    wants_sst = _has_any(norm, (r'\bnr[-\s]?\d*', r'\bnrs?\b', r'\bsst\b', r'\bseguranca\b', r'\balteracao normativa\b', r'\batualizacao normativa\b', r'\bmudanca normativa\b', r'\bportaria\b'))
    wants_gro = _has_any(norm, (r'\bgro\b', r'\bpgr\b', r'\binventario de riscos\b', r'\bperigos\b'))
    wants_insp_sst = _has_any(norm, (r'\binspecao\b', r'\bvistoria\b', r'\bchecklist sst\b', r'\broteiro de inspecao\b'))
    wants_insp_sst = wants_insp_sst or (wants_sst and _has_any(norm, (
        r'\blista de verificac(?:ao|oes)\b', r'\bchecklist\b',
    )))
    wants_incidente = _has_any(norm, (r'\bincidente\b', r'\bacidente\b', r'\bquase acidente\b', r'\bnear miss\b'))
    wants_data = _has_any(norm, (r'\bindicador', r'\bplanilha', r'\bbi\b', r'\bmedicao', r'\bmeta\b', r'\bestatistica', r'\bdesempenho\b'))
    wants_spc = _has_any(norm, (r'\bspc\b', r'\bcep\b', r'\bcpk\b', r'\bmsa\b', r'\bcarta de controle\b'))
    wants_doc_query = _has_any(norm, (r'\bconsulta documental\b', r'\bclassific', r'\bduplicidade', r'\bcomparar\b', r'\brevisao\b', r'\bdocumento\b', r'\bacervo\b'))
    wants_template = _has_any(norm, (r'\bpreencher modelo\b', r'\btemplate\b'))
    wants_lgpd = _has_any(norm, (r'\blgpd\b', r'\banonimiz', r'\bpii\b', r'\bmascarar cpf\b'))
    wants_form = _has_any(norm, (r'\bformulario\b', r'\bficha\b', r'\bchecklist de verificacao\b', r'\bcoleta\b', r'\bregistro de campo\b', r'\bpresenca\b'))
    wants_course = _has_any(norm, COURSE_REQUEST)

    steps: list[str] = []
    rationale: list[str] = []
    indispensable_questions: list[dict[str, Any]] = []

    def add(tool: str, why: str) -> None:
        if tool in TOOLS and tool not in steps:
            steps.append(tool)
            rationale.append(f'{tool}: {why}')

    # Trigger-driven ordering — NO single fixed sequence!
    if trigger_kind == 'auditoria':
        add('diagnostico', 'estabelecer linha de base organizacional para a auditoria')
        add('auditoria', 'executar planejamento e verificações de auditoria (gatilho principal)')
        if wants_nc or wants_capa or wants_course or wants_proc:
            add('nc_5w2h', 'derivar plano de ação 5W2H a partir dos achados da auditoria')
        if wants_capa:
            add('capa_8d', 'estruturar investigação de causa raiz 8D / Ishikawa')
        if wants_sst:
            add('nrs', 'verificar requisitos de SST/NRs correlatos aos achados')
        if wants_proc and has_docs:
            add('procedimento', 'atualizar/estruturar procedimento operacional impactado')
        if wants_form and has_context:
            add('formulario', 'gerar formulário de verificação de eficácia e registros')
        if wants_course and (has_docs or ai_enabled):
            add('curso', 'gerar capacitação corretiva para eliminar causa raiz de competência')

    elif trigger_kind == 'documento':
        if has_docs:
            add('consulta_documental', 'classificar, inspecionar e verificar duplicidades/evidências do documento (gatilho principal)')
        if wants_lgpd and has_docs:
            add('anonimizacao_lgpd', 'mascarar dados pessoais (LGPD) antes do compartilhamento')
        if wants_template and has_docs:
            add('preencher_modelo', 'preencher modelo DOCX com dados empresariais')
        if wants_proc and has_docs:
            add('procedimento', 'estruturar procedimento editável a partir do documento')
        if wants_sst:
            add('nrs', 'cruzar o documento com obrigações de SST/NRs')
        if wants_audit:
            add('diagnostico', 'preparar base documental para auditoria')
            add('auditoria', 'revisar aderência em auditoria após atualização documental')
        if wants_nc:
            add('nc_5w2h', 'gerar plano de ação para lacunas encontradas no documento')
        if wants_form and has_context:
            add('formulario', 'gerar formulário de registro derivado do documento')
        if wants_course and (has_docs or ai_enabled):
            add('curso', 'atualizar ou criar treinamento alinhado ao documento revisado')

    elif trigger_kind == 'indicador':
        if has_spreadsheets:
            add('perfil_dados', 'auditar qualidade, colunas e unidades das planilhas (gatilho principal)')
            add('bi_auto', 'calcular séries mensais, variação MoM e painel de indicadores (BI)')
            if wants_spc:
                add('spc_msa', 'executar análise estatística de processo (SPC/MSA)')
        else:
            indispensable_questions.append({
                'key': 'spreadsheet_input',
                'label': 'Anexe ao menos uma planilha (.xlsx ou .csv) com as medições do indicador',
                'reason': 'Sem dados tabulares anexados não é possível calcular séries reais de indicadores.',
                'field_type': 'file',
            })
        if wants_nc or has_spreadsheets:
            add('nc_5w2h', 'converter desvios de meta dos indicadores em plano de ação 5W2H')
        if wants_form and has_context:
            add('formulario', 'criar formulário padronizado para coleta recorrente do indicador')
        if wants_audit:
            add('diagnostico', 'consolidar evidências para auditoria de desempenho')
            add('auditoria', 'verificar aderência dos controles de processo')
        if wants_course and (has_docs or ai_enabled):
            add('curso', 'gerar capacitação focada na correção dos desvios de desempenho')

    elif trigger_kind == 'alteracao_normativa':
        add('nrs', 'investigar enquadramento, vigência e impactos da alteração normativa (gatilho principal)')
        if wants_gro or wants_sst:
            add('gro_pgr', 'atualizar inventário de riscos GRO/PGR diante da nova exigência')
        if wants_insp_sst or wants_audit:
            add('inspecao_sst', 'preparar roteiro de inspeção de campo atualizado')
        if wants_incidente:
            add('incidente_sst', 'estruturar investigação de incidente ocupacional')
        if wants_nc or wants_gro:
            add('nc_5w2h', 'elaborar plano de adequação 5W2H com prazos e responsáveis')
        if wants_proc and has_docs:
            add('procedimento', 'adequar procedimento operacional às novas diretrizes')
        if wants_form and has_context:
            add('formulario', 'gerar checklist/formulário de evidência normativa')
        if wants_course and (has_docs or ai_enabled):
            add('curso', 'preparar capacitação/reciclagem obrigatória decorrente da norma')

    elif trigger_kind == 'treinamento':
        if has_docs and wants_doc_query:
            add('consulta_documental', 'recuperar e validar trechos autorizados no acervo antes da autoria')
        if has_docs or ai_enabled:
            add('curso', 'desenvolver programa de capacitação completo (gatilho principal)')
        else:
            indispensable_questions.append({
                'key': 'course_sources',
                'label': 'Anexe ao menos um documento técnico/norma autorizada para basear o treinamento',
                'reason': 'No modo sem IA generativa o Portal compõe cursos exclusivamente a partir de fontes autorizadas.',
                'field_type': 'file',
            })
        if wants_form and has_context:
            add('formulario', 'gerar formulário de avaliação de reação/aplicação pós-treinamento')
        if wants_sst:
            add('nrs', 'vincular capacitação às exigências de SST/NRs aplicáveis')
        if wants_nc:
            add('nc_5w2h', 'registrar ações de acompanhamento pós-treinamento')

    # Preserve explicit secondary requests independently of the lead trigger.
    # Previously "auditoria + indicadores + NRs + curso" silently omitted BI
    # because the audit branch handled other domains but not tabular analysis.
    if wants_data and has_spreadsheets and 'bi_auto' not in steps:
        add('perfil_dados', 'verificar estrutura dos indicadores solicitados em pedido multidomínio')
        add('bi_auto', 'calcular indicadores a partir da planilha efetivamente anexada')
        if wants_spc:
            add('spc_msa', 'análise estatística solicitada após perfilamento dos dados')
    elif wants_data and not has_spreadsheets and re.search(
        r'\b(?:calcul\w*|planilh\w*|indicador\w*|taxa\w*|serie\w*)\b', norm
    ):
        if not any(q['key'] == 'spreadsheet_input' for q in indispensable_questions):
            indispensable_questions.append({
                'key': 'spreadsheet_input',
                'label': 'Anexe planilha XLSX ou CSV do indicador antes de calcular',
                'reason': 'Cálculo e conclusão quantitativa requerem dados reais de origem.',
                'field_type': 'file',
            })
    if wants_course and not (has_docs or ai_enabled):
        if not any(q['key'] == 'course_sources' for q in indispensable_questions):
            indispensable_questions.append({
                'key': 'course_sources',
                'label': 'Anexe referências autorizadas para o curso solicitado',
                'reason': 'Sem fonte autorizada, o curso não deve ser inventado.',
                'field_type': 'file',
            })
    elif wants_course and 'curso' not in steps:
        add('curso', 'preservar solicitação explícita de material pedagógico')
    if wants_form and has_context and 'formulario' not in steps:
        add('formulario', 'preservar formulário solicitado em fluxo multidomínio')
    if wants_sst and 'nrs' not in steps:
        add('nrs', 'investigar NRs mencionadas, sem inferir aplicabilidade por CNAE')
    if wants_sst and wants_insp_sst:
        add('inspecao_sst', 'preparar verificações de campo solicitadas com revisão profissional')
    if wants_proc and has_docs and 'procedimento' not in steps:
        add('procedimento', 'estruturar procedimento editável com base no acervo')
    if wants_audit and 'auditoria' not in steps:
        add('diagnostico', 'identificar evidências e lacunas antes de auditar')
        add('auditoria', 'preservar pedido explícito de auditoria multidomínio')

    # Supplementary explicit requests across domains
    if wants_sipoc and 'sipoc_bpmn' not in steps and has_context:
        add('sipoc_bpmn', 'mapear processos SIPOC / BPMN solicitados')
    if wants_fmea and 'riscos_fmea' not in steps and has_context:
        add('riscos_fmea', 'gerar matriz de riscos FMEA solicitada')
    if wants_implementation:
        add('diagnostico', 'registrar o estado atual e as lacunas antes de propor a implantação')
        add('implantacao_sgi', 'estruturar plano e cronograma de implantação para revisão')

    if not steps:
        add('diagnostico', 'diagnóstico inicial do acervo disponível')

    # Always close multi-domain cooperative runs with executive synthesis
    if len(steps) >= 2:
        add('sintese_executiva', 'consolidar achados, vínculos entre domínios e revisão unificada')

    # Determine lead objective for Service.create_job compatibility
    objective_map = {
        'auditoria': 'qualidade',
        'documento': 'dados',
        'indicador': 'dados',
        'alteracao_normativa': 'seguranca',
        'treinamento': 'treinamento',
    }
    agents_ordered: list[str] = []
    for st in steps:
        ag = (TOOL_METADATA.get(st) or {}).get('agent', 'coordenador')
        if ag not in agents_ordered:
            agents_ordered.append(ag)

    reused_evidence = {
        'documents_reused': [
            {'id': d.id, 'title': getattr(d, 'title', ''), 'filename': getattr(d, 'filename', ''), 'edition': getattr(d, 'edition', '')}
            for d in doc_list
        ],
        'memory_nodes_reused': [
            {'id': m.get('id'), 'kind': m.get('kind'), 'title': m.get('title')}
            for m in mem[:12]
        ],
    }

    return {
        'trigger': trigger_kind,
        'lead_objective': objective_map.get(trigger_kind, 'qualidade'),
        'deliverables': steps,
        'agents_sequence': agents_ordered,
        'agents_labels': [DOMAIN_LABELS.get(a, a) for a in agents_ordered],
        'multi_domain': len([a for a in agents_ordered if a != 'coordenador']) >= 2,
        'rationale': rationale,
        'indispensable_questions': indispensable_questions,
        'reused_evidence': reused_evidence,
    }


def build_cross_domain_links(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract explicit cross-domain relationships between outputs of the 4 agents."""
    by_tool = {r.get('tool'): r for r in (results or []) if isinstance(r, dict) and r.get('tool')}
    links: list[dict[str, Any]] = []

    def add_link(src_tool: str, dst_tool: str, relation: str, summary: str) -> None:
        source = by_tool.get(src_tool)
        target = by_tool.get(dst_tool)
        if (source and target and src_tool in (target.get('context_used') or ())
                and all(result.get('execution_state', 'fulfilled') == 'fulfilled'
                        and result.get('review_state') not in ('pendente de insumo', 'requer_correcao')
                        for result in (source, target))):
            src_ag = (TOOL_METADATA.get(src_tool) or {}).get('agent', 'coordenador')
            dst_ag = (TOOL_METADATA.get(dst_tool) or {}).get('agent', 'coordenador')
            links.append({
                'from_tool': src_tool,
                'from_domain': DOMAIN_LABELS.get(src_ag, src_ag),
                'to_tool': dst_tool,
                'to_domain': DOMAIN_LABELS.get(dst_ag, dst_ag),
                'relation': relation,
                'summary': summary,
            })

    # Data (03) -> Quality (01) / Training (04)
    add_link('bi_auto', 'nc_5w2h', 'feeds_actions', 'Séries/desvios de indicadores (Agente 03) alimentam ações corretivas 5W2H (Agente 01).')
    add_link('indicadores', 'nc_5w2h', 'feeds_actions', 'Indicador calculado (Agente 03) fundamenta plano de ação 5W2H (Agente 01).')
    add_link('bi_auto', 'formulario', 'feeds_form', 'Estrutura dos indicadores (Agente 03) orienta formulário de coleta contínua.')
    add_link('consulta_documental', 'curso', 'feeds_training', 'Trechos verificados no acervo (Agente 03) fundamentam o programa de capacitação (Agente 04).')
    add_link('consulta_documental', 'procedimento', 'feeds_procedure', 'Análise documental (Agente 03) alimenta estruturação de procedimento (Agente 01).')

    # Quality (01) -> SST (02) / Data (03) / Training (04)
    add_link('auditoria', 'nc_5w2h', 'feeds_actions', 'Achados de auditoria (Agente 01) geram ações corretivas 5W2H.')
    add_link('auditoria', 'capa_8d', 'feeds_root_cause', 'Não conformidades de auditoria alimentam investigação 8D / Ishikawa.')
    add_link('nc_5w2h', 'curso', 'feeds_training', 'Ações corretivas e lacunas (Agente 01) direcionam capacitação preventiva (Agente 04).')
    add_link('nc_5w2h', 'formulario', 'feeds_verification', 'Plano 5W2H (Agente 01) gera formulário de verificação de eficácia (Agente 03).')
    add_link('procedimento', 'curso', 'feeds_training', 'Procedimento operacional (Agente 01) convertido em unidades didáticas (Agente 04).')
    add_link('procedimento', 'formulario', 'feeds_record', 'Registros exigidos no procedimento (Agente 01) originam formulário preenchível (Agente 03).')

    # SST (02) -> Quality (01) / Data (03) / Training (04)
    add_link('nrs', 'gro_pgr', 'feeds_risk_inventory', 'Enquadramento normativo de NRs alimenta inventário de riscos GRO/PGR (Agente 02).')
    add_link('nrs', 'nc_5w2h', 'feeds_adequacy', 'Lacunas normativas de SST (Agente 02) geram plano de adequação 5W2H (Agente 01).')
    add_link('gro_pgr', 'nc_5w2h', 'feeds_controls', 'Perigos e controles do GRO/PGR (Agente 02) alimentam ações corretivas 5W2H (Agente 01).')
    add_link('nrs', 'curso', 'feeds_training', 'Exigências normativas SST (Agente 02) alimentam capacitação obrigatória (Agente 04).')
    add_link('gro_pgr', 'curso', 'feeds_training', 'Hipóteses de perigos e lacunas do GRO/PGR (Agente 02) orientam necessidades de capacitação a confirmar no estabelecimento (Agente 04).')
    add_link('nrs', 'procedimento', 'feeds_procedure', 'Requisitos de NRs (Agente 02) orientam atualização de procedimento operacional (Agente 01).')
    add_link('inspecao_sst', 'formulario', 'feeds_inspection', 'Roteiro de inspeção SST (Agente 02) alimenta formulário de campo (Agente 03).')

    # Training (04) -> Data/Forms (03)
    add_link('curso', 'formulario', 'feeds_evaluation', 'Programa de capacitação (Agente 04) gera formulário de aplicação/avaliação pós-curso (Agente 03).')

    # All domains -> Executive Synthesis
    if 'sintese_executiva' in by_tool:
        for tool_k in by_tool:
            if tool_k != 'sintese_executiva':
                add_link(tool_k, 'sintese_executiva', 'consolidated_in', f'Resultado de {tool_k} consolidado na síntese executiva.')

    return links


def persist_cross_domain_links(db, cid: int, scope_id: int | None, job: ConsultationJob) -> list[dict[str, Any]]:
    """Persist cross-domain relationships into EnterpriseMemory as KnowledgeNodes/Edges."""
    links = build_cross_domain_links(list(job.results or []))
    if not links:
        return []
    art_by_tool = {
        r.get('tool'): db.get(KnowledgeNode, r['artifact_id'])
        for r in (job.results or [])
        if r.get('tool') and r.get('artifact_id')
    }
    coop_node = put(
        db,
        cid,
        scope_id,
        f'cooperation_job:{job.id}',
        'contexto',
        f'Cooperação multidomínio — Trabalho #{job.id}',
        {'job_id': job.id, 'links_count': len(links), 'links': links[:30]},
        {'origin': 'interna', 'actor': 'coordenador'},
        'verificado',
    )
    for lk in links:
        dst_n = art_by_tool.get(lk['to_tool'])
        if dst_n and dst_n.id != coop_node.id:
            try:
                connect(db, coop_node, dst_n, 'uses')
            except ValueError:
                pass
    return links


def build_consolidated_review(db, company: Any, job: ConsultationJob) -> dict[str, Any]:
    """Build a unified, single-screen review summary across all 4 domains of a job."""
    results = list(job.results or [])
    by_domain: dict[str, list[dict[str, Any]]] = {}
    pending_incorporations: list[dict[str, Any]] = []
    warnings: list[str] = []
    missing_questions: list[dict[str, Any]] = []

    incorporable_tools = {'curso', 'formulario', 'nc_5w2h', 'capa_8d', 'gro_pgr', 'incidente_sst'}

    for idx, r in enumerate(results):
        tool = r.get('tool', 'geral')
        ag = (TOOL_METADATA.get(tool) or {}).get('agent', 'coordenador')
        dom_label = DOMAIN_LABELS.get(ag, ag)
        entry = {
            'index': idx,
            'tool': tool,
            'label': r.get('label') or TOOLS.get(tool, tool),
            'review_state': r.get('review_state', 'aguardando revisão'),
            'execution_state': r.get('execution_state', 'fulfilled'),
            'materialized_id': r.get('materialized_id'),
            'warnings_count': len(r.get('quality_warnings') or []),
        }
        by_domain.setdefault(dom_label, []).append(entry)

        if tool in incorporable_tools and r.get('review_state') == 'aguardando revisão' and not r.get('quality_warnings'):
            pending_incorporations.append({
                'index': idx,
                'tool': tool,
                'label': entry['label'],
                'domain': dom_label,
            })

        for w in (r.get('quality_warnings') or []):
            if w and w not in warnings:
                warnings.append(str(w))
        for q in (r.get('missing_questions') or []):
            if isinstance(q, dict) and q not in missing_questions:
                missing_questions.append(q)

    links = build_cross_domain_links(results)
    coop_plan = (
        (job.options or {}).get('cooperative_plan')
        or (((job.options or {}).get('goal_spec') or {}).get('context') or {}).get('cooperative_plan')
        or {}
    )
    excluded = coop_plan.get('unselected_document_count', 0)
    if excluded:
        warnings.append(
            f'{excluded} documento(s) vigente(s) ficaram fora da seleção automática. '
            'Revise as fontes utilizadas ou inicie um novo trabalho com anexos selecionados.'
        )
    completed = job.cursor
    total = len(job.steps or [])

    diagnosis = {
        'healthy': job.status == 'aguardando revisão' and not job.last_error and not warnings,
        'status': job.status,
        'completed_steps': completed,
        'total_steps': total,
        'last_error': job.last_error or '',
        'has_course_checkpoint': bool((job.options or {}).get('course_checkpoints')),
        'recoverable': job.status in ('pausado', 'em andamento') and completed < total,
        'recommended_recovery': (
            'Retomar trabalho a partir da etapa pendente (etapas concluídas e checkpoints preservados).'
            if job.status in ('pausado', 'em andamento') and completed < total
            else 'Nenhuma recuperação pendente.'
        ),
    }

    return {
        'job_id': job.id,
        'company_id': company.id,
        'company_name': company.name,
        'request': job.request_text,
        'status': job.status,
        'trigger': coop_plan.get('trigger', 'manual'),
        'steps_executed': [r.get('tool') for r in results],
        'steps_planned': list(job.steps or []),
        'domains_count': len(by_domain),
        'deliverables_by_domain': by_domain,
        'cross_domain_links': links,
        'pending_incorporations': pending_incorporations,
        'quality_warnings': warnings,
        'missing_questions': missing_questions,
        'operational_diagnosis': diagnosis,
        'generated_at': datetime.now(timezone.utc).isoformat(),
    }


def measure_automation_metrics(
    plan: dict[str, Any],
    review_summary: dict[str, Any],
    *,
    elapsed_seconds: float,
    human_clicks: int = 2,
    human_interventions: int = 1,
    questions_asked: int | None = None,
    rework_events: int = 0,
) -> dict[str, Any]:
    """Compare real automated execution telemetry against transparent manual consulting baseline."""
    steps = list(review_summary.get('steps_executed') or plan.get('deliverables') or [])
    breakdown: list[dict[str, Any]] = []
    manual_minutes = 0.0
    manual_clicks = 0

    for tool in steps:
        m_min, m_clk = MANUAL_BASELINE_MINUTES.get(tool, (30.0, 12))
        manual_minutes += m_min
        manual_clicks += m_clk
        breakdown.append({
            'tool': tool,
            'manual_minutes_est': m_min,
            'manual_clicks_est': m_clk,
        })

    # Add manual overhead for cross-domain cross-checking and folder organization
    if len(steps) >= 2:
        manual_minutes += 20.0
        manual_clicks += 14

    q_asked = len(plan.get('indispensable_questions') or []) if questions_asked is None else int(questions_asked)
    # Human operation time = submitting request (~0.5 min) + answering any indispensable questions (0.5 min each) + consolidated review (~3 min)
    human_op_minutes = round(0.5 + 0.5 * q_asked + 3.0 * max(1, human_interventions), 2)
    saved_minutes = max(0.0, round(manual_minutes - human_op_minutes, 2))
    saved_pct = round((100.0 * saved_minutes / manual_minutes), 1) if manual_minutes > 0 else 0.0

    return {
        'steps_executed_count': len(steps),
        'domains_cooperating': review_summary.get('domains_count', 0),
        'cross_domain_links_count': len(review_summary.get('cross_domain_links') or []),
        'total_runtime_seconds': round(max(0.01, float(elapsed_seconds)), 2),
        'human_operation_minutes': human_op_minutes,
        'human_clicks': int(human_clicks),
        'human_interventions': int(human_interventions),
        'questions_asked': q_asked,
        'rework_events': int(rework_events),
        'manual_equivalent_minutes': round(manual_minutes, 2),
        'manual_equivalent_clicks': int(manual_clicks),
        'time_saved_minutes': saved_minutes,
        'time_saved_pct': saved_pct,
        'breakdown_by_deliverable': breakdown,
    }
