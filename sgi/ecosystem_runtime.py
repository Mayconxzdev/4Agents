"""Contextual runtime selection, policy-safe fallback execution, and CapabilityRegistry bridge.

Makes the Adaptive Technology Ecosystem actively participate in Portal SGI execution
while strictly preserving hardware fit, privacy/confidentiality, authorization, cost
limits, and taxonomy boundaries.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
import time
from typing import Any, Callable, Iterable

from .capabilities import CapabilityRegistry, CapabilitySpec, artifact_key
from .ecosystem_catalog import (
    EXECUTABLE_ARTIFACT_CLASSES,
    CandidateArtifact,
    classify_artifact,
    get_builtin_implementation, get_builtin_candidate,
)
from .goals import ExecutionProfile, InputRequired, Condition
from .ecosystem_metadata import digest

_SAFE_KEY_RE = re.compile(r'[^a-z0-9_.-]+')
_MAJOR_VERSION_RE = re.compile(r'(\d+)')

CAPABILITY_ALIASES: dict[str, tuple[str, ...]] = {
    'integridade_documental': ('integridade documental','verificar hash','checksum documental','verificar integridade'),
    'anonimizacao_lgpd': (
        'lgpd',
        'anonimizacao',
        'anonimizar',
        'pii',
        'dados pessoais',
        'mascarar cpf',
        'privacidade',
    ),
    'reranking_ptbr': (
        'reranking',
        'reordenacao',
        'busca semantica',
        'ranking documental',
    ),
    'extracao_tabular': (
        'extracao tabular',
        'perfil tabular',
        'planilha csv',
    ),
}

CAPABILITY_DOMAINS: dict[str, str] = {
    'anonimizacao_lgpd': 'agente_03_dados',
    'reranking_ptbr': 'agente_03_dados',
    'extracao_tabular': 'agente_03_dados',
}

CAPABILITY_LABELS: dict[str, str] = {
    'anonimizacao_lgpd': 'Anonimização LGPD de dados pessoais (PII)',
    'reranking_ptbr': 'Reranking de evidências PT-BR',
    'extracao_tabular': 'Extração e resumo tabular',
}


class RuntimeDecision(dict):
    """JSON-serializable dict with attribute access for selection and execution results."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def to_dict(self) -> dict[str, Any]:
        return dict(self)


class EcosystemExecutionError(RuntimeError):
    """Raised when no qualified, policy-compliant implementation can satisfy a capability."""

    def __init__(
        self,
        message: str,
        *,
        capability: str,
        attempts: list[dict[str, Any]] | None = None,
        rejected: list[dict[str, Any]] | None = None,
        decision_trace: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.capability = capability
        self.attempts = list(attempts or ())
        self.rejected = list(rejected or ())
        self.decision_trace = dict(decision_trace or {})


def ensure_runtime_store(store_or_path: Any, *, bootstrap: bool = True):
    """Return an EcosystemRegistryStore from a store, DiscoveryLab, or data folder/file.

    When a data folder/file does not exist yet and ``bootstrap=True``, initializes it via
    ``DiscoveryLab.bootstrap_default_capabilities()`` so built-in qualified capabilities
    (including ``anonimizacao_lgpd``) are immediately ready for runtime selection.
    Explicitly passed ``EcosystemRegistryStore`` instances are NEVER auto-mutated.
    """
    from .discovery_lab import DiscoveryLab, EcosystemRegistryStore

    if isinstance(store_or_path, EcosystemRegistryStore):
        return store_or_path
    if isinstance(store_or_path, DiscoveryLab):
        return store_or_path.store
    if store_or_path is None:
        raise ValueError('Informe registry_store ou pasta de dados do ecossistema.')

    path = Path(store_or_path)
    reg_file = path if path.suffix.lower() == '.json' else (path / 'ecosystem_registry.json')
    existed = reg_file.is_file()
    store = EcosystemRegistryStore(reg_file)
    if bootstrap and not existed and not store.list_approved():
        lab = DiscoveryLab(store)
        lab.bootstrap_default_capabilities()
    return store


def _normalize_hardware(hardware_profile: Any) -> dict[str, Any]:
    if hardware_profile is None:
        try:
            from .adaptive_ai import hardware_profile as _live_hw
            raw = _live_hw()
        except Exception:
            raw = {}
    elif hasattr(hardware_profile, 'hardware') and isinstance(getattr(hardware_profile, 'hardware'), dict):
        raw = dict(hardware_profile.hardware)
    elif hasattr(hardware_profile, 'model_dump'):
        dumped = hardware_profile.model_dump(mode='json')
        raw = dict(dumped.get('hardware') or dumped)
    elif isinstance(hardware_profile, dict):
        raw = dict(hardware_profile)
    else:
        raw = {}

    ram = float(raw.get('ram_gib') or 0.0)
    vram = float(raw.get('vram_gib') or 0.0)
    has_gpu = bool(raw.get('has_dedicated_gpu') if 'has_dedicated_gpu' in raw else (vram > 0.0))
    return {
        'ram_gib': round(max(0.0, ram), 2),
        'vram_gib': round(max(0.0, vram), 2),
        'has_dedicated_gpu': has_gpu,
        'gpu_name': str(raw.get('gpu_name') or ''),
        'accelerator': 'gpu' if has_gpu else 'cpu',
    }


def _normalize_policy(policy: Any) -> dict[str, Any]:
    if policy is None:
        raw: dict[str, Any] = {}
    elif isinstance(policy, dict):
        raw = dict(policy)
    elif hasattr(policy, 'model_dump'):
        raw = dict(policy.model_dump(mode='json'))
    else:
        raw = {
            k: getattr(policy, k)
            for k in (
                'confidentiality',
                'execution_profile',
                'allow_external',
                'external_ai_allowed',
                'source_ai_authorized',
                'max_cost',
                'offline_only',
                'require_offline',
                'min_quality',
                'blocked_implementations',
                'unavailable_implementations',
                'preferred_implementation',
                'local_only',
            )
            if hasattr(policy, k)
        }

    raw_profile = raw.get('execution_profile')
    if isinstance(raw_profile, ExecutionProfile):
        exec_profile: str | None = raw_profile.value
    elif raw_profile is not None and str(raw_profile).strip():
        exec_profile = str(raw_profile).strip().lower()
    else:
        exec_profile = None

    conf_raw = str(raw.get('confidentiality') or 'local').strip().lower()
    if conf_raw in ('publico', 'público', 'public'):
        confidentiality = 'público'
    else:
        confidentiality = 'local'

    max_cost_raw = raw.get('max_cost')
    max_cost = float(max_cost_raw) if max_cost_raw is not None else None

    return {
        'confidentiality': confidentiality,
        'execution_profile': exec_profile,
        'allow_external': bool(raw.get('allow_external', False)),
        'external_ai_allowed': raw.get('external_ai_allowed', True),
        'source_ai_authorized': raw.get('source_ai_authorized', None),
        'max_cost': max_cost,
        'offline_only': bool(raw.get('offline_only') or raw.get('require_offline')),
        'local_only': bool(raw.get('local_only', False)),
        'min_quality': float(raw.get('min_quality') or 0.0),
        'blocked_implementations': {
            str(x).strip() for x in (raw.get('blocked_implementations') or ()) if str(x).strip()
        },
        'unavailable_implementations': {
            str(x).strip() for x in (raw.get('unavailable_implementations') or ()) if str(x).strip()
        },
        'preferred_implementation': str(raw.get('preferred_implementation') or '').strip(),
    }


def _normalize_score_100(value: Any) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0
    if num <= 1.0 and num >= 0.0:
        return round(num * 100.0, 2)
    return round(max(0.0, min(100.0, num)), 2)


def _extract_approved_records(registry_store: Any, capability: str) -> list[dict[str, Any]]:
    raw_items: list[Any] = []
    if registry_store is None:
        return []
    if isinstance(registry_store, (str, Path)):
        registry_store = ensure_runtime_store(registry_store, bootstrap=False)
    if hasattr(registry_store, 'store') and hasattr(registry_store.store, 'list_approved'):
        registry_store = registry_store.store

    if hasattr(registry_store, 'path'):
        registry_store = ensure_runtime_store(registry_store.path, bootstrap=False)
    if hasattr(registry_store, 'list_approved'):
        try:
            raw_items = list(registry_store.list_approved(capability=capability) or ())
        except TypeError:
            raw_items = [
                item for item in (registry_store.list_approved() or ())
                if _record_capability(item) == capability
            ]
    elif isinstance(registry_store, dict):
        if 'approved' in registry_store and isinstance(registry_store['approved'], dict):
            raw_items = list(registry_store['approved'].values())
        elif 'capabilities' in registry_store and isinstance(registry_store['capabilities'], dict):
            raw_items = list(registry_store['capabilities'].values())
        else:
            raw_items = list(registry_store.values())
    elif isinstance(registry_store, (list, tuple)):
        raw_items = list(registry_store)

    normalized: list[dict[str, Any]] = []
    for item in raw_items:
        rec = _normalize_record(item)
        if rec and rec['capability'] == capability:
            normalized.append(rec)
    return normalized


def _record_capability(item: Any) -> str:
    if isinstance(item, CandidateArtifact):
        return item.capability
    if isinstance(item, dict):
        cand = item.get('candidate')
        if isinstance(cand, dict) and cand.get('capability'):
            return str(cand['capability'])
        return str(item.get('capability') or '')
    return str(getattr(item, 'capability', ''))


def _normalize_record(item: Any) -> dict[str, Any] | None:
    if isinstance(item, CandidateArtifact):
        cand = item.to_dict()
        qual: dict[str, Any] = {}
        extra: dict[str, Any] = {}
    elif isinstance(item, dict):
        if isinstance(item.get('candidate'), dict):
            cand = dict(item['candidate'])
            qual = dict(item.get('qualification') or {})
            extra = item
        elif isinstance(item.get('candidate'), CandidateArtifact):
            cand = item['candidate'].to_dict()
            qual = item['qualification'].model_dump(mode='json') if hasattr(item.get('qualification'), 'model_dump') else dict(item.get('qualification') or {})
            extra = item
        else:
            cand = dict(item)
            qual = dict(item.get('qualification') or {})
            extra = item
    elif hasattr(item, 'model_dump'):
        dumped = item.model_dump(mode='json')
        return _normalize_record(dumped)
    else:
        return None

    cand_id = str(cand.get('id') or '').strip()
    cap = str(cand.get('capability') or '').strip()
    if not cand_id or not cap:
        return None

    metrics = qual.get('metrics') if isinstance(qual.get('metrics'), dict) else {}
    if not metrics and isinstance(extra.get('metrics'), dict):
        metrics = dict(extra['metrics'])

    raw_composite = (
        metrics.get('composite_score')
        if metrics.get('composite_score') is not None
        else qual.get('composite_score', extra.get('composite_score'))
    )
    if raw_composite is None:
        raw_composite = float(cand.get('maintenance_score') or 70.0) * 0.6 + float(cand.get('pt_br_support') or 0.8) * 40.0
    composite_100 = _normalize_score_100(raw_composite)

    raw_quality = metrics.get('quality', metrics.get('quality_score', composite_100))
    quality_100 = _normalize_score_100(raw_quality)

    latency_ms = float(metrics.get('latency_ms', extra.get('latency_ms', 0.0)) or 0.0)
    memory_mb = float(metrics.get('memory_mb', extra.get('memory_mb', 0.0)) or 0.0)
    privacy_score = _normalize_score_100(
        metrics.get('privacy_score', 100.0 if cand.get('privacy_scope', 'local') == 'local' else 40.0)
    )
    reliability_score = _normalize_score_100(metrics.get('reliability_score', 90.0))

    approved_flag = extra.get('approved', qual.get('approved', True))
    status = str(extra.get('status') or ('approved' if approved_flag else 'rejected')).strip().lower()
    artifact_class = classify_artifact(cand)

    return {
        'id': cand_id,
        'name': str(cand.get('name') or cand_id),
        'capability': cap,
        'version': str(cand.get('version') or '1.0.0'),
        'origin_ecosystem': str(cand.get('origin_ecosystem') or 'builtin'),
        'source_url': str(cand.get('source_url') or ''),
        'license_spdx': str(cand.get('license_spdx') or ''),
        'artifact_class': artifact_class,
        'dependencies': list(cand.get('dependencies') or ()),
        'ram_gib': float(cand.get('ram_gib') or 0.0),
        'vram_gib': float(cand.get('vram_gib') or 0.0),
        'requires_gpu': bool(cand.get('requires_gpu', False)),
        'offline_capable': bool(cand.get('offline_capable', True)),
        'privacy_scope': str(cand.get('privacy_scope') or 'local').strip().lower(),
        'cost_tier': str(cand.get('cost_tier') or 'free').strip().lower(),
        'cost_estimate': float(cand.get('cost_estimate') or 0.0),
        'pt_br_support': float(cand.get('pt_br_support') or 0.0),
        'param_billions': float(cand.get('param_billions') or 0.0),
        'runtime_format': str(cand.get('runtime_format') or 'python_callable'),
        'implementation_ref': str(cand.get('implementation_ref') or cand_id),
        'tags': [str(t).strip().lower() for t in (cand.get('tags') or ())],
        'description': str(cand.get('description') or ''),
        'status': status,
        'approved': bool(approved_flag) and not extra.get('activation_required') and status in ('approved','enabled') and (not extra.get('metadata_sha256') or extra['metadata_sha256']==digest(cand)),
        'metadata_sha256': extra.get('metadata_sha256'),
        'composite_score': composite_100,
        'quality_score': quality_100,
        'latency_ms': round(latency_ms, 3),
        'memory_mb': round(memory_mb, 3),
        'privacy_score': privacy_score,
        'reliability_score': reliability_score,
        'metrics': dict(metrics),
        'callable': extra.get('callable') if callable(extra.get('callable')) else None,
        'raw_candidate': cand,
    }


def _check_policy_and_hardware(
    rec: dict[str, Any],
    hw: dict[str, Any],
    pol: dict[str, Any],
) -> list[str]:
    """Return strict rejection reasons (policy/privacy/auth/cost/hardware/taxonomy)."""
    reasons: list[str] = []

    if rec['artifact_class'] not in EXECUTABLE_ARTIFACT_CLASSES:
        reasons.append(
            f"classe de artefato não executável ({rec['artifact_class']} bloqueada no runtime do produto)"
        )
    if not rec['approved']:
        reasons.append(f"implementação não aprovada (status={rec['status']})")

    if rec['id'] in pol['blocked_implementations'] or rec['implementation_ref'] in pol['blocked_implementations']:
        reasons.append('implementação bloqueada pela política do objetivo')

    # Privacy & external cloud boundaries (STRICT — fail-closed)
    is_external = rec['privacy_scope'] != 'local'
    if is_external:
        if pol['confidentiality'] != 'público' or pol['local_only']:
            reasons.append(
                'política de privacidade: documentos/dados locais nunca podem usar provedor externo'
            )
        if pol['offline_only']:
            reasons.append('modo offline bloqueia implementação externa')
        if not pol['allow_external']:
            reasons.append('autorização ausente: allow_external=False bloqueia provedor externo')
        if pol['external_ai_allowed'] is False:
            reasons.append('empresa não autorizou uso de provedores externos')
        if pol['execution_profile'] is not None and pol['execution_profile'] != ExecutionProfile.EXTERNAL_AI.value:
            reasons.append(
                f"perfil de execução '{pol['execution_profile']}' bloqueia provedor externo"
            )
    elif pol['offline_only'] and not rec['offline_capable']:
        reasons.append('modo offline bloqueia implementação sem suporte offline')

    # Execution profile & generative AI boundaries
    is_generative = (
        rec['artifact_class'] == 'ai_model'
        or 'generative' in rec['tags']
        or 'llm' in rec['tags']
    )
    if is_generative:
        if pol['execution_profile'] in (ExecutionProfile.SYMBOLIC.value, ExecutionProfile.SPECIALIZED.value):
            reasons.append(
                f"perfil de execução '{pol['execution_profile']}' bloqueia modelos generativos"
            )
        if pol['source_ai_authorized'] is False:
            reasons.append('uso de IA não autorizado para as fontes (source_ai_authorized=False)')

    # Cost cap
    max_cost = 0.0 if is_external and pol['max_cost'] is None else pol['max_cost']
    if max_cost is not None:
        if rec['cost_estimate'] > max_cost:
            reasons.append(
                f"custo estimado ({rec['cost_estimate']:.4f}) excede max_cost ({max_cost:.4f})"
            )
        elif max_cost <= 0.0 and rec['cost_tier'] != 'free':
            reasons.append(
                f"provedor pago (cost_tier={rec['cost_tier']}) bloqueado por max_cost=0"
            )

    # Quality floor
    if pol['min_quality'] > 0.0 and rec['quality_score'] < pol['min_quality']:
        reasons.append(
            f"qualidade ({rec['quality_score']:.1f}) abaixo do mínimo exigido ({pol['min_quality']:.1f})"
        )

    # Hardware fit (RAM / VRAM / GPU)
    if rec['ram_gib'] > hw['ram_gib']:
        reasons.append(
            f"RAM insuficiente (requer {rec['ram_gib']:.2f} GiB, disponível {hw['ram_gib']:.2f} GiB)"
        )
    if rec['vram_gib'] > hw['vram_gib']:
        reasons.append(
            f"VRAM insuficiente (requer {rec['vram_gib']:.2f} GiB, disponível {hw['vram_gib']:.2f} GiB)"
        )
    if rec['requires_gpu'] and not hw['has_dedicated_gpu']:
        reasons.append('GPU dedicada necessária e indisponível neste computador')

    return reasons


def _contextual_score(rec: dict[str, Any], hw: dict[str, Any], pol: dict[str, Any]) -> float:
    """Compute contextual score combining qualified benchmark score and hardware/privacy fit."""
    score = float(rec['composite_score'])

    # Reward local privacy cleanly on close benchmarks
    if rec['privacy_scope'] == 'local':
        score += 1.0

    # Hardware adaptation:
    # - On GPU hosts, GPU-capable candidates that fit VRAM earn acceleration preference
    # - On low-RAM CPU hosts (<= 6 GiB), penalize candidates close to memory ceiling
    if hw['has_dedicated_gpu'] and (rec['requires_gpu'] or rec['vram_gib'] > 0.0) and rec['vram_gib'] <= hw['vram_gib']:
        score += 3.0
    if not hw['has_dedicated_gpu'] and hw['ram_gib'] > 0.0 and hw['ram_gib'] <= 6.0:
        ratio = rec['ram_gib'] / max(0.25, hw['ram_gib'])
        if ratio > 0.35:
            score -= min(12.0, (ratio - 0.35) * 20.0)

    # Slight preference if explicitly preferred by policy
    if pol['preferred_implementation'] and rec['id'] == pol['preferred_implementation']:
        score += 5.0

    return round(score, 4)


def select_best_implementation(
    capability: str,
    *,
    registry_store: Any,
    hardware_profile: Any = None,
    policy: Any = None,
    unavailable: Iterable[str] = (),
    health_checks: dict[str, Callable[[], bool]] | None = None,
    implementation_resolver: Callable[[dict[str, Any]], Callable | None] | None = None,
) -> RuntimeDecision:
    """Select the highest-ranked qualified implementation matching hardware, privacy, auth, cost and availability."""
    hw = _normalize_hardware(hardware_profile)
    pol = _normalize_policy(policy)
    unavailable_set = {str(x).strip() for x in (unavailable or ()) if str(x).strip()} | pol['unavailable_implementations']
    checks = health_checks or {}

    records = _extract_approved_records(registry_store, capability)
    policy_compatible: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for rec in records:
        reasons = _check_policy_and_hardware(rec, hw, pol)
        if reasons:
            rejected.append({
                'id': rec['id'],
                'version': rec['version'],
                'privacy_scope': rec['privacy_scope'],
                'artifact_class': rec['artifact_class'],
                'stage': 'policy_or_hardware',
                'reasons': reasons,
                'reason': '; '.join(reasons),
            })
            continue
        rec_copy = dict(rec)
        rec_copy['contextual_score'] = _contextual_score(rec_copy, hw, pol)
        policy_compatible.append(rec_copy)

    def _rank_key(r: dict[str, Any]):
        return (
            -float(r['contextual_score']),
            -float(r['composite_score']),
            float(r['cost_estimate']),
            float(r['latency_ms']),
            r['id'],
        )

    policy_compatible.sort(key=_rank_key)
    primary_candidate_id = policy_compatible[0]['id'] if policy_compatible else None

    eligible_ranked: list[dict[str, Any]] = []
    for rec in policy_compatible:
        unavail_reasons: list[str] = []
        if rec['id'] in unavailable_set or rec['implementation_ref'] in unavailable_set:
            unavail_reasons.append('indisponível no ambiente atual (marcado como indisponível)')

        hc = checks.get(rec['id']) or checks.get(rec['implementation_ref'])
        if not unavail_reasons and callable(hc):
            try:
                healthy = bool(hc())
            except Exception as exc:
                healthy = False
                unavail_reasons.append(f'falha no health check: {type(exc).__name__}: {exc}')
            else:
                if not healthy:
                    unavail_reasons.append('falha no health check de disponibilidade')

        if not unavail_reasons and implementation_resolver is not None:
            try:
                fn = implementation_resolver(rec)
            except Exception as exc:
                fn = None
                unavail_reasons.append(f'erro ao resolver implementação: {type(exc).__name__}: {exc}')
            if fn is None and not unavail_reasons and get_builtin_implementation(rec['implementation_ref']) is None and rec.get('callable') is None:
                unavail_reasons.append('implementação executável não disponível no runtime')

        if unavail_reasons:
            rejected.append({
                'id': rec['id'],
                'version': rec['version'],
                'privacy_scope': rec['privacy_scope'],
                'artifact_class': rec['artifact_class'],
                'stage': 'availability',
                'reasons': unavail_reasons,
                'reason': '; '.join(unavail_reasons),
            })
            continue
        eligible_ranked.append(rec)

    selected = eligible_ranked[0] if eligible_ranked else None
    fallback_used = bool(selected is not None and primary_candidate_id is not None and selected['id'] != primary_candidate_id)

    if selected is not None:
        reason = (
            f"Selecionado {selected['id']} v{selected['version']} "
            f"(score contextual {selected['contextual_score']:.2f}, privacidade={selected['privacy_scope']})"
        )
        if fallback_used:
            reason += f" em fallback automático após indisponibilidade de {primary_candidate_id}"
    else:
        detail = '; '.join(f"{r['id']}: {r['reason']}" for r in rejected[:4]) or 'nenhuma implementação aprovada registrada'
        reason = f"Nenhuma implementação elegível para '{capability}': {detail}"

    return RuntimeDecision(
        ok=selected is not None,
        capability=capability,
        selected=selected,
        selected_id=selected['id'] if selected else None,
        selected_version=selected['version'] if selected else None,
        implementation_ref=selected['implementation_ref'] if selected else None,
        primary_candidate_id=primary_candidate_id,
        fallback_used=fallback_used,
        ranked_candidates=eligible_ranked,
        rejected=rejected,
        hardware_profile=hw,
        policy={
            'confidentiality': pol['confidentiality'],
            'execution_profile': pol['execution_profile'],
            'allow_external': pol['allow_external'],
            'external_ai_allowed': pol['external_ai_allowed'],
            'source_ai_authorized': pol['source_ai_authorized'],
            'max_cost': pol['max_cost'],
            'offline_only': pol['offline_only'],
            'local_only': pol['local_only'],
        },
        reason=reason,
    )


def _resolve_callable(
    rec: dict[str, Any],
    implementation_resolver: Callable[[dict[str, Any]], Callable | None] | None = None,
) -> Callable[[dict[str, Any]], dict[str, Any]] | None:
    if implementation_resolver is not None:
        fn = implementation_resolver(rec)
        if callable(fn):
            return fn
    if callable(rec.get('callable')):
        return rec['callable']
    canonical = get_builtin_candidate(rec['id'])
    if (rec['origin_ecosystem'] != 'builtin' or canonical is None or canonical.capability != rec['capability']
            or canonical.implementation_ref != rec['implementation_ref']):
        return None
    for ref in (rec.get('implementation_ref'), rec.get('id')):
        if ref:
            fn = get_builtin_implementation(str(ref))
            if callable(fn):
                return fn
    return None


def execute_with_fallback(
    capability: str,
    payload: dict[str, Any],
    *,
    registry_store: Any,
    hardware_profile: Any = None,
    policy: Any = None,
    unavailable: Iterable[str] = (),
    implementation_resolver: Callable[[dict[str, Any]], Callable | None] | None = None,
    health_checks: dict[str, Callable[[], bool]] | None = None,
) -> RuntimeDecision:
    """Execute a qualified capability with automatic policy-safe fallback across ranked candidates."""
    selection = select_best_implementation(
        capability,
        registry_store=registry_store,
        hardware_profile=hardware_profile,
        policy=policy,
        unavailable=unavailable,
        health_checks=health_checks,
        implementation_resolver=None,
    )
    ranked = list(selection['ranked_candidates'])
    rejected = list(selection['rejected'])
    primary_id = selection['primary_candidate_id']
    attempts: list[dict[str, Any]] = []

    if not ranked:
        trace = {
            'capability': capability,
            'primary_candidate_id': primary_id,
            'selected_id': None,
            'fallback_used': False,
            'candidates_considered': [],
            'rejected': rejected,
            'attempts': attempts,
            'hardware_profile': selection['hardware_profile'],
            'policy': selection['policy'],
        }
        raise EcosystemExecutionError(
            selection['reason'],
            capability=capability,
            attempts=attempts,
            rejected=rejected,
            decision_trace=trace,
        )

    for idx, rec in enumerate(ranked):
        t0 = time.monotonic()
        fn = _resolve_callable(rec, implementation_resolver)
        if fn is None:
            attempts.append({
                'candidate_id': rec['id'],
                'version': rec['version'],
                'privacy_scope': rec['privacy_scope'],
                'stage': 'resolve',
                'ok': False,
                'latency_ms': 0.0,
                'error': f"implementação executável não encontrada para '{rec['implementation_ref']}'",
            })
            continue
        try:
            output = fn(deepcopy(payload))
            if not isinstance(output, dict):
                raise ValueError('A implementação não retornou um dicionário estruturado válido.')
            latency_ms = round((time.monotonic() - t0) * 1000.0, 3)
            attempts.append({
                'candidate_id': rec['id'],
                'version': rec['version'],
                'privacy_scope': rec['privacy_scope'],
                'stage': 'execute',
                'ok': True,
                'latency_ms': latency_ms,
                'error': '',
            })
            fallback_used = idx > 0 or (primary_id is not None and rec['id'] != primary_id)
            decision_trace = {
                'capability': capability,
                'primary_candidate_id': primary_id,
                'selected_id': rec['id'],
                'selected_version': rec['version'],
                'fallback_used': fallback_used,
                'candidates_considered': [c['id'] for c in ranked],
                'rejected': rejected,
                'attempts': attempts,
                'hardware_profile': selection['hardware_profile'],
                'policy': selection['policy'],
            }
            return RuntimeDecision(
                ok=True,
                capability=capability,
                selected=rec,
                selected_id=rec['id'],
                selected_version=rec['version'],
                implementation_id=rec['id'],
                primary_candidate_id=primary_id,
                fallback_used=fallback_used,
                output=output,
                data=output,
                attempts=attempts,
                rejected=rejected,
                hardware_profile=selection['hardware_profile'],
                policy=selection['policy'],
                decision_trace=decision_trace,
                reason=(
                    f"Executado {rec['id']} v{rec['version']}"
                    + (f" via fallback automático (primário: {primary_id})" if fallback_used else '')
                ),
            )
        except Exception as exc:
            latency_ms = round((time.monotonic() - t0) * 1000.0, 3)
            attempts.append({
                'candidate_id': rec['id'],
                'version': rec['version'],
                'privacy_scope': rec['privacy_scope'],
                'stage': 'execute',
                'ok': False,
                'latency_ms': latency_ms,
                'error': f'{type(exc).__name__}: {exc}',
            })

    summary = '; '.join(f"{a['candidate_id']}: {a['error']}" for a in attempts[:4])
    trace = {
        'capability': capability,
        'primary_candidate_id': primary_id,
        'selected_id': None,
        'fallback_used': len(attempts) > 1,
        'candidates_considered': [c['id'] for c in ranked],
        'rejected': rejected,
        'attempts': attempts,
        'hardware_profile': selection['hardware_profile'],
        'policy': selection['policy'],
    }
    raise EcosystemExecutionError(
        f"Todas as implementações elegíveis falharam para '{capability}': {summary}",
        capability=capability,
        attempts=attempts,
        rejected=rejected,
        decision_trace=trace,
    )


def _canonical_spec_key(candidate_id: str) -> str:
    cleaned = _SAFE_KEY_RE.sub('_', candidate_id.strip().lower()).strip('._-')
    if not cleaned or not cleaned[0].isalpha():
        cleaned = 'cap_' + cleaned
    key = f'eco.{cleaned}'[:75].rstrip('._-')
    return artifact_key(key)


def _parse_spec_version(version_str: str) -> int:
    match = _MAJOR_VERSION_RE.search(str(version_str or '1'))
    if not match:
        return 1
    return max(1, int(match.group(1)))


def _build_invocation_payload(capability: str, invocation: Any) -> dict[str, Any]:
    """Extract capability payload from a Portal SGI CapabilityRegistry Invocation."""
    inputs = dict(getattr(invocation, 'inputs', None) or {})
    facts = dict(getattr(invocation, 'facts', None) or {})
    goal = getattr(invocation, 'goal', None)
    native = getattr(invocation, 'native', None)

    if capability == 'integridade_documental':
        if native is None:
            raise InputRequired('Acervo local autorizado necessario.')
        from .ecosystem_integrity import manifest_from_job
        return manifest_from_job(native)

    if capability == 'anonimizacao_lgpd':
        if inputs.get('text') or inputs.get('texts'):
            return inputs
        texts: list[str] = []
        if native is not None:
            try:
                db, company, job, folder, _callbacks = native
                from .consultation import validate_job_goal
                _, docs = validate_job_goal(db, company, job, folder, current=True)
                for d in docs:
                    if getattr(d, 'extracted_text', ''):
                        texts.append(f'[{d.filename}]\n{d.extracted_text}')
                if not texts and getattr(job, 'options', None) and job.options.get('text'):
                    texts.append(str(job.options['text']))
            except Exception:
                pass
        if not texts and isinstance(facts.get('context'), dict) and facts['context'].get('text'):
            texts.append(str(facts['context']['text']))
        if not texts and goal is not None and getattr(goal, 'request', ''):
            texts.append(str(goal.request))
        return {'text': '\n\n'.join(texts).strip()}

    if capability == 'reranking_ptbr':
        if 'query' in inputs and 'documents' in inputs:
            return inputs
        ctx = facts.get('context') if isinstance(facts.get('context'), dict) else {}
        return {
            'query': str(inputs.get('query') or ctx.get('query') or (goal.request if goal else '')),
            'documents': list(inputs.get('documents') or ctx.get('documents') or ()),
            'top_k': int(inputs.get('top_k') or ctx.get('top_k') or 5),
        }

    if inputs:
        return inputs
    ctx = facts.get('context') if isinstance(facts.get('context'), dict) else {}
    return dict(ctx)


def register_ecosystem_capabilities(
    registry: CapabilityRegistry,
    registry_store: Any,
    *,
    implementation_resolver: Callable[[dict[str, Any]], Callable | None] | None = None,
) -> list[str]:
    """Bridge qualified executable capabilities from EcosystemRegistryStore into CapabilityRegistry."""
    if registry_store is None:
        return []
    if isinstance(registry_store, (str, Path)):
        registry_store = ensure_runtime_store(registry_store, bootstrap=False)
    if hasattr(registry_store, 'store') and hasattr(registry_store.store, 'list_approved'):
        registry_store = registry_store.store

    try:
        approved = list(registry_store.list_approved(artifact_class='executable_capability') or ())
    except TypeError:
        approved = list(registry_store.list_approved() or ())

    registered: list[str] = []
    for raw in approved:
        rec = _normalize_record(raw)
        if rec is None or not rec['approved']:
            continue
        if rec['artifact_class'] != 'executable_capability':
            continue

        cap_output = rec['capability'].strip().lower()
        try:
            cap_output = artifact_key(cap_output)
            spec_key = _canonical_spec_key(rec['id'])
        except ValueError:
            continue

        spec_version = _parse_spec_version(rec['version'])
        perms = frozenset({'external_data'}) if rec['privacy_scope'] != 'local' else frozenset()
        quality_int = int(round(max(1.0, min(100.0, rec['composite_score']))))
        cost_int = int(round(rec['cost_estimate'] * 100.0)) if rec['cost_estimate'] > 0 else (
            0 if rec['cost_tier'] == 'free' else 10
        )

        # Catalog metadata cannot grant a callable from another artifact.
        if rec['origin_ecosystem'] != 'builtin' and implementation_resolver is None:
            continue
        spec = CapabilitySpec(
            key=spec_key,
            version=spec_version,
            output=cap_output,
            permissions=perms,
            ram_gib=rec['ram_gib'],
            vram_gib=rec['vram_gib'],
            quality=quality_int,
            cost=cost_int,
            label=rec['name'] or CAPABILITY_LABELS.get(cap_output, cap_output),
            aliases=CAPABILITY_ALIASES.get(cap_output, tuple(rec['tags'][:6])),
            domain=CAPABILITY_DOMAINS.get(cap_output, 'ecossistema_adaptativo'),
            focus=f"{cap_output} {' '.join(rec['tags'])}".strip(),
            preconditions=(Condition(path='documents',operation='nonempty'),) if cap_output=='integridade_documental' else (),
            postconditions=(Condition(path='rows',operation='nonempty'),) if cap_output=='integridade_documental' else (),
        )
        if registry.get(spec.identity) is not None:
            continue

        def _still_active(bound_rec):
            # Read current on-disk approval, not a closure over an obsolete snapshot.
            if not hasattr(registry_store, 'path'):
                return True
            current = ensure_runtime_store(registry_store.path, bootstrap=False).get_approved(bound_rec['id'])
            return bool(current and digest(current['candidate']) == digest(bound_rec['raw_candidate'])
                        and (not current.get('metadata_sha256') or current['metadata_sha256']==digest(current['candidate'])))

        def _make_available(bound_rec: dict[str, Any]):
            def _available(facts: dict[str, Any]) -> bool:
                if not _still_active(bound_rec):
                    return False
                unavail = set(facts.get('unavailable_implementations') or ())
                if bound_rec['id'] in unavail or bound_rec['implementation_ref'] in unavail:
                    return False
                if bound_rec['requires_gpu'] and float(facts.get('vram_gib') or 0.0) <= 0.0:
                    return False
                return _resolve_callable(bound_rec, implementation_resolver) is not None
            return _available

        def _make_execute(bound_rec: dict[str, Any], bound_cap: str):
            def _execute(invocation: Any) -> dict[str, Any]:
                if not _still_active(bound_rec):
                    raise InputRequired('Capacidade desativada ou revisao alterada.')
                fn = _resolve_callable(bound_rec, implementation_resolver)
                if fn is None:
                    raise InputRequired(f"Implementação '{bound_rec['id']}' indisponível no runtime.")
                payload = _build_invocation_payload(bound_cap, invocation)
                t0 = time.monotonic()
                try:
                    data = fn(deepcopy(payload))
                except Exception as exc:
                    raise InputRequired(f"{bound_rec['id']}: {type(exc).__name__}: {exc}") from exc
                if not isinstance(data, dict):
                    raise InputRequired(f"{bound_rec['id']} retornou payload fora do contrato.")
                if not _still_active(bound_rec):
                    raise InputRequired('Capacidade desativada durante a execucao.')
                latency_ms = round((time.monotonic() - t0) * 1000.0, 3)
                out_data = dict(data)
                out_data.setdefault('implementation_id', bound_rec['id'])
                out_data['ecosystem_trace'] = {
                    'capability': bound_cap,
                    'selected_id': bound_rec['id'],
                    'selected_version': bound_rec['version'],
                    'privacy_scope': bound_rec['privacy_scope'],
                    'latency_ms': latency_ms,
                }
                return {
                    'tool': bound_cap,
                    'label': bound_rec['name'],
                    'data': out_data,
                    'review_state': 'aguardando revisão',
                    'quality_warnings': [],
                    'ecosystem_trace': out_data['ecosystem_trace'],
                }
            return _execute

        reg_origin = (
            'internal'
            if rec['origin_ecosystem'] == 'builtin'
            else f"ecosystem:{rec['origin_ecosystem']}=={rec['version']}"
        )
        registry.register(
            spec,
            _make_execute(rec, cap_output),
            origin=reg_origin,
            available=_make_available(rec),
        )
        registered.append(spec.identity)
    return registered
