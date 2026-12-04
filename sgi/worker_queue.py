"""Durable worker sub-tasks on the existing SQLite database.

A worker task belongs to a consultation job (company/scope), is claimed under a
lease inside ``BEGIN IMMEDIATE`` and produces checksummed artifacts in a staged
folder. The Portal keeps the acervo; the worker only sees the authorized copy.
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4
import json
import shutil

from sqlalchemy import func, select, text

from .models import Company, ConsultationJob, WorkerTask
from .worker_protocol import (
    PROTOCOL_VERSION, Envelope, PolicyRefusal, Receipt, WorkerCancelled,
    WorkerError, file_checksum, load_or_create_secret, task_identity, utc_now,
)
from .worker_engine import render_pdf

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_ATTEMPTS = 3
STAGING = Path('worker') / 'staging'


def _root(folder: Path) -> Path:
    root = Path(folder).resolve() / STAGING
    root.mkdir(parents=True, exist_ok=True)
    return root


def staging_dir(folder: Path, task: WorkerTask) -> Path:
    return Path(folder).resolve() / STAGING / task.input_name


def _public(task: WorkerTask) -> dict:
    return {
        'id': task.id, 'company_id': task.company_id, 'scope_id': task.scope_id,
        'job_id': task.job_id, 'node': task.node, 'capability': task.capability,
        'attempt': task.attempt, 'status': task.status, 'privacy': task.privacy,
        'authorized': task.authorized, 'input_sha256': task.input_sha256,
        'input_name': task.input_name, 'dpi': task.dpi, 'max_pages': task.max_pages,
        'progress': dict(task.progress or {}), 'result': dict(task.result or {}),
        'last_error': task.last_error, 'expires_at': task.expires_at.isoformat() if task.expires_at else None,
    }


def _envelope_path(folder: Path, task: WorkerTask) -> Path:
    return staging_dir(folder, task) / 'envelope.json'


def _write_envelope(folder: Path, task: WorkerTask, input_path: Path) -> Envelope:
    envelope = Envelope(
        task_id=task_identity(task.company_id, task.job_id, task.node, task.attempt, task.input_sha256),
        company_id=task.company_id, scope_id=task.scope_id, job_id=task.job_id,
        node=task.node, capability=task.capability, attempt=task.attempt,
        privacy=task.privacy, dpi=task.dpi, max_pages=task.max_pages,
        input_name=input_path.name, input_sha256=task.input_sha256,
        expires_at=task.expires_at,
    ).sign(load_or_create_secret(folder))
    _envelope_path(folder, task).write_text(
        envelope.model_dump_json(indent=2), encoding='utf-8')
    return envelope


def enqueue(factory, folder, *, company_id, job_id, node, source, scope_id=None,
            authorized=False, privacy='internal', dpi=144, max_pages=30,
            ttl_hours=24) -> dict:
    """Stage an authorized copy and create one idempotent worker task."""
    source = Path(source)
    if not authorized:
        raise PolicyRefusal('Envio ao worker exige autorizacao explicita.')
    if privacy == 'private':
        raise PolicyRefusal('Documento privado nao pode ser enviado ao worker.')
    if privacy not in ('public', 'internal'):
        raise PolicyRefusal('Classificacao de privacidade desconhecida.')
    if not isinstance(dpi, int) or not 72 <= dpi <= 300:
        raise PolicyRefusal('DPI fora da faixa permitida (72 a 300).')
    if not isinstance(max_pages, int) or not 1 <= max_pages <= 200:
        raise PolicyRefusal('Limite de paginas fora da faixa permitida (1 a 200).')
    if not source.is_file():
        raise FileNotFoundError(str(source))
    if source.stat().st_size > MAX_INPUT_BYTES:
        raise PolicyRefusal('Arquivo acima do limite permitido para o worker.')

    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        company = db.get(Company, company_id)
        job = db.get(ConsultationJob, job_id)
        if company is None or job is None or job.company_id != company_id:
            raise PolicyRefusal('Trabalho nao pertence a empresa informada.')
        if scope_id is not None and job.scope_id != scope_id:
            raise PolicyRefusal('Trabalho fora do escopo selecionado.')
        digest = file_checksum(source)
        existing = db.scalar(select(WorkerTask).where(
            WorkerTask.company_id == company_id, WorkerTask.job_id == job_id,
            WorkerTask.node == node, WorkerTask.status.in_(('queued', 'running', 'done'))))
        if existing is not None:
            return _public(existing)

        identifier = uuid4().hex
        relative = Path(str(company_id)) / identifier
        target_dir = _root(folder) / relative
        target_dir.mkdir(parents=True, exist_ok=False)
        input_name = 'input.pdf'
        shutil.copyfile(source, target_dir / input_name)
        if file_checksum(target_dir / input_name) != digest:
            shutil.rmtree(target_dir, ignore_errors=True)
            raise PolicyRefusal('Copia para o worker nao confere com o original.')

        task = WorkerTask(
            company_id=company_id, scope_id=job.scope_id, job_id=job_id, node=node,
            capability='pdf_rasterize', status='queued', privacy=privacy,
            authorized=True, dpi=dpi, max_pages=max_pages,
            input_name=str(relative).replace('\\', '/'),
            input_sha256=digest, progress={'stage': 'na fila', 'percent': 0},
            expires_at=utc_now() + timedelta(hours=ttl_hours),
        )
        db.add(task)
        db.flush()
        _write_envelope(folder, task, target_dir / input_name)
        db.commit()
        return _public(task)


def claim_next(factory, worker_id, *, lease_seconds=90, company_id=None) -> dict | None:
    """Claim one queued task, recovering stale leases atomically."""
    now = utc_now()
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        stale = db.scalars(select(WorkerTask).where(
            WorkerTask.status.in_(('leased', 'running')),
            WorkerTask.lease_expires_at.is_not(None),
            WorkerTask.lease_expires_at < now)).all()
        for task in stale:
            task.status = 'queued'
            task.lease_owner = ''
            task.lease_expires_at = None
            task.last_error = 'lease_expirado'
            task.progress = {**(task.progress or {}), 'stage': 'recolocada na fila', 'percent': 0}
        db.flush()
        query = select(WorkerTask).where(WorkerTask.status == 'queued')
        if company_id is not None:
            query = query.where(WorkerTask.company_id == company_id)
        task = db.scalar(query.order_by(WorkerTask.id))
        if task is None:
            db.commit()
            return None
        task.status = 'running'
        task.lease_owner = worker_id
        task.lease_expires_at = now + timedelta(seconds=lease_seconds)
        task.progress = {**(task.progress or {}), 'stage': 'reivindicada', 'percent': 1}
        db.commit()
        return _public(task)


def heartbeat(factory, task_id, worker_id, *, lease_seconds=90, progress=None) -> bool:
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        task = db.get(WorkerTask, task_id)
        if task is None or task.status != 'running' or task.lease_owner != worker_id:
            db.rollback()
            return False
        task.lease_expires_at = utc_now() + timedelta(seconds=lease_seconds)
        if progress is not None:
            task.progress = progress
        db.commit()
        return True


def _cancelled(factory, task_id) -> bool:
    with factory() as db:
        task = db.get(WorkerTask, task_id)
        return task is None or task.status == 'cancelled'


def cancel_task(factory, folder, task_id, *, company_id=None) -> dict:
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        task = db.get(WorkerTask, task_id)
        if task is None or (company_id is not None and task.company_id != company_id):
            raise PolicyRefusal('Tarefa inexistente nesta empresa.')
        if task.status in ('done', 'failed', 'expired'):
            db.commit()
            return _public(task)
        task.status = 'cancelled'
        task.lease_owner = ''
        task.lease_expires_at = None
        task.progress = {**(task.progress or {}), 'stage': 'cancelada', 'percent': 0}
        shutil.rmtree(staging_dir(folder, task), ignore_errors=True)
        db.commit()
        return _public(task)


def _matching_receipt(folder: Path, task: WorkerTask, receipt: Receipt) -> bool:
    base = staging_dir(folder, task) / 'out'
    try:
        for artifact in receipt.artifacts:
            path = base / artifact.name
            if not path.is_file() or path.stat().st_size != artifact.bytes:
                return False
            if file_checksum(path) != artifact.sha256:
                return False
        return bool(receipt.artifacts)
    except OSError:
        return False


def complete_task(factory, folder, task_id, receipt: Receipt) -> dict:
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        task = db.get(WorkerTask, task_id)
        if task is None:
            raise PolicyRefusal('Tarefa inexistente.')
        if task.status == 'done' and dict(task.result or {}).get('receipt') == receipt.model_dump(mode='json'):
            db.commit()
            return _public(task)
        if task.status == 'cancelled' or not _matching_receipt(folder, task, receipt):
            raise PolicyRefusal('Recibo nao confere com os artefatos entregues.')
        task.status = 'done'
        task.lease_owner = ''
        task.lease_expires_at = None
        task.result = {'receipt': receipt.model_dump(mode='json'),
                       'artifacts': receipt.model_dump(mode='json')['artifacts']}
        task.progress = {'stage': 'concluida', 'percent': 100, 'pages_done': receipt.pages_done}
        task.last_error = ''
        (staging_dir(folder, task) / 'input.pdf').unlink(missing_ok=True)
        db.commit()
        return _public(task)


def fail_task(factory, folder, task_id, error: WorkerError, *, retry=True) -> dict:
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        task = db.get(WorkerTask, task_id)
        if task is None:
            raise PolicyRefusal('Tarefa inexistente.')
        if task.status == 'cancelled':
            db.commit()
            return _public(task)
        task.last_error = error.code
        if retry and task.attempt < MAX_ATTEMPTS and error.code in (
                'transport', 'timeout', 'checksum_mismatch', 'worker_crash'):
            task.attempt += 1
            task.status = 'queued'
            task.lease_owner = ''
            task.lease_expires_at = None
            task.progress = {'stage': f'nova tentativa {task.attempt}', 'percent': 0}
            task.result = {}
            _write_envelope(folder, task, staging_dir(folder, task) / 'input.pdf')
        else:
            task.status = 'failed'
            task.lease_owner = ''
            task.lease_expires_at = None
            task.progress = {**(task.progress or {}), 'stage': 'falhou', 'percent': 0}
            shutil.rmtree(staging_dir(folder, task) / 'out', ignore_errors=True)
        db.commit()
        return _public(task)


def process_claimed(factory, folder, task: dict, *, worker_id='local-worker') -> dict:
    """Run one claimed task: verify HMAC/checksum, render pages, persist receipt."""
    with factory() as db:
        record = db.get(WorkerTask, task['id'])
        if record is None:
            raise PolicyRefusal('Tarefa inexistente.')
        if record.status != 'running' or record.lease_owner != worker_id:
            raise PolicyRefusal('Tarefa sem lease deste worker.')
        base = staging_dir(folder, record)
        input_path = base / 'input.pdf'
        envelope = Envelope.model_validate_json(_envelope_path(folder, record).read_text(encoding='utf-8'))
        secret = load_or_create_secret(folder)
        if not envelope.verified(secret):
            return fail_task(factory, folder, record.id, WorkerError('checksum_mismatch', 'HMAC invalido.'))
        if envelope.task_id != task_identity(record.company_id, record.job_id, record.node,
                                             record.attempt, record.input_sha256):
            return fail_task(factory, folder, record.id, WorkerError('checksum_mismatch', 'Identidade divergente.'))
        if envelope.expired():
            return fail_task(factory, folder, record.id, WorkerError('expired', 'Tarefa expirada.'), retry=False)
        if not input_path.is_file() or file_checksum(input_path) != record.input_sha256:
            return fail_task(factory, folder, record.id, WorkerError('checksum_mismatch', 'Entrada alterada.'))
        dpi, max_pages = envelope.dpi, envelope.max_pages
        company_id, scope_id, job_id = record.company_id, record.scope_id, record.job_id

    out_dir = base / 'out'
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    started = utc_now()

    def on_progress(stage, percent, pages_done):
        with factory() as db:
            db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
            current = db.get(WorkerTask, task['id'])
            if current is None or current.status != 'running':
                db.rollback()
                return
            current.progress = {'stage': stage, 'percent': percent, 'pages_done': pages_done}
            job = db.get(ConsultationJob, current.job_id)
            if job is not None and job.status == 'executando' and job.company_id == company_id:
                job.progress = {'step_index': job.cursor, 'total_steps': len(job.steps),
                                'tool': job.steps[job.cursor] if job.cursor < len(job.steps) else current.node,
                                'stage': stage, 'percent': percent, 'provider': 'worker'}
            db.commit()

    try:
        artifacts = render_pdf(input_path, out_dir, dpi=dpi, max_pages=max_pages,
                               on_progress=on_progress,
                               is_cancelled=lambda: _cancelled(factory, task['id']))
    except WorkerCancelled:
        return cancel_task(factory, folder, task['id'])
    except WorkerError as exc:
        return fail_task(factory, folder, task['id'], exc, retry=exc.code not in ('policy_refused', 'expired'))
    except Exception:
        return fail_task(factory, folder, task['id'],
                         WorkerError('worker_crash', 'Falha inesperada no worker.'))
    receipt = Receipt(task_id=str(task['id']), attempt=task['attempt'], status='ok',
                      artifacts=artifacts, pages_done=len(artifacts),
                      duration_ms=int((utc_now() - started).total_seconds() * 1000))
    return complete_task(factory, folder, task['id'], receipt)


def purge_expired(factory, folder, *, keep_days=0) -> dict:
    now = utc_now() - timedelta(days=keep_days)
    removed = []
    with factory() as db:
        db.rollback(); db.execute(text('BEGIN IMMEDIATE'))
        tasks = db.scalars(select(WorkerTask).where(
            WorkerTask.expires_at.is_not(None), WorkerTask.expires_at < now,
            WorkerTask.status.in_(('done', 'failed', 'cancelled', 'queued')))).all()
        for task in tasks:
            shutil.rmtree(staging_dir(folder, task), ignore_errors=True)
            task.status = 'expired'
            task.result = {}
            removed.append(task.id)
        db.commit()
    return {'expired': removed}


def health(folder, factory) -> dict:
    with factory() as db:
        counts = dict(db.execute(select(WorkerTask.status, func.count()).group_by(WorkerTask.status)).all())
        last = db.scalar(select(func.max(WorkerTask.updated_at)))
        stale = db.scalar(select(func.count()).select_from(WorkerTask).where(
            WorkerTask.status.in_(('leased', 'running')),
            WorkerTask.lease_expires_at.is_not(None), WorkerTask.lease_expires_at < utc_now()))
    secret = Path(folder).resolve() / 'worker' / 'secret.key'
    return {'status': 'ok' if counts.get('running', 0) == 0 else 'busy',
            'queued': counts.get('queued', 0), 'running': counts.get('running', 0),
            'done': counts.get('done', 0), 'failed': counts.get('failed', 0),
            'cancelled': counts.get('cancelled', 0), 'expired': counts.get('expired', 0),
            'stale_leases': int(stale or 0), 'last_update': last.isoformat() if last else None,
            'staging': str(_root(folder)), 'secret_present': secret.is_file(),
            'protocol': PROTOCOL_VERSION}
