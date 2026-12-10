"""Course generation and composition from authorized teaching material.

Generative work uses the staged Outline -> Unit_i pipeline with checkpoint resume.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Annotated, Any, Callable, Literal
from pydantic import Field, ValidationError
from .consultation import Strict, Question, CourseDraft
from .evidence import normalize

COURSE_NUM_CTX = 8192
COURSE_MATERIAL_KIND = 'portal-sgi-course-v1'
MAX_COURSE_MATERIAL_BYTES = 512 * 1024
DEFAULT_UNIT_SOURCES = 8
MIN_UNIT_SOURCES = 6
MAX_UNIT_SOURCES = 8
STOPWORDS = {
    'para', 'com', 'uma', 'uns', 'umas', 'dos', 'das', 'que', 'por', 'sobre',
    'este', 'esta', 'como', 'mais', 'pelo', 'pela', 'entre', 'apos', 'antes',
    'curso', 'unidade', 'modulo', 'horas', 'hora', 'treinamento',
}


class Outline(Strict):
    title: str = Field(min_length=5, max_length=180)
    audience: str = Field(min_length=3, max_length=180)
    objectives: str = Field(min_length=25, max_length=2000)
    prerequisites: str = Field(min_length=3, max_length=1000)
    topics: list[str] = Field(min_length=2, max_length=16)
    promotional_text: str = Field(min_length=45, max_length=1500)
    uncertainties: list[str] = Field(max_length=20)


class Unit(Strict):
    content: str = Field(min_length=600, max_length=5500)
    source_ids: list[int] = Field(max_length=30)
    questions: list[Question] = Field(min_length=2, max_length=4)
    learning_objectives: list[str] = Field(default_factory=list, max_length=6)
    case_study: str = Field(default='', max_length=2500)
    practical_exercise: str = Field(default='', max_length=2500)
    exercise_rubric: str = Field(default='', max_length=1500)
    key_takeaways: list[str] = Field(default_factory=list, max_length=8)


class CourseMaterialError(ValueError):
    """The selected material needs a correction or more information."""


class MaterialQuestion(Strict):
    question: str = Field(min_length=10, max_length=600)
    answer: str = Field(min_length=5, max_length=1200)
    rationale: str = Field(min_length=25, max_length=1200)


class MaterialModule(Strict):
    title: str = Field(min_length=5, max_length=160)
    minutes: int = Field(gt=0, le=2400, strict=True)
    learning_objectives: list[Annotated[str, Field(min_length=1, max_length=350)]] = Field(
        min_length=1, max_length=6,
    )
    content: str = Field(min_length=1, max_length=6000)
    practical_exercise: str = Field(min_length=1, max_length=6000)
    exercise_rubric: str = Field(min_length=1, max_length=6000)
    case_study: str = Field(default='', max_length=6000)
    key_takeaways: list[Annotated[str, Field(min_length=1, max_length=350)]] = Field(
        default_factory=list, max_length=8,
    )
    questions: list[MaterialQuestion] = Field(min_length=1, max_length=40)


class CourseMaterial(Strict):
    kind: Literal['portal-sgi-course-v1']
    title: str = Field(min_length=5, max_length=180)
    audience: str = Field(min_length=3, max_length=180)
    objectives: str = Field(min_length=25, max_length=5000)
    prerequisites: str = Field(min_length=3, max_length=2000)
    promotional_text: str = Field(min_length=45, max_length=3000)
    modules: list[MaterialModule] = Field(min_length=2, max_length=16)



def guided_course_material(*, title: str, audience: str, objectives: str,
                           minutes: int, modules: list[dict[str, Any]]) -> dict[str, Any]:
    """Converte o conteúdo real informado pelo instrutor para o contrato existente.

    Nunca completa teoria, provas ou gabaritos com conteúdo inventado.
    O resultado pode ser salvo como TXT e importado no fluxo offline normal.
    """
    if not 30 <= minutes <= 2400:
        raise CourseMaterialError('Informe uma duração entre 30 minutos e 40 horas.')
    if len(modules) < 2 or len(modules) > 16:
        raise CourseMaterialError('Descreva entre 2 e 16 módulos.')
    if sum(int(m.get('minutes') or 0) for m in modules) != minutes:
        raise CourseMaterialError('A soma das durações dos módulos deve corresponder à carga horária solicitada.')
    if len({normalize(str(m.get('title') or '')) for m in modules}) != len(modules):
        raise CourseMaterialError('Os títulos dos módulos devem ser diferentes.')
    if sum(len(m.get('questions') or []) for m in modules) < 3:
        raise CourseMaterialError('Inclua pelo menos três questões respondidas e justificadas no programa.')
    from .course_pedagogy import _detect_question_type
    if not any(_detect_question_type(str(q.get('question') or '')) == 'Objetiva'
               for module in modules for q in (module.get('questions') or ())):
        raise CourseMaterialError(
            'Inclua ao menos uma questão objetiva com alternativas A) B) C) D) '
            'e resposta comentada para a avaliação do curso.')
    payload = {
        'kind': COURSE_MATERIAL_KIND,
        'title': title.strip(),
        'audience': audience.strip(),
        'objectives': objectives.strip(),
        'prerequisites': 'A confirmar com a profissional e o instrutor.',
        'promotional_text': (
            f'Proposta de capacitação sobre {title.strip()} para {audience.strip()}. '
            'Conteúdo e inscrição sujeitos à revisão e aprovação da profissional responsável.'
        ),
        'modules': modules,
    }
    try:
        return CourseMaterial.model_validate(payload).model_dump()
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        field = '.'.join(map(str, issue['loc']))
        raise CourseMaterialError(f'Corrija a informação {field}: {issue["msg"]}.') from None


def _load_course_material(docs, folder):
    candidates = []
    for doc in docs:
        if Path(doc.filename).suffix.lower() not in {'.txt', '.md'}:
            continue
        with (folder / 'uploads' / doc.storage_name).open('rb') as stream:
            raw = stream.read(MAX_COURSE_MATERIAL_BYTES + 1)
        if not raw.removeprefix(b'\xef\xbb\xbf').lstrip().startswith(b'{') or COURSE_MATERIAL_KIND.encode() not in raw:
            continue
        if len(raw) > MAX_COURSE_MATERIAL_BYTES:
            raise CourseMaterialError(f'O material didático {doc.title} deve ter até 512 KiB.')
        try:
            candidate = json.loads(raw.decode('utf-8-sig'))
        except (ValueError, RecursionError):
            raise CourseMaterialError(
                f'Corrija a estrutura JSON do material didático {doc.title} e importe em UTF-8.'
            ) from None
        if not isinstance(candidate, dict) or candidate.get('kind') != COURSE_MATERIAL_KIND:
            continue
        if hashlib.sha256(raw).hexdigest() != doc.sha256:
            raise CourseMaterialError('O material didático mudou depois da seleção. Importe a revisão atual.')
        candidates.append((doc, candidate))

    if not candidates:
        raise CourseMaterialError(
            'Selecione material didático estruturado e autorizado para compor este curso sem IA. '
            'Use um arquivo .txt ou .md UTF-8 com o plano portal-sgi-course-v1.'
        )
    if len(candidates) > 1:
        raise CourseMaterialError('Selecione um único plano didático autorizado para o curso solicitado.')
    doc, candidate = candidates[0]
    try:
        return doc, CourseMaterial.model_validate(candidate)
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        field = '.'.join(map(str, issue['loc']))
        raise CourseMaterialError(f'Preencha ou corrija {field} no material didático {doc.title}.') from None


def compose_course_from_documents(prompt: str, docs, folder: Path, *, requested_hours=None, company=None):
    """Compose an editable draft using a didactic plan from the resolved document selection."""
    doc, material = _load_course_material(docs, folder)
    minutes = sum(unit.minutes for unit in material.modules)
    hours = hours_requested(prompt)
    if hours is None:
        hours = requested_hours
    if hours is not None and abs(hours * 60 - minutes) >= 0.5:
        raise CourseMaterialError(
            f'O plano didático dispõe de {minutes} minutos e o pedido solicita {hours * 60:g} minutos. '
            'Ajuste a duração do pedido ou revise o plano didático.'
        )
    if minutes > 40 * 60:
        raise CourseMaterialError('Divida o material didático acima de 40 horas em programas separados.')

    normalized_titles = {normalize(unit.title).strip() for unit in material.modules}
    if len(normalized_titles) != len(material.modules):
        raise CourseMaterialError('Diferencie os títulos dos módulos no plano didático.')
    question_count = sum(len(unit.questions) for unit in material.modules)
    if not 3 <= question_count <= 40:
        raise CourseMaterialError('O plano didático deve incluir de 3 a 40 perguntas com respostas comentadas.')

    modules, questions, sources = [], [], []
    for index, unit in enumerate(material.modules):
        entry = unit.model_dump()
        content = _compose_module_content(unit.minutes, entry, source_supplied=True)
        if len(content) > 6000:
            raise CourseMaterialError(f'Divida o módulo {unit.title} para preservar seu conteúdo na exportação.')
        source_id = -(doc.id * 100 + index + 1)
        modules.append({'title': unit.title, 'content': content, 'source_ids': [source_id]})
        sources.append({
            'id': source_id,
            'document_id': doc.id,
            'title': doc.title,
            'location': f'/modules/{index}',
            'edition': doc.edition,
            'sha256': doc.sha256,
            'confidentiality': doc.confidentiality,
            'text': json.dumps(entry, ensure_ascii=False),
        })
        for question in unit.questions:
            questions.append({**question.model_dump(), 'source_ids': [source_id]})

    data = material.model_dump(exclude={'kind', 'modules'})
    data.update(
        duration_hours=minutes / 60,
        modules=modules,
        questions=questions,
        uncertainties=['A carga horária vem do plano selecionado. Valide profundidade, duração real e aplicação com o instrutor.'],
    )
    draft = CourseDraft.model_validate(data).model_dump()
    # A mesma auditoria pedagógica do caminho com IA deve existir quando
    # a profissional fornece manualmente um plano autorizado. Sem isso,
    # o pré-aceite bloqueia o curso mesmo com PPTX, PDF e gabarito válidos.
    if company is not None:
        draft = _enrich_course_payload(draft, sources, company)
    return draft, sources


def hours_requested(prompt: str) -> float | None:
    """Read durations in Brazilian Portuguese without silently losing word numbers."""
    raw = prompt or ''
    m = re.search(r'\b(\d{1,3}(?:[,.]\d+)?)\s*(?:horas?\b|h\b)', raw, re.I)
    if m:
        return float(m[1].replace(',', '.'))
    normalized = normalize(raw)
    words = {
        'uma': 1, 'um': 1, 'duas': 2, 'dois': 2, 'tres': 3,
        'quatro': 4, 'cinco': 5, 'seis': 6, 'sete': 7, 'oito': 8,
        'nove': 9, 'dez': 10, 'onze': 11, 'doze': 12,
        'treze': 13, 'quatorze': 14, 'catorze': 14, 'quinze': 15,
        'dezesseis': 16, 'dezessete': 17, 'dezoito': 18,
        'dezenove': 19, 'vinte': 20, 'trinta': 30, 'quarenta': 40,
    }
    hours = '|'.join(sorted(words, key=len, reverse=True))
    match = re.search(r'\b(' + hours + r')\s+horas?\b', normalized)
    if match:
        return float(words[match[1]])
    if re.search(r'\bmeia\s+hora\b', normalized):
        return 0.5
    return None


def unit_count_for_hours(hours: float) -> int:
    if hours <= 0:
        raise ValueError('Carga horária deve ser maior que zero.')
    if hours > 40:
        raise ValueError('Divida cursos acima de 40 horas em programas separados para revisão.')
    return max(2, min(16, math.ceil(hours)))


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r'\w{3,}', normalize(text or '')) if w not in STOPWORDS}


def select_unit_sources(
    sources: list[dict[str, Any]],
    topic: str,
    prompt: str = '',
    *,
    limit: int = DEFAULT_UNIT_SOURCES,
) -> list[dict[str, Any]]:
    """Select the top 6-8 most relevant sources for a specific course unit."""
    bounded = max(MIN_UNIT_SOURCES, min(MAX_UNIT_SOURCES, int(limit or DEFAULT_UNIT_SOURCES)))
    if len(sources) <= bounded:
        return list(sources)

    topic_words = _tokens(topic)
    prompt_words = _tokens(prompt) - topic_words

    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, src in enumerate(sources):
        haystack = normalize(
            ' '.join(str(src.get(k, '') or '') for k in ('title', 'location', 'text'))
        )
        score = sum(3 for w in topic_words if w in haystack) + sum(1 for w in prompt_words if w in haystack)
        scored.append((-score, idx, src))

    scored.sort(key=lambda item: (item[0], item[1]))

    # Keep diversity across documents while prioritizing top relevance.
    chosen: list[dict[str, Any]] = []
    seen_ids: set[Any] = set()
    seen_docs: set[Any] = set()
    for _, _, src in scored:
        doc_id = src.get('document_id')
        if doc_id is not None and doc_id not in seen_docs:
            chosen.append(src)
            seen_ids.add(src.get('id'))
            seen_docs.add(doc_id)
            if len(chosen) >= bounded:
                return chosen
    for _, _, src in scored:
        if src.get('id') not in seen_ids:
            chosen.append(src)
            seen_ids.add(src.get('id'))
            if len(chosen) >= bounded:
                break
    return chosen


def _compose_module_content(minutes: int, unit: dict[str, Any], *, source_supplied=False) -> str:
    """Assemble structured unit fields for the existing course exporters."""
    time_note = 'carga horária do material selecionado' if source_supplied else 'estimativa a validar pelo instrutor'
    parts: list[str] = [f'Plano de tempo: {minutes} min ({time_note}).']
    objectives = [str(x).strip() for x in (unit.get('learning_objectives') or []) if str(x).strip()]
    if objectives:
        parts.append('Objetivos da unidade:\n' + '\n'.join(f'- {obj}' for obj in objectives))

    body = (unit.get('content') or '').strip()
    if body:
        parts.append(body)

    case_study = (unit.get('case_study') or '').strip()
    if case_study:
        label = 'Estudo de caso' if source_supplied else 'Estudo de caso hipotético'
        parts.append(f'{label}:\n{case_study}')

    practical = (unit.get('practical_exercise') or '').strip()
    if practical:
        parts.append(f'Exercício prático:\n{practical}')

    rubric = (unit.get('exercise_rubric') or '').strip()
    if rubric:
        parts.append(f'Critérios de correção e gabarito do exercício:\n{rubric}')

    takeaways = [str(x).strip() for x in (unit.get('key_takeaways') or []) if str(x).strip()]
    if takeaways:
        parts.append('Síntese da unidade:\n' + '\n'.join(f'- {item}' for item in takeaways))

    combined = '\n\n'.join(parts)
    if len(combined) > 5950 and not source_supplied:
        combined = combined[:5947].rstrip() + '...'
    return combined


def _emit_checkpoint(callback: Callable[[dict[str, Any]], Any] | None, state: dict[str, Any]) -> None:
    if callback is not None:
        callback(copy.deepcopy(state))


def _enrich_course_payload(
    validated_draft: dict[str, Any],
    sources: list[dict[str, Any]],
    company: Any,
) -> dict[str, Any]:
    """Attach LearningGraph, pedagogical coverage audit, branding, guides and narration script."""
    from .course_pedagogy import (
        build_instructor_guide_and_support,
        build_learning_graph,
        build_narration_script,
        evaluate_pedagogical_coverage,
        resolve_course_branding,
    )

    palette = resolve_course_branding(company, str(validated_draft.get('audience') or ''))
    learning_graph = build_learning_graph(validated_draft, sources)
    ped_audit = evaluate_pedagogical_coverage(validated_draft, sources, learning_graph)
    guides = build_instructor_guide_and_support(validated_draft, learning_graph, company)
    narration = build_narration_script(validated_draft, company)

    return {
        **validated_draft,
        'learning_graph': learning_graph,
        'pedagogical_audit': ped_audit,
        'visual_theme': {
            'id': palette['id'],
            'label': palette['label'],
            'primary_hex': palette['primary_hex'],
            'primary_dark_hex': palette['primary_dark_hex'],
            'accent_hex': palette['accent_hex'],
            'didactic_tone': palette['didactic_tone'],
            'audience_focus': palette['audience_focus'],
        },
        'instructor_guide': guides['instructor_guide'],
        'support_materials': guides['support_materials'],
        'promotional_kit': guides['promotional_kit'],
        'narration_script': narration,
    }


def build_course(
    prompt: str,
    sources: list[dict[str, Any]],
    opts: dict[str, Any],
    company: Any,
    call: Callable[..., tuple[dict[str, Any], dict[str, Any]]],
    *,
    checkpoint: dict[str, Any] | None = None,
    on_checkpoint: Callable[[dict[str, Any]], Any] | None = None,
):
    """Build a structured course in staged calls (Outline -> Unit_i) with checkpoint resume."""
    hours = hours_requested(prompt)
    if hours is None:
        hours = 2.0
    count = unit_count_for_hours(hours)

    opts = dict(opts or {})
    active_checkpoint = checkpoint if checkpoint is not None else opts.get('_course_checkpoint')
    checkpoint_cb = on_checkpoint if on_checkpoint is not None else opts.get('_on_course_checkpoint')
    unit_source_limit = opts.get('max_unit_sources', DEFAULT_UNIT_SOURCES)

    stage_opts = {
        **opts,
        'task_profile': 'long_generation',
        'num_ctx': COURSE_NUM_CTX,
    }

    state: dict[str, Any] = {
        'version': 1,
        'hours': hours,
        'count': count,
        'outline': None,
        'outline_meta': None,
        'completed_units': {},
    }

    resumed_units = 0
    if isinstance(active_checkpoint, dict):
        saved_outline = active_checkpoint.get('outline')
        if (
            isinstance(saved_outline, dict)
            and isinstance(saved_outline.get('topics'), list)
            and len(saved_outline['topics']) == count
        ):
            state['outline'] = copy.deepcopy(saved_outline)
            state['outline_meta'] = copy.deepcopy(active_checkpoint.get('outline_meta') or {'model': 'checkpoint'})
            saved_units = active_checkpoint.get('completed_units')
            if isinstance(saved_units, dict):
                for k, v in saved_units.items():
                    if isinstance(v, dict) and 'module' in v and 'questions' in v:
                        state['completed_units'][str(k)] = copy.deepcopy(v)

    if state['outline'] is None:
        outline_sources = select_unit_sources(sources, prompt, prompt, limit=MAX_UNIT_SOURCES)
        outline_prompt = (
            prompt
            + f'\nPlaneje exatamente {count} unidades distintas, em ordem pedagógica progressiva '
            f'para uma carga horária total de {hours:g} hora(s). '
            f'A lista "topics" deve conter EXATAMENTE {count} itens distintos (nem mais, nem menos). '
            'Não redija o texto das unidades ainda.'
        )
        outline, meta = call(Outline, outline_prompt, outline_sources, stage_opts, company)
        unique_topics = list(dict.fromkeys(x.strip() for x in outline.get('topics', []) if x.strip()))
        if len(outline['topics']) != count or len(set(x.casefold() for x in outline['topics'])) != count:
            # One corrective retry when a small local model returns a different number of topics
            retry_prompt = (
                outline_prompt
                + f'\nATENÇÃO: Na tentativa anterior você retornou {len(outline["topics"])} tópico(s). '
                f'Retorne EXATAMENTE {count} tópicos distintos em "topics".'
            )
            outline, meta = call(Outline, retry_prompt, outline_sources, stage_opts, company)
            if len(outline['topics']) != count or len(set(x.casefold() for x in outline['topics'])) != count:
                raise ValueError('Plano de curso incompleto ou repetido.')
        state['outline'] = copy.deepcopy(outline)
        state['outline_meta'] = copy.deepcopy(meta)
        _emit_checkpoint(checkpoint_cb, state)
    else:
        outline = state['outline']
        meta = state['outline_meta'] or {'model': 'checkpoint'}

    modules: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = [meta]
    total_minutes = round(hours * 60)
    q_min, rem_min = divmod(total_minutes, count)

    for i, topic in enumerate(outline['topics']):
        unit_key = str(i)
        minutes = q_min + (1 if i < rem_min else 0)
        if unit_key in state['completed_units']:
            saved = state['completed_units'][unit_key]
            modules.append(saved['module'])
            questions.extend(saved['questions'])
            if saved.get('meta'):
                models.append(saved['meta'])
            resumed_units += 1
            continue

        unit_sources = select_unit_sources(sources, topic, prompt, limit=unit_source_limit)
        min_target_words = 180 if minutes >= 45 else 130
        request = (
            prompt
            + f'\nProduza exclusivamente a unidade {i + 1} de {count}: "{topic}". '
            f'Tempo previsto: {minutes} minutos. '
            f'Desenvolva explicação técnica aprofundada (pelo menos {min_target_words} palavras no campo "content", '
            'proporcional à duração prevista). '
            'Estruture com: objetivos de aprendizagem claros (learning_objectives), teoria aprofundada (content), '
            'estudo de caso explicitamente hipotético (case_study), exercício prático detalhado (practical_exercise), '
            'gabarito/critérios de avaliação do exercício (exercise_rubric), pontos-chave de síntese (key_takeaways) '
            'e 2 a 4 questões em questions — incluindo questões objetivas com alternativas A), B), C), D) no texto da pergunta '
            'e ao menos uma questão dissertativa com resposta fundamentada e justificativa. '
            'Não invente dados de campo, certificações ou requisitos legais.'
        )
        unit, m = call(Unit, request, unit_sources, stage_opts, company)
        valid = {s['id'] for s in unit_sources}
        if not set(unit['source_ids']) <= valid:
            raise ValueError('Unidade citou fonte inexistente.')
        if len(unit['content'].split()) < 95:
            retry_req = (
                request
                + f'\nATENÇÃO: Na tentativa anterior o campo "content" teve apenas {len(unit["content"].split())} palavras. '
                f'Aprofunde a explicação técnica para pelo menos {min_target_words} palavras mantendo apenas fontes fornecidas.'
            )
            unit, m = call(Unit, retry_req, unit_sources, stage_opts, company)
            if not set(unit['source_ids']) <= valid:
                raise ValueError('Unidade citou fonte inexistente.')
            if len(unit['content'].split()) < 95:
                raise ValueError('Unidade muito superficial; revisão/retentativa necessária.')

        module_entry = {
            'title': topic[:160],
            'content': _compose_module_content(minutes, unit),
            'source_ids': list(unit['source_ids']),
        }
        unit_questions = list(unit['questions'])

        state['completed_units'][unit_key] = {
            'module': module_entry,
            'questions': unit_questions,
            'meta': m,
        }
        _emit_checkpoint(checkpoint_cb, state)

        modules.append(module_entry)
        questions.extend(unit_questions)
        models.append(m)

    data = {k: outline[k] for k in ('title', 'audience', 'objectives', 'prerequisites', 'promotional_text', 'uncertainties')}
    data.update(duration_hours=hours, modules=modules, questions=questions[:40])
    data['uncertainties'] = (
        list(data['uncertainties'])
        + ['Carga horária planejada; instrutor deve validar profundidade e duração real.']
    )[:20]
    validated = CourseDraft.model_validate(data).model_dump()
    enriched = _enrich_course_payload(validated, sources, company)
    return enriched, {
        **meta,
        'stages': len(models),
        'models': [x.get('model') for x in models],
        'resumed_units': resumed_units,
        'num_ctx': COURSE_NUM_CTX,
        'pedagogical_depth_status': enriched['pedagogical_audit']['depth_status'],
    }


def _course_question_from_unit(
    title: str,
    body: str,
    bullets: list[str],
    source_ids: list[int],
    *,
    other_facts: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Derive verifiable objective (A/B/C/D) and dissertative questions strictly from explicit facts."""
    out: list[dict[str, Any]] = []
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', body) if len(s.strip()) >= 35]
    correct_fact = (bullets[0] if bullets else (sentences[0] if sentences else '')).strip()[:160]

    # Build grounded multiple-choice question when corpus provides distinct contrasting items
    distractors = [
        f.strip()[:160]
        for f in (other_facts or [])
        if f and f.strip() and normalize(f) != normalize(correct_fact)
    ]
    unique_dist: list[str] = []
    seen_d = {normalize(correct_fact)}
    for d in distractors:
        nd = normalize(d)
        if nd not in seen_d:
            seen_d.add(nd)
            unique_dist.append(d)
        if len(unique_dist) >= 3:
            break

    # Nunca completar um teste com alternativa fabricada apenas para obter quatro opções.
    # Sem três fatos distintos do material autorizado, manter perguntas discursivas.
    if correct_fact and len(unique_dist) >= 3:
        opts = [correct_fact, unique_dist[0], unique_dist[1], unique_dist[2]]
        # Deterministic rotation by title hash so correct answer isn't always A)
        pos = sum(ord(ch) for ch in title) % 4
        ordered = opts[-pos:] + opts[:-pos] if pos else opts
        labels = ['A', 'B', 'C', 'D']
        correct_lbl = labels[pos]
        q_stem = (
            f'Conforme as fontes autorizadas da unidade "{title[:90]}", qual diretriz ou controle se aplica diretamente a esta etapa?\n'
            + '\n'.join(f'{lbl}) {txt}' for lbl, txt in zip(labels, ordered))
        )
        out.append({
            'question': q_stem[:590],
            'answer': f'{correct_lbl}) {correct_fact}'[:1150],
            'rationale': f'A alternativa {correct_lbl} reproduz requisito explícito documentado na unidade "{title[:90]}".'[:1150],
            'source_ids': list(source_ids),
        })

    if bullets:
        sample = '; '.join(b[:110] for b in bullets[:3])
        out.append({
            'question': f'Quais controles, passos ou requisitos explícitos devem ser observados na unidade "{title[:90]}"?',
            'answer': sample[:1150],
            'rationale': f'Resposta sustentada diretamente pelos itens documentados na seção "{title[:90]}" das fontes autorizadas.'[:1150],
            'source_ids': list(source_ids),
        })
    if sentences:
        out.append({
            'question': f'Qual é a diretriz principal estabelecida nos documentos de referência para "{title[:90]}"?',
            'answer': sentences[0][:1150],
            'rationale': f'Trecho verificado diretamente no material autorizado vinculado à unidade "{title[:90]}".'[:1150],
            'source_ids': list(source_ids),
        })
    return out


def compose_course_from_corpus(
    prompt: str,
    docs,
    folder: Path | None,
    *,
    sources: list[dict[str, Any]] | None = None,
    job_ctx: dict[str, Any] | None = None,
    company: Any = None,
    guided_answers: dict[str, Any] | None = None,
    requested_hours: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compose a complete, reviewable course from multiple common documents (no LLM).

    Accepts PDF, DOCX, XLSX, CSV, Markdown, TXT and prior job artifacts
    (`procedimento`, `processos`, `nrs`) without requiring a manual JSON plan.
    Never invents content for unsupported topics.
    """
    from .document_extractor import extract_corpus

    guided = guided_answers or {}
    source_list = list(sources or [])
    corpus = extract_corpus(list(docs or []), folder, source_list)
    valid_ids = {s['id'] for s in source_list}
    default_sids = [source_list[0]['id']] if source_list else []

    def resolve_sids(*cands) -> list[int]:
        chosen = [sid for sid in cands if sid in valid_ids]
        return list(dict.fromkeys(chosen)) or list(default_sids)

    raw_units: list[dict[str, Any]] = []
    extracted_qa: list[dict[str, Any]] = []
    gaps: list[str] = []
    missing_questions: list[dict[str, Any]] = []

    # 1. Explicit course/syllabus tables (XLSX/CSV/DOCX/MD)
    for tbl in corpus['tables']:
        if tbl['kind'] == 'course_plan':
            headers = tbl['headers']
            pick = lambda pat: next((h for h in headers if re.search(pat, normalize(h))), None)
            mod_col = pick(r'\b(modulo|unidade|topico|tema|aula)\b') or headers[0]
            min_col = pick(r'\b(minuto|duracao|tempo|carga)\b')
            obj_col = pick(r'\b(objetivo)\b')
            cont_col = pick(r'\b(conteudo|descricao|texto|resumo)\b')
            ex_col = pick(r'\b(exercicio|atividade|pratica|dinamica)\b')
            rub_col = pick(r'\b(rubrica|criterio|avaliacao)\b')
            q_col = pick(r'\b(pergunta|questao)\b')
            a_col = pick(r'\b(resposta|gabarito)\b')
            for row in tbl['rows'][:16]:
                title = (row.get(mod_col) or '').strip()
                if len(title) < 4:
                    continue
                mins_raw = re.search(r'\d+', str(row.get(min_col) or '')) if min_col else None
                mins = max(15, min(240, int(mins_raw.group()))) if mins_raw else 30
                content = (row.get(cont_col) or '').strip() if cont_col else ''
                obj = (row.get(obj_col) or '').strip() if obj_col else ''
                ex = (row.get(ex_col) or '').strip() if ex_col else ''
                rub = (row.get(rub_col) or '').strip() if rub_col else ''
                sids = resolve_sids(tbl.get('source_id'))
                raw_units.append({
                    'title': title[:160],
                    'minutes': mins,
                    'learning_objectives': [obj[:300]] if obj else [f'Compreender e aplicar os requisitos de {title[:100]}.'],
                    'content': content or obj or f'Conteúdo estruturado a partir da tabela {tbl["title"]} para o tema {title}.',
                    'bullets': [b for b in (obj, ex) if b],
                    'practical_exercise': ex or f'Aplicar os critérios de {title[:100]} em um registro real da área.',
                    'exercise_rubric': rub or 'Verificar aderência aos passos e evidências exigidos nas fontes autorizadas.',
                    'source_ids': sids,
                })
                if q_col and a_col and row.get(q_col) and row.get(a_col):
                    extracted_qa.append({
                        'question': row[q_col][:580],
                        'answer': row[a_col][:1150],
                        'rationale': f'Resposta extraída diretamente do material autorizado ({tbl["title"]}).'[:1150],
                        'source_ids': sids,
                    })

    # 2. Sections from PDF/DOCX/MD/TXT documents
    for sec in corpus['sections']:
        body_parts = list(sec['paragraphs']) + [f'- {b}' for b in sec['bullets']]
        body = '\n'.join(body_parts).strip()
        if len(body) < 45:
            continue
        title = sec['heading'][:160]
        if len(title) < 5:
            title = f'Unidade: {title}'
        bullets = list(sec['bullets'])
        words = len(body.split())
        # Classroom pacing combines exposition + applied case + practical activity + debrief
        raw_min = 12 + (words / 3.2) + (5 if bullets else 0)
        est_minutes = max(20, min(90, int(round(max(20, raw_min) / 5.0) * 5)))
        sids = resolve_sids(sec.get('source_id'))
        practice = (
            'Executar verificação prática dos itens documentados: ' + '; '.join(b[:120] for b in bullets[:4])
            if bullets
            else f'Revisar a aplicação prática das diretrizes de "{title[:90]}" em um caso real da empresa.'
        )
        raw_units.append({
            'title': title,
            'minutes': est_minutes,
            'learning_objectives': [f'Aplicar as diretrizes documentadas em "{title[:110]}".'],
            'content': body[:4800],
            'bullets': bullets[:8],
            'practical_exercise': practice[:1500],
            'exercise_rubric': 'Conferir se o participante aplicou todos os requisitos e registros previstos na fonte original.',
            'source_ids': sids,
        })

    # 3. Upstream procedure/process/NR results in `job_ctx`
    upstream = (job_ctx or {}).get('upstream_data') or {}
    if isinstance(upstream.get('procedimento'), dict):
        for sec in (upstream['procedimento'].get('sections') or [])[:8]:
            heading = str(sec.get('heading') or '').strip()
            instr = str(sec.get('instructions') or '').strip()
            if len(heading) >= 5 and len(instr) >= 40:
                raw_units.append({
                    'title': heading[:160],
                    'minutes': 30,
                    'learning_objectives': [f'Executar corretamente a etapa "{heading[:110]}" conforme o procedimento.'],
                    'content': instr[:4800],
                    'bullets': [str(r) for r in (sec.get('records') or [])[:6]],
                    'practical_exercise': f'Simular o preenchimento dos registros exigidos na etapa "{heading[:90]}".',
                    'exercise_rubric': 'Todos os passos obrigatórios executados e registro preenchido sem lacunas.',
                    'source_ids': resolve_sids(*(sec.get('source_ids') or [])),
                })

    # 4. Q&A explicitly present in documents
    for qa in corpus['qa_items']:
        if len(qa.get('question', '')) >= 10 and len(qa.get('answer', '')) >= 5:
            extracted_qa.append({
                'question': qa['question'][:580],
                'answer': qa['answer'][:1150],
                'rationale': (qa.get('rationale') or f'Resposta extraída da seção "{qa.get("section", "material autorizado")}".')[:1150],
                'source_ids': resolve_sids(qa.get('source_id')),
            })

    if not raw_units:
        raise CourseMaterialError(
            'Não foi encontrado conteúdo didático ou técnico suficiente nos documentos anexados para compor o curso sem IA. '
            'Anexe procedimentos, manuais, normas autorizadas ou tabelas de conteúdo programático em PDF, Word, Excel, CSV ou texto.'
        )

    # Deduplicate units by normalized title and check topical relevance against the prompt
    deduped: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for u in raw_units:
        key = normalize(u['title'])
        if key in seen_titles:
            continue
        seen_titles.add(key)
        deduped.append(u)

    prompt_terms = _tokens(prompt) - {
        'criar', 'crie', 'montar', 'monte', 'elaborar', 'elabore', 'gerar', 'gere',
        'preparar', 'prepare', 'desenvolver', 'desenvolva', 'apostila', 'slides',
        'avaliacao', 'gabarito', 'exercicios', 'plano', 'aula', 'divulgacao', 'base',
        'documentos', 'materiais', 'anexados', 'empresa', 'equipe', 'completo', 'completa',
        # Forma do entregável e referência genérica NÃO são assunto técnico.
        # “Curso baseado no POP” usa o conteúdo real do POP; pedidos sobre
        # um tema específico ainda precisam corresponder à evidência.
        'produza', 'treinamento', 'capacitacao', 'curso', 'meia', 'hora', 'horas',
        'baseado', 'baseados', 'baseada', 'baseadas', 'autorizado', 'autorizada',
        'fonte', 'fontes', 'pop', 'procedimento', 'minutos', 'minuto', 'didatico',
    }
    if prompt_terms:
        scored = []
        for idx, u in enumerate(deduped):
            hay = normalize(u['title'] + ' ' + u['content'])
            hits = sum(1 for t in prompt_terms if t in hay)
            scored.append((hits, idx, u))
        max_hits = max(h for h, _, _ in scored)
        if max_hits == 0 and len(prompt_terms) >= 2:
            raise CourseMaterialError(
                'Os documentos anexados não contêm conteúdo relacionado ao tema solicitado para o curso sem IA. '
                'Anexe material técnico autorizado sobre o tema ou ative a geração assistida por IA.'
            )
        scored.sort(key=lambda item: (-item[0], item[1]))
        deduped = [u for _, _, u in scored]

    selected_units = deduped[:16]
    if len(selected_units) == 1:
        # Split single long unit into 2 coherent modules if enough paragraphs exist, never inventing text
        only = selected_units[0]
        paras = [p.strip() for p in only['content'].split('\n') if p.strip()]
        if len(paras) >= 2:
            mid = len(paras) // 2
            m1_min = max(15, only['minutes'] // 2)
            m2_min = max(15, only['minutes'] - m1_min)
            selected_units = [
                {**only, 'title': f"{only['title'][:130]} — Fundamentos", 'minutes': m1_min, 'content': '\n'.join(paras[:mid])},
                {**only, 'title': f"{only['title'][:130]} — Aplicação Prática", 'minutes': m2_min, 'content': '\n'.join(paras[mid:])},
            ]
        else:
            raise CourseMaterialError(
                'Há conteúdo suficiente apenas para um único bloco curto. '
                'Anexe mais seções ou documentos autorizados para compor pelo menos duas unidades didáticas.'
            )

    req_hours = hours_requested(prompt)
    if req_hours is None:
        req_hours = requested_hours
    sustained_minutes = sum(u['minutes'] for u in selected_units)
    if req_hours is not None and req_hours > 0:
        req_minutes = round(req_hours * 60)
        if req_minutes > 40 * 60:
            raise CourseMaterialError('Divida cursos acima de 40 horas em programas separados para revisão.')
        if req_minutes > sustained_minutes * 1.5:
            gaps.append(
                f'Carga horária solicitada ({req_hours:g} h / {req_minutes} min) excede o volume sustentado pelos anexos '
                f'({sustained_minutes} min). O curso foi composto com a carga sustentada; anexe mais fontes autorizadas para ampliar.'
            )
            missing_questions.append({
                'key': 'course_extra_sources',
                'label': 'Observação sobre ampliação de carga horária / fontes adicionais',
                'reason': f'Os documentos anexados sustentam aproximadamente {sustained_minutes / 60:.1f} h frente às {req_hours:g} h pedidas.',
                'field_type': 'textarea',
                'default': '',
                'options': [],
            })
            total_minutes = sustained_minutes
        else:
            # Distribute requested minutes proportionally across units
            total_minutes = req_minutes
            q, r = divmod(total_minutes, len(selected_units))
            for i, u in enumerate(selected_units):
                u['minutes'] = max(10, q + (1 if i < r else 0))
    else:
        total_minutes = sustained_minutes

    # Pool of contrasting facts from all units to form grounded A/B/C/D options
    unit_fact_pool: list[tuple[int, str]] = []
    for u_idx, u in enumerate(selected_units):
        b_list = [str(b).strip() for b in (u.get('bullets') or []) if len(str(b).strip()) >= 20]
        s_list = [s.strip() for s in re.split(r'(?<=[.!?])\s+', str(u.get('content') or '')) if len(s.strip()) >= 35]
        # É preciso explorar mais de um fato por módulo; o código antigo
        # limitava o total a um, forçando a invenção da quarta alternativa.
        distinct: set[str] = set()
        for fact in b_list + s_list:
            normalized = normalize(fact)
            if normalized and normalized not in distinct:
                distinct.add(normalized)
                unit_fact_pool.append((u_idx, fact[:160]))
            if len(distinct) >= 5:
                break

    target_q_count = max(4 if total_minutes >= 120 else 3, min(40, len(selected_units) * 2))
    per_unit_q = max(2, min(3, math.ceil(target_q_count / max(1, len(selected_units)))))
    modules: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = list(extracted_qa)
    for u_idx, u in enumerate(selected_units):
        case_text = str(u.get('case_study') or '').strip()
        if not case_text:
            top_bullets = '; '.join(b[:90] for b in (u.get('bullets') or [])[:2])
            case_text = (
                f'Estudo aplicado (baseado no acervo): Analise a execução de "{u["title"][:90]}" '
                + (f'considerando os controles ({top_bullets})' if top_bullets else 'considerando os requisitos documentados')
                + ' e identifique eventuais desvios de registro antes da liberação.'
            )
        entry = {
            'learning_objectives': u['learning_objectives'],
            'content': u['content'],
            'case_study': case_text,
            'practical_exercise': u['practical_exercise'],
            'exercise_rubric': u['exercise_rubric'],
            'key_takeaways': u.get('bullets', [])[:5],
        }
        composed = _compose_module_content(u['minutes'], entry, source_supplied=True)
        modules.append({
            'title': u['title'][:160],
            'content': composed[:5950],
            'source_ids': u['source_ids'],
        })
        other_facts = [f for j, f in unit_fact_pool if j != u_idx]
        if len(questions) < 40:
            unit_qs = _course_question_from_unit(
                u['title'],
                u['content'],
                u.get('bullets', []),
                u['source_ids'],
                other_facts=other_facts,
            )
            questions.extend(unit_qs[:per_unit_q])

    # Ensure 3..40 questions with valid rationale lengths
    clean_questions: list[dict[str, Any]] = []
    seen_q: set[str] = set()
    for q in questions:
        q_txt = ' '.join(str(q.get('question') or '').split()).strip()[:590]
        a_txt = ' '.join(str(q.get('answer') or '').split()).strip()[:1190]
        r_txt = ' '.join(str(q.get('rationale') or '').split()).strip()[:1190]
        if len(q_txt) < 10 or len(a_txt) < 5:
            continue
        if len(r_txt) < 25:
            r_txt = (r_txt + ' — Fundamento verificado diretamente nas fontes autorizadas do curso.').strip(' —')
        norm_q = normalize(q_txt)
        if norm_q in seen_q:
            continue
        seen_q.add(norm_q)
        clean_questions.append({
            'question': q_txt,
            'answer': a_txt,
            'rationale': r_txt,
            'source_ids': resolve_sids(*(q.get('source_ids') or [])),
        })
        if len(clean_questions) >= 40:
            break

    while len(clean_questions) < 3:
        idx = len(clean_questions)
        ref_mod = selected_units[idx % len(selected_units)]
        clean_questions.append({
            'question': f'Qual evidência ou prática comprova a aplicação correta de "{ref_mod["title"][:90]}" na rotina da empresa?',
            'answer': ref_mod['practical_exercise'][:500],
            'rationale': f'Questão de verificação vinculada à atividade prática da unidade "{ref_mod["title"][:90]}" nas fontes autorizadas.',
            'source_ids': ref_mod['source_ids'],
        })

    kv_pairs = corpus['kv_pairs']
    kv_get = lambda pat: next((x['value'] for x in kv_pairs if re.search(pat, x.get('key_norm') or '')), '')
    audience = str(guided.get('course_audience') or kv_get(r'^(publico|publico alvo|destinatarios|participantes)$') or '').strip()
    if not audience:
        audience = f'Colaboradores e responsáveis operacionais de {getattr(company, "name", "a empresa")} (confirmar público-alvo)'
        gaps.append('Público-alvo não especificado nos anexos.')
        missing_questions.append({
            'key': 'course_audience',
            'label': 'Público-alvo principal do treinamento',
            'reason': 'Os documentos anexados não especificam os cargos ou equipes participantes.',
            'field_type': 'text',
            'default': '',
            'options': [],
        })

    prereq = str(guided.get('course_prerequisites') or kv_get(r'^(pre requisitos?|requisitos previos)$') or 'Conhecimento básico da rotina da área e acesso aos documentos internos vigentes.').strip()
    doc_names = ', '.join(d['title'] for d in corpus['documents'][:4]) or 'acervo interno autorizado'
    title = str(guided.get('course_title') or kv_get(r'^(titulo do curso|curso|treinamento)$') or f'Capacitação Técnica — {selected_units[0]["title"][:95]}').strip()[:180]
    if len(title) < 5:
        title = f'Capacitação Técnica — {getattr(company, "name", "Empresa")}'[:180]

    objectives = (
        f'Capacitar os participantes na aplicação dos conteúdos extraídos de {doc_names}, cobrindo: '
        + '; '.join(u['title'][:80] for u in selected_units[:6]) + '.'
    )[:1950]
    promotional = (
        f'Treinamento estruturado com base nas fontes autorizadas ({doc_names}), organizado em {len(modules)} unidades '
        f'práticas com apostila, apresentação, exercícios, avaliação e gabarito comentado.'
    )[:1450]

    data = {
        'title': title,
        'audience': audience[:180],
        'objectives': objectives,
        'prerequisites': prereq[:1000],
        'duration_hours': round(total_minutes / 60.0, 2),
        'modules': modules,
        'questions': clean_questions,
        'promotional_text': promotional,
        'uncertainties': (
            gaps
            + [f'Curso composto deterministicamente (sem IA generativa) a partir de {len(corpus["documents"])} fonte(s) autorizada(s); validar duração real e profundidade com o instrutor.']
        )[:20],
    }
    validated = CourseDraft.model_validate(data).model_dump()
    enriched = _enrich_course_payload(validated, source_list, company)
    return enriched, source_list, missing_questions
