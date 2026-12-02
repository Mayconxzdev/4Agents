"""Professional routine automation: authorized folder watching, automatic classification,
deduplication, revision detection, 4-domain impact analysis, deadline/pendency radar,
recurring routines, batch deliverable organization, ICS calendar, EML drafts & failure recovery.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from .autonomy import TOOL_METADATA
from .documents import ALLOWED_EXTENSIONS
from .enterprise_memory import descendants, document_node, event, scope_nodes
from .evidence import normalize
from .models import (
    AuditCheck,
    AuditPlan,
    Company,
    ConsultationJob,
    CorrectiveAction,
    Course,
    Document,
    FormTemplate,
    Indicator,
    KnowledgeNode,
    Measurement,
)


_REVISION_SUFFIX_RE = re.compile(
    r'(?:[\s._-]+(?:rev(?:isao)?|v|versao|ed(?:icao)?)[\s._-]*\d+(?:\.\d+)?)\Z',
    re.I,
)


def _state_file(folder: Path) -> Path:
    return Path(folder) / 'routine_automation.json'


def _load_state(folder: Path) -> dict[str, Any]:
    path = _state_file(folder)
    if not path.is_file():
        return {'watch_folders': [], 'recurring_routines': [], 'integrations': {}}
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(raw, dict):
            raw.setdefault('watch_folders', [])
            raw.setdefault('recurring_routines', [])
            raw.setdefault('integrations', {})
            return raw
    except Exception:
        pass
    return {'watch_folders': [], 'recurring_routines': [], 'integrations': {}}


def _save_state(folder: Path, data: dict[str, Any]) -> None:
    path = _state_file(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def canonical_doc_stem(filename: str) -> str:
    """Normalize a filename stem stripping revision markers so v1 and v2 match the same series."""
    stem = Path(filename).stem
    norm = normalize(stem)
    cleaned = _REVISION_SUFFIX_RE.sub('', norm).strip(' _-.')
    return cleaned or norm


def classify_document_kind(filename: str, text_sample: str = '') -> str:
    """Classify an incoming document into its operational SGI category.

    Prioritizes explicit document-type markers in the filename/header so a procedure
    (e.g. POP citing NR-11 or internal audits) is not misclassified by body references.
    """
    ext = Path(filename).suffix.lower()
    if ext in ('.xlsx', '.csv'):
        return 'planilha'

    name_norm = re.sub(r'[_\-./]+', ' ', normalize(Path(filename).stem)).strip()
    first_line = normalize((text_sample.splitlines()[0] if text_sample.splitlines() else '')[:200])
    header = f'{name_norm} {first_line}'.strip()

    header_rules = (
        ('procedimento', r'\b(pop|pq|it|procedimento|instrucao de trabalho|manual|politica)\b'),
        ('treinamento', r'\b(treinamento|curso|apostila|capacitacao|ementa|avaliacao de aprendizagem)\b'),
        ('auditoria', r'\b(auditoria|checklist|nao conformidade|rnc|achado)\b'),
        ('norma', r'\b(nr[-\s]?\d+|portaria|iso\s*\d+|abnt|nbr|norma|rdc)\b'),
        ('registro', r'\b(formulario|ficha|registro|inspecao|calibracao|laudo|pgr|pcmso|indicador|kpi)\b'),
    )
    for kind, pattern in header_rules:
        if re.search(pattern, name_norm):
            return kind
    for kind, pattern in header_rules:
        if re.search(pattern, header):
            return kind

    body_norm = normalize(text_sample[:1200])
    body_rules = (
        ('procedimento', r'\b(pop|procedimento operacional|instrucao de trabalho|manual da qualidade|politica)\b'),
        ('treinamento', r'\b(treinamento|curso|apostila|capacitacao|ementa|avaliacao de aprendizagem)\b'),
        ('auditoria', r'\b(auditoria|checklist|nao conformidade|rnc|achado)\b'),
        ('norma', r'\b(nr[-\s]?\d+|portaria|iso\s*\d+|abnt|nbr|norma)\b'),
        ('registro', r'\b(formulario|ficha|registro|inspecao|calibracao|laudo)\b'),
    )
    for kind, pattern in body_rules:
        if re.search(pattern, body_norm):
            return kind
    return 'geral'


# ---------------------------------------------------------------------------
# Authorized Folder Watching & Incremental Sync
# ---------------------------------------------------------------------------

def register_watch_folder(
    data_dir: Path,
    cid: int,
    folder_path: str | Path,
    *,
    scope_id: int | None = None,
    auto_trigger_impact: bool = True,
    authorized_by: str = 'consultor',
) -> dict[str, Any]:
    target = Path(folder_path).resolve()
    if not target.is_dir():
        raise ValueError(f'Pasta autorizada não encontrada: {target}')
    state = _load_state(data_dir)
    for row in state['watch_folders']:
        if row['company_id'] == cid and row.get('scope_id') == scope_id and Path(row['path']).resolve() == target:
            return row
    entry = {
        'id': f'wf-{uuid4().hex[:8]}',
        'company_id': cid,
        'scope_id': scope_id,
        'path': str(target),
        'auto_trigger_impact': bool(auto_trigger_impact),
        'authorized_by': (authorized_by or 'consultor').strip(),
        'created_at': datetime.now(timezone.utc).isoformat(),
        'last_sync_at': None,
        'seen_hashes': [],
    }
    state['watch_folders'].append(entry)
    _save_state(data_dir, state)
    return entry


def list_watch_folders(data_dir: Path, cid: int, *, scope_id: int | None = None) -> list[dict[str, Any]]:
    state = _load_state(data_dir)
    return [
        row for row in state['watch_folders']
        if row['company_id'] == cid and (scope_id is None or row.get('scope_id') == scope_id)
    ]


def _file_is_stable(path: Path) -> bool:
    try:
        s1 = path.stat().st_size
        if s1 <= 0:
            return False
        time.sleep(0.02)
        s2 = path.stat().st_size
        return s1 == s2
    except OSError:
        return False


def sync_watch_folders(service, cid: int, *, scope_id: int | None = None) -> dict[str, Any]:
    """Incrementally import, classify, deduplicate and detect new revisions in authorized folders."""
    state = _load_state(service.folder)
    watches = [
        row for row in state['watch_folders']
        if row['company_id'] == cid and (scope_id is None or row.get('scope_id') == scope_id)
    ]
    imported: list[dict[str, Any]] = []
    revisions_detected: list[dict[str, Any]] = []
    duplicates_skipped: list[str] = []
    impacts: list[dict[str, Any]] = []
    errors: list[str] = []

    for watch in watches:
        root = Path(watch['path'])
        w_scope = watch.get('scope_id')
        if not root.is_dir():
            errors.append(f'Pasta indisponível: {root}')
            continue

        # Snapshot existing current docs in scope
        with service.factory() as db:
            existing_docs = list(db.scalars(
                select(Document).where(
                    Document.company_id == cid,
                    Document.scope_id == w_scope,
                    Document.is_current.is_(True),
                )
            ))
            by_hash = {d.sha256: d for d in existing_docs}
            by_stem = {canonical_doc_stem(d.filename): d for d in existing_docs}

        candidates = sorted(
            (p for p in root.iterdir() if p.is_file() and not p.name.startswith(('~$', '.')) and p.suffix.lower() in ALLOWED_EXTENSIONS),
            key=lambda p: (p.stat().st_mtime, p.name),
        )
        for fpath in candidates:
            if not _file_is_stable(fpath):
                continue
            try:
                raw = fpath.read_bytes()
                digest = sha256(raw).hexdigest()
                if digest in by_hash:
                    duplicates_skipped.append(fpath.name)
                    continue

                stem = canonical_doc_stem(fpath.name)
                if stem in by_stem:
                    old_doc = by_stem[stem]
                    new_id = service.replace_document(cid, old_doc.id, str(fpath), scope_id=w_scope)
                    cat = classify_document_kind(fpath.name)
                    with service.factory() as db:
                        new_doc = db.get(Document, new_id)
                        if new_doc:
                            new_doc.category = cat
                            db.commit()
                    rev_info = {
                        'filename': fpath.name,
                        'old_document_id': old_doc.id,
                        'new_document_id': new_id,
                        'category': cat,
                        'watch_id': watch['id'],
                    }
                    revisions_detected.append(rev_info)
                    with service.factory() as db:
                        new_obj = db.get(Document, new_id)
                        if new_obj:
                            by_hash[digest] = new_obj
                            by_stem[stem] = new_obj
                    if watch.get('auto_trigger_impact', True):
                        imp = analyze_document_impacts_service(service, cid, new_id, scope_id=w_scope)
                        impacts.append(imp)
                else:
                    doc_id = service.import_file(cid, str(fpath), scope_id=w_scope)
                    with service.factory() as db:
                        d_obj = db.get(Document, doc_id)
                        cat = classify_document_kind(fpath.name, (d_obj.extracted_text if d_obj else '') or '')
                        if d_obj:
                            d_obj.category = cat
                            db.commit()
                            by_hash[digest] = d_obj
                            by_stem[stem] = d_obj
                    imported.append({'filename': fpath.name, 'document_id': doc_id, 'category': cat, 'watch_id': watch['id']})
            except Exception as exc:
                errors.append(f'{fpath.name}: {exc}')

        watch['last_sync_at'] = datetime.now(timezone.utc).isoformat()
    _save_state(service.folder, state)

    return {
        'folders_checked': len(watches),
        'imported': imported,
        'revisions_detected': revisions_detected,
        'duplicates_skipped': duplicates_skipped,
        'impacts': impacts,
        'errors': errors,
    }


# ---------------------------------------------------------------------------
# Automatic 4-Domain Impact Analysis on Document Revision
# ---------------------------------------------------------------------------

def analyze_document_impacts(db, cid: int, doc_id: int, *, scope_id: int | None = None) -> dict[str, Any]:
    """Identify impacts of a document (or its revision) across all 4 Portal SGI domains."""
    doc = db.get(Document, doc_id)
    if not doc or doc.company_id != cid or doc.scope_id != scope_id:
        raise ValueError('Documento fora do escopo selecionado.')

    series_id = doc.series_id or doc.id
    series_docs = list(db.scalars(
        select(Document).where(
            Document.company_id == cid,
            Document.scope_id == scope_id,
            Document.series_id == series_id,
        ).order_by(Document.revision_index)
    )) or [doc]
    series_doc_ids = {d.id for d in series_docs}
    old_doc_ids = series_doc_ids - {doc.id}
    stem_tokens = {w for w in re.findall(r'[a-z0-9]{4,}', canonical_doc_stem(doc.filename))}
    title_tokens = {w for w in re.findall(r'[a-z0-9]{4,}', normalize(doc.title or ''))}
    keywords = stem_tokens | title_tokens

    # 1. Knowledge graph descendants of previous revisions
    stale_nodes: list[dict[str, Any]] = []
    for old_d in series_docs:
        if old_d.id == doc.id:
            continue
        try:
            old_node = document_node(db, old_d)
            desc_ids = descendants(db, old_node)
            for kn in db.scalars(
                scope_nodes(cid, scope_id).where(
                    KnowledgeNode.id.in_(desc_ids),
                    KnowledgeNode.id != old_node.id,
                )
            ):
                stale_nodes.append({'id': kn.id, 'identity': kn.identity, 'kind': kn.kind, 'title': kn.title, 'stale': bool(kn.stale)})
        except Exception:
            pass

    # 2. Impacted Jobs (procedures, processes, NRs, courses, BI, etc.)
    impacted_jobs: list[dict[str, Any]] = []
    for j in db.scalars(
        select(ConsultationJob)
        .where(ConsultationJob.company_id == cid, ConsultationJob.scope_id == scope_id)
        .order_by(ConsultationJob.id.desc())
        .limit(80)
    ):
        j_docs = set((j.options or {}).get('document_ids') or [])
        if j_docs & old_doc_ids:
            tools_in_job = [r.get('tool') for r in (j.results or []) if r.get('tool')]
            impacted_jobs.append({
                'job_id': j.id,
                'request': j.request_text[:120],
                'tools': tools_in_job,
                'status': j.status,
                'can_replay': j.status in ('aguardando revisão', 'pausado'),
            })

    # 3. Impacted Audits
    impacted_audits: list[dict[str, Any]] = []
    for plan in db.scalars(select(AuditPlan).where(AuditPlan.company_id == cid, AuditPlan.scope_id == scope_id)):
        checks = list(db.scalars(select(AuditCheck).where(AuditCheck.plan_id == plan.id)))
        linked = [c for c in checks if c.document_id in old_doc_ids or any(kw in normalize(c.question + ' ' + (c.criterion or '')) for kw in keywords)]
        if linked:
            impacted_audits.append({
                'plan_id': plan.id,
                'title': plan.title,
                'impacted_checks_count': len(linked),
                'check_ids': [c.id for c in linked[:15]],
            })

    # 4. Impacted Courses (Agent 04)
    impacted_courses: list[dict[str, Any]] = []
    for crs in db.scalars(select(Course).where(Course.company_id == cid, Course.scope_id == scope_id)):
        hay = normalize(f'{crs.title} {crs.references} {crs.objectives}')
        if any(str(oid) in (crs.references or '') for oid in old_doc_ids) or (
            keywords and sum(1 for kw in keywords if kw in hay) >= min(2, len(keywords))
        ):
            impacted_courses.append({
                'course_id': crs.id,
                'title': crs.title,
                'duration_hours': crs.duration_hours,
                'reason': 'Curso referencia documento ou tema da série revisada.',
            })

    # 5. Impacted Forms & Indicators (Agent 03)
    impacted_forms: list[dict[str, Any]] = []
    for fm in db.scalars(select(FormTemplate).where(FormTemplate.company_id == cid, FormTemplate.scope_id == scope_id)):
        if keywords and sum(1 for kw in keywords if kw in normalize(fm.title + ' ' + json.dumps(fm.schema or {}, ensure_ascii=False))) >= min(2, len(keywords)):
            impacted_forms.append({'form_id': fm.id, 'title': fm.title})

    impacted_indicators: list[dict[str, Any]] = []
    for ind in db.scalars(select(Indicator).where(Indicator.company_id == cid, Indicator.scope_id == scope_id)):
        if any(f'Doc #{oid}' in (ind.formula_note or '') for oid in old_doc_ids):
            impacted_indicators.append({'indicator_id': ind.id, 'name': ind.name})

    # 6. Event-driven recommended actions
    event_actions: list[dict[str, Any]] = []
    for ij in impacted_jobs:
        event_actions.append({
            'action_type': 'replay_affected_job',
            'target_id': ij['job_id'],
            'domain': 'coordenador',
            'description': f"Atualizar seletivamente trabalho #{ij['job_id']} ({', '.join(ij['tools'])}) após nova revisão de {doc.filename}.",
        })
    for ia in impacted_audits:
        event_actions.append({
            'action_type': 'review_audit_checks',
            'target_id': ia['plan_id'],
            'domain': 'agente_01_iso',
            'description': f"Reavaliar {ia['impacted_checks_count']} verificação(ões) da auditoria '{ia['title']}'.",
        })
    for ic in impacted_courses:
        event_actions.append({
            'action_type': 'revise_course',
            'target_id': ic['course_id'],
            'domain': 'agente_04_ensino',
            'description': f"Revisar conteúdo do curso '{ic['title']}' alinhado à nova revisão documental.",
        })
    for ii in impacted_indicators:
        event_actions.append({
            'action_type': 'recalculate_indicator',
            'target_id': ii['indicator_id'],
            'domain': 'agente_03_dados',
            'description': f"Recalcular indicador '{ii['name']}' com a nova revisão da planilha.",
        })

    return {
        'document_id': doc.id,
        'filename': doc.filename,
        'title': doc.title,
        'revision_index': doc.revision_index,
        'series_id': series_id,
        'previous_document_ids': sorted(old_doc_ids),
        'stale_graph_nodes': stale_nodes,
        'impacted_jobs': impacted_jobs,
        'impacted_audits': impacted_audits,
        'impacted_courses': impacted_courses,
        'impacted_forms': impacted_forms,
        'impacted_indicators': impacted_indicators,
        'event_actions': event_actions,
        'total_impacts': len(impacted_jobs) + len(impacted_audits) + len(impacted_courses) + len(impacted_forms) + len(impacted_indicators) + len(stale_nodes),
    }


def analyze_document_impacts_service(service, cid: int, doc_id: int, *, scope_id: int | None = None) -> dict[str, Any]:
    with service.factory() as db:
        return analyze_document_impacts(db, cid, doc_id, scope_id=scope_id)


# ---------------------------------------------------------------------------
# Pendencies, Deadlines & Recurring Routines Radar
# ---------------------------------------------------------------------------

def _parse_iso_date(text: str) -> date | None:
    s = (text or '').strip()[:10]
    if not s:
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def add_recurring_routine(
    data_dir: Path,
    cid: int,
    title: str,
    request_text: str,
    cadence_days: int,
    next_due_date: str,
    *,
    scope_id: int | None = None,
) -> dict[str, Any]:
    if not title.strip() or not request_text.strip():
        raise ValueError('Informe título e solicitação da rotina recorrente.')
    if int(cadence_days) < 1:
        raise ValueError('A periodicidade deve ser de pelo menos 1 dia.')
    if _parse_iso_date(next_due_date) is None:
        raise ValueError('Informe a próxima data no formato AAAA-MM-DD.')
    state = _load_state(data_dir)
    item = {
        'id': f'rot-{uuid4().hex[:8]}',
        'company_id': cid,
        'scope_id': scope_id,
        'title': title.strip()[:160],
        'request_text': request_text.strip(),
        'cadence_days': int(cadence_days),
        'next_due_date': next_due_date.strip()[:10],
        'last_run_job_id': None,
        'last_run_at': None,
    }
    state['recurring_routines'].append(item)
    _save_state(data_dir, state)
    return item


def list_recurring_routines(data_dir: Path, cid: int, *, scope_id: int | None = None) -> list[dict[str, Any]]:
    state = _load_state(data_dir)
    return [
        r for r in state['recurring_routines']
        if r['company_id'] == cid and (scope_id is None or r.get('scope_id') == scope_id)
    ]


def mark_routine_prepared(data_dir: Path, routine_id: str, job_id: int, *, reference_date: date | None = None) -> dict[str, Any] | None:
    state = _load_state(data_dir)
    today = reference_date or date.today()
    for r in state['recurring_routines']:
        if r['id'] == routine_id:
            r['last_run_job_id'] = job_id
            r['last_run_at'] = datetime.now(timezone.utc).isoformat()
            r['next_due_date'] = (today + timedelta(days=int(r['cadence_days']))).isoformat()
            _save_state(data_dir, state)
            return r
    return None


def build_routine_radar(
    db,
    data_dir: Path,
    cid: int,
    *,
    scope_id: int | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Consolidate overdue actions, pending audits, NR deadlines, stale nodes, courses & recurring jobs."""
    today = reference_date or date.today()
    soon_cutoff = today + timedelta(days=15)

    overdue_actions: list[dict[str, Any]] = []
    upcoming_actions: list[dict[str, Any]] = []
    efficacy_pending: list[dict[str, Any]] = []
    for act in db.scalars(select(CorrectiveAction).where(CorrectiveAction.company_id == cid, CorrectiveAction.scope_id == scope_id)):
        if act.status != 'encerrada':
            due = _parse_iso_date(act.due_date)
            row = {'id': act.id, 'title': act.title, 'owner': act.owner, 'due_date': act.due_date, 'status': act.status}
            if due and due < today:
                overdue_actions.append(row)
            elif due and due <= soon_cutoff:
                upcoming_actions.append(row)
            if not act.efficacy_verified:
                efficacy_pending.append(row)

    unverified_audits: list[dict[str, Any]] = []
    for chk in db.scalars(select(AuditCheck).where(AuditCheck.company_id == cid, AuditCheck.scope_id == scope_id, AuditCheck.outcome == 'não verificado')):
        unverified_audits.append({'check_id': chk.id, 'plan_id': chk.plan_id, 'question': chk.question[:120]})

    nr_deadlines: list[dict[str, Any]] = []
    for node in db.scalars(scope_nodes(cid, scope_id).where(KnowledgeNode.identity.like('nr_decision:%'))):
        due_str = str((node.payload or {}).get('due_date') or '')
        due = _parse_iso_date(due_str)
        if due and due <= soon_cutoff:
            nr_deadlines.append({
                'nr_code': node.identity.split(':', 1)[1],
                'decision': (node.payload or {}).get('decision', ''),
                'due_date': due_str,
                'overdue': due < today,
            })

    stale_artifacts = [
        {'id': n.id, 'identity': n.identity, 'title': n.title}
        for n in db.scalars(
            scope_nodes(cid, scope_id).where(KnowledgeNode.kind == 'artefato', KnowledgeNode.stale.is_(True))
        )
    ]

    reviewed_course_ids = {
        n.identity.split(':', 1)[1]
        for n in db.scalars(scope_nodes(cid, scope_id).where(KnowledgeNode.identity.like('course_review:%')))
        if (n.payload or {}).get('status') == 'aprovado pelo instrutor'
    }
    courses_pending_review = [
        {'course_id': c.id, 'title': c.title, 'duration_hours': c.duration_hours}
        for c in db.scalars(select(Course).where(Course.company_id == cid, Course.scope_id == scope_id))
        if str(c.id) not in reviewed_course_ids
    ]

    indicators_off_target: list[dict[str, Any]] = []
    for ind in db.scalars(select(Indicator).where(Indicator.company_id == cid, Indicator.scope_id == scope_id)):
        if ind.target is None:
            continue
        latest = db.scalar(select(Measurement).where(Measurement.indicator_id == ind.id).order_by(Measurement.period.desc()).limit(1))
        if latest and latest.value < ind.target:
            indicators_off_target.append({
                'indicator_id': ind.id,
                'name': ind.name,
                'period': latest.period,
                'value': latest.value,
                'target': ind.target,
                'unit': ind.unit,
            })

    recurring = list_recurring_routines(data_dir, cid, scope_id=scope_id)
    due_routines = [
        r for r in recurring
        if (d := _parse_iso_date(r.get('next_due_date', ''))) is not None and d <= soon_cutoff
    ]

    calendar_items: list[dict[str, str]] = []
    for a in overdue_actions + upcoming_actions:
        if a.get('due_date'):
            calendar_items.append({'date': a['due_date'], 'summary': f"[Ação 5W2H] {a['title']}", 'description': f"Responsável: {a.get('owner') or 'A definir'}"})
    for nr in nr_deadlines:
        calendar_items.append({'date': nr['due_date'], 'summary': f"[SST {nr['nr_code']}] Adequação normativa", 'description': nr['decision']})
    for rt in due_routines:
        calendar_items.append({'date': rt['next_due_date'], 'summary': f"[Rotina SGI] {rt['title']}", 'description': rt['request_text']})

    return {
        'reference_date': today.isoformat(),
        'overdue_actions': overdue_actions,
        'upcoming_actions': upcoming_actions,
        'efficacy_pending_count': len(efficacy_pending),
        'unverified_audits_count': len(unverified_audits),
        'unverified_audits': unverified_audits[:20],
        'nr_deadlines': nr_deadlines,
        'stale_artifacts': stale_artifacts,
        'courses_pending_review': courses_pending_review,
        'indicators_off_target': indicators_off_target,
        'recurring_routines': recurring,
        'due_routines': due_routines,
        'calendar_items': calendar_items,
        'total_alerts': (
            len(overdue_actions)
            + len(nr_deadlines)
            + len(stale_artifacts)
            + len(indicators_off_target)
            + len(due_routines)
        ),
    }


# ---------------------------------------------------------------------------
# Optional Integrations: RFC 5545 .ICS Calendar, .EML Draft & Organized Batches
# ---------------------------------------------------------------------------

def generate_deadlines_ics(company_name: str, calendar_items: list[dict[str, str]]) -> str:
    """Generate a standards-compliant RFC 5545 .ics calendar file for Outlook/Google/Windows Calendar."""
    now_stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//Portal SGI//Rotina Consultoria//PT-BR',
        'CALSCALE:GREGORIAN',
        f'X-WR-CALNAME:Portal SGI - {company_name}',
    ]
    for idx, item in enumerate(calendar_items, 1):
        d = _parse_iso_date(item.get('date', ''))
        if d is None:
            continue
        dt_start = d.strftime('%Y%m%d')
        dt_end = (d + timedelta(days=1)).strftime('%Y%m%d')
        summary = str(item.get('summary') or 'Prazo SGI').replace('\n', ' ')
        desc = str(item.get('description') or '').replace('\n', '\\n')
        lines.extend([
            'BEGIN:VEVENT',
            f'UID:portal-sgi-{dt_start}-{idx}@local',
            f'DTSTAMP:{now_stamp}',
            f'DTSTART;VALUE=DATE:{dt_start}',
            f'DTEND;VALUE=DATE:{dt_end}',
            f'SUMMARY:{summary}',
            f'DESCRIPTION:{desc}',
            'END:VEVENT',
        ])
    lines.append('END:VCALENDAR')
    return '\r\n'.join(lines) + '\r\n'


def generate_review_email_eml(company_name: str, review_summary: dict[str, Any], recipient: str = '') -> bytes:
    """Generate a local RFC 5322 .eml review draft requiring explicit human approval before sending."""
    msg = EmailMessage()
    msg['Subject'] = f"[Portal SGI] Revisão Consolidada — {company_name} (Trabalho #{review_summary.get('job_id')})"
    msg['From'] = 'portal-sgi@local.invalid'
    msg['To'] = recipient or 'destinatario-a-confirmar@empresa.local'
    msg['X-Portal-SGI-External-Approval'] = 'PENDENTE_APROVACAO_HUMANA'

    dom_lines = []
    for dom, items in (review_summary.get('deliverables_by_domain') or {}).items():
        dom_lines.append(f'- {dom}: ' + ', '.join(it['label'] for it in items))

    body = (
        f"RASCUNHO DE COMUNICADO — REVISÃO E APROVAÇÃO HUMANA OBRIGATÓRIA ANTES DO ENVIO\n\n"
        f"Empresa: {company_name}\n"
        f"Trabalho #{review_summary.get('job_id')}: {review_summary.get('request')}\n"
        f"Status: {review_summary.get('status')}\n\n"
        f"Entregas consolidadas por domínio:\n" + ('\n'.join(dom_lines) or '- Nenhuma') + "\n\n"
        f"Vínculos cruzados entre agentes: {len(review_summary.get('cross_domain_links') or [])}\n"
        f"Itens prontos para incorporação: {len(review_summary.get('pending_incorporations') or [])}\n"
        f"Alertas de qualidade: {len(review_summary.get('quality_warnings') or [])}\n"
    )
    msg.set_content(body)
    return msg.as_bytes()


def external_integrations_catalog() -> list[dict[str, Any]]:
    """Structured catalog of optional integrations with explicit permission/privacy boundaries."""
    return [
        {
            'id': 'local_shared_folders',
            'name': 'Pastas locais e compartilhamentos SMB/OneDrive/SharePoint sincronizados',
            'mode': 'nativo_local',
            'available': True,
            'requires_external_approval': False,
            'privacy': 'local (zero envio externo)',
        },
        {
            'id': 'calendar_ics',
            'name': 'Agenda de prazos e rotinas (.ics RFC 5545 — Outlook / Google / Windows)',
            'mode': 'exportacao_estruturada',
            'available': True,
            'requires_external_approval': False,
            'privacy': 'arquivo local gerado sob demanda',
        },
        {
            'id': 'email_eml_smtp',
            'name': 'Rascunho de e-mail (.eml) e envio SMTP opcional',
            'mode': 'rascunho_local_com_aprovacao',
            'available': True,
            'requires_external_approval': True,
            'privacy': 'nenhum envio automático sem aprovação explícita',
        },
        {
            'id': 'spreadsheets_erp_bridge',
            'name': 'Planilhas corporativas (.xlsx/.csv) e exportação JSON estruturada para ERP',
            'mode': 'exportacao_estruturada',
            'available': True,
            'requires_external_approval': True,
            'privacy': 'dados confidenciais permanecem locais',
        },
    ]


_DOMAIN_FOLDER_MAP = {
    'agente_01_iso': '01-Qualidade-e-ISO',
    'agente_02_sst': '02-Seguranca-e-NRs',
    'agente_03_dados': '03-Documentos-Dados-e-BI',
    'agente_04_ensino': '04-Capacitacao-e-Treinamentos',
    'coordenador': '00-Resumo-Executivo-e-Revisao',
}


def organize_job_deliverables(
    service,
    cid: int,
    jid: int,
    target_dir: str | Path | None = None,
    *,
    scope_id: int | None = None,
    include_ics: bool = True,
    include_eml_draft: bool = True,
) -> dict[str, Any]:
    """Organize all job outputs into clean domain folders with executive index, ICS & EML draft."""
    from .routine_coordinator import build_consolidated_review

    extracted = service.export_job_to_folder(cid, jid, target_dir=target_dir, scope_id=scope_id)
    base_dir = Path(extracted['folder'])
    organized_dir = base_dir / 'Entregas-Organizadas'
    organized_dir.mkdir(parents=True, exist_ok=True)

    with service.factory() as db:
        company = db.get(Company, cid)
        job = db.get(ConsultationJob, jid)
        review_summary = build_consolidated_review(db, company, job)
        radar = build_routine_radar(db, service.folder, cid, scope_id=scope_id)

    summary_dir = organized_dir / '00-Resumo-Executivo-e-Revisao'
    summary_dir.mkdir(parents=True, exist_ok=True)

    moved_map: dict[str, list[str]] = {}
    for rel in extracted.get('files') or []:
        src = base_dir / rel
        if not src.is_file():
            continue
        parts = Path(rel).parts
        folder_name = '00-Resumo-Executivo-e-Revisao'
        if len(parts) >= 2 and re.match(r'^\d{2}-', parts[0]):
            tool_name = parts[0].split('-', 1)[1]
            ag = (TOOL_METADATA.get(tool_name) or {}).get('agent', 'coordenador')
            folder_name = _DOMAIN_FOLDER_MAP.get(ag, '00-Resumo-Executivo-e-Revisao')
        dst_dir = organized_dir / folder_name
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst_file = dst_dir / (f'{parts[0]}__{parts[-1]}' if len(parts) >= 2 else src.name)
        dst_file.write_bytes(src.read_bytes())
        moved_map.setdefault(folder_name, []).append(dst_file.name)

    (summary_dir / 'revisao-consolidada.json').write_text(
        json.dumps(review_summary, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    moved_map.setdefault('00-Resumo-Executivo-e-Revisao', []).append('revisao-consolidada.json')

    if include_ics:
        ics_txt = generate_deadlines_ics(company.name, radar.get('calendar_items') or [])
        (summary_dir / 'agenda-prazos-sgi.ics').write_text(ics_txt, encoding='utf-8')
        moved_map['00-Resumo-Executivo-e-Revisao'].append('agenda-prazos-sgi.ics')

    if include_eml_draft:
        eml_raw = generate_review_email_eml(company.name, review_summary)
        (summary_dir / 'rascunho-comunicado-revisao.eml').write_bytes(eml_raw)
        moved_map['00-Resumo-Executivo-e-Revisao'].append('rascunho-comunicado-revisao.eml')

    index_lines = [
        f'ÍNDICE DE ENTREGAS ORGANIZADAS — {company.name} (Trabalho #{jid})',
        '=' * 68,
        '',
    ]
    for dom_folder, files in sorted(moved_map.items()):
        index_lines.append(f'[{dom_folder}] ({len(files)} arquivo(s))')
        for fn in sorted(files):
            index_lines.append(f'  - {fn}')
        index_lines.append('')
    (summary_dir / 'INDICE-ENTREGAS.txt').write_text('\n'.join(index_lines), encoding='utf-8')

    return {
        'organized_folder': str(organized_dir),
        'domains': {k: sorted(v) for k, v in moved_map.items()},
        'total_files': sum(len(v) for v in moved_map.values()),
        'review_summary': review_summary,
    }


# ---------------------------------------------------------------------------
# Operational Failure Diagnosis & Recovery
# ---------------------------------------------------------------------------

def diagnose_job_failure(service, cid: int, jid: int, *, scope_id: int | None = None) -> dict[str, Any]:
    with service.factory() as db:
        job = db.get(ConsultationJob, jid)
        if not job or job.company_id != cid or job.scope_id != scope_id:
            raise ValueError('Trabalho fora do escopo selecionado.')
        steps = list(job.steps or [])
        completed_tools = [r.get('tool') for r in (job.results or [])]
        remaining_tools = steps[job.cursor:]
        return {
            'job_id': job.id,
            'status': job.status,
            'cursor': job.cursor,
            'total_steps': len(steps),
            'completed_tools': completed_tools,
            'remaining_tools': remaining_tools,
            'failed_step': remaining_tools[0] if remaining_tools else None,
            'last_error': job.last_error or '',
            'checkpoints_saved': list(((job.options or {}).get('course_checkpoints') or {}).keys()),
            'decision_log': list((job.options or {}).get('decision_log') or []),
            'can_resume': job.status in ('pausado', 'em andamento', 'aguardando aprovação') and job.cursor < len(steps),
            'preserved_valid_results': len(job.results or []),
        }


def recover_job(service, cid: int, jid: int, *, scope_id: int | None = None) -> dict[str, Any]:
    diag = diagnose_job_failure(service, cid, jid, scope_id=scope_id)
    if not diag['can_resume']:
        return {'recovered': False, 'reason': 'Trabalho não está pausado com etapas pendentes.', 'diagnosis': diag}
    service.resume(cid, jid, scope_id=scope_id)
    return {'recovered': True, 'action': 'resumed_from_cursor', 'resumed_at_cursor': diag['cursor'], 'diagnosis': diag}
