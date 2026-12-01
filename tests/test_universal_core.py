import json
import time
from contextlib import contextmanager
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from pydantic import TypeAdapter

from sgi.capabilities import CapabilityRegistry, CapabilitySpec, plan_goal
from sgi.goals import GoalSpec


def goal(*deliverables, **kwargs):
    return GoalSpec(
        version=2, company_id=1, objective='experiment', request='Produzir entregáveis de teste.',
        deliverables=list(deliverables), documents=[], execution_profile='simbolico',
        public_research=False, **kwargs,
    )


def register(registry, key, output, **kwargs):
    registry.register(CapabilitySpec(key=key, output=output, **kwargs), lambda context: {'data': {}})


def test_new_outputs_compose_transitive_dependencies_and_share_producers():
    registry = CapabilityRegistry()
    register(registry, 'local.ler', 'extracao')
    register(registry, 'local.medir', 'medicao', requires=('extracao',))
    register(registry, 'local.concluir', 'conclusao', requires=('medicao',))
    register(registry, 'local.ficha', 'ficha', requires=('extracao',))
    assert [n.target for n in plan_goal(goal('conclusao', 'ficha'), registry, {}).nodes] == [
        'extracao', 'medicao', 'conclusao', 'ficha',
    ]
    assert [n.target for n in plan_goal(goal('ficha'), registry, {}).nodes] == ['extracao', 'ficha']


def test_replanning_preserves_completed_artifacts_and_tries_another_contract_implementation():
    registry = CapabilityRegistry()
    register(registry, 'extract', 'base')
    register(registry, 'fast', 'response', requires=('base',), quality=90)
    register(registry, 'portable', 'response', requires=('base',), quality=60)
    original = goal('response')
    assert plan_goal(original, registry, {}).nodes[-1].capability == 'fast@1'
    plan = plan_goal(original, registry, {}, completed={'base'}, failed={'fast@1'})
    assert [(n.target, n.capability) for n in plan.nodes] == [('response', 'portable@1')]


def test_cycle_is_explained_and_independent_goal_is_kept():
    registry = CapabilityRegistry()
    register(registry, 'first', 'a', requires=('b',))
    register(registry, 'second', 'b', requires=('a',))
    register(registry, 'independent', 'c')
    plan = plan_goal(goal('a', 'c'), registry, {})
    assert [n.target for n in plan.nodes] == ['c', 'a']
    assert plan.nodes[-1].capability is None
    assert 'ciclo' in plan.nodes[-1].reason.lower()


def test_policy_hardware_availability_and_output_versions():
    registry = CapabilityRegistry()
    register(registry, 'confidential', 'answer@2', permissions={'external_data'}, quality=100)
    register(registry, 'gpu', 'answer@2', vram_gib=4, quality=90)
    registry.register(CapabilitySpec(key='down', output='answer@2', quality=80), lambda ctx: {}, available=lambda _: False)
    register(registry, 'old', 'answer', quality=100)
    register(registry, 'cpu', 'answer@2', quality=70)
    plan = plan_goal(goal('answer@2'), registry, {'vram_gib': 1, 'external_data': True})
    assert plan.nodes[0].capability == 'cpu@1'
    assert all(word in plan.nodes[0].reason for word in ('permissão', 'hardware', 'indisponível'))


def test_discovery_loads_only_qualified_version_and_keeps_builtins(monkeypatch):
    from sgi import capabilities

    loaded = []

    def plugin(name, version, setup):
        def load():
            loaded.append(version)
            return setup
        return SimpleNamespace(name=name, dist=SimpleNamespace(metadata={'Name': 'example'}, version=version), load=load)

    def setup(registry):
        register(registry, 'plugin.example', 'external_artifact')

    monkeypatch.setattr(capabilities, 'entry_points', lambda **kwargs: [
        plugin('provider', '2', setup), plugin('provider', '3', setup),
    ])
    registry = CapabilityRegistry()
    register(registry, 'builtin', 'internal_artifact')
    registry.discover({('example', '2', 'provider')})
    assert loaded == ['2']
    assert registry.get('plugin.example@1').origin == 'example==2'
    assert len(registry.outputs()) == 2


def test_installed_entry_point_adds_an_executable_deliverable(tmp_path, monkeypatch):
    from sgi.native_service import Service

    package = tmp_path / 'plugin_environment'
    metadata = package / 'sgi_example-4.2.dist-info'
    metadata.mkdir(parents=True)
    (metadata / 'METADATA').write_text('Name: sgi-example\nVersion: 4.2\n', encoding='utf-8')
    (metadata / 'entry_points.txt').write_text(
        '[portal_sgi.capabilities]\nqualified = sgi_example:register\n', encoding='utf-8')
    (package / 'sgi_example.py').write_text(
        'from sgi.capabilities import CapabilitySpec\n'
        'def execute(ctx):\n'
        '    assert ctx.native is None\n'
        '    return {"data": {"verified": True}}\n'
        'def register(registry):\n'
        '    registry.register(CapabilitySpec(key="example.external", output="external_report"), execute)\n',
        encoding='utf-8',
    )
    monkeypatch.syspath_prepend(str(package))
    monkeypatch.setattr(Service, 'hardware_profile', lambda _: {})
    with service_open(Service(tmp_path / 'data', approved_extensions=[('sgi-example', '4.2', 'qualified')])) as service:
        cid = service.add_company('Organização de avaliação')
        jid = service.create_job(cid, 'extensão', 'Gere o relatório experimental aprovado.', [],
                                 execution_profile='simbolico', deliverables=['external_report'])
        result = await_job(service, cid, jid)
        assert result['goal_met']
        assert result['results'][0]['capability'] == 'example.external@1'


def await_job(service, cid, jid):
    until = time.monotonic() + 12
    while time.monotonic() < until:
        job = next(j for j in service.jobs(cid) if j['id'] == jid)
        if job['status'] not in ('na fila', 'executando'):
            assert job['status'] == 'aguardando revisão', job
            return job
        time.sleep(.025)
    pytest.fail('Fila de execução não terminou')


def test_queue_replans_using_evidence_checks_output_and_keeps_independent_results(tmp_path, monkeypatch):
    from sgi.native_service import Service

    registry = CapabilityRegistry()
    calls = []

    def implementation(key, output, result, **kwargs):
        def call(ctx):
            calls.append(key)
            return {'data': result}
        registry.register(CapabilitySpec(key=key, output=output, **kwargs), call, output_type=TypeAdapter(dict))

    implementation('reader', 'evidence_base', {'qualified': True})
    implementation('insufficient', 'report', {'ready': False}, requires=('evidence_base',), quality=100,
                   preconditions=({'path': 'evidence.evidence_base.qualified', 'operation': 'equals', 'value': True},))
    implementation('alternative', 'report', {'ready': True}, requires=('evidence_base',), quality=80)
    implementation('independent', 'file', {'name': 'fixture'})
    implementation('needs_missing', 'pending', {}, requires=('missing',))
    monkeypatch.setattr(Service, 'hardware_profile', lambda _: {})
    with service_open(Service(tmp_path / 'data', registry=registry)) as service:
        cid = service.add_company('Laboratório sintético')
        jid = service.create_job(cid, 'novo', 'Combine entregas do laboratório.', [],
            execution_profile='simbolico', deliverables=['report', 'file', 'pending'],
            quality_criteria={'report': [{'path': 'ready', 'operation': 'equals', 'value': True}]})
        job = await_job(service, cid, jid)
        assert calls == ['reader', 'insufficient', 'alternative', 'independent']
        assert job['results'][1]['capability'] == 'alternative@1'
        assert not job['goal_met']
        assert job['results'][-1]['review_state'] == 'pendente de insumo'
        assert 'ready' in job['decision_log'][0]['reason']


def test_real_synthesis_falls_back_when_configured_generation_is_unavailable(tmp_path, monkeypatch):
    from sgi import consultation, native_service

    def unavailable(*args, **kwargs):
        raise ValueError('Provedor local indisponível durante o ensaio')

    provider = {'name': 'local-test', 'local': True, 'base_url': 'http://localhost:11434',
                'model': 'dummy', 'key_env': ''}
    monkeypatch.setattr(native_service, 'configured_providers', lambda _: [provider])
    monkeypatch.setattr(consultation, 'call_model', unavailable)
    monkeypatch.setattr(native_service.Service, 'hardware_profile', lambda _: {})
    with service_open(native_service.Service(tmp_path / 'data')) as service:
        cid = service.add_company('Serviço experimental de revisão')
        jid = service.create_job(cid, 'sintese', 'Consolide uma investigação preliminar.', [],
                                 execution_profile='ia_local', deliverables=['diagnostico', 'sintese_executiva'])
        job = await_job(service, cid, jid)
        assert job['goal_met']
        assert [r['capability'] for r in job['results']] == [
            'portal.diagnostico.local@1', 'portal.sintese_executiva.local@1',
        ]
        assert job['decision_log'][0]['implementation'] == 'portal.sintese_executiva.generation@1'
        export = tmp_path / 'result.zip'
        service.export(cid, jid, export)
        with ZipFile(export) as bundle:
            result = json.loads(bundle.read('resultados.json'))
            assert result['objetivo_atendido']
            assert result['objetivo_estruturado']['deliverables'] == ['diagnostico', 'sintese_executiva']


def test_registry_rejects_incompatible_schema_for_same_artifact_version():
    registry = CapabilityRegistry()
    registry.register(CapabilitySpec(key='vetted', output='result'), lambda ctx: {}, output_type=TypeAdapter(dict[str, int]))
    with pytest.raises(ValueError, match='Esquema diferente'):
        registry.register(CapabilitySpec(key='breaking', output='result'), lambda ctx: {}, output_type=TypeAdapter(dict[str, str]))
    registry.register(CapabilitySpec(key='breaking', output='result@2'), lambda ctx: {}, output_type=TypeAdapter(dict[str, str]))


def test_negative_evidence_replans_to_a_different_dependency(tmp_path, monkeypatch):
    from sgi.native_service import Service

    registry = CapabilityRegistry()
    registry.register(CapabilitySpec(key='probe', output='verified'), lambda ctx: {'data': {'ready': False}})
    registry.register(CapabilitySpec(
        key='preferred', output='report', requires=('verified',), quality=90,
        preconditions=({'path': 'evidence.verified.ready', 'operation': 'equals', 'value': True},),
    ), lambda ctx: pytest.fail('A evidência rejeitou a implementação preferida'))
    registry.register(CapabilitySpec(key='manual', output='manual_set'), lambda ctx: {'data': {'ready': True}})
    registry.register(CapabilitySpec(key='alternate', output='report', requires=('manual_set',)),
                      lambda ctx: {'data': ctx.inputs['manual_set']})
    monkeypatch.setattr(Service, 'hardware_profile', lambda _: {})
    with service_open(Service(tmp_path / 'data', registry=registry)) as service:
        cid = service.add_company('Instituto de pesquisa sintético')
        jid = service.create_job(cid, 'relatório', 'Prepare o relatório técnico da amostra.', [],
                                 execution_profile='simbolico', deliverables=['report'])
        result = await_job(service, cid, jid)
        assert result['goal_met']
        assert [r['tool'] for r in result['results']] == ['verified', 'manual_set', 'report']
        assert result['results'][-1]['capability'] == 'alternate@1'
        assert 'pré-condições' in result['results'][-1]['planning_reason']


def test_windows_service_recovers_v1_job_after_interruption(tmp_path):
    from sgi.models import ConsultationJob
    from sgi.native_service import Service

    folder = tmp_path / 'legacy'
    with service_open(Service(folder)) as service:
        cid = service.add_company('Laboratório legado')
        request = 'Organize a auditoria com o histórico já produzido.'
        legacy_goal = GoalSpec(company_id=cid, objective='qualidade', request=request,
                               deliverables=['diagnostico', 'auditoria'], documents=[],
                               execution_profile='simbolico', public_research=False)
        with service.factory() as db:
            job = ConsultationJob(company_id=cid, request_text=request, cursor=1,
                steps=['diagnostico', 'auditoria'], results=[{'tool': 'diagnostico', 'label': 'Registro anterior', 'data': {}}],
                options={'goal_spec': legacy_goal.model_dump(mode='json')}, status='executando', run_token='interrompido')
            db.add(job);db.flush()
            jid = job.id
            db.commit()
    with service_open(Service(folder)) as recovered:
        assert recovered.jobs(cid)[0]['status'] == 'pausado'
        recovered.resume(cid,jid)
        result = await_job(recovered, cid, jid)
        assert result['results'][0]['label'] == 'Registro anterior'
        assert result['results'][1]['tool'] == 'auditoria'


@contextmanager
def service_open(service):
    try:
        yield service
    finally:
        service.close()
