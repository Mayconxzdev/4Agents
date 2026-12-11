"""Pedagogical intelligence, LearningGraph, company/audience branding,
depth & coverage evaluation, and cross-material consistency auditing for Agent 04.
"""
from __future__ import annotations

import re
from typing import Any

from .evidence import normalize


# ---------------------------------------------------------------------------
# Visual & Pedagogical Branding per Sector / Audience
# ---------------------------------------------------------------------------

_BRAND_PROFILES: dict[str, dict[str, Any]] = {
    'industrial_seguranca': {
        'id': 'industrial_seguranca',
        'label': 'Industrial & Segurança Operacional',
        'primary_hex': '12355B',
        'primary_dark_hex': '0B2239',
        'accent_hex': 'D97706',
        'bg_light_hex': 'F5F7FA',
        'callout_hex': 'EBF3FB',
        'text_hex': '1E293B',
        'muted_hex': '475569',
        'didactic_tone': 'Objetivo, operacional e orientado a prevenção de falhas e riscos críticos.',
    },
    'saude_laboratorio': {
        'id': 'saude_laboratorio',
        'label': 'Saúde, Alimentos & Laboratório',
        'primary_hex': '0F5E59',
        'primary_dark_hex': '083D3A',
        'accent_hex': '0284C7',
        'bg_light_hex': 'F2F9F8',
        'callout_hex': 'E3F4F2',
        'text_hex': '132A2E',
        'muted_hex': '4B6368',
        'didactic_tone': 'Rigoroso em rastreabilidade, higiene, biossegurança e integridade de registros.',
    },
    'logistica_operacional': {
        'id': 'logistica_operacional',
        'label': 'Logística, Movimentação & Operações',
        'primary_hex': '1E3A5F',
        'primary_dark_hex': '10233B',
        'accent_hex': 'EA580C',
        'bg_light_hex': 'F6F8FB',
        'callout_hex': 'EAF0F7',
        'text_hex': '1F2937',
        'muted_hex': '4B5563',
        'didactic_tone': 'Prático, sequencial e focado em rotinas de campo, sinalização e checagens.',
    },
    'agro_campo': {
        'id': 'agro_campo',
        'label': 'Agronegócio & Operações de Campo',
        'primary_hex': '1F5132',
        'primary_dark_hex': '13331F',
        'accent_hex': 'B45309',
        'bg_light_hex': 'F4F8F4',
        'callout_hex': 'E6F2E8',
        'text_hex': '1C2B1E',
        'muted_hex': '4B5E4E',
        'didactic_tone': 'Claro, acessível para equipes de campo e baseado em controles visuais e práticos.',
    },
    'corporativo_qualidade': {
        'id': 'corporativo_qualidade',
        'label': 'Gestão Corporativa, Qualidade & SGI',
        'primary_hex': '0F4C5C',
        'primary_dark_hex': '0A313D',
        'accent_hex': '1B7F79',
        'bg_light_hex': 'F4F7F9',
        'callout_hex': 'E8F3F5',
        'text_hex': '1F2933',
        'muted_hex': '52606D',
        'didactic_tone': 'Estruturado para análise crítica, processos, indicadores e auditorias.',
    },
}


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip('#')
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def resolve_course_branding(company: Any = None, audience: str = '') -> dict[str, Any]:
    """Adapt visual identity and didactic tone to the company sector and audience."""
    sector = normalize(getattr(company, 'sector', '') or '')
    desc = normalize(getattr(company, 'description', '') or '')
    aud = normalize(audience or '')
    combined = f'{sector} {desc} {aud}'

    if any(k in combined for k in ('alimento', 'saude', 'hospital', 'clinica', 'laboratorio', 'farmac', 'higiene', 'alergen', 'sanitari')):
        profile_key = 'saude_laboratorio'
    elif any(k in combined for k in ('logistica', 'transporte', 'armazem', 'empilhadeira', 'ponte rolante', 'movimentacao', 'carga', 'expedicao')):
        profile_key = 'logistica_operacional'
    elif any(k in combined for k in ('agro', 'rural', 'fazenda', 'agricol', 'lavoura', 'pecuaria', 'silvicult')):
        profile_key = 'agro_campo'
    elif any(k in combined for k in ('metalurg', 'usinagem', 'manutencao', 'eletric', 'caldeira', 'prensa', 'construcao', 'obra', 'industria', 'solda', 'nr-')):
        profile_key = 'industrial_seguranca'
    else:
        profile_key = 'corporativo_qualidade'

    prof = dict(_BRAND_PROFILES[profile_key])
    prof['primary_rgb'] = _hex_to_rgb(prof['primary_hex'])
    prof['primary_dark_rgb'] = _hex_to_rgb(prof['primary_dark_hex'])
    prof['accent_rgb'] = _hex_to_rgb(prof['accent_hex'])
    prof['bg_light_rgb'] = _hex_to_rgb(prof['bg_light_hex'])
    prof['callout_rgb'] = _hex_to_rgb(prof['callout_hex'])
    prof['text_rgb'] = _hex_to_rgb(prof['text_hex'])
    prof['muted_rgb'] = _hex_to_rgb(prof['muted_hex'])
    prof['company_name'] = str(getattr(company, 'name', '') or 'Organização')
    prof['audience_focus'] = (
        'Operacional / Chão de fábrica (linguagem direta e prática)'
        if any(k in aud for k in ('operador', 'tecnico', 'manutencao', 'campo', 'producao', 'motorista', 'equipe'))
        else 'Analítico / Supervisão e Gestão (critérios, indicadores e decisão)'
        if any(k in aud for k in ('gestor', 'supervisor', 'analista', 'auditor', 'engenheiro', 'coordenador', 'lider'))
        else 'Misto / Equipe multidisciplinar'
    )
    return prof


# ---------------------------------------------------------------------------
# Bloom Taxonomy & Module Section Parsing
# ---------------------------------------------------------------------------

_BLOOM_RULES: list[tuple[str, tuple[str, ...]]] = [
    ('Criar', ('elaborar', 'projetar', 'desenvolver', 'estruturar', 'construir', 'propor', 'formular', 'planejar')),
    ('Avaliar', ('avaliar', 'auditar', 'julgar', 'validar', 'verificar', 'conferir', 'decidir', 'aprovar')),
    ('Analisar', ('analisar', 'investigar', 'diagnosticar', 'comparar', 'diferenciar', 'correlacionar', 'mapear', 'inspecionar')),
    ('Aplicar', ('aplicar', 'executar', 'operar', 'preencher', 'implementar', 'utilizar', 'demonstrar', 'simular', 'registrar', 'tratar')),
    ('Compreender', ('compreender', 'entender', 'explicar', 'interpretar', 'descrever', 'resumir', 'classificar', 'discutir')),
    ('Lembrar', ('identificar', 'listar', 'nomear', 'citar', 'reconhecer', 'definir', 'memorizar', 'recordar')),
]


def classify_bloom_level(text: str) -> str:
    """Classify an objective, module, or question into a Portuguese Bloom taxonomy level."""
    norm = normalize(text or '')
    for level, verbs in _BLOOM_RULES:
        for verb in verbs:
            if re.search(rf'\b{verb}\w*\b', norm):
                return level
    return 'Compreender'


def _parse_module_blocks(raw_content: str) -> dict[str, Any]:
    """Local lightweight parser matching documents._parse_module_sections without circular imports."""
    clean_lines: list[str] = []
    for line in (raw_content or '').splitlines():
        if re.match(r'^\s*(?:Fontes candidatas|Trechos de refer[êe]ncia)\s*:', line, re.I):
            continue
        clean_lines.append(line)
    clean = '\n'.join(clean_lines).strip()

    minutes = None
    m_min = re.search(r'(?m)^Plano de tempo:\s*(\d+(?:[.,]\d+)?)\s*min', clean, re.I)
    if m_min:
        minutes = round(float(m_min.group(1).replace(',', '.')))
        clean = re.sub(r'^Plano de tempo:[^\n]*\n?', '', clean, flags=re.I).strip()

    markers = [
        ('objectives', r'Objetivos da unidade\s*:'),
        ('case_study', r'Estudo de caso(?:\s+hipot[ée]tico)?\s*:'),
        ('practical_exercise', r'Exerc[ií]cio pr[aá]tico\s*:'),
        ('exercise_rubric', r'Crit[eé]rios de (?:corre[çc][ãa]o|avalia[çc][ãa]o)[^\n:]*\s*:'),
        ('key_takeaways', r'S[ií]ntese da unidade\s*:'),
    ]
    hits: list[tuple[int, int, str]] = []
    for key, pat in markers:
        m = re.search(rf'(?im)^\s*{pat}', clean)
        if m:
            hits.append((m.start(), m.end(), key))
    hits.sort(key=lambda x: x[0])

    out: dict[str, Any] = {
        'minutes': minutes,
        'objectives': '',
        'theory': '',
        'case_study': '',
        'practical_exercise': '',
        'exercise_rubric': '',
        'key_takeaways': '',
        'clean_body': clean,
    }
    if not hits:
        out['theory'] = clean
        return out

    prefix = clean[:hits[0][0]].strip()
    if prefix:
        out['theory'] = prefix

    for idx, (_s, end, key) in enumerate(hits):
        nxt = hits[idx + 1][0] if idx + 1 < len(hits) else len(clean)
        block = clean[end:nxt].strip()
        if key == 'objectives':
            chunks = re.split(r'\n\s*\n', block, maxsplit=1)
            out['objectives'] = chunks[0].strip()
            if len(chunks) > 1 and chunks[1].strip():
                out['theory'] = (str(out['theory']) + '\n\n' + chunks[1].strip()).strip()
        else:
            out[key] = block

    if not out['theory']:
        out['theory'] = clean
    return out


def _detect_question_type(question_text: str) -> str:
    txt = (question_text or '').strip()
    hits = [m.group(1) for m in re.finditer(r'(?:^|\n|\s)([A-D])\)\s+', txt)]
    if len(hits) >= 4 and hits[:4] == ['A', 'B', 'C', 'D']:
        return 'Objetiva'
    return 'Dissertativa'


def _keyword_set(text: str) -> set[str]:
    stop = {'para', 'como', 'quais', 'qual', 'sobre', 'entre', 'apos', 'antes', 'deve', 'devem', 'curso', 'unidade', 'modulo'}
    return {w for w in re.findall(r'[a-z0-9]{4,}', normalize(text or '')) if w not in stop}


# ---------------------------------------------------------------------------
# LearningGraph Builder
# ---------------------------------------------------------------------------

def build_learning_graph(course_data: dict[str, Any], sources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Build an explicit pedagogical dependency and traceability graph (LearningGraph)."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []

    prereq_text = str(course_data.get('prerequisites') or '').strip()
    prereq_items = [x.strip(' -•;') for x in re.split(r'[;\n]+', prereq_text) if len(x.strip(' -•;')) >= 3][:6]
    if not prereq_items:
        prereq_items = ['Conhecimento básico da rotina da área']

    for idx, p in enumerate(prereq_items, 1):
        nodes.append({'id': f'pre_{idx}', 'kind': 'prerequisite', 'label': p[:180]})

    # General & unit-level learning objectives
    raw_objectives: list[dict[str, Any]] = []
    modules = list(course_data.get('modules') or [])
    parsed_mods = []
    for idx, mod in enumerate(modules, 1):
        parsed = _parse_module_blocks(str(mod.get('content') or ''))
        parsed_mods.append((idx, mod, parsed))
        obj_lines = [ln.strip(' -•').strip() for ln in str(parsed['objectives'] or '').splitlines() if ln.strip(' -•').strip()]
        if not obj_lines:
            obj_lines = [f'Aplicar os requisitos e controles de {mod.get("title", f"Módulo {idx}")}.']
        for line in obj_lines[:3]:
            raw_objectives.append({'label': line[:240], 'module_idx': idx})

    if not raw_objectives and course_data.get('objectives'):
        for part in re.split(r'[;\n]+', str(course_data['objectives'])):
            part = part.strip(' -•.')
            if len(part) >= 8:
                raw_objectives.append({'label': part[:240], 'module_idx': 1})

    objectives: list[dict[str, Any]] = []
    seen_obj: set[str] = set()
    for o in raw_objectives:
        key = normalize(o['label'])
        if key in seen_obj:
            continue
        seen_obj.add(key)
        oid = f'obj_{len(objectives) + 1}'
        bloom = classify_bloom_level(o['label'])
        obj_node = {
            'id': oid,
            'kind': 'objective',
            'label': o['label'],
            'bloom_level': bloom,
            'module_idx': o['module_idx'],
        }
        objectives.append(obj_node)
        nodes.append(obj_node)

    # Modules & activities
    duration_hours = float(course_data.get('duration_hours') or 2.0)
    default_min = max(15, round((duration_hours * 60) / max(1, len(parsed_mods))))
    module_nodes: list[dict[str, Any]] = []
    for idx, mod, parsed in parsed_mods:
        mid = f'mod_{idx}'
        mins = parsed['minutes'] if parsed['minutes'] is not None else default_min
        mod_bloom = classify_bloom_level(str(parsed['objectives'] or mod.get('title') or ''))
        mnode = {
            'id': mid,
            'kind': 'module',
            'order': idx,
            'label': str(mod.get('title') or f'Módulo {idx}'),
            'minutes': int(mins),
            'bloom_level': mod_bloom,
            'word_count': len(str(parsed['clean_body']).split()),
            'has_case': bool(parsed['case_study']),
            'has_practice': bool(parsed['practical_exercise']),
            'has_rubric': bool(parsed['exercise_rubric']),
            'source_ids': list(mod.get('source_ids') or []),
        }
        module_nodes.append(mnode)
        nodes.append(mnode)

        if idx == 1:
            for p_idx in range(1, len(prereq_items) + 1):
                edges.append({'from': f'pre_{p_idx}', 'to': mid, 'relation': 'requires'})
        else:
            edges.append({'from': f'mod_{idx - 1}', 'to': mid, 'relation': 'sequence'})

        for obj in objectives:
            if obj['module_idx'] == idx:
                edges.append({'from': mid, 'to': obj['id'], 'relation': 'teaches'})

        if parsed['case_study'] or parsed['practical_exercise']:
            aid = f'act_{idx}'
            act_label = f"Prática M{idx}: {(parsed['practical_exercise'] or parsed['case_study'])[:110]}"
            nodes.append({'id': aid, 'kind': 'activity', 'module_id': mid, 'label': act_label})
            edges.append({'from': mid, 'to': aid, 'relation': 'practices'})

        for sid in (mod.get('source_ids') or []):
            edges.append({'from': mid, 'to': f'src_{sid}', 'relation': 'grounded_in'})

    # Questions -> modules / objectives
    questions = list(course_data.get('questions') or [])
    q_to_mod: dict[int, list[int]] = {m['order']: [] for m in module_nodes}
    for q_idx, q in enumerate(questions, 1):
        q_text = str(q.get('question') or '')
        q_type = _detect_question_type(q_text)
        q_bloom = classify_bloom_level(q_text)
        qid = f'q_{q_idx}'
        nodes.append({
            'id': qid,
            'kind': 'assessment',
            'order': q_idx,
            'question_type': q_type,
            'bloom_level': q_bloom,
            'label': q_text[:140],
            'source_ids': list(q.get('source_ids') or []),
        })

        # Match best module by source_id overlap + keyword overlap
        q_kws = _keyword_set(q_text + ' ' + str(q.get('answer') or '') + ' ' + str(q.get('rationale') or ''))
        q_sids = set(q.get('source_ids') or [])
        best_mod_idx = module_nodes[(q_idx - 1) % len(module_nodes)]['order'] if module_nodes else 1
        best_score = -1
        for mnode, (_i, raw_m, _p) in zip(module_nodes, parsed_mods):
            m_kws = _keyword_set(str(raw_m.get('title') or '') + ' ' + str(raw_m.get('content') or ''))
            kw_overlap = len(q_kws & m_kws)
            sid_overlap = 2 if (q_sids and set(mnode['source_ids']) & q_sids) else 0
            score = kw_overlap * 2 + sid_overlap
            if score > best_score:
                best_score = score
                best_mod_idx = mnode['order']

        q_to_mod.setdefault(best_mod_idx, []).append(q_idx)
        edges.append({'from': qid, 'to': f'mod_{best_mod_idx}', 'relation': 'evaluates'})
        for obj in objectives:
            if obj['module_idx'] == best_mod_idx:
                edges.append({'from': qid, 'to': obj['id'], 'relation': 'assesses'})

    # Source nodes
    seen_sids: set[Any] = set()
    for src in (sources or []):
        sid = src.get('id')
        if sid is None or sid in seen_sids:
            continue
        seen_sids.add(sid)
        nodes.append({
            'id': f'src_{sid}',
            'kind': 'source',
            'source_id': sid,
            'label': f"{src.get('title', 'Fonte')} ({src.get('edition', 's/rev')})"[:160],
        })

    # Traceability matrix (Objective -> Module -> Assessment -> Sources)
    traceability: list[dict[str, Any]] = []
    mod_by_order = {m['order']: m for m in module_nodes}
    for obj in objectives:
        m = mod_by_order.get(obj['module_idx'])
        q_nums = q_to_mod.get(obj['module_idx'], [])
        traceability.append({
            'objective_id': obj['id'],
            'objective': obj['label'],
            'bloom_level': obj['bloom_level'],
            'module_order': obj['module_idx'],
            'module_title': m['label'] if m else '',
            'question_indices': q_nums,
            'source_ids': m['source_ids'] if m else [],
            'covered': bool(m and q_nums),
        })

    return {
        'version': 1,
        'prerequisites': prereq_items,
        'nodes': nodes,
        'edges': edges,
        'modules': module_nodes,
        'objectives': objectives,
        'traceability_matrix': traceability,
    }


# ---------------------------------------------------------------------------
# Pedagogical Coverage, Depth & Consistency Audit
# ---------------------------------------------------------------------------

def evaluate_pedagogical_coverage(
    course_data: dict[str, Any],
    sources: list[dict[str, Any]] | None = None,
    learning_graph: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit pedagogical depth, workload realism, Bloom balance and assessment coverage."""
    lg = learning_graph or build_learning_graph(course_data, sources)
    modules = lg.get('modules') or []
    questions = list(course_data.get('questions') or [])
    duration_hours = float(course_data.get('duration_hours') or 0.0)
    expected_minutes = round(duration_hours * 60) if duration_hours > 0 else 0
    planned_minutes = sum(int(m.get('minutes') or 0) for m in modules)

    total_words = sum(int(m.get('word_count') or 0) for m in modules)
    words_per_hour = round(total_words / duration_hours, 1) if duration_hours > 0 else float(total_words)
    avg_words = round(total_words / len(modules), 1) if modules else 0.0

    obj_q = sum(1 for q in questions if _detect_question_type(str(q.get('question') or '')) == 'Objetiva')
    essay_q = len(questions) - obj_q

    prac_count = sum(1 for m in modules if m.get('has_practice') or m.get('has_case'))
    rubric_count = sum(1 for m in modules if m.get('has_rubric'))
    grounded_mods = sum(1 for m in modules if m.get('source_ids'))
    grounded_qs = sum(1 for q in questions if q.get('source_ids') or ('Fontes candidatas:' in str(q.get('rationale') or '')))

    trace = lg.get('traceability_matrix') or []
    covered_objs = sum(1 for r in trace if r.get('covered'))
    objectives_covered_pct = round((100.0 * covered_objs / len(trace)), 1) if trace else 0.0
    practical_coverage_pct = round((100.0 * prac_count / len(modules)), 1) if modules else 0.0
    rubric_coverage_pct = round((100.0 * rubric_count / len(modules)), 1) if modules else 0.0

    # Time breakdown estimate across theory (~60%), practice/case (~28%), synthesis/assessment (~12%)
    theory_min = round(planned_minutes * 0.60)
    practice_min = round(planned_minutes * 0.28)
    assessment_min = max(0, planned_minutes - theory_min - practice_min)

    issues: list[str] = []
    if len(modules) < 2:
        issues.append('Curso possui menos de 2 módulos estruturados.')
    if expected_minutes > 0 and abs(planned_minutes - expected_minutes) > 10:
        issues.append(f'Soma dos minutos dos módulos ({planned_minutes} min) diverge da carga horária ({expected_minutes} min).')
    if duration_hours >= 4.0 and words_per_hour < 90.0:
        issues.append(
            f'Profundidade instrucional insuficiente para {duration_hours:g}h: '
            f'apenas {total_words} palavras ({words_per_hour} palavras/hora; mínimo recomendado >= 90/h).'
        )
    if duration_hours >= 4.0 and len(questions) < max(4, round(duration_hours)):
        issues.append(
            f'Banco de questões reduzido para {duration_hours:g}h: '
            f'{len(questions)} questão(ões) para carga de {duration_hours:g}h (mínimo esperado >= {max(4, round(duration_hours))}).'
        )
    if modules and practical_coverage_pct < 75.0:
        issues.append(f'Cobertura de atividades práticas/casos abaixo de 75% ({practical_coverage_pct}%).')
    if modules and grounded_mods < len(modules):
        issues.append(f'{len(modules) - grounded_mods} módulo(s) sem vínculo explícito a fonte autorizada.')

    bloom_dist: dict[str, int] = {}
    for o in (lg.get('objectives') or []):
        lv = o.get('bloom_level') or 'Compreender'
        bloom_dist[lv] = bloom_dist.get(lv, 0) + 1

    depth_status = 'insuficiente' if issues else 'adequada (sujeita a validação do instrutor)'
    return {
        'duration_hours': round(duration_hours, 2),
        'planned_minutes': planned_minutes,
        'module_count': len(modules),
        'question_count': len(questions),
        'objective_questions': obj_q,
        'essay_questions': essay_q,
        'total_substantive_words': total_words,
        'words_per_hour': words_per_hour,
        'avg_words_per_module': avg_words,
        'time_breakdown_minutes': {
            'teoria': theory_min,
            'pratica_e_casos': practice_min,
            'avaliacao_e_sintese': assessment_min,
        },
        'objectives_total': len(trace),
        'objectives_covered': covered_objs,
        'objectives_covered_pct': objectives_covered_pct,
        'practical_coverage_pct': practical_coverage_pct,
        'rubric_coverage_pct': rubric_coverage_pct,
        'grounded_modules_pct': round((100.0 * grounded_mods / len(modules)), 1) if modules else 0.0,
        'grounded_questions_pct': round((100.0 * grounded_qs / len(questions)), 1) if questions else 0.0,
        'bloom_distribution': bloom_dist,
        'depth_status': depth_status,
        'issues': issues,
        'pedagogical_review_status': 'pendente de validação externa por instrutor habilitado',
        'external_validation_performed': False,
    }


def audit_cross_material_consistency(
    course_data: dict[str, Any],
    *,
    artifact_inventory: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify structural consistency across apostila, slides, plano de aula, avaliacao, gabarito and SCORM."""
    title = str(course_data.get('title') or '').strip()
    modules = list(course_data.get('modules') or [])
    questions = list(course_data.get('questions') or [])
    duration = float(course_data.get('duration_hours') or 0.0)
    inventory = artifact_inventory or {}

    checks: list[dict[str, Any]] = []
    discrepancies: list[str] = []

    def add_check(name: str, ok: bool, detail: str) -> None:
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})
        if not ok:
            discrepancies.append(f'{name}: {detail}')

    # Answer key parity 1:1
    q_valid = all(bool(str(q.get('question') or '').strip()) and bool(str(q.get('answer') or '').strip()) for q in questions)
    add_check(
        'Paridade Avaliação x Gabarito (1:1)',
        bool(questions) and q_valid,
        f'{len(questions)} questão(ões) com resposta e justificativa correspondente.' if q_valid else 'Há questão sem resposta no gabarito.',
    )

    # Module count & workload parity across generated artifacts (if passed)
    for art_name, meta in inventory.items():
        if 'title' in meta and title and normalize(meta['title']).lstrip('rascunho ') != normalize(title).lstrip('rascunho '):
            if normalize(title) not in normalize(meta['title']):
                add_check(f'Título em {art_name}', False, f"Esperado '{title}', encontrado '{meta['title']}'.")
                continue
        if 'module_count' in meta and int(meta['module_count']) != len(modules):
            add_check(f'Módulos em {art_name}', False, f"Esperado {len(modules)}, encontrado {meta['module_count']}.")
            continue
        if 'question_count' in meta and int(meta['question_count']) != len(questions):
            add_check(f'Questões em {art_name}', False, f"Esperado {len(questions)}, encontrado {meta['question_count']}.")
            continue
        if 'duration_hours' in meta and abs(float(meta['duration_hours']) - duration) > 0.1:
            add_check(f'Carga horária em {art_name}', False, f"Esperado {duration}h, encontrado {meta['duration_hours']}h.")
            continue
        add_check(f'Coerência {art_name}', True, 'Alinhado à especificação única do curso.')

    return {
        'consistent': len(discrepancies) == 0,
        'checks_count': len(checks),
        'checks': checks,
        'discrepancies': discrepancies,
    }


# ---------------------------------------------------------------------------
# Instructor Guide, Post-Training Support & Multichannel Promo Kit
# ---------------------------------------------------------------------------

def build_instructor_guide_and_support(
    course_data: dict[str, Any],
    learning_graph: dict[str, Any],
    company: Any = None,
) -> dict[str, Any]:
    """Produce instructor facilitation guide, post-course field support guide, and promo kit."""
    company_name = str(getattr(company, 'name', '') or 'Organização')
    title = str(course_data.get('title') or 'Capacitação')
    audience = str(course_data.get('audience') or 'Equipe participante')
    duration = float(course_data.get('duration_hours') or 2.0)
    prerequisites = str(course_data.get('prerequisites') or 'Conhecimento básico da rotina')
    promo = str(course_data.get('promotional_text') or '')

    modules = list(course_data.get('modules') or [])
    lg_mods = {m['order']: m for m in (learning_graph.get('modules') or [])}

    unit_guides: list[dict[str, Any]] = []
    checklist_items: list[dict[str, str]] = []
    quick_cards: list[dict[str, Any]] = []

    for idx, mod in enumerate(modules, 1):
        parsed = _parse_module_blocks(str(mod.get('content') or ''))
        lg_m = lg_mods.get(idx, {})
        mins = int(lg_m.get('minutes') or 30)
        mod_title = str(mod.get('title') or f'Unidade {idx}')
        takeaways = [ln.strip(' -•').strip() for ln in str(parsed['key_takeaways'] or '').splitlines() if ln.strip(' -•').strip()]
        if not takeaways:
            sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', str(parsed['theory'] or '')) if len(s.strip()) >= 20]
            takeaways = sents[:3] or [f'Aplicar os requisitos centrais de {mod_title}.']

        # Pontos de corte acumulados: o arredondamento não aumenta a carga horária.
        offsets = [0, round(mins * 0.15), round(mins * 0.60), round(mins * 0.90), mins]
        guidance = [
            f'Conectar o tema "{mod_title}" à rotina prática de {audience}',
            'Expor os fundamentos e critérios técnicos da apostila/slides',
            'Conduzir o estudo de caso e atividade prática em duplas/grupos',
            'Debater respostas com base na rubrica e verificar a aprendizagem',
        ]
        unit_guides.append({
            'module_order': idx,
            'title': mod_title,
            'minutes': mins,
            'bloom_level': lg_m.get('bloom_level', 'Compreender'),
            'facilitation_steps': [
                f'{step} ({end - start} min).'
                for step, start, end in zip(guidance, offsets[:-1], offsets[1:])
                if end > start
            ],
            'trigger_question': f'Na rotina de {company_name}, onde ocorrem mais desvios ou dúvidas em "{mod_title}"?',
            'common_pitfalls': 'Evite tratar o procedimento de forma genérica; exija que os participantes apontem qual registro comprova a execução.',
            'practice_answer_notes': str(parsed['exercise_rubric'] or 'Confirmar coerência com as fontes autorizadas.'),
        })
        quick_cards.append({
            'module': f'Módulo {idx:02d} — {mod_title}',
            'remember': takeaways[:4],
        })
        checklist_items.append({
            'area': mod_title,
            'verification': f'Verificar se a equipe executa e registra em campo os controles de "{mod_title[:80]}" conforme instruído.',
            'evidence': 'Registro operacional, formulário preenchido ou inspeção visual assinada.',
        })

    instructor_guide = {
        'opening_script': (
            f'Boas-vindas ao treinamento "{title}" da {company_name}. Apresente a carga horária ({duration:g}h), '
            f'alinhe os pré-requisitos ({prerequisites}), explicite os objetivos de aprendizagem e reforce '
            'que todas as atividades práticas visam aplicação segura e verificável no dia a dia.'
        ),
        'materials_checklist': [
            'Apostila impressa ou digital (PDF/DOCX)',
            'Apresentação de slides com notas do instrutor (PPTX)',
            'Caderno de exercícios e estudo de caso (DOCX)',
            'Avaliação do participante + gabarito comentado do instrutor (DOCX)',
            'Lista de presença e registro de certificação/validação interna',
        ],
        'unit_guides': unit_guides,
        'closing_script': (
            'Retomar a matriz de objetivos, aplicar a avaliação de aprendizagem no tempo previsto, '
            'realizar feedback coletivo sobre os pontos críticos e registrar eventuais planos de ação em aberto.'
        ),
    }

    support_materials = {
        'quick_reference_title': f'Guia Rápido de Consulta — {title}',
        'quick_cards': quick_cards,
        'post_training_checklist': checklist_items,
    }

    mod_bullets_txt = '\n'.join(f'• Módulo {i:02d}: {m.get("title", "")}' for i, m in enumerate(modules, 1))
    promotional_kit = {
        'headline': title,
        'value_proposition': promo,
        'email_invite': (
            f'Assunto: Convocação/Convite — Capacitação: {title} ({duration:g}h)\n\n'
            f'Prezados(as),\n\n'
            f'A {company_name} promoverá o treinamento "{title}", direcionado a {audience}, '
            f'com carga horária total de {duration:g} hora(s).\n\n'
            f'{promo}\n\n'
            f'Conteúdo Programático:\n{mod_bullets_txt}\n\n'
            f'Pré-requisitos: {prerequisites}\n'
            'Data/Horário/Local: [confirmar com RH / Coordenação de Treinamentos]\n'
        ),
        'whatsapp_short': (
            f'*{title}* ({duration:g}h) — {company_name}\n'
            f'Público: {audience}\n'
            f'Programa em {len(modules)} módulos práticos com estudo de caso e avaliação.\n'
            f'Confirme sua participação com a liderança.'
        ),
        'intranet_post': (
            f'Estão abertas as inscrições internas para a capacitação "{title}" ({duration:g}h), '
            f'voltada para {audience}. {promo}'
        ),
    }

    return {
        'instructor_guide': instructor_guide,
        'support_materials': support_materials,
        'promotional_kit': promotional_kit,
    }


# ---------------------------------------------------------------------------
# Narration Script & Timeline (for Subtitles, Transcript & Video)
# ---------------------------------------------------------------------------

def build_narration_script(course_data: dict[str, Any], company: Any = None) -> list[dict[str, Any]]:
    """Create synchronized narration/caption segments for slides, transcript and video assembly."""
    company_name = str(getattr(company, 'name', '') or 'Organização')
    title = str(course_data.get('title') or 'Curso Técnico')
    audience = str(course_data.get('audience') or 'Participantes')
    duration = float(course_data.get('duration_hours') or 2.0)
    modules = list(course_data.get('modules') or [])
    questions = list(course_data.get('questions') or [])

    segments: list[dict[str, Any]] = []
    cursor_sec = 0.0

    def push(kicker: str, slide_title: str, bullets: list[str], spoken: str, visual_desc: str, dur: float) -> None:
        nonlocal cursor_sec
        dur = max(3.0, round(dur, 2))
        segments.append({
            'index': len(segments) + 1,
            'kicker': kicker,
            'slide_title': slide_title[:95],
            'bullets': [b[:130] for b in bullets[:5]],
            'spoken_text': ' '.join(spoken.split()),
            'visual_description': visual_desc,
            'start_sec': round(cursor_sec, 2),
            'end_sec': round(cursor_sec + dur, 2),
            'duration_sec': dur,
        })
        cursor_sec += dur

    push(
        f'Capacitação • {company_name}',
        title,
        [f'Público-alvo: {audience}', f'Carga horária: {duration:g} hora(s)', f'{len(modules)} módulos estruturados'],
        f'Bem-vindos ao treinamento {title}, preparado para {audience} da {company_name}, com carga horária planejada de {duration:g} horas.',
        f'Tela de capa com identidade institucional da {company_name}, título do curso e resumo da carga horária.',
        5.0,
    )

    agenda = [f'{i:02d}. {m.get("title", "")}' for i, m in enumerate(modules[:5], 1)]
    if len(modules) > 5:
        agenda.append(f'... e mais {len(modules) - 5} unidade(s) no programa completo.')
    push(
        'Estrutura do Programa',
        'Roteiro e Objetivos de Aprendizagem',
        agenda,
        f'O programa está organizado em {len(modules)} módulos progressivos, combinando base técnica, estudos de caso e prática verificável.',
        'Slide de agenda exibindo a sequência dos módulos e o fluxo de progressão pedagógica.',
        5.0,
    )

    for idx, mod in enumerate(modules, 1):
        parsed = _parse_module_blocks(str(mod.get('content') or ''))
        sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', str(parsed['theory'] or '')) if len(s.strip()) >= 15]
        bullets = sents[:4] or [f'Requisitos principais de {mod.get("title", "")}.']
        spoken = f'Módulo {idx}: {mod.get("title", "")}. ' + ' '.join(sents[:2])
        if parsed['practical_exercise']:
            spoken += ' Na atividade prática, a equipe aplicará os critérios e registros previstos.'
        est_dur = min(8.0, max(4.0, len(spoken.split()) / 3.0))
        push(
            f'Módulo {idx:02d} de {len(modules):02d}',
            str(mod.get('title') or f'Módulo {idx}'),
            bullets,
            spoken,
            f'Slide conceitual do módulo {idx} com pontos-chave e destaque da atividade prática.',
            est_dur,
        )

    push(
        'Encerramento e Avaliação',
        'Verificação de Aprendizagem e Próximos Passos',
        [
            f'Avaliação com {len(questions)} questão(ões) e gabarito comentado.',
            'Checklist pós-treinamento disponível no guia rápido de apoio.',
            'Revisão técnica obrigatória pelo instrutor antes da aplicação oficial.',
        ],
        f'Concluímos os módulos técnicos. Na sequência, realize a avaliação de aprendizagem com {len(questions)} questões e utilize o checklist de campo.',
        'Slide de encerramento destacando a avaliação final, gabarito comentado e governança do instrutor.',
        4.5,
    )

    return segments
