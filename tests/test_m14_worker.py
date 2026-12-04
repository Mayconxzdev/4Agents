"""Mission 14: durable, tenant-scoped PDF worker with checksums and fallback."""
from pathlib import Path
import json

import pytest
from reportlab.pdfgen import canvas

from sgi.models import Company, ConsultationJob, Document, WorkerTask
from sgi.native_service import Service
from sgi.worker_protocol import PolicyRefusal, file_checksum
from sgi.worker_queue import (
    cancel_task, claim_next, enqueue, process_claimed, purge_expired, staging_dir,
)


def pdf(path: Path, pages=3) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet = canvas.Canvas(str(path))
    for index in range(pages):
        sheet.drawString(72, 720, f'Pagina sintetica {index + 1}')
        sheet.showPage()
    sheet.save()
    return path


def seed(folder: Path, *, pages=3, confidentiality='público'):
    service = Service(folder)
    with service.factory() as db:
        company = Company(name='Empresa sintetica')
        db.add(company); db.flush()
        job = ConsultationJob(company_id=company.id, request_text='Renderizar paginas',
                              options={}, steps=['renderizar_paginas'], cursor=0,
                              status='na fila')
        db.add(job); db.flush()
        stored = 'doc.pdf'
        (folder / 'uploads').mkdir(exist_ok=True)
        pdf(folder / 'uploads' / stored, pages)
        document = Document(company_id=company.id, title='Documento', filename='doc.pdf',
                            storage_name=stored, mime='application/pdf',
                            sha256=file_checksum(folder / 'uploads' / stored),
                            size_bytes=(folder / 'uploads' / stored).stat().st_size,
                            confidentiality=confidentiality)
        db.add(document); db.commit()
        ids = {'company': company.id, 'job': job.id, 'document': document.id}
    return service, ids


def test_enqueue_requires_authorization_and_public_or_internal_data(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = tmp_path / 'base' / 'uploads' / 'doc.pdf'
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='renderizar_paginas', source=source, authorized=False)
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='renderizar_paginas', source=source, authorized=True, privacy='private')
    service.close()


def test_worker_renders_checksummed_pages_and_is_idempotent(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True)
    again = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                    node='renderizar_paginas', source=source, authorized=True)
    assert again['id'] == task['id'] and task['status'] == 'queued'

    claimed = claim_next(service.factory, 'worker-a')
    assert claimed['id'] == task['id']
    result = process_claimed(service.factory, service.folder, claimed, worker_id='worker-a')
    assert result['status'] == 'done'
    receipt = result['result']['receipt']
    assert receipt['pages_done'] == 3
    base = service.folder / 'worker' / 'staging' / task['input_name'] / 'out'
    assert sorted(p.name for p in base.iterdir()) == ['pagina-001.png', 'pagina-002.png', 'pagina-003.png']
    for artifact in receipt['artifacts']:
        assert file_checksum(base / artifact['name']) == artifact['sha256']
    assert not (base.parent / 'input.pdf').exists()
    assert claim_next(service.factory, 'worker-a') is None
    service.close()


def test_wrong_company_or_scope_is_refused(tmp_path):
    service, ids = seed(tmp_path / 'base')
    with service.factory() as db:
        other = Company(name='Outra empresa')
        db.add(other); db.commit(); other_id = other.id
    source = service.folder / 'uploads' / 'doc.pdf'
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=other_id, job_id=ids['job'],
                node='renderizar_paginas', source=source, authorized=True)
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='renderizar_paginas', source=source, authorized=True, scope_id=99)
    service.close()


def test_tampered_input_fails_closed_and_stops_after_limit(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True)
    staged = service.folder / 'worker' / 'staging' / task['input_name'] / 'input.pdf'
    staged.write_bytes(staged.read_bytes() + b'tampered')
    for _ in range(3):
        claimed = claim_next(service.factory, 'worker-b')
        if claimed is None:
            break
        result = process_claimed(service.factory, service.folder, claimed, worker_id='worker-b')
    assert result['status'] == 'failed'
    assert result['last_error'] == 'checksum_mismatch'
    assert result['attempt'] == 3
    service.close()


def test_cancel_removes_staging_and_blocks_claim(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True)
    cancelled = cancel_task(service.factory, service.folder, task['id'], company_id=ids['company'])
    assert cancelled['status'] == 'cancelled'
    assert not (service.folder / 'worker' / 'staging' / task['input_name']).exists()
    assert claim_next(service.factory, 'worker-c') is None
    service.close()


def test_expired_lease_is_recovered_by_another_worker(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True)
    first = claim_next(service.factory, 'worker-d', lease_seconds=-1)
    assert first['id'] == task['id']
    second = claim_next(service.factory, 'worker-e')
    assert second['id'] == task['id']
    with service.factory() as db:
        record = db.get(WorkerTask, task['id'])
        assert record.lease_owner == 'worker-e' and record.status == 'running'
    service.close()


def test_expired_task_is_purged_with_its_staging(tmp_path):
    service, ids = seed(tmp_path / 'base')
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True, ttl_hours=-1)
    folder = service.folder / 'worker' / 'staging' / task['input_name']
    assert folder.exists()
    result = purge_expired(service.factory, service.folder)
    assert task['id'] in result['expired'] and not folder.exists()
    service.close()


def test_auto_mode_uses_local_fallback_without_worker(tmp_path):
    service, ids = seed(tmp_path / 'base')
    result = service.render_document_pages(
        ids['company'], ids['document'], job_id=ids['job'], authorized=True, mode='auto')
    assert result['mode'] == 'local'
    assert result['pages_done'] == 3
    assert all(Path(item['path']).is_file() for item in result['artifacts'])
    service.close()


def test_private_document_is_never_sent_to_worker(tmp_path):
    service, ids = seed(tmp_path / 'base', confidentiality='local')
    with pytest.raises(ValueError, match='privado'):
        service.render_document_pages(
            ids['company'], ids['document'], job_id=ids['job'], authorized=True, mode='auto')
    assert claim_next(service.factory, 'worker-f') is None
    service.close()


def test_large_file_is_refused_before_staging(tmp_path, monkeypatch):
    service, ids = seed(tmp_path / 'base')
    monkeypatch.setattr('sgi.worker_queue.MAX_INPUT_BYTES', 10)
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='renderizar_paginas', source=service.folder / 'uploads' / 'doc.pdf',
                authorized=True)
    service.close()


def test_requested_limits_are_persisted_in_envelope_and_honored(tmp_path):
    service, ids = seed(tmp_path / 'base', pages=6)
    source = service.folder / 'uploads' / 'doc.pdf'
    task = enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                   node='renderizar_paginas', source=source, authorized=True,
                   dpi=96, max_pages=2)
    assert task['dpi'] == 96 and task['max_pages'] == 2
    envelope = service.folder / 'worker' / 'staging' / task['input_name'] / 'envelope.json'
    payload = json.loads(envelope.read_text(encoding='utf-8'))
    assert payload['dpi'] == 96 and payload['max_pages'] == 2
    claimed = claim_next(service.factory, 'worker-g')
    result = process_claimed(service.factory, service.folder, claimed, worker_id='worker-g')
    assert result['status'] == 'done'
    assert result['result']['receipt']['pages_done'] == 2
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='outro_no', source=source, authorized=True, dpi=600)
    with pytest.raises(PolicyRefusal):
        enqueue(service.factory, service.folder, company_id=ids['company'], job_id=ids['job'],
                node='outro_no_2', source=source, authorized=True, max_pages=500)
    service.close()


def test_service_health_reports_no_worker_dependency(tmp_path):
    service, _ = seed(tmp_path / 'base')
    status = service.worker_status()
    assert status['protocol'] == 1 and status['queued'] == 0
    assert status['secret_present'] is False
    service.close()
