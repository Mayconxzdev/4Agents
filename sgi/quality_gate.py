"""Conservative textual review gate: detects unsupported normative references,
shallow/duplicated course modules, duration mismatches and question/answer-key parity issues.
It cannot prove factual correctness; candidate claims remain subject to human review.
"""
from __future__ import annotations
import re, json, difflib
from .evidence import normalize

_PORTARIA_ORG = r'(?:(?:CONJUNTA|INTERMINISTERIAL)\s+)?(?:(?:GM/)?(?:MTE|SEPRT|MTP|SIT|MTB|DSST|STRAB|MTE/MS|MS/MTE))'
_EXTENDED_DATE = (
    r'(?:[:/]\s*(?:19|20)\d{2}'
    r'|\s*,?\s*de\s+\d{1,2}(?:º|°)?\s+de\s+[a-zçãéíóú]+\s+de\s+(?:19|20)\d{2}'
    r'|\s*,?\s*de\s+\d{1,2}/\d{1,2}/(?:19|20)\d{2}'
    r'|\s*,?\s*de\s+(?:19|20)\d{2})'
)

VERSIONED = re.compile(
    r'\b(?:'
    r'(?:ABNT\s+)?(?:NBR\s+)?ISO(?:/(?:IEC|PAS|TS|TR))?\s*\d{4,6}\s*[:/]\s*(?:19|20)\d{2}'
    r'|(?:ABNT\s+)?NBR\s+\d{4,6}\s*[:/]\s*(?:19|20)\d{2}'
    r'|IEC\s+\d{4,6}\s*[:/]\s*(?:19|20)\d{2}'
    r'|(?:PORTARIA\s+)?INMETRO\s*(?:N[º°O.]\s*)?\d[\d.]*\s*[:/]\s*(?:19|20)\d{2}'
    r'|PORTARIA\s+' + _PORTARIA_ORG + r'\s*(?:N[º°O.]\s*)?\d[\d.]*\s*' + _EXTENDED_DATE +
    r'|NR\s*[-–]?\s*\d{1,2}\s*[:/]\s*(?:19|20)\d{2}'
    r')\b',
    re.I,
)

UNVERSIONED = re.compile(
    r'\b(?:'
    r'(?:ABNT\s+)?(?:NBR\s+)?ISO(?:/(?:IEC|PAS|TS|TR))?\s*\d{4,6}'
    r'|(?:ABNT\s+)?NBR\s+\d{4,6}'
    r'|IEC\s+\d{4,6}'
    r'|(?:PORTARIA\s+)?INMETRO\s*(?:N[º°O.]\s*)?\d[\d.]*'
    r'|PORTARIA\s+' + _PORTARIA_ORG + r'\s*(?:N[º°O.]\s*)?\d[\d.]*'
    r'|NR\s*[-–]?\s*\d{1,2}'
    r')\b(?!\s*' + _EXTENDED_DATE + r'\b)',
    re.I,
)

_PLAN_TIME_RE = re.compile(r'plano\s+de\s+tempo\s*:\s*(\d+(?:[.,]\d+)?)\s*min', re.I)
_FIRST_LINE_MIN_RE = re.compile(r'\b(\d+(?:[.,]\d+)?)\s*(?:min|minutos)\b', re.I)
_TRAILING_DATE_RE = re.compile(
    r'(?:\s*[:/]\s*((?:19|20)\d{2})'
    r'|\s*,?\s*de\s+\d{1,2}[oº°]?\s+de\s+[a-z]+\s+de\s+((?:19|20)\d{2})'
    r'|\s*,?\s*de\s+\d{1,2}/\d{1,2}/((?:19|20)\d{2})'
    r'|\s*,?\s*de\s+((?:19|20)\d{2}))\s*$',
    re.I,
)


def _strip_common_norm_tokens(cleaned: str) -> str:
    cleaned = re.sub(r'\bportaria\b', '', cleaned)
    cleaned = re.sub(r'\b(?:conjunta|interministerial)\b', '', cleaned)
    cleaned = re.sub(r'\babnt\b', '', cleaned)
    if re.search(r'\biso\b', cleaned):
        cleaned = re.sub(r'\bnbr\b', '', cleaned)
    cleaned = re.sub(r'\bn[oº°.]?\b', '', cleaned)
    return cleaned


def key(value: str) -> str:
    cleaned = normalize(value)
    year = ''
    m_date = _TRAILING_DATE_RE.search(cleaned)
    if m_date:
        year = next((g for g in m_date.groups() if g), '')
        cleaned = cleaned[:m_date.start()]
    cleaned = _strip_common_norm_tokens(cleaned)
    raw = re.sub(r'[^a-z0-9]', '', cleaned) + year
    m = re.fullmatch(r'nr0*(\d+)((?:19|20)\d{2})?', raw)
    if m:
        return f"nr{int(m.group(1))}{m.group(2) or ''}"
    return raw


def _base_key(value: str) -> str:
    cleaned = normalize(value)
    cleaned = _TRAILING_DATE_RE.sub('', cleaned)
    cleaned = _strip_common_norm_tokens(cleaned)
    raw = re.sub(r'[^a-z0-9]', '', cleaned)
    m = re.fullmatch(r'nr0*(\d+)', raw)
    if m:
        return f'nr{int(m.group(1))}'
    return raw


def _corpus_text(sources, authorized='') -> str:
    parts = []
    for s in sources or []:
        if isinstance(s, dict):
            for field in (
                'text',
                'title',
                'latest_portaria',
                'official_version',
                'updated_at',
                'edition',
                'reference',
                'code',
                'nr_code',
                'notes',
            ):
                val = s.get(field)
                if val:
                    parts.append(str(val))
            for lnk in s.get('candidate_text_links') or []:
                if isinstance(lnk, dict) and lnk.get('title'):
                    parts.append(str(lnk['title']))
        else:
            parts.append(str(s))
    if isinstance(authorized, (list, tuple)):
        parts.extend(json.dumps(x, ensure_ascii=False) if isinstance(x, dict) else str(x) for x in authorized if x)
    elif isinstance(authorized, dict):
        parts.append(json.dumps(authorized, ensure_ascii=False))
    elif authorized:
        parts.append(str(authorized))
    return '\n'.join(parts)


def check_reference_versions(data, sources, authorized=''):
    corpus = _corpus_text(sources, authorized)
    allowed = {key(m.group()) for m in VERSIONED.finditer(corpus)}
    output = json.dumps(data, ensure_ascii=False)
    refs = {m.group() for m in VERSIONED.finditer(output)}
    return sorted(r for r in refs if key(r) not in allowed)


def check_unversioned_references(data, sources, authorized=''):
    corpus = _corpus_text(sources, authorized)
    allowed_bases = {_base_key(m.group()) for m in VERSIONED.finditer(corpus)}
    allowed_bases.update(_base_key(m.group()) for m in UNVERSIONED.finditer(corpus))
    output = json.dumps(data, ensure_ascii=False)
    refs = {}
    for m in UNVERSIONED.finditer(output):
        ref = m.group().strip()
        bk = _base_key(ref)
        if bk and bk not in allowed_bases:
            refs.setdefault(bk, ref)
    return sorted(refs.values())


def _strip_time_header(content: str) -> str:
    lines = (content or '').splitlines()
    if lines and _PLAN_TIME_RE.search(lines[0]):
        return '\n'.join(lines[1:]).strip()
    return (content or '').strip()


def _extract_module_minutes(module: dict) -> float | None:
    for field in ('minutes', 'duration_minutes', 'planned_minutes'):
        val = module.get(field)
        if isinstance(val, (int, float)) and val > 0:
            return float(val)
    content = str(module.get('content', ''))
    m = _PLAN_TIME_RE.search(content)
    if m:
        return float(m.group(1).replace(',', '.'))
    first_line = content.splitlines()[0] if content else ''
    if 'tempo' in normalize(first_line) or 'duracao' in normalize(first_line):
        m2 = _FIRST_LINE_MIN_RE.search(first_line)
        if m2:
            return float(m2.group(1).replace(',', '.'))
    return None


def review_generated(data, sources, authorized=''):
    warnings = []
    if not isinstance(data, dict):
        return warnings

    # (a) Referências normativas/portarias COM ano ausentes nas fontes/autorizados
    versioned_refs = check_reference_versions(data, sources, authorized)
    if versioned_refs:
        warnings.append(
            'Referências com edição/ano não localizado nas fontes: '
            + ', '.join(versioned_refs)
            + '. Não utilize sem confirmação.'
        )

    # (b) Referências normativas/portarias SEM ano inventadas quando ausentes nas fontes/autorizados
    unversioned_refs = check_unversioned_references(data, sources, authorized)
    if unversioned_refs:
        warnings.append(
            'Referências normativas/portarias sem respaldo nas fontes autorizadas: '
            + ', '.join(unversioned_refs)
            + '. Confirme aplicabilidade e origem antes de citar.'
        )

    # (c) Menos de 3 processos distintos em ProcessDraft
    if 'processes' in data and isinstance(data['processes'], list):
        distinct_processes = {
            normalize(str(p.get('name', '')))
            for p in data['processes']
            if isinstance(p, dict) and str(p.get('name', '')).strip()
        }
        if len(distinct_processes) < 3:
            warnings.append(
                'Mapa contém menos de três processos distintos. Confirme se o escopo solicitado foi coberto.'
            )

    # (d) Módulos sem source_ids ou conteúdo duplicado/superficial
    if 'modules' in data and isinstance(data['modules'], list):
        normalized_bodies = []
        seen_titles = set()
        duplicate_titles = []
        duplicate_contents = []
        planned_minutes = []

        for idx, m in enumerate(data['modules'], 1):
            if not isinstance(m, dict):
                continue
            title = str(m.get('title', f'Módulo {idx}')).strip()
            if not m.get('source_ids'):
                warnings.append('Módulo sem referência localizada: ' + title)

            body = _strip_time_header(str(m.get('content', '')))
            if len(body) < 180 or len(body.split()) < 35:
                warnings.append('Módulo com conteúdo superficial: ' + title)

            norm_title = normalize(title)
            if norm_title and norm_title in seen_titles:
                duplicate_titles.append(title)
            elif norm_title:
                seen_titles.add(norm_title)

            norm_body = normalize(body)
            if norm_body:
                for prev_title, prev_body in normalized_bodies:
                    if norm_body == prev_body or difflib.SequenceMatcher(None, norm_body[:1500], prev_body[:1500]).ratio() >= 0.96:
                        duplicate_contents.append(f'{prev_title} / {title}')
                        break
                normalized_bodies.append((title, norm_body))

            mins = _extract_module_minutes(m)
            if mins is not None:
                planned_minutes.append(mins)

        if duplicate_titles:
            warnings.append('Módulos com título duplicado: ' + ', '.join(dict.fromkeys(duplicate_titles)))
        if duplicate_contents:
            warnings.append('Módulos com conteúdo duplicado ou excessivamente semelhante: ' + '; '.join(dict.fromkeys(duplicate_contents)))

        # (e1) Divergência entre soma dos minutos planejados e duration_hours
        duration_hours = data.get('duration_hours')
        if isinstance(duration_hours, (int, float)) and duration_hours > 0 and planned_minutes:
            expected_minutes = round(float(duration_hours) * 60)
            total_minutes = round(sum(planned_minutes))
            if len(planned_minutes) == len(data['modules']):
                if abs(total_minutes - expected_minutes) > 5:
                    warnings.append(
                        f'Divergência entre soma dos minutos planejados ({total_minutes} min) '
                        f'e carga horária do curso ({expected_minutes} min / {duration_hours}h).'
                    )
            elif total_minutes > expected_minutes + 5:
                warnings.append(
                    f'Soma parcial dos minutos planejados ({total_minutes} min) excede '
                    f'a carga horária do curso ({expected_minutes} min / {duration_hours}h).'
                )

        # (e2) Profundidade pedagógica e densidade proporcionais à carga horária (especialmente cursos >= 6h)
        if isinstance(duration_hours, (int, float)) and (
            duration_hours >= 6
            or (duration_hours >= 4 and len(planned_minutes) == len(data['modules']) and len(data['modules']) > 0)
        ):
            total_words = sum(
                len(_strip_time_header(str(m.get('content', ''))).split())
                for m in data['modules']
                if isinstance(m, dict)
            )
            words_per_hour = total_words / float(duration_hours)
            if words_per_hour < 90:
                warnings.append(
                    f'Profundidade instrucional insuficiente para a carga horária declarada '
                    f'({duration_hours:g}h: {total_words} palavras, {words_per_hour:.1f} palavras/hora). '
                    'Aprofunde o conteúdo técnico das unidades ou reduza a carga horária.'
                )
            qs = data.get('questions') if isinstance(data.get('questions'), list) else []
            min_qs = max(4, round(float(duration_hours)))
            if len(qs) < min_qs:
                warnings.append(
                    f'Banco de questões insuficiente para a carga horária do curso '
                    f'({len(qs)} questões para {duration_hours:g}h; esperado >= {min_qs}).'
                )
            if duration_hours >= 6:
                for idx_m, m in enumerate(data['modules'], 1):
                    if not isinstance(m, dict):
                        continue
                    c_norm = normalize(str(m.get('content') or ''))
                    if 'exercicio pratico' not in c_norm and 'atividade pratica' not in c_norm:
                        warnings.append(
                            f'Curso de longa duração com módulo sem atividade prática explícita: {m.get("title", f"Módulo {idx_m}")}.'
                        )

    # (e2) Falta de paridade 1:1 entre questões da avaliação e gabarito
    if 'questions' in data and isinstance(data['questions'], list):
        questions = data['questions']
        answer_key = data.get('answer_key') if 'answer_key' in data else data.get('gabarito')
        if isinstance(answer_key, list) and len(answer_key) != len(questions):
            warnings.append(
                f'Falta de paridade 1:1 entre questões da avaliação ({len(questions)}) '
                f'e gabarito ({len(answer_key)}).'
            )
        missing_answer = 0
        missing_question = 0
        for q in questions:
            if isinstance(q, dict):
                q_text = str(q.get('question', '')).strip()
                a_text = str(q.get('answer', '')).strip()
                if not q_text:
                    missing_question += 1
                if not a_text and not isinstance(answer_key, list):
                    missing_answer += 1
            elif isinstance(q, str) and not isinstance(answer_key, list):
                missing_answer += 1
        if missing_question or missing_answer:
            warnings.append(
                f'Falta de paridade 1:1 entre questões da avaliação e gabarito '
                f'(questões incompletas: {missing_question}, respostas ausentes: {missing_answer}).'
            )

    return warnings
