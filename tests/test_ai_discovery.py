import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel

from sgi import adaptive_ai, ai_router, autonomy, consultation, provider_settings, semantic
from sgi.consultation import IntentPlan, ProcessDraft, build_job_context
from sgi.provider_settings import save, load


def test_ollama_catalog_tag_can_be_entered_without_latest_suffix():
    def ollama(request):
        return httpx.Response(200, json={'models': [{'name': 'vendor/general:latest'}]})

    with httpx.Client(transport=httpx.MockTransport(ollama)) as client:
        adaptive_ai.ensure_local_ollama_tag(client, 'vendor/general')
    assert adaptive_ai.validate_local_model_id('vendor/general') == 'vendor/general:latest'


def test_discovered_ollama_tag_is_rechecked_before_private_prompt():
    provider = {'name': 'ollama-auto', 'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'local-alias:latest', 'key_env': 'SGI_LOCAL_API_KEY', 'local': True,
                'api_style': 'ollama', 'discovered': True}

    def ollama(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [
                {'name': 'local-alias:latest', 'remote_model': 'external-model', 'remote_host': 'https://ollama.com'},
            ]})
        pytest.fail('Um prompt não deve ser enviado ao modelo que agora é remoto.')

    class Draft(BaseModel):
        summary: str

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(ollama), **kwargs)
    with pytest.raises(ValueError, match='remoto'):
        ai_router.route_call(Draft, 'Dados privados', [], {}, SimpleNamespace(), [provider],
                              client_factory=factory, max_retries=0)


def test_openai_generation_supports_responses_only_models(monkeypatch):
    class Draft(BaseModel):
        summary: str

    monkeypatch.setenv('SGI_TEST_CLOUD_TOKEN', 'test-key')
    provider = {'name': 'openai', 'base_url': 'https://api.openai.com/v1',
                'model': 'new-responses-model', 'key_env': 'SGI_TEST_CLOUD_TOKEN', 'local': False,
                'api_style': 'openai-responses'}

    def responses(request):
        if request.url.path != '/v1/responses':
            return httpx.Response(404, json={'error': 'model only available for Responses'})
        payload = json.loads(request.content)
        assert payload['store'] is False
        assert payload['text']['format']['type'] == 'json_schema'
        assert 'temperature' not in payload
        events = [
            {'type': 'response.output_text.delta', 'delta': '{"summary":"Resultado'} ,
            {'type': 'response.output_text.delta', 'delta': ' validado"}'},
            {'type': 'response.completed', 'response': {'status': 'completed'}},
        ]
        body = ''.join('data: ' + json.dumps(event) + '\n\n' for event in events)
        return httpx.Response(200, text=body, headers={'content-type': 'text/event-stream'})

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(responses), **kwargs)
    with pytest.raises(ValueError, match='custo zero'):
        ai_router.route_call(Draft, 'Produza a síntese.', [], {'allow_external': True},
            SimpleNamespace(external_ai_allowed=True), [provider], client_factory=factory, max_retries=0)

    # Preserve transport compatibility tests without enabling a paid Portal route.
    with factory() as client:
        raw = ai_router._stream_openai_responses(
            client, provider, 'test-key', [{'role':'user','content':'Exemplo'}], Draft,
            ai_router.TaskProfile(kind='analysis'), None, None, 'auto',
        )
    assert ai_router._validate_output(Draft, raw, []) == {'summary': 'Resultado validado'}


def test_discovery_replaces_translator_with_future_local_models(tmp_path, monkeypatch):
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    save(tmp_path, [{'name': 'ollama-local', 'base_url': 'http://127.0.0.1:11434/v1',
                     'model': 'translategemma:12b', 'key_env': 'SGI_LOCAL_API_KEY',
                     'local': True, 'api_style': 'ollama'}])
    models = [
        {'name': 'studio/novel:7b', 'size': 4 * 2**30},
        {'name': 'studio/novel:2b', 'size': 2 * 2**30},
        {'name': 'translategemma:12b', 'size': 8 * 2**30},
        {'name': 'studio/vector:latest', 'size': 200 * 2**20},
        {'name': 'studio/remote:latest', 'size': 100, 'remote_host': 'https://ollama.com'},
        {'name': 'studio/unfit:80b', 'size': 60 * 2**30},
    ]
    capabilities = {
        'studio/novel:7b': ['completion', 'thinking'],
        'studio/novel:2b': ['completion'],
        'translategemma:12b': ['completion', 'vision'],
        'studio/vector:latest': ['embedding'],
        'studio/unfit:80b': ['completion', 'thinking'],
    }

    def ollama(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': models})
        tag = json.loads(request.content)['model']
        return httpx.Response(200, json={'capabilities': capabilities[tag], 'template': '{{ .Messages }}'})

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(ollama), **kwargs)
    assert set(adaptive_ai.detect(tmp_path, client_factory=factory, memory=16)) == {
        'studio/novel:7b', 'studio/novel:2b',
    }
    providers = load(tmp_path)
    assert [p['model'] for p in ai_router.order_providers(providers, ai_router.profile_for_schema(IntentPlan))] == [
        'studio/novel:2b', 'studio/novel:7b',
    ]
    assert [p['model'] for p in ai_router.order_providers(providers, ai_router.profile_for_schema(ProcessDraft))] == [
        'studio/novel:7b', 'studio/novel:2b',
    ]
    assert adaptive_ai.embedding_model(tmp_path) == 'studio/vector:latest'


def test_gemini_catalog_uses_native_pages_and_generation_capability():
    def gemini(request):
        assert request.url.path == '/v1beta/models'
        assert 'key' not in request.url.params
        assert request.headers['x-goog-api-key'] == 'test-key'
        if request.url.params.get('pageToken') == 'next':
            return httpx.Response(200, json={'models': [
                {'name': 'models/gemini-next', 'supportedGenerationMethods': ['generateContent']},
            ]})
        return httpx.Response(200, json={'models': [
            {'name': 'models/gemini-vector', 'supportedGenerationMethods': ['embedContent']},
        ], 'nextPageToken': 'next'})

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(gemini), **kwargs)
    catalog = adaptive_ai.list_cloud_models('https://generativelanguage.googleapis.com/v1beta/openai',
                                            'test-key', client_factory=factory)
    assert [item['id'] for item in catalog] == ['gemini-next']


def test_integrated_plan_keeps_explicit_requests_when_classifier_omits_them():
    steps, missing = autonomy.plan('qualidade',
        'Prepare auditoria, investigação de NRs, indicadores de planilha, procedimento, formulário e curso.',
        [SimpleNamespace(filename='indicadores.xlsx')], [1], True, {}, False, False, True, '', True,
        intent={'objectives': ['qualidade'], 'procedure': True, 'form': True})
    assert not missing
    assert steps.index('nrs') < steps.index('nc_5w2h') < steps.index('curso')
    assert steps.index('bi_auto') < steps.index('formulario')
    assert steps.index('procedimento') < steps.index('formulario') < steps.index('curso')
    specs = {s['tool']: s for s in autonomy.build_step_specs(steps)}
    assert {'nrs', 'bi_auto'} <= set(specs['nc_5w2h']['consumes'])
    assert 'procedimento' in specs['formulario']['consumes']
    assert {'nc_5w2h', 'formulario'} <= set(specs['curso']['consumes'])


def test_form_handoff_keeps_procedure_controls_and_only_prior_results():
    procedure = {'tool': 'procedimento', 'data': {'title': 'Inspeção mensal', 'sections': [
        {'heading': 'Recebimento', 'text': 'Conferir número de lote e preencher o registro da inspeção. ' * 200},
    ]}}
    results = [procedure, {'tool': 'formulario', 'data': {}},
               {'tool': 'bi_auto', 'data': {'series': [{'column': 'resultado futuro'}]}}]
    job = SimpleNamespace(steps=['procedimento', 'formulario', 'bi_auto'], results=results)
    context = build_job_context(job, 'formulario')
    assert context['upstream_tools'] == ['procedimento']
    summary = json.loads(context['summary_text'])
    assert 'número de lote' in json.dumps(summary, ensure_ascii=False)
    assert len(context['summary_text']) <= 6000


def test_research_sources_are_ranked_by_task_and_keep_company_evidence():
    documents = [{'id': 12, 'title': 'Procedimento interno', 'text': 'Inspecionar lote antes da liberação.'}]
    research = [
        {'id': -2, 'title': 'Notícias', 'text': 'Novas contratações e eventos.'},
        {'id': -5, 'title': 'Orientação sobre inspeções', 'text': 'Registrar lote, data e resultado da inspeção.'},
    ]
    sources = consultation._prompt_sources(documents, research, 'inspeção lote', max_sources=2)
    assert [source['id'] for source in sources] == [12, -5]


def test_assessment_schema_uses_the_actual_authorized_criterion_ids():
    from pydantic import ValidationError
    schema = consultation.assessment_schema([37])
    item = {'criterion_id': 37, 'observation': 'Evidência parcial de controle de inspeções.',
            'source_ids': [], 'next_action': 'Verificar o registro físico de inspeção.'}
    assert schema.model_validate({'items': [item], 'uncertainties': []}).items[0].criterion_id == 37
    with pytest.raises(ValidationError):
        schema.model_validate({'items': [{**item, 'criterion_id': 1}], 'uncertainties': []})
    with pytest.raises(ValidationError):
        schema.model_validate({'items': [item, item], 'uncertainties': []})


def test_hardware_profile_detects_gpu_vram_and_handles_missing_nvidia(monkeypatch):
    def fake_run_nvidia(cmd, **kwargs):
        if cmd[0] == 'nvidia-smi':
            return SimpleNamespace(returncode=0, stdout='NVIDIA GeForce RTX 4070, 12288\n')
        raise AssertionError('CIM should not be called when nvidia-smi succeeds')

    monkeypatch.setattr(adaptive_ai.subprocess, 'run', fake_run_nvidia)
    monkeypatch.setattr(adaptive_ai, 'ram_gib', lambda: 16.0)
    hw = adaptive_ai.hardware_profile()
    assert hw['has_dedicated_gpu'] is True
    assert hw['gpu_name'] == 'NVIDIA GeForce RTX 4070'
    assert hw['vram_gib'] == 12.0
    assert hw['accelerator'] == 'gpu'
    assert hw['budget_gib'] >= 10.2

    def fake_run_no_gpu(cmd, **kwargs):
        if cmd[0] == 'nvidia-smi':
            raise FileNotFoundError('nvidia-smi')
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps([
                {'Name': 'Microsoft Remote Display Adapter', 'AdapterRAM': None},
                {'Name': 'Adaptador de Vídeo Básico da Microsoft', 'AdapterRAM': 0},
            ]),
        )

    monkeypatch.setattr(adaptive_ai.subprocess, 'run', fake_run_no_gpu)
    hw_cpu = adaptive_ai.hardware_profile()
    assert hw_cpu['has_dedicated_gpu'] is False
    assert hw_cpu['vram_gib'] == 0.0
    assert hw_cpu['accelerator'] == 'cpu'
    assert hw_cpu['budget_gib'] == round(16.0 * 0.35, 2)


def test_universal_ranking_and_sanitation_prefer_newer_richer_model(tmp_path, monkeypatch):
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    # Seed both standard ollama-local translator AND a stray local ollama entry with an embedding model
    save(tmp_path, [
        {'name': 'ollama-local', 'base_url': 'http://127.0.0.1:11434/v1',
         'model': 'translategemma:12b', 'key_env': 'SGI_LOCAL_API_KEY', 'local': True, 'api_style': 'ollama'},
        {'name': 'legado-ollama', 'base_url': 'http://127.0.0.1:11434/v1',
         'model': 'nomic-embed-text:latest', 'key_env': 'SGI_LOCAL_API_KEY', 'local': True, 'api_style': 'ollama'},
        {'name': 'lmstudio', 'base_url': 'http://127.0.0.1:1234/v1',
         'model': 'local-custom-gguf', 'key_env': 'SGI_LOCAL_API_KEY', 'local': True, 'api_style': 'compatible'},
    ])
    models = [
        {
            'name': 'qwen3:4b',
            'size': 2_497_293_931,
            'modified_at': '2026-08-28T12:25:38-03:00',
            'details': {'family': 'qwen3', 'parameter_size': '4.0B', 'context_length': 262144},
        },
        {
            'name': 'qwen3.5:4b',
            'size': 3_324_173_934,
            'modified_at': '2026-12-01T08:42:29-03:00',
            'details': {'family': 'qwen35', 'parameter_size': '4.2B', 'context_length': 262144},
        },
        {
            'name': 'translategemma:12b',
            'size': 8_109_827_612,
            'modified_at': '2026-09-01T14:36:28-03:00',
            'details': {'family': 'gemma3', 'parameter_size': '12.2B', 'context_length': 131072},
        },
        {
            'name': 'nomic-embed-text:latest',
            'size': 274_302_450,
            'modified_at': '2026-09-01T14:22:57-03:00',
            'details': {'family': 'nomic-bert', 'parameter_size': '137M', 'context_length': 2048},
        },
    ]
    shows = {
        'qwen3:4b': {'capabilities': ['completion', 'tools', 'thinking']},
        'qwen3.5:4b': {'capabilities': ['completion', 'vision', 'tools', 'thinking']},
        'translategemma:12b': {'capabilities': ['completion', 'vision']},
        'nomic-embed-text:latest': {'capabilities': ['embedding']},
    }

    def ollama(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': models})
        tag = json.loads(request.content)['model']
        return httpx.Response(200, json=shows[tag])

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(ollama), **kwargs)
    detected = adaptive_ai.detect(tmp_path, client_factory=factory, memory=32)
    assert 'translategemma:12b' not in detected
    assert 'nomic-embed-text:latest' not in detected
    assert 'local-custom-gguf' in detected
    assert 'qwen3.5:4b' in detected and 'qwen3:4b' in detected

    providers = load(tmp_path)
    ollama_only = [p for p in providers if p.get('api_style') == 'ollama']
    assert ollama_only[0]['model'] == 'qwen3.5:4b'
    draft_order = [p['model'] for p in ai_router.order_providers(ollama_only, ai_router.profile_for_schema(ProcessDraft))]
    assert draft_order == ['qwen3.5:4b', 'qwen3:4b']


def test_local_mode_auto_vs_pinned_and_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    assert adaptive_ai.get_local_mode(tmp_path) == {'mode': 'auto', 'preferred_model': ''}

    models = [
        {'name': 'alpha/next:4b', 'size': 3 * 2**30, 'modified_at': '2026-11-15T10:00:00Z',
         'details': {'family': 'alpha2', 'parameter_size': '4B', 'context_length': 131072}},
        {'name': 'alpha/base:2b', 'size': 1500 * 2**20, 'modified_at': '2026-06-01T10:00:00Z',
         'details': {'family': 'alpha1', 'parameter_size': '2B', 'context_length': 32768}},
    ]
    shows = {
        'alpha/next:4b': {'capabilities': ['completion', 'tools', 'thinking']},
        'alpha/base:2b': {'capabilities': ['completion']},
    }

    def ollama(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': models})
        return httpx.Response(200, json=shows[json.loads(request.content)['model']])

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(ollama), **kwargs)
    adaptive_ai.detect(tmp_path, client_factory=factory, memory=16)

    # Pin the smaller model: it must lead BOTH planning and drafting while keeping the 4b model as fallback.
    prefs = adaptive_ai.set_local_mode(tmp_path, mode='pinned', preferred_model='alpha/base:2b')
    assert prefs == {'mode': 'pinned', 'preferred_model': 'alpha/base:2b'}
    assert provider_settings.get_local_mode(tmp_path) == prefs

    providers = load(tmp_path)
    assert [p['model'] for p in ai_router.order_providers(providers, ai_router.profile_for_schema(ProcessDraft))] == [
        'alpha/base:2b', 'alpha/next:4b',
    ]
    assert [p['model'] for p in ai_router.order_providers(providers, ai_router.profile_for_schema(IntentPlan))] == [
        'alpha/base:2b', 'alpha/next:4b',
    ]

    # Switching back to auto restores per-profile selection.
    adaptive_ai.set_local_mode(tmp_path, mode='auto')
    assert adaptive_ai.get_local_mode(tmp_path) == {'mode': 'auto', 'preferred_model': ''}
    providers_auto = load(tmp_path)
    assert [p['model'] for p in ai_router.order_providers(providers_auto, ai_router.profile_for_schema(ProcessDraft))] == [
        'alpha/next:4b', 'alpha/base:2b',
    ]
    assert [p['model'] for p in ai_router.order_providers(providers_auto, ai_router.profile_for_schema(IntentPlan))] == [
        'alpha/base:2b', 'alpha/next:4b',
    ]


def test_search_ollama_catalog_parses_live_html_and_handles_errors():
    sample_html = """
    <ul>
      <li class="border-t-[0.5px]">
        <a href="/library/qwen3.8" class="group">
          <div>
            <h2 title="qwen3.8"><span>qwen3.8</span></h2>
            <span title="Updated November 8, 2026">3w</span>
          </div>
          <div>
            <span class="bg-indigo-50 text-indigo-600">vision</span>
            <span class="bg-indigo-50 text-indigo-600">tools</span>
            <span class="bg-indigo-50 text-indigo-600">thinking</span>
          </div>
          <p>Next-gen open-weights model &amp; agentic reasoning.</p>
          <div>
            <span title="7,910,312 downloads"><span>7.9M</span></span>
            <span class="bg-[#ddf4ff] text-blue-600">4b</span>
            <span class="bg-[#ddf4ff] text-blue-600">27b</span>
          </div>
        </a>
      </li>
      <li class="border-t-[0.5px]">
        <a href="/library/cloud-only-x" class="group">
          <div>
            <h2 title="cloud-only-x"><span>cloud-only-x</span></h2>
            <span title="Updated October 17, 2026">1mo</span>
          </div>
          <div>
            <span class="bg-indigo-50 text-indigo-600">tools</span>
            <span class="bg-cyan-50 text-cyan-500">cloud</span>
          </div>
          <p>Cloud hosted preview.</p>
        </a>
      </li>
    </ul>
    """
    seen = {}

    def ok_handler(request):
        seen['url'] = str(request.url)
        return httpx.Response(200, text=sample_html)

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(ok_handler), **kwargs)
    items = adaptive_ai.search_ollama_catalog(query='qwen', sort='newest', client_factory=factory)
    assert 'q=qwen' in seen['url'] and 'sort=newest' in seen['url']
    assert len(items) == 2
    assert items[0]['name'] == 'qwen3.8'
    assert items[0]['description'] == 'Next-gen open-weights model & agentic reasoning.'
    assert items[0]['sizes'] == ['4b', '27b']
    assert items[0]['capabilities'] == ['vision', 'tools', 'thinking']
    assert items[0]['pulls'] == '7.9M'
    assert items[0]['updated'] == '3w'
    assert items[0]['is_cloud'] is False
    assert items[0]['url'] == 'https://ollama.com/library/qwen3.8'
    assert items[1]['is_cloud'] is True

    def fail_handler(request):
        return httpx.Response(503)

    fail_factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(fail_handler), **kwargs)
    with pytest.raises(ValueError, match='HTTP 503'):
        adaptive_ai.search_ollama_catalog('qwen', client_factory=fail_factory)


def test_custom_openai_compatible_anthropic_catalog_and_remove_provider(tmp_path, monkeypatch):
    for var in ('SGI_PROVIDERS_JSON', 'SGI_AI_BASE_URL', 'SGI_AI_MODEL'):
        monkeypatch.delenv(var, raising=False)
    stored = {}
    monkeypatch.setattr(adaptive_ai, 'store_secret', lambda folder, name, key: stored.__setitem__(name, key))
    monkeypatch.setattr(adaptive_ai, 'delete_secret', lambda folder, name: stored.pop(name, None))

    # Custom HTTPS compatible endpoint (outside KNOWN_CLOUD_PROVIDERS) must be accepted
    p_custom = adaptive_ai.configure_cloud(tmp_path, 'https://custom-ai.example.com/v1', 'future-model-9', 'k-cust')
    assert p_custom['api_style'] == 'compatible'
    assert p_custom['local'] is False
    assert p_custom['base_url'] == 'https://custom-ai.example.com/v1'

    # Anthropic endpoint auto-detects api_style='anthropic' and passes configured_providers
    p_ant = adaptive_ai.configure_cloud(tmp_path, 'https://api.anthropic.com/v1', 'claude-sonnet-4-6', 'k-ant')
    assert p_ant['api_style'] == 'anthropic'
    assert p_ant['name'] == 'anthropic'
    assert p_ant['local'] is False

    # Loopback local compatible server (LM Studio / vLLM) without key
    p_lm = adaptive_ai.configure_cloud(tmp_path, 'http://127.0.0.1:1234/v1', 'qwen3.5-9b-gguf', '', name='lmstudio')
    assert p_lm['local'] is True
    assert p_lm['api_style'] == 'compatible'
    assert p_lm['key_env'] == 'SGI_LOCAL_API_KEY'

    assert adaptive_ai.remove_provider(tmp_path, p_custom['name']) is True
    assert p_custom['name'] not in stored
    assert adaptive_ai.remove_provider(tmp_path, 'inexistente') is False
    assert [p['name'] for p in load(tmp_path)] == ['anthropic', 'lmstudio']

    # Custom OpenAI-compatible catalog + Anthropic live catalog
    def catalog_handler(request):
        if request.url.host == 'api.anthropic.com':
            assert request.url.path == '/v1/models'
            assert request.headers['x-api-key'] == 'sk-ant'
            assert request.headers['anthropic-version'] == '2023-06-01'
            return httpx.Response(200, json={
                'data': [
                    {'id': 'claude-3-5-haiku', 'display_name': 'Claude 3.5 Haiku', 'created_at': '2024-10-22T00:00:00Z'},
                    {'id': 'claude-sonnet-4-6', 'display_name': 'Claude Sonnet 4.6', 'created_at': '2026-05-01T00:00:00Z'},
                ],
                'has_more': False,
            })
        assert request.url.host == '127.0.0.1'
        assert request.url.path == '/v1/models'
        return httpx.Response(200, json={
            'data': [
                {'id': 'text-embedding-3-large'},
                {'id': 'legacy-chat', 'created': 1700000000},
                {'id': 'future-chat-v5', 'created': 1790000000},
            ]
        })

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(catalog_handler), **kwargs)
    ant_models = adaptive_ai.list_cloud_models('https://api.anthropic.com/v1', 'sk-ant', client_factory=factory)
    assert [m['id'] for m in ant_models] == ['claude-sonnet-4-6', 'claude-3-5-haiku']

    with pytest.raises(ValueError, match='origem'):
        adaptive_ai.list_cloud_models('https://custom-ai.example.com/v1', 'k-cust', client_factory=factory)
    cust_models = adaptive_ai.list_cloud_models('http://127.0.0.1:1234/v1', '', client_factory=factory)
    assert [m['id'] for m in cust_models] == ['future-chat-v5', 'legacy-chat']


def test_anthropic_sse_streaming_and_test_connection(monkeypatch):
    class Draft(BaseModel):
        summary: str

    monkeypatch.setenv('SGI_TEST_ANTHROPIC_KEY', 'sk-ant-test')
    provider = {
        'name': 'anthropic',
        'base_url': 'https://api.anthropic.com/v1',
        'model': 'claude-sonnet-4-6',
        'key_env': 'SGI_TEST_ANTHROPIC_KEY',
        'local': False,
        'api_style': 'anthropic',
    }
    captured = {}

    class SSEStream(httpx.SyncByteStream):
        def __init__(self, chunks):
            self._chunks = chunks

        def __iter__(self):
            for c in self._chunks:
                yield c.encode('utf-8')

    def handler(request):
        if request.method == 'GET':
            assert request.url.path == '/v1/models'
            return httpx.Response(200, json={'data':[{'id':'claude-sonnet-4-6'}]})
        assert request.url.path == '/v1/messages'
        assert request.headers['x-api-key'] == 'sk-ant-test'
        assert request.headers['anthropic-version'] == '2023-06-01'
        body = json.loads(request.content)
        captured['body'] = body
        if not body.get('stream'):
            return httpx.Response(200, json={
                'type': 'message',
                'content': [{'type': 'tool_use', 'id': 't1', 'name': 'structured_response', 'input': {'ok': True}}],
                'stop_reason': 'tool_use',
            })
        assert 'system' in body and all(m['role'] != 'system' for m in body['messages'])
        assert body['tool_choice'] == {'type': 'tool', 'name': 'structured_response'}
        events = [
            'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"tool_use","id":"t1","name":"structured_response","input":{}}}\n\n',
            'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"{\\"summary\\":\\"Anthropic "}}\n\n',
            'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"SSE OK\\"}"}}\n\n',
            'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"tool_use"}}\n\n',
            'event: message_stop\ndata: {"type":"message_stop"}\n\n',
        ]
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=SSEStream(events))

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(handler), **kwargs)
    with pytest.raises(ValueError, match='custo zero'):
        ai_router.route_call(Draft, 'Teste Anthropic.', [], {'allow_external': True},
            SimpleNamespace(external_ai_allowed=True), [provider], client_factory=factory, max_retries=0)
    with factory() as client:
        raw = ai_router._stream_anthropic(
            client, provider, 'sk-ant-test',
            [{'role':'system','content':'Exemplo'}, {'role':'user','content':'Teste'}],
            Draft, ai_router.TaskProfile(kind='analysis'), None, None,
        )
    assert ai_router._validate_output(Draft, raw, []) == {'summary':'Anthropic SSE OK'}

    probe = adaptive_ai.test_provider_connection(
        'https://api.anthropic.com/v1',
        'claude-sonnet-4-6',
        'sk-ant-test',
        client_factory=factory,
    )
    assert probe['ok'] and probe['mode'] == 'metadata' and not probe['eligible_zero_cost']


def test_semantic_prefix_only_for_nomic_models():
    docs = [{'text': 'controle de documentos'}, {'text': 'inspeção de segurança'}]
    seen_inputs = {}

    def make_factory(tag_name):
        def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models': [{'name': tag_name}]})
            seen_inputs[tag_name] = json.loads(request.content)['input']
            return httpx.Response(200, json={'embeddings': [[1.0, 0.0], [0.2, 0.8], [0.9, 0.1]]})

        return lambda **kwargs: httpx.Client(transport=httpx.MockTransport(handler), **kwargs)

    ranked_nomic, used_nomic = semantic.rerank('segurança', docs, 'nomic-embed-text:latest', client_factory=make_factory('nomic-embed-text:latest'))
    assert used_nomic is True and ranked_nomic == docs[::-1]
    assert seen_inputs['nomic-embed-text:latest'][0].startswith('search_query: ')
    assert seen_inputs['nomic-embed-text:latest'][1].startswith('search_document: ')

    ranked_minilm, used_minilm = semantic.rerank('segurança', docs, 'all-minilm:latest', client_factory=make_factory('all-minilm:latest'))
    assert used_minilm is True and ranked_minilm == docs[::-1]
    assert seen_inputs['all-minilm:latest'] == ['segurança', 'controle de documentos', 'inspeção de segurança']

    ranked_bge, used_bge = semantic.rerank('segurança', docs, 'bge-m3:latest', client_factory=make_factory('bge-m3:latest'))
    assert used_bge is True
    assert seen_inputs['bge-m3:latest'] == ['segurança', 'controle de documentos', 'inspeção de segurança']
