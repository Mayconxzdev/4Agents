"""Comprehensive acceptance & regression suite for the Adaptive Technology Ecosystem & Discovery Lab."""
from __future__ import annotations

import os
from pathlib import Path
import time

import httpx
import pytest

from sgi import ai_router
from sgi.capability_adapters import builtin_registry
from sgi.discovery_lab import (
    DiscoveryLab,
    EcosystemRegistryStore,
    GovernancePolicy,
    benchmark_model_candidates,
    default_benchmark_suite,
    default_portal_model_tasks,
    detect_environment_inventory,
    qualify_candidate,
    verify_candidate_compatibility,
)
from sgi.ecosystem_catalog import (
    CandidateArtifact,
    VulnerabilityRecord,
    classify_artifact,
    discover_ecosystem_candidates,
    get_builtin_candidate,
    get_builtin_implementation,
    is_runtime_executable,
    validate_cnpj,
    validate_cpf,
)
from sgi.ecosystem_runtime import (
    EcosystemExecutionError,
    ensure_runtime_store,
    execute_with_fallback,
    register_ecosystem_capabilities,
    select_best_implementation,
)
from sgi.goals import ExecutionProfile, GoalSpec
from sgi.capabilities import plan_goal
from sgi.native_service import Service


# ---------------------------------------------------------------------------
# 1. New Capability NOT in Initial Catalog (anonimizacao_lgpd) — End-to-End
# ---------------------------------------------------------------------------

def test_new_capability_lgpd_qualified_in_isolation_and_executed_in_portal(tmp_path, monkeypatch):
    # Strictly offline: no network requests allowed during qualification & execution
    monkeypatch.setattr(httpx.Client, 'send', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('HTTP proibido offline')))

    assert validate_cpf('52998224725') is True
    assert validate_cpf('11111111111') is False
    assert validate_cnpj('11222333000181') is True
    assert validate_cnpj('11222333000199') is False

    # Qualify the brand-new capability anonimizacao_lgpd from scratch in an empty store
    store = EcosystemRegistryStore(tmp_path / 'ecosystem_registry.json')
    assert store.list_approved(capability='anonimizacao_lgpd') == []

    env = detect_environment_inventory(include_ollama=False)
    baseline_c = get_builtin_candidate('lgpd.regex_checksum')
    nlp_c = get_builtin_candidate('lgpd.contextual_nlp')
    assert baseline_c is not None and nlp_c is not None

    q_base = qualify_candidate(baseline_c, env=env)
    assert q_base.qualified is True
    assert q_base.metrics.quality >= 60.0
    store.approve_and_record(baseline_c, q_base, actor='consultor-qa', note='baseline lgpd v1')

    q_nlp = qualify_candidate(nlp_c, env=env, baseline_candidate=baseline_c)
    assert q_nlp.qualified is True
    assert q_nlp.metrics.quality >= q_base.metrics.quality
    store.approve_and_record(nlp_c, q_nlp, actor='consultor-qa', note='contextual nlp lgpd v2')

    # Dynamically register into CapabilityRegistry without rewriting core
    reg = builtin_registry(ecosystem_store=store)
    lgpd_specs = reg.outputs().get('anonimizacao_lgpd')
    assert lgpd_specs is not None and len(lgpd_specs) >= 2

    # Execute end-to-end inside Portal SGI Service + job pipeline
    svc = Service(tmp_path / 'portal_data')
    try:
        cid = svc.add_company('Clínica Vida Segura Ltda', sector='Saúde', description='Atendimento ocupacional')
        doc_path = tmp_path / 'prontuario.txt'
        doc_path.write_text(
            'Colaborador: Maria Fernanda Costa\n'
            'CPF: 529.982.247-25\n'
            'CNPJ Clínica: 11.222.333/0001-81\n'
            'E-mail: maria.costa@vidasegura.com.br\n'
            'Telefone: (11) 98765-4321\n',
            encoding='utf-8',
        )
        doc_id = svc.import_file(cid, doc_path)
        jid = svc.create_job(
            cid,
            'dados',
            'Aplicar anonimizacao lgpd para mascarar cpf e dados pessoais do prontuario',
            [doc_id],
            auto=True,
            ai=False,
        )
        deadline = time.monotonic() + 15
        job = None
        while time.monotonic() < deadline:
            job = next(j for j in svc.jobs(cid) if j['id'] == jid)
            if job['status'] in ('aguardando revisão', 'pausado'):
                break
            time.sleep(0.05)
        assert job and job['status'] == 'aguardando revisão', job
        lgpd_res = next((r for r in job['results'] if r['tool'] == 'anonimizacao_lgpd'), None)
        assert lgpd_res is not None, f'anonimizacao_lgpd não executado no trabalho: {[r["tool"] for r in job["results"]]}'
        out = lgpd_res['data']
        assert '529.982.247-25' not in out['anonymized_text']
        assert 'maria.costa@vidasegura.com.br' not in out['anonymized_text']
        assert out['redaction_count'] >= 4
        assert out['implementation_id'] in ('lgpd.contextual_nlp', 'lgpd.regex_checksum')
    finally:
        svc.close()


# ---------------------------------------------------------------------------
# 2. Compare 2+ Real Implementations of the Same Task vs Baseline
# ---------------------------------------------------------------------------

def test_compare_multiple_real_implementations_vs_baseline(tmp_path):
    env = detect_environment_inventory(include_ollama=False)

    # Task A: anonimizacao_lgpd (regex_checksum vs contextual_nlp)
    c_regex = get_builtin_candidate('lgpd.regex_checksum')
    c_nlp = get_builtin_candidate('lgpd.contextual_nlp')
    q_regex = qualify_candidate(c_regex, env=env)
    q_nlp = qualify_candidate(c_nlp, env=env, baseline_candidate=c_regex)

    assert q_regex.qualified and q_nlp.qualified
    assert q_nlp.metrics.quality > q_regex.metrics.quality
    assert q_nlp.baseline_metrics is not None
    assert q_nlp.beats_baseline is True
    assert q_nlp.metrics.privacy_score >= 90.0
    assert q_nlp.metrics.cost_score >= 90.0

    # Task B: reranking_ptbr (bm25_lexical vs tfidf_phrase)
    c_bm25 = get_builtin_candidate('rerank.bm25_lexical')
    c_tfidf = get_builtin_candidate('rerank.tfidf_phrase')
    q_bm25 = qualify_candidate(c_bm25, env=env)
    q_tfidf = qualify_candidate(c_tfidf, env=env, baseline_candidate=c_bm25)

    assert q_bm25.qualified and q_tfidf.qualified
    assert q_bm25.metrics.composite_score > 0 and q_tfidf.metrics.composite_score > 0
    assert q_tfidf.baseline_metrics is not None


# ---------------------------------------------------------------------------
# 3. Compare Models of Different Sizes Across Multiple Hardware Profiles
# ---------------------------------------------------------------------------

def test_compare_model_sizes_and_adapt_across_hardware_profiles(tmp_path):
    models = [c for c in discover_ecosystem_candidates('', allow_network=False) if c.artifact_class == 'ai_model']
    local_sizes = {m.param_billions for m in models if m.privacy_scope == 'local'}
    assert len(local_sizes) >= 4, 'Deve comparar modelos de múltiplos tamanhos (1.5B, 4B, 8B, 14B, 32B)'

    # Profile 1: Legacy 4 GiB RAM CPU-only PC
    env_low = detect_environment_inventory(
        include_ollama=False,
        hardware={'ram_gib': 4.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False},
    )
    rep_low = benchmark_model_candidates(models, tasks=default_portal_model_tasks(), env=env_low)
    assert rep_low.recommended_model_id is not None
    low_winner = next(e for e in rep_low.entries if e.model_id == rep_low.recommended_model_id)
    assert low_winner.param_billions <= 4.0
    assert low_winner.privacy_scope == 'local'

    # Profile 2: Mid-tier 16 GiB RAM CPU-only PC
    env_mid = detect_environment_inventory(
        include_ollama=False,
        hardware={'ram_gib': 16.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False},
    )
    rep_mid = benchmark_model_candidates(models, tasks=default_portal_model_tasks(), env=env_mid)
    assert rep_mid.recommended_model_id is not None
    mid_winner = next(e for e in rep_mid.entries if e.model_id == rep_mid.recommended_model_id)
    assert mid_winner.param_billions >= low_winner.param_billions

    # Profile 3: Workstation 64 GiB RAM + 16 GiB VRAM GPU
    env_gpu = detect_environment_inventory(
        include_ollama=False,
        hardware={'ram_gib': 64.0, 'vram_gib': 16.0, 'has_dedicated_gpu': True, 'gpu_name': 'RTX 4080'},
    )
    rep_gpu = benchmark_model_candidates(models, tasks=default_portal_model_tasks(), env=env_gpu)
    assert rep_gpu.recommended_model_id is not None
    gpu_winner = next(e for e in rep_gpu.entries if e.model_id == rep_gpu.recommended_model_id)
    assert gpu_winner.param_billions > low_winner.param_billions
    assert rep_low.recommended_model_id != rep_gpu.recommended_model_id

    # Verify ai_router dynamically integrates ecosystem benchmark rankings (no static list!)
    store = EcosystemRegistryStore(tmp_path / 'reg.json')
    store.record_model_benchmark(rep_gpu, note='benchmark workstation gpu')
    providers = [
        {'name': 'local-small', 'model': 'qwen2.5:1.5b', 'local': True, 'base_url': 'http://127.0.0.1:11434/v1'},
        {'name': 'local-14b', 'model': 'qwen2.5:14b', 'local': True, 'base_url': 'http://127.0.0.1:11434/v1'},
    ]
    ranked_local, trace = ai_router.rank_providers_with_ecosystem(
        providers,
        ai_router.DRAFTING_PROFILE,
        ecosystem_store=store,
        hardware={'ram_gib': 64.0, 'vram_gib': 16.0, 'has_dedicated_gpu': True},
    )
    assert all(p['local'] for p in ranked_local)
    assert ranked_local[0]['model'] == 'qwen2.5:14b'
    assert len(trace) == 2


# ---------------------------------------------------------------------------
# 4. Forced Unavailability & Automatic Fallback Between Qualified Alternatives
# ---------------------------------------------------------------------------

def test_forced_unavailability_and_runtime_failure_automatic_fallback(tmp_path):
    store = ensure_runtime_store(tmp_path, bootstrap=True)
    hw = {'ram_gib': 16.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False}
    payload = {'text': 'Responsável: Carlos Lima, CPF 529.982.247-25, e-mail carlos@industria.com.br'}

    primary = select_best_implementation('anonimizacao_lgpd', registry_store=store, hardware_profile=hw)
    assert primary['selected_id'] == 'lgpd.contextual_nlp'

    # Case A: Force primary unavailable -> automatically selects lgpd.regex_checksum
    fb_res = execute_with_fallback(
        'anonimizacao_lgpd',
        payload,
        registry_store=store,
        hardware_profile=hw,
        unavailable=('lgpd.contextual_nlp',),
    )
    assert fb_res['selected_id'] == 'lgpd.regex_checksum'
    assert fb_res['fallback_used'] is True
    assert '529.982.247-25' not in fb_res['output']['anonymized_text']

    # Case B: Primary fails health check / throws runtime exception -> seamless fallback
    def crashing_resolver(cand_dict):
        if cand_dict.get('id') == 'lgpd.contextual_nlp':
            def _boom(_p):
                raise RuntimeError('Dependência NLP temporariamente indisponível')
            return _boom
        return get_builtin_implementation(cand_dict.get('implementation_ref', ''))

    fb_crash = execute_with_fallback(
        'anonimizacao_lgpd',
        payload,
        registry_store=store,
        hardware_profile=hw,
        implementation_resolver=crashing_resolver,
    )
    assert fb_crash['selected_id'] == 'lgpd.regex_checksum'
    assert fb_crash['fallback_used'] is True
    assert len(fb_crash['attempts']) == 2
    assert fb_crash['attempts'][0]['ok'] is False and fb_crash['attempts'][1]['ok'] is True


# ---------------------------------------------------------------------------
# 5. Privacy, Authorization, Cost & Taxonomy Security Policies
# ---------------------------------------------------------------------------

def test_privacy_authorization_cost_and_taxonomy_policies_enforced(tmp_path):
    store = EcosystemRegistryStore(tmp_path / 'policy_reg.json')
    env = detect_environment_inventory(include_ollama=False)

    # Approve a PAID EXTERNAL implementation of a custom capability, plus NO local fallback
    cloud_cand = CandidateArtifact(
        id='ext.paid_analyzer',
        name='Analisador Nuvem Pago',
        capability='anonimizacao_lgpd',
        version='1.0.0',
        origin_ecosystem='openrouter',
        source_url='https://openrouter.ai/models/demo',
        license_spdx='MIT',
        artifact_class='executable_capability',
        ram_gib=0.1,
        offline_capable=False,
        privacy_scope='external',
        cost_tier='medium',
        cost_estimate=5.0,
        maintenance_score=90.0,
        pt_br_support=True,
        implementation_ref='lgpd.regex_checksum',
    )
    perm_policy = GovernancePolicy(
        allow_external=True,
        confidentiality='público',
        execution_profile='ia_externa',
        max_cost_estimate=10.0,
    )
    q_cloud = qualify_candidate(cloud_cand, env=env, policy=perm_policy)
    assert q_cloud.qualified is True
    store.approve_and_record(cloud_cand, q_cloud, actor='admin')

    # Local implementation also registered
    local_cand = get_builtin_candidate('lgpd.regex_checksum')
    q_local = qualify_candidate(local_cand, env=env)
    store.approve_and_record(local_cand, q_local, actor='admin')

    hw = {'ram_gib': 8.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False}
    payload = {'text': 'CPF 529.982.247-25'}

    # 1) Confidential 'local' document + local impl unavailable -> MUST REFUSE fallback to external cloud!
    with pytest.raises(EcosystemExecutionError):
        execute_with_fallback(
            'anonimizacao_lgpd',
            payload,
            registry_store=store,
            hardware_profile=hw,
            policy={'confidentiality': 'local', 'allow_external': True, 'external_ai_allowed': True},
            unavailable=('lgpd.regex_checksum',),
        )

    # 2) Public document BUT max_cost=0 -> MUST block paid external implementation!
    with pytest.raises(EcosystemExecutionError):
        execute_with_fallback(
            'anonimizacao_lgpd',
            payload,
            registry_store=store,
            hardware_profile=hw,
            policy={'confidentiality': 'público', 'allow_external': True, 'external_ai_allowed': True, 'max_cost': 0.0},
            unavailable=('lgpd.regex_checksum',),
        )

    # 3) Symbolic execution profile MUST block external/generative candidates
    with pytest.raises(EcosystemExecutionError):
        execute_with_fallback(
            'anonimizacao_lgpd',
            payload,
            registry_store=store,
            hardware_profile=hw,
            policy={'confidentiality': 'público', 'execution_profile': ExecutionProfile.SYMBOLIC.value, 'allow_external': True},
            unavailable=('lgpd.regex_checksum',),
        )

    # 4) Taxonomy separation: dev_skill & agent_instruction MUST NEVER execute in product or qualify as runtime tools
    all_cands = discover_ecosystem_candidates('', allow_network=False)
    dev_skills = [c for c in all_cands if classify_artifact(c) == 'dev_skill']
    agent_instrs = [c for c in all_cands if classify_artifact(c) == 'agent_instruction']
    assert dev_skills and agent_instrs
    for non_exec in dev_skills + agent_instrs:
        assert is_runtime_executable(non_exec) is False
        compat = verify_candidate_compatibility(non_exec, env)
        assert compat.compatible is False


# ---------------------------------------------------------------------------
# 6. Incompatible Dependency Rejection, Vulnerability Gate, Safe Update & Rollback
# ---------------------------------------------------------------------------

def test_incompatible_dependency_rejection_safe_update_and_rollback(tmp_path):
    lab = DiscoveryLab(tmp_path)
    lab.bootstrap_default_capabilities()
    env = detect_environment_inventory(include_ollama=False)
    rev_initial = lab.store.active_revision

    base = get_builtin_candidate('lgpd.regex_checksum')
    assert base is not None

    # A) Reject incompatible Python/dependency requirement
    bad_dep = base.model_copy(update={
        'version': '2.0.0',
        'min_python': '3.99',
        'dependencies': ['pacote-inexistente-xyz>=9.0'],
    })
    res_bad_dep = lab.store.safe_update('lgpd.regex_checksum', bad_dep, env=env, actor='qa')
    assert res_bad_dep['promoted'] is False
    assert lab.store.active_revision == rev_initial
    assert lab.store.get_approved('lgpd.regex_checksum')['candidate']['version'] == base.version

    # B) Reject prohibited license (non-commercial) & unmitigated critical vulnerability
    bad_lic = base.model_copy(update={'version': '2.1.0', 'license_spdx': 'CC-BY-NC-4.0'})
    res_bad_lic = lab.store.safe_update('lgpd.regex_checksum', bad_lic, env=env, actor='qa')
    assert res_bad_lic['promoted'] is False

    bad_cve = base.model_copy(update={
        'version': '2.2.0',
        'known_vulnerabilities': [
            VulnerabilityRecord(cve_id='CVE-2026-99999', severity='critical', summary='RCE crítica', mitigated=False),
        ],
    })
    res_bad_cve = lab.store.safe_update('lgpd.regex_checksum', bad_cve, env=env, actor='qa')
    assert res_bad_cve['promoted'] is False
    assert lab.store.active_revision == rev_initial

    # C) Validated safe update v1 -> v1.2.0 succeeds, then rollback cleanly restores v1
    good_v2 = base.model_copy(update={'version': '1.2.0'})
    res_ok = lab.store.safe_update('lgpd.regex_checksum', good_v2, env=env, actor='qa')
    assert res_ok['promoted'] is True
    assert lab.store.active_revision == rev_initial + 1
    assert lab.store.get_approved('lgpd.regex_checksum')['candidate']['version'] == '1.2.0'

    # Monitor detects newer version / vulnerability cleanly
    mon = lab.store.monitor_updates_and_vulnerabilities([base.model_copy(update={'version': '1.3.0'})])
    assert len(mon['outdated']) >= 1

    # Provisioning blocks installation without explicit permission
    prov_denied = lab.store.provision_candidate(good_v2, permissions={'allow_install': False})
    assert prov_denied['status'] == 'permission_denied'

    # Deterministic rollback restores previous version and preserves audit trail
    rb = lab.store.rollback(target_revision=rev_initial, actor='qa', reason='Regressão simulada na v1.2.0')
    assert rb['rolled_back'] is True
    assert lab.store.get_approved('lgpd.regex_checksum')['candidate']['version'] == base.version
    assert any(e.get('action') == 'rollback' for e in lab.store.audit_log())


# ---------------------------------------------------------------------------
# 7. Windows Desktop UI & Service Discovery Lab Integration
# ---------------------------------------------------------------------------

def test_desktop_ui_discovery_lab_dialog_and_service_methods(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QLabel, QTableWidget
    import native_main
    from native_ecosystem_ui import ecosystem_lab_dialog

    app = QApplication.instance() or QApplication([])
    svc = Service(tmp_path / 'ui_eco_data')
    monkeypatch.setattr(svc, 'discover_ai', lambda: [])

    st = svc.ecosystem_status(include_ollama=False)
    assert st['active_revision'] >= 1
    assert len(st['approved_capabilities']) >= 4

    disc = svc.run_discovery_lab('lgpd', allow_network=False)
    assert disc['total'] >= 2

    exec_out = svc.execute_adaptive_capability(
        'anonimizacao_lgpd',
        {'text': 'Colaborador: Pedro Rocha, CPF 529.982.247-25'},
        hardware_profile={'ram_gib': 8.0, 'vram_gib': 0.0, 'has_dedicated_gpu': False},
    )
    assert '529.982.247-25' not in exec_out['output']['anonymized_text']

    win = native_main.Window(svc)
    try:
        win.settings()
        app.processEvents()
        settings_labels = ' | '.join(lbl.text() for lbl in win.findChildren(QLabel))
        assert 'Discovery Lab' in settings_labels

        dlg = ecosystem_lab_dialog(win)
        try:
            dlg_labels = ' | '.join(lbl.text() for lbl in dlg.findChildren(QLabel))
            assert 'Discovery Lab' in dlg_labels
            tables = dlg.findChildren(QTableWidget)
            assert len(tables) == 2
            assert tables[0].rowCount() >= 4
            assert tables[1].rowCount() >= 5
        finally:
            dlg.close()
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        svc.close()
        app.processEvents()
