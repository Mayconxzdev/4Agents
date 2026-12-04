"""Real evidence for Mission 14: separate worker process, progress, cancel, resume.

Runs on Windows with real subprocesses and a real SQLite database. No network.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reportlab.pdfgen import canvas

from sgi.models import Company, ConsultationJob, Document, WorkerTask
from sgi.native_service import Service
from sgi.worker_protocol import file_checksum
from sgi.worker_queue import cancel_task, enqueue, staging_dir


def make_pdf(path: Path, pages: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet = canvas.Canvas(str(path))
    for index in range(pages):
        sheet.setFont('Helvetica', 12)
        sheet.drawString(60, 780, f'Pagina sintetica {index + 1} de {pages}')
        for line in range(30):
            sheet.drawString(60, 740 - line * 20, f'Linha {line + 1}: conteudo publico de homologacao.')
        sheet.showPage()
    sheet.save()
    return path


def seed(folder: Path, pages: int):
    service = Service(folder)
    with service.factory() as db:
        company = Company(name='Empresa sintetica 14')
        db.add(company); db.flush()
        job = ConsultationJob(company_id=company.id, request_text='Renderizar paginas do PDF',
                              options={}, steps=['renderizar_paginas'], cursor=0, status='na fila')
        db.add(job); db.flush()
        (folder / 'uploads').mkdir(exist_ok=True)
        source = make_pdf(folder / 'uploads' / 'sintetico.pdf', pages)
        document = Document(company_id=company.id, title='PDF sintetico', filename='sintetico.pdf',
                            storage_name='sintetico.pdf', mime='application/pdf',
                            sha256=file_checksum(source), size_bytes=source.stat().st_size,
                            confidentiality='público')
        db.add(document); db.commit()
        return service, {'company': company.id, 'job': job.id, 'document': document.id}, source


def status_of(service, task_id):
    with service.factory() as db:
        record = db.get(WorkerTask, task_id)
        if record is None:
            return None
        return {'status': record.status, 'progress': dict(record.progress or {}),
                'attempt': record.attempt, 'last_error': record.last_error,
                'result': dict(record.result or {})}


def wait(condition, seconds, step=0.05):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(step)
    return condition()


def spawn_worker(folder: Path, *extra):
    return subprocess.Popen(
        [sys.executable, str(ROOT / 'scripts' / 'worker_sgi.py'), '--data-dir', str(folder), *extra],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    folder = output / 'base'
    if folder.exists():
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    report = {'date': time.strftime('%Y-%m-%dT%H:%M:%S'), 'platform': sys.platform,
              'python': sys.version.split()[0], 'network_used': False, 'scenarios': {}}

    started = time.perf_counter()
    service, ids, source = seed(folder, 6)
    report['app_open_without_worker_s'] = round(time.perf_counter() - started, 3)
    report['health_before_worker'] = service.worker_status()
    assert report['health_before_worker']['running'] == 0

    # A. Local render baseline.
    local = service.render_document_pages(ids['company'], ids['document'], job_id=ids['job'],
                                          mode='local')
    report['scenarios']['local_render'] = {
        'mode': local['mode'], 'pages': local['pages_done'],
        'duration_ms': local['duration_ms'],
        'checksums': [item['sha256'] for item in local['artifacts']],
    }

    # B. Real separate worker with sampled progress.
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True, dpi=180, max_pages=6)
    envelope_path = service.folder / 'worker' / 'staging' / task['input_name'] / 'envelope.json'
    envelope_data = json.loads(envelope_path.read_text(encoding='utf-8'))
    envelope_data.pop('token', None)
    proc = spawn_worker(folder, '--once', '--worker-id', 'evidencia-14')
    samples = []
    deadline = time.monotonic() + 90
    while proc.poll() is None and time.monotonic() < deadline:
        state = status_of(service, task['id'])
        if state and (not samples or samples[-1]['percent'] != state['progress'].get('percent')):
            samples.append({'status': state['status'], **state['progress']})
        time.sleep(0.05)
    stdout, _ = proc.communicate(timeout=30)
    final = status_of(service, task['id'])
    artifacts = (final['result'].get('receipt') or {}).get('artifacts') or []
    verified = []
    base = service.folder / 'worker' / 'staging' / task['input_name'] / 'out'
    for artifact in artifacts:
        path = base / artifact['name']
        verified.append({'name': artifact['name'], 'present': path.is_file(),
                         'sha256_matches': path.is_file() and file_checksum(path) == artifact['sha256'],
                         'bytes': artifact['bytes']})
    report['scenarios']['separate_worker'] = {
        'exit_code': proc.returncode, 'status': final['status'],
        'attempt': final['attempt'], 'pages': len(artifacts),
        'duration_ms': (final['result'].get('receipt') or {}).get('duration_ms'),
        'progress_samples': samples[:20], 'artifacts': verified,
        'envelope': envelope_data,
        'worker_stdout': stdout.strip().splitlines()[-3:],
    }
    assert final['status'] == 'done' and all(v['sha256_matches'] for v in verified)
    assert envelope_data['dpi'] == 180 and envelope_data['max_pages'] == 6
    assert len(verified) == 6

    # C. Cancellation while the worker is rendering.
    big = make_pdf(output / 'grande.pdf', 40)
    task_c = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                     node='renderizar_paginas_cancelavel', source=big, authorized=True,
                     dpi=180, max_pages=40)
    proc_c = spawn_worker(folder, '--once', '--worker-id', 'evidencia-14-cancel', '--lease-seconds', '30')
    running = wait(lambda: (status_of(service, task_c['id']) or {}).get('status') == 'running', 30)
    time.sleep(0.4)
    cancel_task(service.factory, service.folder, task_c['id'], company_id=ids['company'])
    proc_c.wait(timeout=90)
    final_c = status_of(service, task_c['id'])
    out_c = service.folder / 'worker' / 'staging' / task_c['input_name']
    report['scenarios']['cancel'] = {
        'reached_running': bool(running), 'status': final_c['status'],
        'staging_removed': not out_c.exists(), 'exit_code': proc_c.returncode,
    }
    assert final_c['status'] == 'cancelled' and not out_c.exists()

    # D. Worker killed mid-task: lease expires and another worker finishes it.
    task_d = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                     node='renderizar_paginas_retomada', source=big, authorized=True,
                     dpi=200, max_pages=12)
    proc_d = spawn_worker(folder, '--watch', '--worker-id', 'evidencia-14-crash', '--lease-seconds', '2')
    wait(lambda: (status_of(service, task_d['id']) or {}).get('status') == 'running', 30)
    proc_d.kill(); proc_d.wait(timeout=30)
    time.sleep(2.2)
    proc_e = spawn_worker(folder, '--once', '--worker-id', 'evidencia-14-recovery')
    proc_e.wait(timeout=90)
    final_d = status_of(service, task_d['id'])
    resumed_artifacts = (final_d['result'].get('receipt') or {}).get('artifacts') or []
    report['scenarios']['resume_after_kill'] = {
        'status': final_d['status'], 'attempt': final_d['attempt'],
        'last_error': final_d['last_error'], 'recovery_exit': proc_e.returncode,
        'pages': len(resumed_artifacts),
    }
    assert final_d['status'] == 'done' and len(resumed_artifacts) == 12

    # E. Refusals: wrong company, private data, tampered input.
    with service.factory() as db:
        other = Company(name='Empresa alheia')
        db.add(other); db.commit(); other_id = other.id
    refusals = {}
    for name, kwargs in (
        ('wrong_company', {'company_id': other_id, 'job_id': ids['job']}),
        ('private_data', {'company_id': ids['company'], 'job_id': ids['job'], 'privacy': 'private'}),
    ):
        try:
            enqueue(service.factory, service.folder, node=f'refusal_{name}', source=source,
                    authorized=True, **kwargs)
            refusals[name] = 'accepted'
        except Exception as exc:
            refusals[name] = type(exc).__name__
    task_t = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                     node='renderizar_paginas_adulterado', source=source, authorized=True)
    staged = service.folder / 'worker' / 'staging' / task_t['input_name'] / 'input.pdf'
    staged.write_bytes(staged.read_bytes() + b'x')
    tampered = []
    for _ in range(3):
        proc_t = spawn_worker(folder, '--once', '--worker-id', f'evidencia-14-tamper-{len(tampered)}')
        proc_t.wait(timeout=60)
        state = status_of(service, task_t['id'])
        tampered.append({'status': state['status'], 'attempt': state['attempt'],
                         'error': state['last_error']})
    report['scenarios']['refusals'] = {'enqueue': refusals, 'tampered_attempts': tampered}
    assert refusals == {'wrong_company': 'PolicyRefusal', 'private_data': 'PolicyRefusal'}
    assert tampered[-1]['status'] == 'failed'

    report['health_after'] = service.worker_status()
    service.close()
    (output / 'relatorio.json').write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                           encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
