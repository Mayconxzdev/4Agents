from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic, sleep
from zipfile import ZipFile

from docx import Document as Docx
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
import pytest


def make_image(path, text='CONTROLE DE QUALIDADE'):
    image = Image.new('RGB', (1200, 280), 'white')
    ImageDraw.Draw(image).text((35, 80), text, fill='black', font=ImageFont.load_default(size=59))
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('Comment', 'DADO SENSÍVEL DE TESTE')
    image.save(path, pnginfo=metadata)
    return sha256(path.read_bytes()).hexdigest()


def wait_for_job(service, company_id, job_id):
    limit = monotonic() + 15
    while monotonic() < limit:
        record = next(job for job in service.jobs(company_id) if job['id'] == job_id)
        if record['status'] not in ('na fila', 'executando'):
            return record
        sleep(.05)
    pytest.fail('A fila não terminou a análise visual.')


def test_prepare_binds_original_sha_and_removes_metadata(tmp_path):
    from sgi.cloud_vision import prepare_vision_image

    path = tmp_path / 'amostra.png'
    original_hash = make_image(path)
    image = prepare_vision_image(path, original_hash)
    assert image.media_type == 'image/jpeg'
    assert image.sha256 == sha256(image.data).hexdigest()
    assert image.sha256 != original_hash
    with Image.open(BytesIO(image.data)) as reopened:
        assert reopened.format == 'JPEG'
        assert max(reopened.size) <= 1280
        assert not reopened.getexif()
        assert 'comment' not in reopened.info
    assert b'SENS' not in image.data

    make_image(path, 'ARQUIVO MODIFICADO')
    with pytest.raises(ValueError, match='revisão'):
        prepare_vision_image(path, original_hash)


def test_visual_natural_language_queue_uses_minimal_prompt_and_exports_review(tmp_path, monkeypatch):
    from sgi import consultation
    from sgi.models import ConsultationJob
    from sgi.native_service import Service

    monkeypatch.setenv('OPENROUTER_API_KEY', 'fixture-key')
    observed = []

    def fixture_model(schema, prompt, sources, opts, _company, **kwargs):
        image = kwargs['vision_image']
        assert opts['modality'] == 'vision' and opts['_confirm_public']()
        assert sources == [{'id': 1, 'confidentiality': 'público'}]
        assert 'Empresa reservada' not in prompt and 'sentinela privada' not in prompt
        assert 'nome-reservado' not in prompt and kwargs['is_cancelled']() is False
        assert image.sha256 == sha256(image.data).hexdigest()
        observed.append(image.sha256)
        draft = schema.model_validate({
            'description': 'Cartaz claro com uma linha de texto escuro.',
            'visible_text': 'CONTROLE DE QUALIDADE',
            'observations': ['Texto disposto horizontalmente.'],
            'uncertainties': ['Finalidade do cartaz requer confirmação.'],
        })
        return draft.model_dump(), {'provider': 'fixture', 'model': 'vision-fixture', 'local': False}

    monkeypatch.setattr(consultation,'call_model',fixture_model)
    service = Service(tmp_path / 'portal')
    try:
        cid = service.add_company('Empresa reservada')
        path = tmp_path / 'nome-reservado.png'
        original_hash = make_image(path)
        did = service.import_file(cid,path,execution_profile='local_especializado')
        service.set_document_confidentiality(cid,did,'público')
        jid = service.create_job(cid,'dados','Interprete a imagem anexada, sentinela privada',
                                 [did],execution_profile='ia_externa',cloud=True,auto=True)
        job = wait_for_job(service,cid,jid)
        result = next(item for item in job['results'] if item['tool']=='visual_imagem')
        page, = result['data']['pages']
        assert observed == [page['sent_sha256']]
        assert (page['document_id'],page['sha256'],page['page']) == (did,original_hash,1)
        assert result['review_state'] == 'aguardando revisão' and page['review_required']
        assert page['verified'] is False
        with service.factory() as db:
            saved = db.get(ConsultationJob,jid)
            assert next(item for item in saved.results if item['tool']=='visual_imagem')['evidence_parts']['/pages/0']

        destination = tmp_path / 'revisao.zip'
        service.export(cid,jid,destination)
        with ZipFile(destination) as report:
            name = next(p for p in report.namelist() if p.endswith('-visual_imagem/relatorio.docx'))
            docx = Docx(BytesIO(report.read(name)))
            assert any('Cartaz claro' in p.text for p in docx.paragraphs)
            assert 'rastreabilidade.json' in report.namelist()
    finally:
        service.close()


def test_visual_unavailable_cloud_replans_to_real_local_ocr(tmp_path, monkeypatch):
    from sgi import consultation, indexing
    from sgi.models import ConsultationJob
    from sgi.native_service import Service

    if not indexing.ocr_available():
        pytest.skip('Tesseract local indisponível nesta máquina.')
    monkeypatch.setenv('OPENROUTER_API_KEY','fixture-key')
    called = []

    def unavailable(*args, **kwargs):
        called.append('simulação de rota externa indisponível')
        raise ValueError('Sem rota visual gratuita comprovada.')

    monkeypatch.setattr(consultation,'call_model',unavailable)
    service = Service(tmp_path / 'portal')
    try:
        cid = service.add_company('Operação de teste')
        path = tmp_path / 'cartaz.png'
        make_image(path)
        did = service.import_file(cid,path,execution_profile='local_especializado')
        service.set_document_confidentiality(cid,did,'público')
        jid = service.create_job(cid,'dados','Faça uma análise visual do cartaz',[did],
                                 execution_profile='ia_externa',cloud=True,deliverables=['visual_imagem'])
        result, = wait_for_job(service,cid,jid)['results']
        assert called
        assert result['review_state'] == 'extração parcial'
        assert result['data']['engine'] == 'Tesseract local'
        assert 'CONTROLE DE QUALIDADE' in result['data']['pages'][0]['visible_text']
        with service.factory() as db:
            saved, = db.get(ConsultationJob,jid).results
            assert saved['execution_state'] == 'partial'
            assert 'artifact_id' not in saved
    finally:
        service.close()


def test_private_vision_never_enters_remote_adapter(tmp_path, monkeypatch):
    from sgi import consultation
    from sgi.native_service import Service

    monkeypatch.setenv('OPENROUTER_API_KEY','fixture-key')
    monkeypatch.setattr(consultation,'call_model',lambda *_args,**_kwargs: pytest.fail('Tentativa remota indevida'))
    service = Service(tmp_path / 'portal')
    try:
        cid = service.add_company('Área privada')
        path = tmp_path / 'local.png'
        make_image(path)
        did = service.import_file(cid,path,execution_profile='local_especializado')
        with pytest.raises(ValueError, match='privados'):
            service.create_job(cid,'dados','Analise a imagem anexada',[did],
                               execution_profile='ia_externa',cloud=True,deliverables=['visual_imagem'])
        jid = service.create_job(cid,'dados','Analise a imagem anexada',[did],
                                 execution_profile='local_especializado',deliverables=['visual_imagem'])
        result, = wait_for_job(service,cid,jid)['results']
        assert result['review_state'] in ('extração parcial', 'pendente de insumo')
    finally:
        service.close()
