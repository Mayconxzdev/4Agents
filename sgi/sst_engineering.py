"""Specialized EHS / SST Engineering capabilities for Agent 02.

Implements deterministic, traceable, professional-grade tools for:
- GRO/PGR Preliminary Risk Inventory, Hierarchy of Controls, Adequacy Plan & Training Matrix (`gro_pgr`)
- Contextualized EHS Field Inspection Checklists (`inspecao_sst`)
- Occupational Incident / Near-Miss Investigation with Root Cause Tree & Controls (`incidente_sst`)

All outputs preserve the legal responsibility of licensed professionals
(Engenheiro de Segurança do Trabalho / Médico do Trabalho / Técnico).
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from .document_extractor import extract_corpus
from .nr_rule_packs import evaluate_establishment_nrs, load_rule_packs

_HAZARD_GROUP_MAP = {
    'NR-09': ('Físico / Químico / Biológico', 3, 4),
    'NR-10': ('Acidente / Elétrico', 3, 5),
    'NR-11': ('Acidente / Movimentação de Cargas', 3, 4),
    'NR-12': ('Acidente / Mecânico (Máquinas)', 3, 5),
    'NR-13': ('Acidente / Pressurizados', 2, 5),
    'NR-14': ('Físico / Térmico', 3, 4),
    'NR-15': ('Físico / Químico / Biológico (Insalubridade)', 3, 4),
    'NR-16': ('Acidente / Periculosidade', 3, 5),
    'NR-17': ('Ergonômico', 3, 3),
    'NR-18': ('Acidente / Construção Civil', 3, 5),
    'NR-19': ('Acidente / Explosivos', 2, 5),
    'NR-20': ('Acidente / Químico (Inflamáveis)', 3, 5),
    'NR-21': ('Físico / Intempéries (Céu Aberto)', 3, 3),
    'NR-22': ('Acidente / Físico (Mineração)', 3, 5),
    'NR-23': ('Acidente / Incêndio e Emergência', 2, 5),
    'NR-25': ('Químico / Ambiental (Resíduos)', 2, 3),
    'NR-26': ('Químico / Sinalização GHS', 3, 3),
    'NR-29': ('Acidente / Portuário', 3, 5),
    'NR-30': ('Acidente / Aquaviário', 2, 4),
    'NR-31': ('Químico / Acidente (Rural)', 3, 4),
    'NR-32': ('Biológico / Químico (Saúde)', 3, 4),
    'NR-33': ('Acidente / Atmosfera Perigosa (Espaço Confinado)', 2, 5),
    'NR-34': ('Acidente / Naval', 3, 5),
    'NR-35': ('Acidente / Queda em Altura', 3, 5),
    'NR-36': ('Ergonômico / Físico (Frigorífico)', 3, 4),
    'NR-37': ('Acidente / Offshore', 2, 5),
    'NR-38': ('Acidente / Biológico (Limpeza Urbana)', 3, 4),
}


def _risk_level(prob: int, sev: int) -> str:
    score = prob * sev
    if score >= 15:
        return 'Crítico'
    if score >= 10:
        return 'Alto'
    if score >= 6:
        return 'Moderado'
    return 'Baixo'


def _controls_for_nr(nr_code: str, matched_signals: dict[str, list[str]]) -> dict[str, str]:
    equip = ', '.join((matched_signals.get('equipment') or [])[:3]) or 'equipamentos da atividade'
    exp = ', '.join((matched_signals.get('exposures') or [])[:3]) or 'exposições identificadas'
    return {
        'eliminacao_substituicao': f'Avaliar eliminação da exposição ({exp}) ou substituição de insumos/processos perigosos quando tecnicamente viável.',
        'engenharia': f'Implementar proteções coletivas, enclausuramento, ventilação/exaustão, aterramento ou intertravamento em {equip}.',
        'administrativo': f'Aplicar procedimentos operacionais, permissões de trabalho (APR/PT), sinalização, bloqueio (LOTO) e capacitação conforme {nr_code}.',
        'epi': f'Fornecer EPIs com CA vigente compatíveis com {nr_code} e manter registro assinado de entrega e conservação (NR-06).',
    }


def build_gro_pgr(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    scope_info: dict[str, Any] | None = None,
    facts: dict[str, str] | None = None,
    guided_answers: dict[str, Any] | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Build preliminary GRO/PGR Risk Inventory, Hierarchy of Controls, Adequacy Plan and Training Matrix."""
    upstream = (job_ctx or {}).get('upstream_data') or {}
    nr_data = upstream.get('nrs') if isinstance(upstream.get('nrs'), dict) else None
    if not nr_data or not nr_data.get('rows') or 'enquadramento' not in nr_data:
        doc_inputs = [{'id': s.get('id'), 'title': s.get('title', ''), 'text': s.get('text', '')} for s in sources]
        for d in docs:
            if getattr(d, 'extracted_text', ''):
                doc_inputs.append({'id': None, 'title': d.title, 'text': d.extracted_text})
        nr_data = evaluate_establishment_nrs(
            company, doc_inputs, facts=facts, scope_info=scope_info, data_dir=data_dir or folder,
        )

    enq = nr_data.get('enquadramento') or {}
    inventory: list[dict[str, Any]] = []
    for row in (nr_data.get('rows') or []):
        code = row['code']
        if not row.get('candidate') or code not in _HAZARD_GROUP_MAP:
            continue
        # Only include in risk inventory if there is a real signal, confirmed activity, CNAE trigger, or contradiction
        sigs = row.get('signals_matched') or {}
        has_context = bool(
            row.get('declared') == 'sim'
            or row.get('epistemic_state') in ('condição confirmada', 'contradição detectada', 'requisito pertinente')
            or any(sigs.values())
            or row.get('cnae_triggers')
        )
        if not has_context:
            continue
        hgroup, prob, sev = _HAZARD_GROUP_MAP[code]
        if row.get('epistemic_state') == 'contradição detectada':
            prob = min(5, prob + 1)
        level = _risk_level(prob, sev)
        sources_list = list(row.get('candidate_source_ids') or [])
        hazards_text = ', '.join(
            list(dict.fromkeys(
                (sigs.get('exposures') or [])
                + (sigs.get('equipment') or [])
                + (sigs.get('activities') or [])
                + (sigs.get('installations') or [])
            ))[:6]
        ) or row.get('title', '')

        inventory.append({
            'risk_id': f'GRO-{len(inventory) + 1:02d}',
            'nr_code': code,
            'nr_title': row.get('title', ''),
            'epistemic_state': row.get('epistemic_state', row.get('state', '')),
            'hazard_group': hgroup,
            'hazard_and_source': hazards_text,
            'establishment': enq.get('establishment', getattr(company, 'name', '')),
            'probability': prob,
            'severity': sev,
            'risk_score': prob * sev,
            'risk_level': level,
            'controls_hierarchy': _controls_for_nr(code, sigs),
            'missing_documents': [m['document'] for m in (row.get('missing_documents') or [])],
            'source_ids': sources_list,
            'calibration_status': 'preliminar — validar em campo por profissional habilitado (NR-01)',
        })

    inventory.sort(key=lambda x: (-x['risk_score'], x['nr_code']))
    summary = {
        'total_risks': len(inventory),
        'critico': sum(1 for r in inventory if r['risk_level'] == 'Crítico'),
        'alto': sum(1 for r in inventory if r['risk_level'] == 'Alto'),
        'moderado': sum(1 for r in inventory if r['risk_level'] == 'Moderado'),
        'baixo': sum(1 for r in inventory if r['risk_level'] == 'Baixo'),
    }
    data = {
        'company': getattr(company, 'name', ''),
        'establishment': enq.get('establishment', getattr(company, 'name', '')),
        'enquadramento': enq,
        'summary': summary,
        'risk_inventory': inventory,
        'training_needs': list(nr_data.get('training_needs') or []),
        'preliminary_adequacy_plan': list(nr_data.get('preliminary_adequacy_plan') or []),
        'revoked_alerts': list(nr_data.get('revoked_alerts') or []),
        'uncertainties': [
            'Inventário preliminar de apoio ao GRO/PGR (NR-01); probabilidades, severidades e medidas de controle exigem levantamento de campo e assinatura de profissional legalmente habilitado.',
            'Ausência de evidência documental não comprova descumprimento legal; confirmar condições reais por estabelecimento.',
        ],
    }
    return {
        'data': data,
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'quality_gate': {'method': 'GRO/PGR declarativo determinístico (NR-01)', 'attempts': 1, 'retried': False},
    }


def build_inspecao_sst(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    scope_info: dict[str, Any] | None = None,
    facts: dict[str, str] | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Build contextualized EHS field inspection script and checklist based on active NRs and establishment conditions."""
    upstream = (job_ctx or {}).get('upstream_data') or {}
    nr_data = upstream.get('nrs') if isinstance(upstream.get('nrs'), dict) else None
    if not nr_data or not nr_data.get('rows') or 'enquadramento' not in nr_data:
        doc_inputs = [{'id': s.get('id'), 'title': s.get('title', ''), 'text': s.get('text', '')} for s in sources]
        for d in docs:
            if getattr(d, 'extracted_text', ''):
                doc_inputs.append({'id': None, 'title': d.title, 'text': d.extracted_text})
        nr_data = evaluate_establishment_nrs(
            company, doc_inputs, facts=facts, scope_info=scope_info, data_dir=data_dir or folder,
        )

    pack = load_rule_packs(data_dir=data_dir or folder)
    rules_by_code = {r['code'].upper(): r for r in pack['rules']}
    items: list[dict[str, Any]] = []

    for row in (nr_data.get('rows') or []):
        if not row.get('candidate'):
            continue
        code = row['code']
        rule_items = row.get('inspection_items') or rules_by_code.get(code, {}).get('inspection_items') or []
        for q in rule_items:
            items.append({
                'item_id': f'INSP-{len(items) + 1:02d}',
                'nr_code': code,
                'nr_title': row.get('title', ''),
                'epistemic_state': row.get('epistemic_state', row.get('state', '')),
                'question': q,
                'verification_method': 'Inspeção em campo + entrevista + conferência documental',
                'result': 'não verificado',
                'evidence_required': '; '.join((row.get('documents_to_investigate') or [])[:2]),
                'reviewer': '',
            })
        if row.get('epistemic_state') == 'contradição detectada':
            items.append({
                'item_id': f'INSP-{len(items) + 1:02d}',
                'nr_code': code,
                'nr_title': row.get('title', ''),
                'epistemic_state': 'contradição detectada',
                'question': f'ESCLARECER CONTRADIÇÃO ({code}): declarada como "não", mas há indícios em {", ".join((row.get("text_clues") or row.get("cnae_triggers") or [])[:4])}. Confirmar existência real em campo.',
                'verification_method': 'Verificação presencial obrigatória por profissional habilitado',
                'result': 'não verificado',
                'evidence_required': 'Registro fotográfico / ata de verificação de escopo',
                'reviewer': '',
            })

    for ra in (nr_data.get('revoked_alerts') or []):
        items.append({
            'item_id': f'INSP-{len(items) + 1:02d}',
            'nr_code': ra['code'],
            'nr_title': 'Atualização normativa / revogação',
            'epistemic_state': 'revogada',
            'question': f'Atualizar documento "{ra["document_title"]}" que cita referência revogada/substituída ({ra["code"]}).',
            'verification_method': 'Revisão documental',
            'result': 'não verificado',
            'evidence_required': ra.get('guidance', ''),
            'reviewer': '',
        })

    data = {
        'company': getattr(company, 'name', ''),
        'establishment': (nr_data.get('enquadramento') or {}).get('establishment', getattr(company, 'name', '')),
        'total_items': len(items),
        'checklist': items,
        'uncertainties': [
            'Roteiro de inspeção SST em estado "não verificado"; nenhum item é marcado como atendido sem vistoria presencial e evidência objetiva.',
        ],
    }
    return {
        'data': data,
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'quality_gate': {'method': 'Checklist contextualizado SST determinístico', 'attempts': 1, 'retried': False},
    }


def build_incidente_sst(
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    prompt: str = '',
    job_ctx: dict[str, Any] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured occupational incident/accident investigation (Root Cause Tree, 5 Whys, Controls)."""
    corpus = extract_corpus(docs, folder, sources)
    guided = guided_answers or {}
    incident_re = re.compile(
        r'\b(acidente|incidente|quase acidente|near miss|lesao|queda|choque eletrico|queimadura|corte|'
        r'esmagamento|intoxicacao|afastamento|cat|ocorrencia|principio de incendio|vazamento)\b',
        re.I,
    )

    events: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sec in corpus['sections']:
        body_text = ' '.join(
            list(sec.get('paragraphs') or [])
            + list(sec.get('bullets') or [])
            + ([sec['body']] if sec.get('body') else [])
        ).strip()
        heading = str(sec.get('heading') or 'Ocorrência SST')
        block = f'{heading} {body_text}'
        if incident_re.search(block):
            key = heading.strip().casefold()
            if key not in seen and len(events) < 6:
                seen.add(key)
                events.append({
                    'title': heading[:160],
                    'description': (body_text or heading)[:600],
                    'source_ids': [sec['source_id']] if sec.get('source_id') else [],
                })

    if not events and guided.get('incident_description'):
        events.append({
            'title': str(guided.get('incident_title') or 'Incidente de SST informado pelo consultor')[:160],
            'description': str(guided['incident_description'])[:800],
            'source_ids': [],
        })

    if not events and incident_re.search(prompt or ''):
        events.append({
            'title': 'Ocorrência de SST descrita na solicitação (confirmar registros em campo)',
            'description': (prompt or '')[:600],
            'source_ids': [s['id'] for s in sources[:3] if isinstance(s.get('id'), int)],
        })

    if not events:
        raise ValueError(
            'incidente_sst: nenhum registro de acidente, incidente ou quase acidente foi encontrado nos documentos anexados. '
            'Anexe o relato da ocorrência ou informe os dados na solicitação/lacunas guiadas; nenhum incidente é inventado.'
        )

    investigations: list[dict[str, Any]] = []
    for idx, ev in enumerate(events, 1):
        investigations.append({
            'incident_id': f'INC-{idx:02d}',
            'title': ev['title'],
            'description': ev['description'],
            'source_ids': ev['source_ids'],
            'immediate_containment': 'Isolar área/equipamento envolvido, prestar assistência imediata e preservar evidências do local.',
            'immediate_factors': [
                'Condição insegura ou falha de barreira física/proteção coletiva (confirmar em vistoria).',
                'Ato ou desvio operacional sob pressão de tempo ou ausência de procedimento claro (confirmar em entrevistas).',
            ],
            'systemic_factors': [
                'Revisar identificação do perigo no GRO/PGR (NR-01) e eficácia da hierarquia de controles.',
                'Verificar capacitação vigente, permissão de trabalho (APR/PT) e manutenção preventiva aplicáveis.',
            ],
            'five_whys': [
                {'level': 1, 'question': f'O que desencadeou "{ev["title"]}"?', 'answer': ev['description'][:260]},
                {'level': 2, 'question': 'Qual barreira de engenharia ou proteção coletiva falhou ou estava ausente?', 'answer': 'Pendente de confirmação em vistoria técnica no local.'},
                {'level': 3, 'question': 'Por que o controle administrativo/procedimento não preveniu a exposição?', 'answer': 'Confirmar aderência ao procedimento, APR/PT e supervisão.'},
                {'level': 4, 'question': 'O perigo estava previsto no inventário de riscos do PGR?', 'answer': 'Conferir inventário GRO/PGR (NR-01) e histórico de inspeções.'},
                {'level': 5, 'question': 'Qual mudança sistêmica elimina ou reduz o risco na fonte?', 'answer': 'Definir ação corretiva na hierarquia de controles com verificação de eficácia.'},
            ],
            'corrective_controls': [
                'Revisar inventário de riscos do PGR (NR-01) e atualizar controles de engenharia/coletivos.',
                'Registrar ações corretivas com responsável, prazo e verificação formal de eficácia (CIPA/SESMT).',
            ],
            'legal_governance_note': (
                'Avaliar obrigatoriedade de emissão de CAT (Comunicação de Acidente de Trabalho) e evento eSocial S-2210 '
                'junto ao SESMT/RH/Médico do Trabalho. O Portal SGI não transmite CAT nem substitui investigação legal.'
            ),
            'efficacy_status': 'pendente',
        })

    return {
        'data': {
            'company': getattr(company, 'name', ''),
            'investigations': investigations,
            'uncertainties': [
                'Investigação preliminar baseada nos relatos disponíveis; entrevistas com envolvidos/testemunhas e vistoria técnica pela CIPA/SESMT são obrigatórias.',
            ],
        },
        'review_state': 'aguardando revisão',
        'quality_warnings': [],
        'quality_gate': {'method': 'Investigação de Incidentes SST determinística', 'attempts': 1, 'retried': False},
    }
