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


def compose_course_from_documents(prompt: str, docs, folder: Path, *, requested_hours=None):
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
    return CourseDraft.model_validate(data).model_dump(), sources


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
