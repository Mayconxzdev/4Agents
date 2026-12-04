"""Host adapter: authorized PDF rendering with worker and local fallback."""
from __future__ import annotations

from pathlib import Path
from time import monotonic, sleep

from .worker_engine import render_pdf
from .worker_queue import (
    cancel_task, claim_next, enqueue, health, process_claimed, purge_expired,
)
from .models import WorkerTask

WORKER_FRESH_SECONDS = 120


class WorkerUnavailable(RuntimeError):
    pass


def _collect(folder: Path, task: dict) -> dict:
    with_task = task
    base = Path(folder).resolve() / 'worker' / 'staging' / with_task['input_name'] / 'out'
    receipt = (with_task.get('result') or {}).get('receipt') or {}
    files = []
    for artifact in receipt.get('artifacts') or []:
        path = base / artifact['name']
        files.append({'name': artifact['name'], 'path': str(path),
                      'sha256': artifact['sha256'], 'bytes': artifact['bytes'],
                      'present': path.is_file()})
    return {'mode': 'worker', 'task': with_task, 'artifacts': files,
            'pages_done': receipt.get('pages_done', 0),
            'duration_ms': receipt.get('duration_ms', 0)}


def wait_for_completion(folder: Path, factory, task_id: int, timeout_s: float) -> dict:
    deadline = monotonic() + timeout_s
    while monotonic() < deadline:
        with factory() as db:
            task = db.get(WorkerTask, task_id)
            if task is None:
                raise WorkerUnavailable('Tarefa do worker desapareceu.')
            if task.status in ('done', 'failed', 'cancelled', 'expired'):
                public = {
                    'id': task.id, 'company_id': task.company_id, 'job_id': task.job_id,
                    'attempt': task.attempt, 'status': task.status,
                    'input_name': task.input_name, 'result': dict(task.result or {}),
                    'last_error': task.last_error, 'progress': dict(task.progress or {}),
                }
                break
        sleep(0.1)
    else:
        raise WorkerUnavailable('Worker nao concluiu dentro do prazo; tarefa segue na fila.')
    if public['status'] != 'done':
        raise WorkerUnavailable(f"Worker terminou como {public['status']}: {public['last_error']}")
    return _collect(folder, public)


def render_authorized(folder, factory, *, company_id, job_id, node, source, scope_id=None,
                      authorized=False, privacy='internal', dpi=144, max_pages=30,
                      mode='auto', timeout_s=30.0, worker_id='attached-worker') -> dict:
    """Render a PDF. ``worker`` waits for the separate process, ``local`` stays in-process."""
    if mode not in ('auto', 'worker', 'local', 'inline'):
        raise ValueError('Modo de renderizacao invalido.')
    if mode == 'local':
        started = monotonic()
        artifacts = render_pdf(Path(source), Path(folder) / 'worker' / 'local-out',
                               dpi=dpi, max_pages=max_pages)
        return {'mode': 'local', 'artifacts': [
            {'name': a.name, 'path': str(Path(folder) / 'worker' / 'local-out' / a.name),
             'sha256': a.sha256, 'bytes': a.bytes, 'present': True} for a in artifacts],
            'pages_done': len(artifacts), 'duration_ms': int((monotonic() - started) * 1000)}

    task = enqueue(factory, folder, company_id=company_id, job_id=job_id, node=node,
                   source=source, scope_id=scope_id, authorized=authorized,
                   privacy=privacy, dpi=dpi, max_pages=max_pages)
    if task['status'] == 'done':
        return _collect(folder, task)

    if mode == 'inline':
        claimed = claim_next(factory, worker_id, company_id=company_id)
        if claimed is None or claimed['id'] != task['id']:
            raise WorkerUnavailable('Tarefa nao reivindicada pelo worker embutido.')
        result = process_claimed(factory, folder, claimed, worker_id=worker_id)
        if result['status'] != 'done':
            raise WorkerUnavailable(f"Worker embutido terminou como {result['status']}.")
        return _collect(folder, result)

    if mode == 'auto':
        status = health(folder, factory)
        seen = status['running'] > 0 or status['done'] > 0 or status['failed'] > 0
        if not seen:
            cancel_task(factory, folder, task['id'], company_id=company_id)
            return render_authorized(folder, factory, company_id=company_id, job_id=job_id,
                                     node=node, source=source, scope_id=scope_id,
                                     authorized=authorized, privacy=privacy, dpi=dpi,
                                     max_pages=max_pages, mode='local')
    return wait_for_completion(folder, factory, task['id'], timeout_s)


__all__ = ['WorkerUnavailable', 'render_authorized', 'wait_for_completion', 'health',
           'purge_expired', 'process_claimed', 'claim_next']
