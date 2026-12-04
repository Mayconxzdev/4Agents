from types import SimpleNamespace

import httpx

from scripts import homologar_missao_13a as benchmark


def test_public_discovery_does_not_send_credentials_or_promote_announcements():
    requests = []
    catalog = {
        'data': [
            {
                'id': 'sample/current:free',
                'pricing': {'prompt': '0', 'completion': '0', 'image': '0'},
                'architecture': {'input_modalities': ['text', 'image'], 'output_modalities': ['text']},
                'supported_parameters': ['response_format'],
                'context_length': 8192,
            },
            {'id': 'sample/fee:free', 'pricing': {'prompt': '0', 'completion': '0', 'image': '0.1'}},
            {'id': 'sample/unpriced:free', 'pricing': {'prompt': '0'}},
        ],
    }

    def responder(request):
        requests.append(request)
        return httpx.Response(200, json=catalog)

    with httpx.Client(transport=httpx.MockTransport(responder)) as client:
        report = benchmark.discover_public(client, endpoint_limit=0)

    assert len(requests) == 1
    assert requests[0].method == 'GET'
    assert str(requests[0].url) == 'https://openrouter.ai/api/v1/models'
    assert 'authorization' not in requests[0].headers
    assert report['catalog']['http_status'] == 200
    assert len(report['catalog']['body_sha256']) == 64
    by_model = {model['id']: model for model in report['models']}
    assert by_model['sample/current:free']['price_class'] == 'catalog_zero'
    assert by_model['sample/current:free']['account_verified'] is False
    assert by_model['sample/current:free']['inference_tested'] is False
    assert by_model['sample/fee:free']['price_class'] == 'positive'
    assert by_model['sample/unpriced:free']['price_class'] == 'unknown'


def test_rubric_separates_grounding_accuracy_completeness_and_format():
    case = benchmark.CASES[0]
    first, second = case.expected[:2]
    data = {
        'fields': [
            {'key': first.key, 'value': first.accepted[0], 'source_ids': [999]},
            {'key': second.key, 'value': 'valor divergente', 'source_ids': list(second.source_ids)},
        ],
    }
    result = benchmark.score(case, data)

    assert result['format_valid'] is True
    assert 0 < result['accuracy'] < 1
    assert 0 < result['grounding'] < 1
    assert result['completeness'] == 2 / len(case.expected)
    assert result['approved'] is False
    assert 'valor divergente' not in str(result)


def test_benchmark_snapshot_does_not_treat_the_zero_ceiling_as_billed_cost(tmp_path):
    case = benchmark.CASES[0]
    names = []

    def route(schema, prompt, sources, options, company, providers, **kwargs):
        names.append(providers[0]['model'])
        assert options['disable_cache'] and options['benchmark_single_model']
        assert options['max_cost_usd'] == 0
        assert options['allow_external'] and company.external_ai_allowed
        assert all(src['confidentiality'] == 'público' for src in sources)
        data = {'fields': [{'key': field.key, 'value': field.accepted[0],
                            'source_ids': list(field.source_ids)} for field in case.expected]}
        return data, {'model_reported': providers[0]['model'], 'tokens_reported': 12}

    provider = {'name': 'test', 'model': 'sample/current:free', 'local': False,
                'base_url': 'https://openrouter.ai/api/v1'}
    report = benchmark.run_samples(tmp_path, [provider], cases=(case,), repeats=1, route=route)
    entry = report['entries'][0]
    assert names == ['sample/current:free']
    assert report['transport'] == 'test_transport'
    assert entry['cases'][0]['metrics']['approved'] is False
    assert entry['cases'][0]['error'] == 'cost_not_reported'
    assert entry['cases'][0]['tokens_reported'] == 12
    assert entry['cases'][0]['cost_reported_usd'] is None
    assert entry['cases'][0]['cost_limit_usd'] == 0
    assert entry['p50_ms'] is None and entry['p95_ms'] is None
    assert report['cost_evidence'] == 'unknown'
    assert benchmark.routing_summary(report)['entries'] == []


def test_benchmark_only_homologates_observed_zero_cost(tmp_path):
    case = benchmark.CASES[0]

    def route(schema, prompt, sources, options, company, providers, **kwargs):
        data = {'fields': [{'key': field.key, 'value': field.accepted[0],
                            'source_ids': list(field.source_ids)} for field in case.expected]}
        return data, {'model_reported': providers[0]['model'], 'tokens_reported': 12,
                      'cost_reported_usd': 0.0}

    provider = {'name': 'test', 'model': 'sample/current:free', 'local': False,
                'base_url': 'https://openrouter.ai/api/v1'}
    report = benchmark.run_samples(tmp_path, [provider], cases=(case,), repeats=1, route=route)
    assert report['cost_evidence'] == 'reported_zero'
    assert report['entries'][0]['cases'][0]['metrics']['approved'] is True
    assert benchmark._benchmark_cost_proven(report) is True
    assert report['entries'][0]['p95_ms'] >= report['entries'][0]['p50_ms'] >= 0


def test_routing_summary_ignores_untested_routes_and_averages_relevant_samples():
    report = {'transport': 'live', 'executed_at': '2026-12-03T16:00:00+00:00', 'entries': [
        {'provider': 'cloud', 'model': 'sample/current:free', 'local': False, 'cases': [
            {'task_kind': 'analysis', 'quality_score': 90, 'error': None},
            {'task_kind': 'analysis', 'quality_score': 70, 'error': None},
            {'task_kind': 'analysis', 'quality_score': 0, 'error': 'transport_failure'},
        ]},
        {'provider': 'cloud', 'model': 'openrouter/free', 'local': False, 'cases': []},
        {'provider': 'private', 'model': 'local', 'local': True, 'cases': []},
    ]}

    summary = benchmark.routing_summary(report)
    assert summary['transport'] == 'live'
    assert summary['entries'] == [{
        'provider': 'cloud', 'model': 'sample/current:free', 'local': False,
        'cases': [{'task_kind': 'analysis', 'quality_score': 80.0, 'error': ''}],
    }]
