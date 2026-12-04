from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel

from sgi.ai_router import route_call
from sgi.cloud_hybrid import infer_provider_id


class Draft(BaseModel):
    title: str


def provider(name='openrouter', model='openrouter/free', url='https://openrouter.ai/api/v1'):
    return {'name': name, 'model': model, 'base_url': url, 'key_env': 'TEST_PORTAL_CLOUD',
            'local': False, 'api_style': 'compatible'}


def test_quality_retry_cannot_send_to_paid_route(tmp_path, monkeypatch):
    monkeypatch.setenv('TEST_PORTAL_CLOUD', 'synthetic')
    calls = []
    def handle(request):
        calls.append(request)
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"title":"modelo cobrado"}'}}]})
    with pytest.raises(ValueError, match='custo|gratuit'):
        route_call(Draft, 'Teste independente', [], {'_data_dir': tmp_path, 'allow_external': True,
                   'retry_after_provider': 'anterior'}, SimpleNamespace(id=1,external_ai_allowed=True),
                   [provider(model='openrouter/auto')],
                   client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw))
    assert not calls


def test_brand_alias_does_not_identify_an_official_host():
    assert infer_provider_id('https://gemini.example.org/v1', 'gemini') != 'gemini'


def test_local_flag_cannot_authorize_a_remote_origin():
    def unexpected(request):
        pytest.fail(f'Origem externa recebeu uma requisição: {request.url.host}')

    remote = {**provider(url='https://externo.example/v1'), 'local':True}
    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(unexpected), **kw)
    with pytest.raises(ValueError,match='loopback'):
        route_call(Draft,'Dados privados',[],{},SimpleNamespace(id=1),[remote],client_factory=factory)


def test_ocr_credential_is_disjoint_from_generic_provider_alias(tmp_path, monkeypatch):
    from sgi import provider_settings
    from sgi.adaptive_ai import configure_cloud
    from sgi.cloud_hybrid import configure_free_cloud_bundle
    from sgi.cloud_ocr import credential
    values = {}
    vault = SimpleNamespace(set_password=lambda service,key,value: values.update({key:value}),
                            get_password=lambda service,key: values.get(key))
    monkeypatch.setattr(provider_settings,'windows_vault',lambda: vault)
    monkeypatch.delenv('SGI_PROVIDERS_JSON',raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL',raising=False)
    configure_free_cloud_bundle(tmp_path,{'ocr_space':'ocr-test'})
    configured = configure_cloud(tmp_path,'https://openrouter.ai/api/v1','openrouter/free','text-test',name='ocr_space')
    assert credential(tmp_path) == 'ocr-test'
    assert provider_settings.get_secret(tmp_path,configured['key_env'],False) == 'text-test'


def test_cloud_quota_reserves_atomically_and_rejects_oversized_first_request(tmp_path):
    from sgi.cloud_gate import CloudMeter, CloudPolicyError
    meter = CloudMeter(tmp_path)
    with pytest.raises(CloudPolicyError, match='TPM'):
        meter.reserve('fixture', 3, {'tpm':2})
    def reserve(_):
        try:
            with CloudMeter(tmp_path) as worker:
                worker.reserve('fixture',1,{'rpm':3,'rpd':3})
            return True
        except CloudPolicyError:
            return False
    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(reserve,range(12))) == 3
    meter.close()


def test_ocr_uses_only_official_free_endpoint_and_never_sends_private(tmp_path):
    from PIL import Image
    from sgi.cloud_ocr import recognize_public
    path = tmp_path / 'nome-interno.png'
    Image.new('RGB', (10, 10), 'white').save(path)
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={'OCRExitCode': 1, 'IsErroredOnProcessing': False,
            'ParsedResults': [{'FileParseExitCode': 1, 'ParsedText': 'Inspeção de recebimento'}]})

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw)
    with pytest.raises(ValueError, match='público'):
        recognize_public(path, 'local', 'synthetic', tmp_path, client_factory=factory)
    assert requests == []
    assert recognize_public(path, 'público', 'synthetic', tmp_path, client_factory=factory) == ['Inspeção de recebimento']
    assert len(requests) == 1
    assert str(requests[0].url) == 'https://api.ocr.space/parse/image'
    assert b'nome-interno' not in requests[0].content


@pytest.mark.parametrize('status',[402,429])
def test_quota_refusal_never_retries_cloud_and_preserves_local_fallback(tmp_path, monkeypatch, status):
    from sgi.ai_router import TaskProfile
    from sgi.cloud_gate import CloudMeter
    monkeypatch.setenv('TEST_PORTAL_CLOUD','synthetic')
    urls = []

    def handle(request):
        urls.append(request.url.host)
        if request.url.host == 'openrouter.ai':
            import json
            policy = json.loads(request.content)['provider']
            assert policy['max_price'] == {'prompt': 0, 'completion': 0, 'request': 0, 'image': 0}
            assert policy['data_collection'] == 'deny' and policy['zdr'] is True
            return httpx.Response(status, headers={'Retry-After':'10'})
        return httpx.Response(200, json={'choices': [{'message':{'content':'{"title":"alternativa local"}'}}]})

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw)
    local = {**provider('local','local-model','http://127.0.0.1:11434/v1'), 'local':True}
    data, meta = route_call(Draft, 'Composição', [], {'_data_dir':tmp_path, 'allow_external':True,
        'prefer_cloud':True}, SimpleNamespace(id=1,external_ai_allowed=True), [provider(),local],
        profile=TaskProfile(kind='planning',stream=False), client_factory=factory)
    assert data['title'] == 'alternativa local' and meta['local']
    assert urls == ['openrouter.ai','127.0.0.1']
    with CloudMeter(tmp_path) as meter:
        assert meter.diagnostics('openrouter')['rpd_used'] == 1
        assert meter.diagnostics('openrouter')['paused']


def test_transient_error_moves_to_another_compatible_free_sku(tmp_path, monkeypatch):
    import json
    from sgi.ai_router import TaskProfile
    monkeypatch.setenv('TEST_PORTAL_CLOUD','synthetic')
    seen = []

    def handle(request):
        body = json.loads(request.content)
        seen.append(body['model'])
        if body['model'] == 'new/unavailable:free':
            return httpx.Response(503)
        return httpx.Response(200, json={'choices':[{'message':{'content':'{"title":"modelo alternativo"}'}}],
                                         'usage':{'cost':0}})

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw)
    data, meta = route_call(Draft,'Pedido público',[],{'_data_dir':tmp_path,'allow_external':True},
        SimpleNamespace(id=1,external_ai_allowed=True),
        [provider(model='new/unavailable:free'),provider(model='new/alternative:free')],
        client_factory=factory,profile=TaskProfile(kind='planning',stream=False),max_retries=0)
    assert seen == ['new/unavailable:free','new/alternative:free']
    assert data['title'] == 'modelo alternativo' and meta['model'] == 'new/alternative:free'


def test_discovery_requires_explicit_free_sku_and_zero_in_all_price_fields(tmp_path):
    from sgi.cloud_hybrid import expand_free_routes, refresh_cloud_catalog
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={'data': [
            {'id':'new/zero:free','pricing':{'prompt':'0','completion':'0','request':'0'}},
            {'id':'new/unknown:free','pricing':{'prompt':'0'}},
            {'id':'new/hidden-fee:free','pricing':{'prompt':'0','completion':'0','request':'0.001'}},
            {'id':'new/not-a-free-sku','pricing':{'prompt':'0','completion':'0'}},
        ]})

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw)
    snapshot = refresh_cloud_catalog(tmp_path, probe_configured=False, client_factory=factory)
    assert 'openrouter_official' in snapshot.sources_checked
    assert [p['model'] for p in expand_free_routes([provider()],tmp_path)] == ['openrouter/free','new/zero:free']
    assert len(requests) == 1 and 'authorization' not in requests[0].headers


def test_cached_result_expires_with_passage_scope_and_remote_permission(tmp_path, monkeypatch):
    import json
    from sgi.ai_router import TaskProfile
    monkeypatch.setenv('TEST_PORTAL_CLOUD','synthetic')
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        payload = json.loads(sent[-1]['messages'][-1]['content'])
        return httpx.Response(200, json={'choices':[{'message':{'content':json.dumps(
            {'title':payload['fontes'][0]['text']})}}], 'usage':{'cost':0}})

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handle), **kw)
    options = {'_data_dir':tmp_path, 'allow_external':True, 'enable_cache':True, 'scope_id':1}
    company = SimpleNamespace(id=1,external_ai_allowed=True)
    source = {'id':1,'sha256':'documento','text':'primeiro trecho','confidentiality':'público'}
    profile = TaskProfile(kind='planning',stream=False)

    def run(item, opts):
        return route_call(Draft,'Pedido público',[item],opts,company,[provider()],
                          client_factory=factory,profile=profile)

    assert run(source,options)[1]['cached'] is False
    assert run(source,options)[1]['cached'] is True
    assert run({**source,'text':'outro trecho'},options)[0]['title'] == 'outro trecho'
    assert run(source,{**options,'scope_id':2})[1]['cached'] is False
    with pytest.raises(ValueError,match='política'):
        run({**source,'confidentiality':'local'},options)
    with pytest.raises(ValueError,match='política'):
        run(source,{**options,'allow_external':False})
    assert len(sent) == 3


def test_queue_replans_from_unavailable_cloud_to_real_local_ocr(tmp_path, monkeypatch):
    import time
    from PIL import Image, ImageDraw, ImageFont
    from sgi import cloud_ocr, indexing
    from sgi.native_service import Service

    if not indexing.ocr_available():
        pytest.skip('Executável ou dados de idioma do Tesseract ausentes.')
    image = Image.new('RGB',(940,200),'white')
    ImageDraw.Draw(image).text((35,60),'CONTROLE DE QUALIDADE',fill='black',
                               font=ImageFont.load_default(size=54))
    image_path = tmp_path / 'qualidade.png'
    image.save(image_path)
    original = cloud_ocr.recognize_public
    calls = []

    def offline(request):
        calls.append(request.url.host)
        raise httpx.ConnectError('indisponibilidade de transporte simulada', request=request)

    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(offline), **kw)
    monkeypatch.setenv('OCR_SPACE_API_KEY','synthetic')
    monkeypatch.setattr(cloud_ocr,'recognize_public',
                        lambda *args,**kw: original(*args,client_factory=factory,**kw))
    service = Service(tmp_path / 'portal')
    try:
        cid = service.add_company('Centro de documentação demonstrativo')
        from PySide6.QtWidgets import QApplication
        from native_main import Window
        app = QApplication.instance() or QApplication([])
        win = Window(service)
        win.reload_companies(cid)
        win.work('dados')
        try:
            assert win.execution_profile.findData('ia_externa') >= 0
        finally:
            win.pool.waitForDone(5000)
            app.processEvents()
            win.pending.clear()
            win.close()
        assert service.configured_ai_summary()['has_cloud_ocr']
        doc = service.import_file(cid,image_path,execution_profile='local_especializado')
        service.set_document_confidentiality(cid,doc,'público')
        jid = service.create_job(cid,'dados','Reconhecer texto digitalizado',[doc],
                                 execution_profile='ia_externa',cloud=True,deliverables=['ocr_documental'])
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            row = next(job for job in service.jobs(cid) if job['id'] == jid)
            if row['status'] not in ('na fila','executando'):
                break
            time.sleep(.05)
        assert calls == ['api.ocr.space']
        assert row['status'] == 'aguardando revisão', row
        result, = row['results']
        assert result['data']['engine'] == 'Tesseract local'
        assert 'CONTROLE DE QUALIDADE' in result['data']['pages'][0]['text']
        from sgi.models import ConsultationJob
        with service.factory() as db:
            assert db.get(ConsultationJob,jid).results[0]['evidence_parts']['/pages/0']
    finally:
        service.close()
