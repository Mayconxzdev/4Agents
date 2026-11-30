"""Resilient course generation in bounded typed stages with checkpoints and source filtering.

Always uses the staged Outline -> Unit_i pipeline (including short 1h-2h courses)
to avoid monolithic timeouts and preserve progress across interruptions.
"""
from __future__ import annotations
import copy
import math
import re
from typing import Any, Callable
from pydantic import Field
from .consultation import Strict, Question, CourseDraft
from .evidence import normalize

COURSE_NUM_CTX = 8192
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


def hours_requested(prompt: str) -> float | None:
    m = re.search(r'\b(\d{1,3}(?:[,.]\d+)?)\s*(?:horas?\b|h\b)', prompt or '', re.I)
    return float(m[1].replace(',', '.')) if m else None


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


def _compose_module_content(minutes: int, unit: dict[str, Any]) -> str:
    """Assemble structured unit fields into CourseDraft-compatible module content (<= 6000 chars)."""
    parts: list[str] = [f'Plano de tempo: {minutes} min (estimativa a validar pelo instrutor).']
    objectives = [str(x).strip() for x in (unit.get('learning_objectives') or []) if str(x).strip()]
    if objectives:
        parts.append('Objetivos da unidade:\n' + '\n'.join(f'- {obj}' for obj in objectives))

    body = (unit.get('content') or '').strip()
    if body:
        parts.append(body)

    case_study = (unit.get('case_study') or '').strip()
    if case_study:
        parts.append(f'Estudo de caso hipotético:\n{case_study}')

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
    if len(combined) > 5950:
        combined = combined[:5947].rstrip() + '...'
    return combined


def _emit_checkpoint(callback: Callable[[dict[str, Any]], Any] | None, state: dict[str, Any]) -> None:
    if callback is not None:
        callback(copy.deepcopy(state))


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
        request = (
            prompt
            + f'\nProduza exclusivamente a unidade {i + 1} de {count}: "{topic}". '
            f'Tempo previsto: {minutes} minutos. '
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
                'Aprofunde a explicação técnica para pelo menos 130 palavras mantendo apenas fontes fornecidas.'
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
    return validated, {
        **meta,
        'stages': len(models),
        'models': [x.get('model') for x in models],
        'resumed_units': resumed_units,
        'num_ctx': COURSE_NUM_CTX,
    }
