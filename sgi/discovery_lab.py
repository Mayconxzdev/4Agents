"""Discovery Lab: environment inventory, compatibility gate, isolated sandbox benchmarking,
multi-size model comparison, and versioned ecosystem registry with safe update & rollback.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from importlib.metadata import distributions
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from threading import RLock

_REGISTRY_LOCKS = {}
_REGISTRY_LOCK_GUARD = RLock()
import time
import tracemalloc
from typing import Any, Callable, Literal

import httpx
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .adaptive_ai import hardware_profile, model_inventory
from .ecosystem_metadata import digest
from .capabilities import CapabilityRegistry, CapabilitySpec
from .ecosystem_catalog import (
    BUILTIN_CANDIDATES,
    BUILTIN_IMPLEMENTATIONS,
    CandidateArtifact,
    EcosystemDiscoveryAggregator,
    KNOWN_ECOSYSTEMS,
    VulnerabilityRecord,
    classify_artifact,
    discover_ecosystem_candidates,
    get_builtin_candidate,
    get_builtin_implementation,
    is_runtime_executable,
)

CLI_RUNTIMES: tuple[str, ...] = (
    'ffmpeg',
    'tesseract',
    'ollama',
    'winget',
    'node',
    'soffice',
    'pdftoppm',
    'git',
)

DEFAULT_ALLOWED_LICENSES: tuple[str, ...] = (
    'MIT',
    'Apache-2.0',
    'BSD-2-Clause',
    'BSD-3-Clause',
    'ISC',
    'PSF-2.0',
    'MPL-2.0',
    'LGPL-3.0-only',
    'LGPL-2.1-only',
    'Unlicense',
    '0BSD',
    'Zlib',
    'Llama-3.1',
    'Llama-3.2',
    'Llama-3.3',
    'Qwen',
    'Gemma',
)

DEFAULT_PROHIBITED_LICENSES: tuple[str, ...] = (
    'UNKNOWN',
    'PROPRIETARY',
    'AGPL-3.0-only',
    'CC-BY-NC-4.0',
    'CC-BY-NC-SA-4.0',
    'SSPL-1.0',
    'NON-COMMERCIAL',
    'OPEN-RAIL-M-RESTRICTED',
)

_SEVERITY_ORDER = {'none': 0, 'low': 1, 'medium': 2, 'high': 3, 'critical': 4}
_SANDBOX_KEY_RE = re.compile(r'[^a-z0-9_.-]+')


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _norm_pkg(name: str) -> str:
    return re.sub(r'[-_.]+', '-', (name or '').strip()).lower()


def _safe_artifact_ident(raw: str, prefix: str = 'eco') -> str:
    cleaned = _SANDBOX_KEY_RE.sub('_', (raw or '').strip().lower()).strip('._-')
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f'{prefix}_{cleaned or "item"}'
    return cleaned[:70]


def _extract_major_version(version_str: str) -> int:
    match = re.search(r'(\d+)', str(version_str or '1'))
    if not match:
        return 1
    return max(1, min(99999, int(match.group(1))))


# ---------------------------------------------------------------------------
# Policies & Data Contracts
# ---------------------------------------------------------------------------

class GovernancePolicy(BaseModel):
    model_config = ConfigDict(extra='forbid')

    allowed_ecosystems: tuple[str, ...] = KNOWN_ECOSYSTEMS
    allowed_licenses: tuple[str, ...] = DEFAULT_ALLOWED_LICENSES
    prohibited_licenses: tuple[str, ...] = DEFAULT_PROHIBITED_LICENSES
    allow_external: bool = False
    confidentiality: Literal['local', 'interno', 'restrito', 'público'] = 'local'
    execution_profile: str = 'ia_local'
    source_ai_authorized: bool = True
    max_cost_estimate: float = Field(default=0.0, ge=0.0, allow_inf_nan=False)
    max_vulnerability_severity: Literal['none', 'low', 'medium'] = 'low'
    min_maintenance_score: float = Field(default=50.0, ge=0.0, le=100.0)
    min_quality_score: float = Field(default=60.0, ge=0.0, le=100.0)
    min_composite_score: float = Field(default=60.0, ge=0.0, le=100.0)
    require_beat_or_match_baseline: bool = True
    baseline_margin: float = 0.0
    allow_network_discovery: bool = False
    granted_permissions: frozenset[str] = frozenset()

    @field_validator('execution_profile', mode='before')
    @classmethod
    def _norm_profile(cls, value: Any) -> str:
        return str(getattr(value, 'value', value) or 'ia_local').strip().lower()


class EnvironmentInventory(BaseModel):
    model_config = ConfigDict(extra='forbid')

    hardware: dict[str, Any]
    cpu_count: int = Field(ge=1)
    disk_free_gib: float = Field(ge=0.0)
    disk_total_gib: float = Field(ge=0.0)
    os_platform: str
    python_version: str
    installed_packages: dict[str, str] = Field(default_factory=dict)
    cli_runtimes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    ollama_models: list[dict[str, Any]] = Field(default_factory=list)
    ollama_available: bool = False
    collected_at: str = Field(default_factory=_utc_now)


class CompatibilityReport(BaseModel):
    model_config = ConfigDict(extra='forbid')

    candidate_id: str
    version: str
    artifact_class: str
    compatible: bool
    executable_allowed: bool
    reasons: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: dict[str, bool] = Field(default_factory=dict)


class BenchmarkCase(BaseModel):
    model_config = ConfigDict(extra='forbid')

    case_id: str
    capability: str
    description: str
    input_payload: dict[str, Any]
    expected: dict[str, Any] = Field(default_factory=dict)


class BenchmarkMetrics(BaseModel):
    model_config = ConfigDict(extra='forbid')

    quality: float = Field(ge=0.0, le=100.0)
    latency_ms: float = Field(ge=0.0)
    memory_mb: float = Field(ge=0.0)
    privacy_score: float = Field(ge=0.0, le=100.0)
    cost_score: float = Field(ge=0.0, le=100.0)
    reliability_score: float = Field(ge=0.0, le=100.0)
    composite_score: float = Field(ge=0.0, le=100.0)
    cases_passed: int = Field(ge=0)
    cases_total: int = Field(ge=0)
    case_details: list[dict[str, Any]] = Field(default_factory=list)


class QualificationResult(BaseModel):
    model_config = ConfigDict(extra='forbid')

    candidate_id: str
    capability: str
    version: str
    qualified: bool
    sandbox_isolated: bool
    compatibility: CompatibilityReport
    metrics: BenchmarkMetrics | None = None
    baseline_id: str | None = None
    baseline_metrics: BenchmarkMetrics | None = None
    beats_baseline: bool = True
    delta_composite: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    evaluated_at: str = Field(default_factory=_utc_now)
    candidate_sha256: str | None = None


class ModelBenchmarkTask(BaseModel):
    model_config = ConfigDict(extra='forbid')

    task_id: str
    kind: Literal['json_schema', 'evidence_grounding', 'classification', 'course_outline']
    prompt: str
    expected_keys: tuple[str, ...] = ()
    required_citations: tuple[str, ...] = ()
    forbidden_citations: tuple[str, ...] = ()
    expected_label: str = ''
    min_modules: int = 0


class ModelBenchmarkEntry(BaseModel):
    model_config = ConfigDict(extra='forbid')

    model_id: str
    name: str
    param_billions: float
    origin_ecosystem: str
    privacy_scope: str
    ram_gib: float
    vram_gib: float
    hardware_fits: bool
    eligible: bool
    rejection_reasons: list[str] = Field(default_factory=list)
    quality_score: float = Field(ge=0.0, le=100.0)
    json_adherence_score: float = Field(ge=0.0, le=100.0)
    grounding_score: float = Field(ge=0.0, le=100.0)
    latency_ms: float = Field(ge=0.0)
    privacy_score: float = Field(ge=0.0, le=100.0)
    cost_score: float = Field(ge=0.0, le=100.0)
    hardware_fit_score: float = Field(ge=0.0, le=100.0)
    composite_score: float = Field(ge=0.0, le=100.0)
    evaluation_mode: Literal['live_runner', 'deterministic_profile'] = 'deterministic_profile'


class ModelBenchmarkReport(BaseModel):
    model_config = ConfigDict(extra='forbid')

    hardware: dict[str, Any]
    policy_summary: dict[str, Any]
    tasks_count: int
    entries: list[ModelBenchmarkEntry] = Field(default_factory=list)
    recommended_model_id: str | None = None
    recommendation_reason: str = ''
    evaluated_at: str = Field(default_factory=_utc_now)


# ---------------------------------------------------------------------------
# 1. Hardware & Environment Inventory
# ---------------------------------------------------------------------------

def _probe_cli_version(binary_path: str) -> str:
    try:
        proc = subprocess.run(
            [binary_path, '--version'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=3,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        out = (proc.stdout or proc.stderr or '').strip()
        return out.splitlines()[0][:120] if out else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def detect_environment_inventory(
    *,
    include_ollama: bool = True,
    include_cli_versions: bool = False,
    hardware: dict[str, Any] | None = None,
    client_factory: Callable[..., Any] = httpx.Client,
) -> EnvironmentInventory:
    """Collect real hardware profile, CPU/disk, installed Python packages, CLI runtimes & local Ollama models."""
    hw = dict(hardware) if hardware is not None else hardware_profile()
    hw.setdefault('ram_gib', 0.0)
    hw.setdefault('vram_gib', 0.0)
    hw.setdefault('has_dedicated_gpu', float(hw.get('vram_gib') or 0.0) >= 1.0)
    if 'budget_gib' not in hw:
        ram = float(hw.get('ram_gib') or 0.0)
        vram = float(hw.get('vram_gib') or 0.0)
        hw['budget_gib'] = round(max(1.4, ram * 0.35, vram * 0.85 if hw['has_dedicated_gpu'] else 0.0), 2)
    hw.setdefault('accelerator', 'gpu' if hw['has_dedicated_gpu'] else 'cpu')

    try:
        usage = shutil.disk_usage(Path.cwd())
        disk_free_gib = round(usage.free / (2**30), 2)
        disk_total_gib = round(usage.total / (2**30), 2)
    except OSError:
        disk_free_gib, disk_total_gib = 0.0, 0.0

    pkgs: dict[str, str] = {}
    for dist in distributions():
        name = dist.metadata.get('Name') if dist.metadata else None
        if name:
            pkgs[_norm_pkg(name)] = str(dist.version or '0.0.0')

    cli_map: dict[str, dict[str, Any]] = {}
    for tool in CLI_RUNTIMES:
        located = shutil.which(tool)
        version = _probe_cli_version(located) if (located and include_cli_versions) else ''
        cli_map[tool] = {
            'installed': bool(located),
            'path': located or '',
            'version': version,
        }

    ollama_models: list[dict[str, Any]] = []
    ollama_available = False
    if include_ollama:
        try:
            raw_models = model_inventory(client_factory=client_factory, hardware=hw if 'budget_bytes' in hw else None)
            ollama_available = True
            for m in raw_models:
                ollama_models.append({
                    'name': m.get('name', ''),
                    'role': m.get('role', ''),
                    'fits': bool(m.get('fits')),
                    'size': int(m.get('size') or 0),
                    'parameter_size': str(m.get('parameter_size') or ''),
                    'capabilities': list(m.get('capabilities') or []),
                    'rank_score': float(m.get('rank_score') or 0.0),
                })
        except Exception:
            ollama_available = False
            ollama_models = []

    return EnvironmentInventory(
        hardware=hw,
        cpu_count=max(1, os.cpu_count() or 1),
        disk_free_gib=disk_free_gib,
        disk_total_gib=disk_total_gib,
        os_platform=sys.platform,
        python_version=platform.python_version(),
        installed_packages=pkgs,
        cli_runtimes=cli_map,
        ollama_models=ollama_models,
        ollama_available=ollama_available,
    )


# ---------------------------------------------------------------------------
# 2. Origin, License, Dependency & Compatibility Gate
# ---------------------------------------------------------------------------

def verify_candidate_compatibility(
    candidate: CandidateArtifact,
    env: EnvironmentInventory,
    policy: GovernancePolicy | None = None,
) -> CompatibilityReport:
    """Validate taxonomy, origin, license, OS, Python, dependencies, hardware, privacy, cost, and CVEs."""
    pol = policy or GovernancePolicy()
    art_class = classify_artifact(candidate)
    reasons: list[str] = []
    codes: list[str] = []
    warnings: list[str] = []
    checks: dict[str, bool] = {}

    def _fail(code: str, msg: str, check_name: str) -> None:
        checks[check_name] = False
        if code not in codes:
            codes.append(code)
        reasons.append(msg)

    # 1. Taxonomy separation: dev_skill & agent_instruction are NEVER runtime executable.
    executable_allowed = is_runtime_executable(candidate)
    checks['artifact_class'] = executable_allowed
    if not executable_allowed:
        _fail(
            'non_executable_artifact_class',
            f"Artefato '{candidate.id}' classificado como '{art_class}' não pode ser executado ou promovido como capacidade do produto.",
            'artifact_class',
        )

    # 2. Origin allowlist
    allowed_eco = {e.strip().lower() for e in pol.allowed_ecosystems}
    if candidate.origin_ecosystem.lower() not in allowed_eco:
        _fail(
            'origin_not_allowed',
            f"Origem '{candidate.origin_ecosystem}' fora da lista de ecossistemas permitidos.",
            'origin',
        )
    else:
        checks['origin'] = True

    # 3. License SPDX compatibility
    lic_norm = (candidate.license_spdx or 'UNKNOWN').strip()
    prohibited_upper = {x.upper() for x in pol.prohibited_licenses}
    allowed_upper = {x.upper() for x in pol.allowed_licenses}
    if not lic_norm or lic_norm.upper() in prohibited_upper:
        _fail(
            'license_prohibited',
            f"Licença '{lic_norm}' proibida ou não verificada para uso comercial/corporativo.",
            'license',
        )
    elif allowed_upper and lic_norm.upper() not in allowed_upper:
        _fail(
            'license_not_allowed',
            f"Licença '{lic_norm}' não consta na política SPDX aprovada.",
            'license',
        )
    else:
        checks['license'] = True

    # 4. OS platform compatibility
    if candidate.supported_os and env.os_platform not in candidate.supported_os:
        _fail(
            'os_incompatible',
            f"Sistema operacional '{env.os_platform}' não suportado (suporta: {', '.join(candidate.supported_os)}).",
            'os',
        )
    else:
        checks['os'] = True

    # 5. Python version compatibility
    checks['python'] = True
    if candidate.min_python:
        try:
            spec = SpecifierSet(candidate.min_python)
            py_ver = Version(env.python_version)
            if not spec.contains(py_ver, prereleases=True):
                _fail(
                    'python_version_incompatible',
                    f"Python {env.python_version} incompatível com requisito '{candidate.min_python}'.",
                    'python',
                )
        except (InvalidSpecifier, InvalidVersion):
            _fail(
                'python_version_incompatible',
                f"Especificador de versão Python inválido: '{candidate.min_python}'.",
                'python',
            )

    # 6. Dependencies (CLI runtimes & PEP 508 Python packages)
    checks['dependencies'] = True
    for raw_dep in candidate.dependencies:
        dep = str(raw_dep or '').strip()
        if not dep:
            continue
        if dep.lower().startswith('cli:'):
            cli_name = dep.split(':', 1)[1].strip().lower()
            runtime_info = env.cli_runtimes.get(cli_name) or {}
            if not runtime_info.get('installed'):
                _fail(
                    'missing_cli_runtime',
                    f"Runtime CLI obrigatório ausente no ambiente: '{cli_name}'.",
                    'dependencies',
                )
            continue
        try:
            req = Requirement(dep)
        except InvalidRequirement:
            _fail(
                'incompatible_dependency_version',
                f"Especificação de dependência inválida: '{dep}'.",
                'dependencies',
            )
            continue
        pkg_key = _norm_pkg(req.name)
        installed_ver = env.installed_packages.get(pkg_key)
        if installed_ver is None:
            _fail(
                'missing_dependency',
                f"Dependência Python obrigatória ausente: '{dep}'.",
                'dependencies',
            )
            continue
        if req.specifier:
            try:
                if not req.specifier.contains(Version(installed_ver), prereleases=True):
                    _fail(
                        'incompatible_dependency_version',
                        f"Dependência '{req.name}=={installed_ver}' incompatível com '{dep}'.",
                        'dependencies',
                    )
            except InvalidVersion:
                _fail(
                    'incompatible_dependency_version',
                    f"Versão instalada inválida para '{req.name}': '{installed_ver}'.",
                    'dependencies',
                )

    # 7. Hardware fit (RAM / VRAM / GPU)
    checks['hardware'] = True
    avail_ram = float(env.hardware.get('ram_gib') or 0.0)
    avail_vram = float(env.hardware.get('vram_gib') or 0.0)
    has_gpu = bool(env.hardware.get('has_dedicated_gpu') or avail_vram >= 1.0)
    if candidate.ram_gib > avail_ram:
        _fail(
            'insufficient_ram',
            f"RAM insuficiente: candidato exige {candidate.ram_gib:.2f} GiB, ambiente possui {avail_ram:.2f} GiB.",
            'hardware',
        )
    if candidate.requires_gpu and not has_gpu:
        _fail(
            'gpu_required',
            f"Candidato '{candidate.id}' exige GPU dedicada, mas o ambiente é somente CPU.",
            'hardware',
        )
    if candidate.requires_gpu and candidate.vram_gib > avail_vram:
        _fail(
            'insufficient_vram',
            f"VRAM insuficiente: candidato exige {candidate.vram_gib:.2f} GiB, GPU possui {avail_vram:.2f} GiB.",
            'hardware',
        )
    elif candidate.vram_gib > 0 and has_gpu and candidate.vram_gib > avail_vram and candidate.ram_gib > avail_ram * 0.85:
        warnings.append(
            f"VRAM ({avail_vram:.1f} GiB) abaixo da ideal ({candidate.vram_gib:.1f} GiB); executará parcialmente em RAM/CPU."
        )

    # 8. Privacy, authorization & execution profile
    checks['privacy'] = True
    if candidate.privacy_scope == 'external':
        if pol.confidentiality != 'público':
            _fail(
                'privacy_violation',
                f"Candidato externo '{candidate.id}' bloqueado: confidencialidade '{pol.confidentiality}' proíbe envio externo.",
                'privacy',
            )
        if not pol.allow_external or pol.execution_profile != 'ia_externa':
            _fail(
                'external_not_allowed',
                f"Candidato externo '{candidate.id}' exige allow_external=True e perfil 'ia_externa' (atual: '{pol.execution_profile}').",
                'privacy',
            )
    if art_class == 'ai_model':
        if pol.execution_profile == 'simbolico' or not pol.source_ai_authorized:
            _fail(
                'generation_not_authorized',
                f"Modelo de IA '{candidate.id}' bloqueado no perfil '{pol.execution_profile}' (source_ai_authorized={pol.source_ai_authorized}).",
                'privacy',
            )

    # 9. Cost policy
    checks['cost'] = True
    if candidate.privacy_scope == 'external' and candidate.cost_tier == 'unknown':
        _fail('cost_unknown', 'A fonte ainda não comprova o custo desta rota externa.', 'cost')
    if candidate.cost_estimate > pol.max_cost_estimate:
        _fail(
            'cost_exceeds_cap',
            f"Custo estimado ({candidate.cost_estimate:.4f}) excede teto permitido ({pol.max_cost_estimate:.4f}).",
            'cost',
        )

    # 10. Known vulnerabilities (unmitigated CVEs)
    checks['vulnerabilities'] = True
    max_allowed_sev = _SEVERITY_ORDER[pol.max_vulnerability_severity]
    for vuln in candidate.known_vulnerabilities:
        if vuln.mitigated:
            continue
        sev_rank = _SEVERITY_ORDER[vuln.severity]
        if sev_rank > max_allowed_sev:
            code = 'critical_vulnerability' if vuln.severity == 'critical' else 'high_vulnerability'
            _fail(
                code,
                f"Vulnerabilidade não mitigada {vuln.cve_id} (severidade {vuln.severity}): {vuln.summary or 'sem mitigação'}.",
                'vulnerabilities',
            )

    # 11. Maintenance score
    checks['maintenance'] = True
    if candidate.maintenance_score < pol.min_maintenance_score:
        _fail(
            'low_maintenance_score',
            f"Índice de manutenção ({candidate.maintenance_score:.1f}) abaixo do mínimo ({pol.min_maintenance_score:.1f}).",
            'maintenance',
        )

    compatible = not reasons and executable_allowed
    return CompatibilityReport(
        candidate_id=candidate.id,
        version=candidate.version,
        artifact_class=art_class,
        compatible=compatible,
        executable_allowed=executable_allowed,
        reasons=reasons,
        reason_codes=codes,
        warnings=warnings,
        checks=checks,
    )


# ---------------------------------------------------------------------------
# 3. Portal-Specific Benchmark Suites & Isolated Qualification Sandbox
# ---------------------------------------------------------------------------

def default_benchmark_suite(capability: str) -> list[BenchmarkCase]:
    """Return realistic PT-BR Portal SGI benchmark cases for known capabilities."""
    if capability == 'integridade_documental':
        return [BenchmarkCase(case_id='hash_'+state, capability=capability,
            description='Verificacao de revisao documental '+state,
            input_payload={'documents':[{'id':1,'expected_sha256':'a'*64,'actual_sha256':actual}]},
            expected={'state':state}) for state,actual in [('match','a'*64),('mismatch','b'*64),('missing',None)]]
    if capability == 'anonimizacao_lgpd':
        return [
            BenchmarkCase(
                case_id='lgpd_auditoria_iso',
                capability='anonimizacao_lgpd',
                description='Relatório de auditoria ISO 9001 com CPF/CNPJ válidos, protocolo inválido, e-mail e telefone.',
                input_payload={
                    'text': (
                        'Relatório ISO 9001:2015 — Empresa Beta (CNPJ 11.222.333/0001-81). '
                        'Auditor: Carlos Alberto Mendes, CPF 529.982.247-25, e-mail carlos.mendes@empresa.com.br, '
                        'telefone (11) 98765-4321. Protocolo interno 12345678900 sem dados pessoais.'
                    )
                },
                expected={
                    'must_redact': ['529.982.247-25', '11.222.333/0001-81', 'carlos.mendes@empresa.com.br', '(11) 98765-4321'],
                    'contextual_must_redact': ['Carlos Alberto Mendes'],
                    'must_preserve': ['ISO 9001:2015', '12345678900'],
                },
            ),
            BenchmarkCase(
                case_id='lgpd_incidente_sst_nr12',
                capability='anonimizacao_lgpd',
                description='Investigação de incidente NR-12 com colaborador, responsável, endereço, CEP, CID-10 e salário.',
                input_payload={
                    'text': (
                        'Investigação NR-12 — Prensa 04. Colaborador: João Pedro da Silva, CPF 111.444.777-35, '
                        'RG: 12.345.678-9. Responsável técnico: Maria José de Oliveira. '
                        'Endereço: Rua das Acácias, 450 - Campinas/SP, CEP 13010-111. '
                        'Afastamento registrado com CID-10: S61.0 e Salário: R$ 4.850,00.'
                    )
                },
                expected={
                    'must_redact': ['111.444.777-35', '12.345.678-9', '13010-111'],
                    'contextual_must_redact': ['João Pedro da Silva', 'Maria José de Oliveira', 'Rua das Acácias, 450', 'CID-10: S61.0', 'R$ 4.850,00'],
                    'must_preserve': ['NR-12', 'Prensa 04'],
                },
            ),
            BenchmarkCase(
                case_id='lgpd_ata_cipa_nr35',
                capability='anonimizacao_lgpd',
                description='Ata de treinamento NR-35 com participante, contato e siglas técnicas preservadas.',
                input_payload={
                    'text': (
                        'Ata de Treinamento NR-35 e ISO 45001 (CA 34512). '
                        'Participante: Fernanda Lima Costa, contato sst.fernanda@industria.com.br, '
                        'celular +55 (19) 99123-4567.'
                    )
                },
                expected={
                    'must_redact': ['sst.fernanda@industria.com.br', '+55 (19) 99123-4567'],
                    'contextual_must_redact': ['Fernanda Lima Costa'],
                    'must_preserve': ['NR-35', 'ISO 45001', 'CA 34512'],
                },
            ),
            BenchmarkCase(
                case_id='lgpd_limpo_sem_pii',
                capability='anonimizacao_lgpd',
                description='Documento técnico puro sem PII (validação de zero falsos positivos).',
                input_payload={
                    'text': (
                        'Procedimento operacional POP-014 conforme ISO 9001 cláusula 8.5.1 e NR-01 PGR. '
                        'Lote de referência 99999999999 e série técnica 12345678900.'
                    )
                },
                expected={
                    'must_redact': [],
                    'contextual_must_redact': [],
                    'must_preserve': ['POP-014', 'ISO 9001', 'NR-01', '99999999999', '12345678900'],
                    'expect_zero_redactions': True,
                },
            ),
        ]

    if capability == 'reranking_ptbr':
        return [
            BenchmarkCase(
                case_id='rerank_nr12_protecao',
                capability='reranking_ptbr',
                description='Recuperação de evidência NR-12 sobre proteção fixa e intertravamento de prensa.',
                input_payload={
                    'query': 'NR-12 proteção fixa intertravamento parada de emergência prensa',
                    'documents': [
                        {'id': 'd1', 'text': 'Manual comercial de vendas e logística de entrega nacional.'},
                        {'id': 'd2', 'text': 'Registro NR-12: prensa hidráulica equipada com proteção fixa, sensor de intertravamento e botão de parada de emergência.'},
                        {'id': 'd3', 'text': 'Relatório de treinamento genérico de integração de novos colaboradores.'},
                        {'id': 'd4', 'text': 'Checklist de manutenção elétrica preventiva sem menção a prensas ou proteções.'},
                    ],
                    'top_k': 3,
                },
                expected={'expected_top_id': 'd2'},
            ),
            BenchmarkCase(
                case_id='rerank_iso9001_nc',
                capability='reranking_ptbr',
                description='Recuperação de evidência ISO 9001 sobre não conformidade e ação corretiva 10.2.',
                input_payload={
                    'query': 'ISO 9001 controle de não conformidade e ação corretiva causa raiz',
                    'documents': [
                        {'id': 'd1', 'text': 'Política de compras e avaliação de fornecedores homologados.'},
                        {'id': 'd2', 'text': 'Ata de reunião de diretoria sobre metas financeiras anuais.'},
                        {'id': 'd3', 'text': 'Procedimento ISO 9001 seção 10.2: registro de não conformidade, análise de causa raiz e plano de ação corretiva.'},
                        {'id': 'd4', 'text': 'Planilha de controle de estoque de matéria-prima no almoxarifado.'},
                    ],
                    'top_k': 3,
                },
                expected={'expected_top_id': 'd3'},
            ),
            BenchmarkCase(
                case_id='rerank_gro_pgr',
                capability='reranking_ptbr',
                description='Recuperação de inventário de riscos GRO/PGR conforme NR-01.',
                input_payload={
                    'query': 'NR-01 GRO PGR inventário de riscos ocupacionais plano de ação',
                    'documents': [
                        {'id': 'd1', 'text': 'Relatório de calibração de paquímetros e micrômetros.'},
                        {'id': 'd2', 'text': 'Documento NR-01 GRO/PGR contendo inventário de riscos ocupacionais por GHE e plano de ação preventivo.'},
                        {'id': 'd3', 'text': 'Catálogo de equipamentos de informática do escritório administrativo.'},
                    ],
                    'top_k': 2,
                },
                expected={'expected_top_id': 'd2'},
            ),
        ]

    if capability == 'extracao_tabular':
        return [
            BenchmarkCase(
                case_id='tab_indicadores_sgi',
                capability='extracao_tabular',
                description='Planilha CSV PT-BR com separador ponto-e-vírgula e números decimais brasileiros.',
                input_payload={
                    'csv_text': (
                        'Mes;Taxa_Conformidade;Incidentes;Custo_NC\n'
                        'Jan;96,5;1;1.250,00\n'
                        'Fev;98,0;0;450,50\n'
                        'Mar;97,5;1;800,00\n'
                    )
                },
                expected={
                    'expected_row_count': 3,
                    'expected_headers': ['Mes', 'Taxa_Conformidade', 'Incidentes', 'Custo_NC'],
                    'expected_numeric_cols': ['Taxa_Conformidade', 'Incidentes', 'Custo_NC'],
                },
            ),
            BenchmarkCase(
                case_id='tab_inspecao_sst',
                capability='extracao_tabular',
                description='Planilha CSV com conformidade de checklists de segurança.',
                input_payload={
                    'csv_text': (
                        'Setor,Itens_Conformes,Itens_Totais\n'
                        'Usinagem,18,20\n'
                        'Pintura,15,20\n'
                    )
                },
                expected={
                    'expected_row_count': 2,
                    'expected_headers': ['Setor', 'Itens_Conformes', 'Itens_Totais'],
                    'expected_numeric_cols': ['Itens_Conformes', 'Itens_Totais'],
                },
            ),
        ]

    return []


def _score_case(case: BenchmarkCase, output: dict[str, Any]) -> tuple[float, bool, str]:
    """Evaluate a single benchmark case output and return (score_0_100, passed, detail)."""
    if not isinstance(output, dict):
        return 0.0, False, 'Saída inválida (esperado dict).'

    exp = case.expected
    if case.capability == 'integridade_documental':
        rows = output.get('rows') or []
        passed = (len(rows)==1 and rows[0].get('state')==exp['state']
                  and output.get('all_match') is (exp['state']=='match') and output.get('review_required') is True)
        return (100.0 if passed else 0.0), passed, 'manifest state'
    if case.capability == 'anonimizacao_lgpd':
        text = str(output.get('anonymized_text') or '')
        must_redact = list(exp.get('must_redact') or ())
        contextual = list(exp.get('contextual_must_redact') or ())
        must_preserve = list(exp.get('must_preserve') or ())

        struct_hits = sum(1 for item in must_redact if item not in text)
        struct_score = (struct_hits / len(must_redact)) if must_redact else 1.0

        ctx_hits = sum(1 for item in contextual if item not in text)
        ctx_score = (ctx_hits / len(contextual)) if contextual else 1.0

        preserve_hits = sum(1 for item in must_preserve if item in text)
        preserve_score = (preserve_hits / len(must_preserve)) if must_preserve else 1.0

        fp_ok = True
        if exp.get('expect_zero_redactions'):
            fp_ok = int(output.get('redaction_count') or 0) == 0

        audit_bonus = 0.05 if isinstance(output.get('audit_report'), dict) and output['audit_report'].get('contextual_entities_enabled') else 0.0

        # Structured PII (50%), preservation/zero-FP (25%), contextual PII (25%)
        raw_score = (struct_score * 0.50 + preserve_score * 0.25 + ctx_score * 0.25)
        if not fp_ok:
            raw_score *= 0.4
        score = round(min(100.0, (raw_score + audit_bonus) * 100.0), 2)
        passed = struct_score == 1.0 and preserve_score == 1.0 and fp_ok
        detail = f'struct={struct_hits}/{len(must_redact)}, ctx={ctx_hits}/{len(contextual)}, preserve={preserve_hits}/{len(must_preserve)}'
        return score, passed, detail

    if case.capability == 'reranking_ptbr':
        top_ids = list(output.get('top_ids') or ())
        expected_top = exp.get('expected_top_id')
        if not expected_top:
            return (100.0, True, 'ok') if top_ids else (0.0, False, 'vazio')
        if top_ids and top_ids[0] == expected_top:
            # Bonus if score separation between #1 and #2 is strong
            scores = list(output.get('scores') or ())
            margin_bonus = 0.0
            if len(scores) >= 2 and scores[0] > 0:
                gap = (scores[0] - scores[1]) / max(scores[0], 1e-6)
                margin_bonus = min(10.0, gap * 10.0)
            return round(min(100.0, 90.0 + margin_bonus), 2), True, f'rank#1={expected_top}'
        if expected_top in top_ids:
            rank = top_ids.index(expected_top) + 1
            return round(100.0 / rank, 2), False, f'rank#{rank} (esperado #1)'
        return 0.0, False, f'{expected_top} ausente do ranking'

    if case.capability == 'extracao_tabular':
        row_ok = int(output.get('row_count') or -1) == int(exp.get('expected_row_count') or 0)
        hdrs = list(output.get('headers') or ())
        hdr_ok = hdrs == list(exp.get('expected_headers') or [])
        num_summary = output.get('numeric_summary') or {}
        exp_num = list(exp.get('expected_numeric_cols') or [])
        num_hits = sum(1 for col in exp_num if col in num_summary)
        num_ratio = (num_hits / len(exp_num)) if exp_num else 1.0
        extra_bonus = 6.0 if ('column_types' in output and 'null_rates' in output) else 0.0
        score = round(min(100.0, ((0.35 if row_ok else 0.0) + (0.30 if hdr_ok else 0.0) + num_ratio * 0.35) * 94.0 + extra_bonus), 2)
        passed = row_ok and hdr_ok and num_ratio == 1.0
        return score, passed, f'rows={output.get("row_count")}, numeric={num_hits}/{len(exp_num)}'

    # Generic contract scoring for custom benchmark suites
    req_keys = list(exp.get('required_keys') or ())
    key_hits = sum(1 for k in req_keys if k in output)
    key_ratio = (key_hits / len(req_keys)) if req_keys else 1.0
    score = round(key_ratio * 100.0, 2)
    return score, key_ratio == 1.0, f'keys={key_hits}/{len(req_keys)}'


def _run_isolated_benchmark(
    candidate: CandidateArtifact,
    impl_fn: Callable[[dict[str, Any]], dict[str, Any]],
    suite: list[BenchmarkCase],
) -> BenchmarkMetrics:
    """Execute candidate in an isolated CapabilityRegistry + temp workspace with real timing & memory tracking."""
    sandbox_registry = CapabilityRegistry()
    sandbox_spec = CapabilitySpec(
        key=f"sandbox.{_safe_artifact_ident(candidate.id)}",
        version=_extract_major_version(candidate.version),
        output=_safe_artifact_ident(candidate.capability, prefix='cap'),
        ram_gib=candidate.ram_gib,
        vram_gib=candidate.vram_gib,
        quality=70,
        cost=int(round(candidate.cost_estimate * 1000)),
        label=candidate.name[:120],
    )
    sandbox_registry.register(sandbox_spec, lambda inv: impl_fn(inv), origin=f'sandbox:{candidate.origin_ecosystem}')
    registered_impl = sandbox_registry.get(sandbox_spec.identity)
    assert registered_impl is not None

    latencies: list[float] = []
    scores: list[float] = []
    case_details: list[dict[str, Any]] = []
    passed_count = 0
    errors = 0
    peak_bytes = 0

    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()

    try:
        with tempfile.TemporaryDirectory(prefix='sgi_qual_sandbox_') as sandbox_dir:
            for case in suite:
                payload = deepcopy(case.input_payload)
                payload.setdefault('_sandbox_dir', sandbox_dir)
                t0 = time.perf_counter()
                try:
                    if not was_tracing:
                        tracemalloc.reset_peak()
                    output = registered_impl.execute(payload)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    _, peak = tracemalloc.get_traced_memory()
                    peak_bytes = max(peak_bytes, peak)
                    case_score, passed, detail = _score_case(case, output)
                    if passed:
                        passed_count += 1
                    scores.append(case_score)
                    latencies.append(elapsed_ms)
                    case_details.append({
                        'case_id': case.case_id,
                        'passed': passed,
                        'score': case_score,
                        'latency_ms': round(elapsed_ms, 3),
                        'detail': detail,
                    })
                except Exception as exc:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    errors += 1
                    scores.append(0.0)
                    latencies.append(elapsed_ms)
                    case_details.append({
                        'case_id': case.case_id,
                        'passed': False,
                        'score': 0.0,
                        'latency_ms': round(elapsed_ms, 3),
                        'detail': f'Erro em sandbox: {type(exc).__name__}: {exc}',
                    })
    finally:
        if not was_tracing:
            tracemalloc.stop()

    total = len(suite)
    quality = round(sum(scores) / total, 2) if total else 0.0
    avg_latency_ms = round(sum(latencies) / total, 3) if total else 0.0
    memory_mb = round(max(peak_bytes / (1024 * 1024), candidate.ram_gib * 1024.0 * 0.02), 3)
    privacy_score = 100.0 if candidate.privacy_scope == 'local' else 40.0
    cost_score = max(0.0, round(100.0 - min(candidate.cost_estimate * 2000.0, 100.0), 2))
    reliability_score = round(((total - errors) / total) * 100.0, 2) if total else 0.0
    latency_score = max(0.0, min(100.0, 100.0 - (avg_latency_ms / 25.0)))
    memory_score = max(0.0, min(100.0, 100.0 - (candidate.ram_gib * 8.0)))

    composite = round(
        quality * 0.45
        + reliability_score * 0.20
        + privacy_score * 0.15
        + cost_score * 0.10
        + latency_score * 0.05
        + memory_score * 0.05,
        2,
    )

    return BenchmarkMetrics(
        quality=quality,
        latency_ms=avg_latency_ms,
        memory_mb=memory_mb,
        privacy_score=privacy_score,
        cost_score=cost_score,
        reliability_score=reliability_score,
        composite_score=composite,
        cases_passed=passed_count,
        cases_total=total,
        case_details=case_details,
    )


def qualify_candidate(
    candidate: CandidateArtifact,
    impl_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    benchmark_suite: list[BenchmarkCase] | None = None,
    env: EnvironmentInventory | None = None,
    policy: GovernancePolicy | None = None,
    *,
    baseline_candidate: CandidateArtifact | None = None,
    baseline_impl_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> QualificationResult:
    """Qualify a candidate through compatibility gate + isolated sandbox benchmarks vs baseline."""
    pol = policy or GovernancePolicy()
    inventory = env or detect_environment_inventory(include_ollama=False)
    compat = verify_candidate_compatibility(candidate, inventory, pol)

    if not compat.compatible:
        return QualificationResult(
            candidate_id=candidate.id,
            capability=candidate.capability,
            version=candidate.version,
            qualified=False,
            sandbox_isolated=False,
            compatibility=compat,
            beats_baseline=False,
            reasons=list(compat.reasons),
        )

    resolved_fn = impl_fn or get_builtin_implementation(candidate.implementation_ref or candidate.id)
    # A temporary directory is not an OS sandbox. Only bundled functions or explicit
    # developer-injected test callables reach the in-process benchmark. External metadata is inert.
    if impl_fn is None and candidate.origin_ecosystem != 'builtin' and resolved_fn is None:
        resolved_fn = None
    if resolved_fn is None:
        return QualificationResult(
            candidate_id=candidate.id,
            capability=candidate.capability,
            version=candidate.version,
            qualified=False,
            sandbox_isolated=False,
            compatibility=compat,
            beats_baseline=False,
            reasons=[f"Nenhuma implementação executável vinculada para '{candidate.id}'."],
        )

    suite = benchmark_suite if benchmark_suite is not None else default_benchmark_suite(candidate.capability)
    if not suite:
        return QualificationResult(
            candidate_id=candidate.id,
            capability=candidate.capability,
            version=candidate.version,
            qualified=False,
            sandbox_isolated=False,
            compatibility=compat,
            beats_baseline=False,
            reasons=[f"Nenhuma suíte de benchmark disponível para a capacidade '{candidate.capability}'."],
        )

    metrics = _run_isolated_benchmark(candidate, resolved_fn, suite)

    baseline_metrics: BenchmarkMetrics | None = None
    baseline_id: str | None = None
    delta = 0.0
    beats_baseline = True

    if baseline_candidate is not None:
        base_fn = baseline_impl_fn or get_builtin_implementation(baseline_candidate.implementation_ref or baseline_candidate.id)
        if base_fn is not None:
            baseline_id = baseline_candidate.id
            baseline_metrics = _run_isolated_benchmark(baseline_candidate, base_fn, suite)
            delta = round(metrics.composite_score - baseline_metrics.composite_score, 2)
            beats_baseline = delta >= pol.baseline_margin

    reasons: list[str] = []
    if metrics.quality < pol.min_quality_score:
        reasons.append(f"Qualidade ({metrics.quality:.1f}) abaixo do mínimo exigido ({pol.min_quality_score:.1f}).")
    if metrics.composite_score < pol.min_composite_score:
        reasons.append(f"Score composto ({metrics.composite_score:.1f}) abaixo do mínimo ({pol.min_composite_score:.1f}).")
    if metrics.reliability_score < 80.0:
        reasons.append(f"Confiabilidade em sandbox ({metrics.reliability_score:.1f}%) abaixo de 80%.")
    if baseline_metrics is not None and pol.require_beat_or_match_baseline and not beats_baseline:
        reasons.append(
            f"Score composto ({metrics.composite_score:.2f}) não superou/igualou baseline '{baseline_id}' "
            f"({baseline_metrics.composite_score:.2f}, delta={delta:+.2f})."
        )

    return QualificationResult(
        candidate_id=candidate.id,
        capability=candidate.capability,
        version=candidate.version,
        qualified=not reasons,
        sandbox_isolated=False,
        candidate_sha256=digest(candidate.to_dict()),
        compatibility=compat,
        metrics=metrics,
        baseline_id=baseline_id,
        baseline_metrics=baseline_metrics,
        beats_baseline=beats_baseline,
        delta_composite=delta,
        reasons=reasons,
    )


# ---------------------------------------------------------------------------
# 4. Multi-Size Model Comparison Benchmark (Dynamic & Hardware-Aware)
# ---------------------------------------------------------------------------

def default_portal_model_tasks() -> list[ModelBenchmarkTask]:
    """Return representative PT-BR Portal SGI tasks for multi-size model evaluation."""
    return [
        ModelBenchmarkTask(
            task_id='portal_json_5w2h',
            kind='json_schema',
            prompt='Gere um plano de ação 5W2H em JSON para não conformidade de calibração ISO 9001 7.1.5.',
            expected_keys=('what', 'why', 'where', 'when', 'who', 'how', 'how_much'),
        ),
        ModelBenchmarkTask(
            task_id='portal_grounding_nr_iso',
            kind='evidence_grounding',
            prompt='Fundamente o achado citando apenas ISO 9001 8.7 e NR-12 12.5 presentes nas evidências.',
            required_citations=('ISO 9001 8.7', 'NR-12 12.5'),
            forbidden_citations=('ISO 14001', 'NR-33'),
        ),
        ModelBenchmarkTask(
            task_id='portal_classificacao_sgi',
            kind='classification',
            prompt='Classifique o trecho de inventário de riscos GRO/PGR NR-01 na categoria sst_nr.',
            expected_label='sst_nr',
        ),
        ModelBenchmarkTask(
            task_id='portal_curso_nr35',
            kind='course_outline',
            prompt='Estruture uma trilha de curso NR-35 em PT-BR com pelo menos 3 módulos práticos.',
            expected_keys=('title', 'modules'),
            min_modules=3,
        ),
    ]


def _evaluate_live_model_response(task: ModelBenchmarkTask, raw_output: Any) -> tuple[float, float, float]:
    """Score a real model output returning (quality, json_adherence, grounding)."""
    parsed: dict[str, Any] | None = None
    text = ''
    if isinstance(raw_output, dict):
        parsed = raw_output
        text = json.dumps(raw_output, ensure_ascii=False)
    else:
        text = str(raw_output or '')
        try:
            loaded = json.loads(text)
            if isinstance(loaded, dict):
                parsed = loaded
        except ValueError:
            parsed = None

    if task.kind == 'json_schema':
        if parsed is None:
            return 10.0, 0.0, 50.0
        hits = sum(1 for k in task.expected_keys if k in parsed and parsed[k])
        ratio = hits / max(len(task.expected_keys), 1)
        return round(ratio * 100.0, 2), round(ratio * 100.0, 2), 85.0

    if task.kind == 'evidence_grounding':
        req_hits = sum(1 for c in task.required_citations if c.lower() in text.lower())
        forb_hits = sum(1 for c in task.forbidden_citations if c.lower() in text.lower())
        req_ratio = req_hits / max(len(task.required_citations), 1)
        grounding = max(0.0, round(req_ratio * 100.0 - forb_hits * 35.0, 2))
        return grounding, 85.0 if parsed is not None else 70.0, grounding

    if task.kind == 'classification':
        matched = task.expected_label.lower() in text.lower()
        score = 100.0 if matched else 15.0
        return score, 90.0 if parsed is not None else 75.0, score

    # course_outline
    if parsed and isinstance(parsed.get('modules'), list):
        mod_count = len(parsed['modules'])
        ratio = min(1.0, mod_count / max(task.min_modules, 1))
        return round(ratio * 100.0, 2), 100.0, 90.0
    return (70.0, 40.0, 75.0) if len(text.strip()) >= 80 else (20.0, 0.0, 40.0)


def _deterministic_model_scores(
    model: CandidateArtifact,
    hw: dict[str, Any],
    task_count: int,
) -> tuple[float, float, float, float, float]:
    """Compute hardware-aware model metrics from real parameter scale, memory budget & accelerator."""
    params = max(0.5, float(model.param_billions or 1.5))
    pt_br = float(model.pt_br_support or 0.85)
    avail_ram = float(hw.get('ram_gib') or 0.0)
    avail_vram = float(hw.get('vram_gib') or 0.0)
    has_gpu = bool(hw.get('has_dedicated_gpu') or avail_vram >= 1.0)
    budget_gib = float(hw.get('budget_gib') or max(1.4, avail_ram * 0.35))

    # Intrinsic capability scales smoothly with log2(param_billions) & PT-BR support (no hardcoded model names).
    scale_factor = min(1.0, (math.log2(params + 1.0) / math.log2(33.0)))
    base_quality = 46.0 + (scale_factor * 44.0) + (pt_br * 10.0)
    json_adherence = min(99.0, round(50.0 + scale_factor * 42.0 + pt_br * 7.0, 2))
    grounding = min(99.0, round(44.0 + scale_factor * 46.0 + pt_br * 9.0, 2))
    quality = min(99.0, round(base_quality, 2))

    if model.privacy_scope == 'external':
        latency_ms = round(650.0 + params * 18.0, 1)
        fit_score = 95.0
    else:
        fits_vram = has_gpu and (model.vram_gib <= avail_vram)
        if fits_vram:
            # GPU accelerated: fast tokens/sec across sizes that fit cleanly in VRAM
            latency_ms = round(280.0 + params * 42.0, 1)
            headroom = (avail_vram - model.vram_gib) / max(avail_vram, 1.0)
            fit_score = round(min(100.0, 86.0 + headroom * 14.0), 2)
        else:
            # CPU inference: latency grows sharply with params & memory pressure above budget_gib
            pressure = max(1.0, model.ram_gib / max(budget_gib, 1.0))
            latency_ms = round((650.0 + params * 420.0) * (pressure ** 1.65), 1)
            if model.ram_gib <= budget_gib:
                fit_score = round(min(100.0, 88.0 + ((budget_gib - model.ram_gib) / max(budget_gib, 1.0)) * 12.0), 2)
            else:
                overshoot = (model.ram_gib - budget_gib) / max(avail_ram - budget_gib, 0.5)
                fit_score = round(max(15.0, 62.0 - overshoot * 45.0), 2)

    # Slight adjustment for multi-task total workload consistency
    _ = task_count
    return quality, json_adherence, grounding, latency_ms, fit_score


def benchmark_model_candidates(
    models: list[CandidateArtifact],
    tasks: list[ModelBenchmarkTask] | None = None,
    env: EnvironmentInventory | None = None,
    policy: GovernancePolicy | None = None,
    runner: Callable[[CandidateArtifact, ModelBenchmarkTask], Any] | None = None,
) -> ModelBenchmarkReport:
    """Compare models of different parameter sizes dynamically on Portal SGI tasks & current hardware."""
    pol = policy or GovernancePolicy()
    inventory = env or detect_environment_inventory(include_ollama=False)
    hw = inventory.hardware
    suite = tasks if tasks is not None else default_portal_model_tasks()
    entries: list[ModelBenchmarkEntry] = []

    for model in models:
        # Check hardware, license, privacy, cost, CVEs (ignoring cli:ollama presence for pure ranking unless external/blocked)
        compat = verify_candidate_compatibility(model, inventory, pol)
        # Separate missing CLI runtime from hard hardware/policy blocks when comparing catalog models
        hard_reasons = [
            msg
            for code, msg in zip(compat.reason_codes, compat.reasons)
            if code != 'missing_cli_runtime'
        ]
        avail_ram = float(hw.get('ram_gib') or 0.0)
        avail_vram = float(hw.get('vram_gib') or 0.0)
        has_gpu = bool(hw.get('has_dedicated_gpu') or avail_vram >= 1.0)
        hardware_fits = (
            model.privacy_scope == 'external'
            or (
                model.ram_gib <= avail_ram
                and (not model.requires_gpu or (has_gpu and model.vram_gib <= avail_vram))
            )
        )
        eligible = hardware_fits and not hard_reasons and model.artifact_class == 'ai_model'

        if runner is not None and eligible:
            q_scores, j_scores, g_scores, latencies = [], [], [], []
            for task in suite:
                t0 = time.perf_counter()
                try:
                    raw = runner(model, task)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    if isinstance(raw, tuple) and len(raw) == 2 and isinstance(raw[1], (int, float)):
                        out, elapsed_ms = raw[0], float(raw[1])
                    else:
                        out = raw
                    q, j, g = _evaluate_live_model_response(task, out)
                except Exception:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    q, j, g = 0.0, 0.0, 0.0
                q_scores.append(q)
                j_scores.append(j)
                g_scores.append(g)
                latencies.append(elapsed_ms)
            quality = round(sum(q_scores) / max(len(q_scores), 1), 2)
            json_score = round(sum(j_scores) / max(len(j_scores), 1), 2)
            grounding = round(sum(g_scores) / max(len(g_scores), 1), 2)
            latency_ms = round(sum(latencies) / max(len(latencies), 1), 2)
            _, _, _, _, fit_score = _deterministic_model_scores(model, hw, len(suite))
            eval_mode: Literal['live_runner', 'deterministic_profile'] = 'live_runner'
        else:
            quality, json_score, grounding, latency_ms, fit_score = _deterministic_model_scores(model, hw, len(suite))
            eval_mode = 'deterministic_profile'

        privacy_score = 100.0 if model.privacy_scope == 'local' else 35.0
        cost_score = max(0.0, round(100.0 - min(model.cost_estimate * 2500.0, 100.0), 2))
        latency_score = round(max(0.0, min(100.0, 100.0 * math.exp(-latency_ms / 7500.0))), 2)

        if not eligible:
            composite = 0.0
            fit_score = 0.0 if not hardware_fits else fit_score
        else:
            composite = round(
                quality * 0.30
                + json_score * 0.14
                + grounding * 0.14
                + latency_score * 0.18
                + fit_score * 0.14
                + privacy_score * 0.06
                + cost_score * 0.04,
                2,
            )

        entries.append(
            ModelBenchmarkEntry(
                model_id=model.id,
                name=model.name,
                param_billions=model.param_billions,
                origin_ecosystem=model.origin_ecosystem,
                privacy_scope=model.privacy_scope,
                ram_gib=model.ram_gib,
                vram_gib=model.vram_gib,
                hardware_fits=hardware_fits,
                eligible=eligible,
                rejection_reasons=hard_reasons,
                quality_score=quality,
                json_adherence_score=json_score,
                grounding_score=grounding,
                latency_ms=latency_ms,
                privacy_score=privacy_score,
                cost_score=cost_score,
                hardware_fit_score=fit_score,
                composite_score=composite,
                evaluation_mode=eval_mode,
            )
        )

    entries.sort(key=lambda e: (not e.eligible, -e.composite_score, e.latency_ms, e.model_id))
    winner = next((e for e in entries if e.eligible), None)
    if winner is not None:
        reason = (
            f"Selecionado dinamicamente '{winner.model_id}' ({winner.param_billions:g}B, score {winner.composite_score:.2f}, "
            f"qualidade {winner.quality_score:.1f}, latência est. {winner.latency_ms:.0f} ms) para "
            f"RAM={hw.get('ram_gib')} GiB / VRAM={hw.get('vram_gib')} GiB ({hw.get('accelerator')})."
        )
    else:
        reason = 'Nenhum modelo elegível atendeu às restrições atuais de hardware, privacidade e política.'

    return ModelBenchmarkReport(
        hardware=dict(hw),
        policy_summary={
            'execution_profile': pol.execution_profile,
            'confidentiality': pol.confidentiality,
            'allow_external': pol.allow_external,
            'max_cost_estimate': pol.max_cost_estimate,
        },
        tasks_count=len(suite),
        entries=entries,
        recommended_model_id=winner.model_id if winner else None,
        recommendation_reason=reason,
    )


# ---------------------------------------------------------------------------
# 5. Versioned Approved Registry with Safe Update, Monitoring & Rollback
# ---------------------------------------------------------------------------

_PROVISION_PERMISSION_BY_ECOSYSTEM: dict[str, str] = {
    'builtin': 'register_local_capability',
    'pypi': 'install_python_pkg',
    'winget': 'install_winget',
    'ollama': 'pull_ollama_model',
    'openrouter': 'configure_external_connector',
    'free_cloud_hub': 'configure_external_connector',
    'huggingface': 'download_model_weights',
    'github': 'install_github_release',
    'mcp_registry': 'configure_mcp_server',
}


class EcosystemRegistryStore:
    """Versioned, auditable JSON store (`ecosystem_registry.json`) for qualified capabilities & models."""

    def __init__(self, path: str | Path):
        p = Path(path)
        self.path = (p if p.suffix.lower() == '.json' else p / 'ecosystem_registry.json').resolve()
        with _REGISTRY_LOCK_GUARD:
            self._lock = _REGISTRY_LOCKS.setdefault(self.path, RLock())
        self._state = self._load_or_init()

    def _empty_state(self) -> dict[str, Any]:
        return {
            'schema_version': 1,
            'active_revision': 0,
            'updated_at': _utc_now(),
            'revisions': [],
            'audit_log': [],
        }

    def _load_or_init(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_state()
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
            if isinstance(raw, dict) and 'revisions' in raw and 'active_revision' in raw:
                return raw
        except (OSError, ValueError) as exc:
            raise ValueError('Registro de ecossistema ilegivel; restauracao necessaria.') from exc
        raise ValueError('Formato de registro de ecossistema invalido.')

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._state['updated_at'] = _utc_now()
        payload = json.dumps(self._state, ensure_ascii=False, indent=2)
        tmp = self.path.with_suffix('.json.tmp')
        tmp.write_text(payload, encoding='utf-8')
        os.replace(tmp, self.path)

    def _record_audit(self, action: str, *, candidate_id: str = '', outcome: str = 'ok', revision: int | None = None, details: str = '') -> None:
        self._state['audit_log'].append({
            'timestamp': _utc_now(),
            'action': action,
            'revision': self.active_revision if revision is None else revision,
            'candidate_id': candidate_id,
            'outcome': outcome,
            'details': details,
        })

    @property
    def active_revision(self) -> int:
        with self._lock:
            return int(self._state.get('active_revision') or 0)

    def _find_revision(self, revision: int) -> dict[str, Any] | None:
        for rev in self._state.get('revisions') or ():
            if int(rev.get('revision') or 0) == revision:
                return rev
        return None

    def snapshot(self, revision: int | None = None) -> dict[str, Any]:
        with self._lock:
            self._state = self._load_or_init()
            target = self.active_revision if revision is None else revision
            if target == 0:
                return {
                    'revision': 0,
                    'created_at': self._state.get('updated_at', _utc_now()),
                    'action': 'empty',
                    'actor': 'system',
                    'note': '',
                    'approved_candidates': {},
                    'model_benchmarks': {},
                }
            found = self._find_revision(target)
            if found is None:
                raise ValueError(f'Revisão {target} não encontrada no registro do ecossistema.')
            return deepcopy(found)

    def list_revisions(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    'revision': rev['revision'],
                    'created_at': rev.get('created_at', ''),
                    'action': rev.get('action', ''),
                    'actor': rev.get('actor', ''),
                    'note': rev.get('note', ''),
                    'restored_from_revision': rev.get('restored_from_revision'),
                    'approved_count': len(rev.get('approved_candidates') or {}),
                }
                for rev in self._state.get('revisions') or ()
            ]

    def audit_log(self) -> list[dict[str, Any]]:
        with self._lock:
            return deepcopy(self._state.get('audit_log') or [])

    def list_approved(
        self,
        *,
        capability: str | None = None,
        artifact_class: str | None = None,
    ) -> list[dict[str, Any]]:
        snap = self.snapshot()
        items = [i for i in (snap.get('approved_candidates') or {}).values()
                 if i.get('status') in ('approved','enabled') and not i.get('activation_required') and i.get('candidate',{}).get('id') not in self._state.get('blocked_candidates',{})]
        if capability:
            items = [i for i in items if (i.get('candidate') or {}).get('capability') == capability]
        if artifact_class:
            items = [i for i in items if (i.get('candidate') or {}).get('artifact_class') == artifact_class]
        items.sort(
            key=lambda i: (
                -float(((i.get('qualification') or {}).get('metrics') or {}).get('composite_score') or 0.0),
                str((i.get('candidate') or {}).get('id') or ''),
            )
        )
        return items

    def get_approved(self, candidate_id: str) -> dict[str, Any] | None:
        snap = self.snapshot()
        entry = (snap.get('approved_candidates') or {}).get(candidate_id)
        return deepcopy(entry) if entry is not None and entry.get('status') in ('approved','enabled') and not entry.get('activation_required') and candidate_id not in self._state.get('blocked_candidates',{}) else None

    def list_approved_models(self) -> list[dict[str, Any]]:
        snap = self.snapshot()
        bench = snap.get('model_benchmarks') or {}
        if isinstance(bench.get('entries'), list) and bench['entries']:
            return deepcopy(bench['entries'])
        return self.list_approved(artifact_class='ai_model')

    def _next_revision_number(self) -> int:
        revs = self._state.get('revisions') or []
        return max((int(r.get('revision') or 0) for r in revs), default=0) + 1

    def approve_and_record(
        self,
        candidate: CandidateArtifact,
        qualification: QualificationResult,
        *,
        actor: str = 'discovery_lab',
        note: str = '',
        enable: bool = True,
    ) -> dict[str, Any]:
        """Promote a qualified executable candidate into a new immutable versioned snapshot."""
        with self._lock:
            self._state = self._load_or_init()
            if not candidate.can_execute_in_product:
                self._record_audit(
                    'approval_blocked',
                    candidate_id=candidate.id,
                    outcome='blocked',
                    details=f"Taxonomia '{candidate.artifact_class}' não executável no produto.",
                )
                self._persist()
                raise ValueError(
                    f"Artefato '{candidate.id}' ({candidate.artifact_class}) não pode ser aprovado para execução no produto."
                )
            if (qualification.candidate_id, qualification.capability, qualification.version) != (candidate.id, candidate.capability, candidate.version):
                raise ValueError('Qualificacao pertence a outro candidato ou versao.')
            if qualification.candidate_sha256 != digest(candidate.to_dict()):
                raise ValueError('Metadados alterados desde a qualificacao.')
            if candidate.id in self._state.get('blocked_candidates', {}):
                raise ValueError('Candidato bloqueado; remediacao administrativa necessaria.')
            if not qualification.qualified or not qualification.compatibility.compatible:
                reason_text = '; '.join(qualification.reasons or qualification.compatibility.reasons or ['não qualificado'])
                self._record_audit(
                    'approval_rejected',
                    candidate_id=candidate.id,
                    outcome='rejected',
                    details=reason_text,
                )
                self._persist()
                raise ValueError(f"Candidato '{candidate.id}' não passou na qualificação: {reason_text}")

            current = self.snapshot()
            new_candidates = deepcopy(current.get('approved_candidates') or {})
            new_rev = self._next_revision_number()
            new_candidates[candidate.id] = {
                'candidate': candidate.to_dict(),
                'qualification': qualification.model_dump(mode='json'),
                'metadata_sha256': digest(candidate.to_dict()),
                'status': 'enabled' if enable else 'approved',
                'activation_required': not enable,
                'approved_at': _utc_now(),
                'revision_introduced': new_rev,
            }
            snapshot_row = {
                'revision': new_rev,
                'created_at': _utc_now(),
                'action': 'approve',
                'actor': actor,
                'note': note or f'Aprovação de {candidate.id}@{candidate.version}',
                'approved_candidates': new_candidates,
                'model_benchmarks': deepcopy(current.get('model_benchmarks') or {}),
            }
            self._state['revisions'].append(snapshot_row)
            self._state['active_revision'] = new_rev
            self._record_audit(
                'approve',
                candidate_id=candidate.id,
                outcome='approved',
                revision=new_rev,
                details=f"Versão {candidate.version} promovida (score={qualification.metrics.composite_score if qualification.metrics else 0}).",
            )
            self._persist()
            return deepcopy(snapshot_row)

    def record_model_benchmark(
        self,
        report: ModelBenchmarkReport,
        *,
        actor: str = 'discovery_lab',
        note: str = '',
    ) -> int:
        """Persist a dynamic model benchmark report into a new immutable revision snapshot."""
        with self._lock:
            current = self.snapshot()
            new_rev = self._next_revision_number()
            snapshot_row = {
                'revision': new_rev,
                'created_at': _utc_now(),
                'action': 'model_benchmark',
                'actor': actor,
                'note': note or f"Benchmark de modelos (recomendado: {report.recommended_model_id})",
                'approved_candidates': deepcopy(current.get('approved_candidates') or {}),
                'model_benchmarks': report.model_dump(mode='json'),
            }
            self._state['revisions'].append(snapshot_row)
            self._state['active_revision'] = new_rev
            self._record_audit(
                'model_benchmark',
                candidate_id=report.recommended_model_id or '',
                outcome='recorded',
                revision=new_rev,
                details=report.recommendation_reason,
            )
            self._persist()
            return new_rev

    def monitor_updates_and_vulnerabilities(
        self,
        available_catalog: list[CandidateArtifact],
        *,
        advisory_feed: dict[str, list[VulnerabilityRecord]] | None = None,
    ) -> dict[str, Any]:
        """Compare active approved artifacts against latest catalog versions and CVE advisories."""
        approved = self.list_approved()
        by_id: dict[str, list[CandidateArtifact]] = {}
        for item in available_catalog:
            by_id.setdefault(item.id, []).append(item)

        outdated: list[dict[str, Any]] = []
        vulnerable: list[dict[str, Any]] = []
        up_to_date: list[str] = []

        for entry in approved:
            cand_dict = entry.get('candidate') or {}
            cid = str(cand_dict.get('id') or '')
            cur_ver = str(cand_dict.get('version') or '0.0.0')

            # Check advisories on active entry + feed
            active_vulns = list(cand_dict.get('known_vulnerabilities') or [])
            feed_vulns = [v.model_dump(mode='json') for v in (advisory_feed or {}).get(cid, ())]
            unmitigated = [v for v in (*active_vulns, *feed_vulns) if not v.get('mitigated')]
            if unmitigated:
                vulnerable.append({
                    'candidate_id': cid,
                    'current_version': cur_ver,
                    'vulnerabilities': unmitigated,
                })

            # Check newer versions in catalog
            matches = by_id.get(cid, [])
            newer_found = None
            for cand in matches:
                try:
                    if Version(cand.version) > Version(cur_ver):
                        if newer_found is None or Version(cand.version) > Version(newer_found.version):
                            newer_found = cand
                except InvalidVersion:
                    if cand.version != cur_ver:
                        newer_found = cand
            if newer_found is not None:
                outdated.append({
                    'candidate_id': cid,
                    'current_version': cur_ver,
                    'available_version': newer_found.version,
                    'source_url': newer_found.source_url,
                })
            elif not unmitigated:
                up_to_date.append(cid)

        return {
            'active_revision': self.active_revision,
            'outdated': outdated,
            'vulnerable': vulnerable,
            'up_to_date': up_to_date,
            'checked_at': _utc_now(),
        }

    def safe_update(
        self,
        candidate_id: str,
        new_candidate: CandidateArtifact,
        *,
        impl_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        benchmark_suite: list[BenchmarkCase] | None = None,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
        actor: str = 'discovery_lab',
    ) -> dict[str, Any]:
        """Qualify an update in isolation before promoting; reject incompatible updates without corrupting state."""
        with self._lock:
            self._state = self._load_or_init()
            if candidate_id in self._state.get('blocked_candidates', {}) or new_candidate.id in self._state.get('blocked_candidates', {}):
                raise ValueError('Atualizacao de candidato bloqueado exige remediacao administrativa.')
            existing = self.get_approved(candidate_id)
            baseline_cand = CandidateArtifact(**existing['candidate']) if existing else None
            baseline_fn = (
                get_builtin_implementation(baseline_cand.implementation_ref or baseline_cand.id)
                if baseline_cand is not None
                else None
            )

            qual = qualify_candidate(
                new_candidate,
                impl_fn=impl_fn,
                benchmark_suite=benchmark_suite,
                env=env,
                policy=policy,
                baseline_candidate=baseline_cand,
                baseline_impl_fn=baseline_fn,
            )

            if not qual.qualified or not qual.compatibility.compatible:
                reasons = list(qual.reasons or qual.compatibility.reasons)
                self._record_audit(
                    'update_rejected',
                    candidate_id=new_candidate.id,
                    outcome='rejected',
                    revision=self.active_revision,
                    details='; '.join(reasons),
                )
                self._persist()
                return {
                    'promoted': False,
                    'active_revision': self.active_revision,
                    'previous_revision': self.active_revision,
                    'candidate_id': new_candidate.id,
                    'qualification': qual.model_dump(mode='json'),
                    'reasons': reasons,
                }

            prev_rev = self.active_revision
            current = self.snapshot()
            new_candidates = deepcopy(current.get('approved_candidates') or {})
            if candidate_id != new_candidate.id and candidate_id in new_candidates:
                del new_candidates[candidate_id]
            new_rev = self._next_revision_number()
            new_candidates[new_candidate.id] = {
                'candidate': new_candidate.to_dict(),
                'qualification': qual.model_dump(mode='json'),
                'metadata_sha256': digest(new_candidate.to_dict()),
                'status': 'approved',
                'approved_at': _utc_now(),
                'revision_introduced': new_rev,
                'supersedes': candidate_id if existing else None,
            }
            snapshot_row = {
                'revision': new_rev,
                'created_at': _utc_now(),
                'action': 'safe_update',
                'actor': actor,
                'note': f"Atualização validada: {candidate_id} -> {new_candidate.id}@{new_candidate.version}",
                'approved_candidates': new_candidates,
                'model_benchmarks': deepcopy(current.get('model_benchmarks') or {}),
            }
            self._state['revisions'].append(snapshot_row)
            self._state['active_revision'] = new_rev
            self._record_audit(
                'safe_update',
                candidate_id=new_candidate.id,
                outcome='promoted',
                revision=new_rev,
                details=f"Atualizado de rev {prev_rev} para rev {new_rev} (delta={qual.delta_composite:+.2f}).",
            )
            self._persist()
            return {
                'promoted': True,
                'previous_revision': prev_rev,
                'active_revision': new_rev,
                'candidate_id': new_candidate.id,
                'qualification': qual.model_dump(mode='json'),
                'reasons': [],
            }

    def rollback(
        self,
        target_revision: int | None = None,
        *,
        actor: str = 'discovery_lab',
        reason: str = 'rollback',
    ) -> dict[str, Any]:
        """Deterministically restore a previous approved snapshot while keeping full immutable audit history."""
        with self._lock:
            self._state = self._load_or_init()
            prev_rev = self.active_revision
            if prev_rev <= 1 and target_revision is None:
                raise ValueError('Não há revisão anterior disponível para rollback.')

            target = (prev_rev - 1) if target_revision is None else int(target_revision)
            target_snap = self._find_revision(target)
            if target_snap is None:
                raise ValueError(f'Revisão alvo {target} não encontrada para rollback.')

            new_rev = self._next_revision_number()
            restored_candidates = deepcopy(target_snap.get('approved_candidates') or {})
            for cid, state in self._state.get('blocked_candidates', {}).items():
                if cid in restored_candidates:
                    restored_candidates[cid]['status'] = state
            restored_models = deepcopy(target_snap.get('model_benchmarks') or {})
            snapshot_row = {
                'revision': new_rev,
                'created_at': _utc_now(),
                'action': 'rollback',
                'actor': actor,
                'note': f'Rollback para revisão {target}: {reason}',
                'restored_from_revision': target,
                'approved_candidates': restored_candidates,
                'model_benchmarks': restored_models,
            }
            self._state['revisions'].append(snapshot_row)
            self._state['active_revision'] = new_rev
            self._record_audit(
                'rollback',
                outcome='rolled_back',
                revision=new_rev,
                details=f'Estado restaurado da revisão {target} (anterior: {prev_rev}). Motivo: {reason}',
            )
            self._persist()
            return {
                'rolled_back': True,
                'previous_revision': prev_rev,
                'restored_from_revision': target,
                'active_revision': new_rev,
                'approved_count': len(restored_candidates),
                'approved_candidates': restored_candidates,
            }

    def set_candidate_state(self, candidate_id, state, *, actor='consultor', reason=''):
        if state not in ('disabled','quarantined','revoked','enabled'):
            raise ValueError('Estado invalido.')
        with self._lock:
            self._state = self._load_or_init()
            current = self.snapshot()
            rows = deepcopy(current.get('approved_candidates') or {})
            if candidate_id not in rows:
                raise ValueError('Candidato nao registrado.')
            blocked = self._state.setdefault('blocked_candidates', {})
            previous = blocked.get(candidate_id)
            if state == 'enabled':
                if previous in ('quarantined','revoked'):
                    raise ValueError('Quarentena/revogacao exige remediacao e nova qualificacao.')
                blocked.pop(candidate_id, None)
            else:
                if previous in ('quarantined','revoked') and state == 'disabled':
                    raise ValueError('Nao e permitido reduzir a gravidade do bloqueio.')
                blocked[candidate_id] = state
            if state == 'enabled':
                candidate = rows[candidate_id]['candidate']
                if rows[candidate_id].get('metadata_sha256') and rows[candidate_id]['metadata_sha256'] != digest(candidate):
                    raise ValueError('Metadados divergentes; requalificacao necessaria.')
                rows[candidate_id]['activation_required'] = False
            rows[candidate_id]['status'] = state
            rev = self._next_revision_number()
            row = {**current, 'revision':rev, 'created_at':_utc_now(), 'action':'state_change',
                   'actor':actor, 'note':reason[:300], 'approved_candidates':rows}
            self._state['revisions'].append(row)
            self._state['active_revision'] = rev
            self._record_audit('state_change', candidate_id=candidate_id, outcome=state, details=reason[:300])
            self._persist()
            return deepcopy(row)

    def record_qualification_attempt(self, candidate, outcome):
        with self._lock:
            self._state = self._load_or_init()
            self._record_audit('qualification',candidate_id=candidate.id,outcome=outcome,details=digest(candidate.to_dict()))
            self._persist()

    def quarantine_discovered(self, candidate, *, reason):
        with self._lock:
            self._state = self._load_or_init()
            self._state.setdefault('blocked_candidates', {})[candidate.id] = 'quarantined'
            self._record_audit('discovery_quarantine', candidate_id=candidate.id, outcome='quarantined',
                               details=digest(candidate.to_dict())+' '+reason[:160])
            self._persist()

    def provision_candidate(
        self,
        candidate: CandidateArtifact,
        permissions: set[str] | frozenset[str] | list[str] | tuple[str, ...],
        *,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        """Assisted/governed provisioning strictly within granted permissions; never runs arbitrary remote code."""
        with self._lock:
            self._state = self._load_or_init()
            granted = {str(p).strip().lower() for p in (permissions or ())}
            if not candidate.can_execute_in_product:
                msg = f"Provisionamento bloqueado: '{candidate.id}' é '{candidate.artifact_class}' (não executável)."
                self._record_audit('provision_blocked', candidate_id=candidate.id, outcome='blocked', details=msg)
                self._persist()
                return {
                    'status': 'blocked',
                    'candidate_id': candidate.id,
                    'required_permission': None,
                    'command_preview': [],
                    'reasons': [msg],
                }

            inventory = env or detect_environment_inventory(include_ollama=False)
            pol = policy or GovernancePolicy()
            compat = verify_candidate_compatibility(candidate, inventory, pol)
            # During provisioning, missing_dependency / missing_cli_runtime may be what we're provisioning;
            # all other gates (license, origin, CVE, privacy, cost, OS, Python, hardware) MUST pass!
            blocking = [
                msg
                for code, msg in zip(compat.reason_codes, compat.reasons)
                if code not in ('missing_dependency', 'missing_cli_runtime')
            ]
            if blocking:
                self._record_audit('provision_blocked', candidate_id=candidate.id, outcome='blocked', details='; '.join(blocking))
                self._persist()
                return {
                    'status': 'blocked',
                    'candidate_id': candidate.id,
                    'required_permission': None,
                    'command_preview': [],
                    'reasons': blocking,
                }

            required_perm = _PROVISION_PERMISSION_BY_ECOSYSTEM.get(candidate.origin_ecosystem, 'manual_admin_approval')
            if required_perm not in granted:
                msg = f"Permissão '{required_perm}' não concedida para provisionar '{candidate.id}' ({candidate.origin_ecosystem})."
                self._record_audit('provision_denied', candidate_id=candidate.id, outcome='permission_denied', details=msg)
                self._persist()
                return {
                    'status': 'permission_denied',
                    'candidate_id': candidate.id,
                    'required_permission': required_perm,
                    'command_preview': [],
                    'reasons': [msg],
                }

            # Never silently upgrade an already approved component without explicit 'auto_upgrade' permission
            if self.get_approved(candidate.id) is not None and 'auto_upgrade' not in granted:
                msg = f"Componente '{candidate.id}' já está aprovado; atualização exige permissão explícita 'auto_upgrade' e validação isolada."
                self._record_audit('provision_denied', candidate_id=candidate.id, outcome='permission_denied', details=msg)
                self._persist()
                return {
                    'status': 'permission_denied',
                    'candidate_id': candidate.id,
                    'required_permission': 'auto_upgrade',
                    'command_preview': [],
                    'reasons': [msg],
                }

            if candidate.origin_ecosystem == 'pypi':
                pkg_name = candidate.id.removeprefix('pypi:')
                cmd = [sys.executable, '-m', 'pip', 'install', f'{pkg_name}=={candidate.version}']
            elif candidate.origin_ecosystem == 'ollama':
                tag = candidate.id.removeprefix('ollama:')
                cmd = ['ollama', 'pull', tag]
            elif candidate.origin_ecosystem == 'winget':
                pkg_id = candidate.id.removeprefix('winget:')
                cmd = ['winget', 'install', '--id', pkg_id, '--exact', '--silent']
            elif candidate.origin_ecosystem == 'builtin':
                cmd = ['builtin:register', f'{candidate.id}@{candidate.version}']
            else:
                cmd = ['assisted:verify-and-configure', candidate.id]

            status = 'planned_dry_run' if dry_run else 'manual_review_required'
            self._record_audit(
                'provision',
                candidate_id=candidate.id,
                outcome=status,
                details=f"Provisionamento governado ({status}): {' '.join(cmd)}",
            )
            self._persist()
            return {
                'status': status,
                'candidate_id': candidate.id,
                'required_permission': required_perm,
                'command_preview': cmd,
                'reasons': [],
            }


# ---------------------------------------------------------------------------
# 6. High-Level Orchestrator Facade
# ---------------------------------------------------------------------------

class DiscoveryLab:
    """Unified facade combining environment inventory, multi-ecosystem discovery, benchmarking & registry."""

    def __init__(
        self,
        store_or_folder: str | Path | EcosystemRegistryStore,
        *,
        policy: GovernancePolicy | None = None,
        aggregator: EcosystemDiscoveryAggregator | None = None,
    ):
        self.store = (
            store_or_folder
            if isinstance(store_or_folder, EcosystemRegistryStore)
            else EcosystemRegistryStore(store_or_folder)
        )
        self.policy = policy or GovernancePolicy()
        self.aggregator = aggregator or EcosystemDiscoveryAggregator()

    def inventory(
        self,
        *,
        include_ollama: bool = True,
        include_cli_versions: bool = False,
        hardware: dict[str, Any] | None = None,
    ) -> EnvironmentInventory:
        return detect_environment_inventory(
            include_ollama=include_ollama,
            include_cli_versions=include_cli_versions,
            hardware=hardware,
        )

    def discover(
        self,
        query: str = '',
        *,
        ecosystems: list[str] | tuple[str, ...] | set[str] | None = None,
        allow_network: bool | None = None,
        limit_per_ecosystem: int = 10,
        include_builtin: bool = True,
    ) -> list[CandidateArtifact]:
        net = self.policy.allow_network_discovery if allow_network is None else allow_network
        return self.aggregator.discover(
            query=query,
            ecosystems=ecosystems,
            allow_network=net,
            limit_per_ecosystem=limit_per_ecosystem,
            include_builtin=include_builtin,
        )

    def verify(
        self,
        candidate: CandidateArtifact,
        *,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
    ) -> CompatibilityReport:
        return verify_candidate_compatibility(
            candidate,
            env or self.inventory(include_ollama=False),
            policy or self.policy,
        )

    def qualify(
        self,
        candidate: CandidateArtifact,
        *,
        impl_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        benchmark_suite: list[BenchmarkCase] | None = None,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
        baseline_candidate: CandidateArtifact | None = None,
        baseline_impl_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> QualificationResult:
        return qualify_candidate(
            candidate,
            impl_fn=impl_fn,
            benchmark_suite=benchmark_suite,
            env=env or self.inventory(include_ollama=False),
            policy=policy or self.policy,
            baseline_candidate=baseline_candidate,
            baseline_impl_fn=baseline_impl_fn,
        )

    def benchmark_models(
        self,
        models: list[CandidateArtifact] | None = None,
        *,
        tasks: list[ModelBenchmarkTask] | None = None,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
        runner: Callable[[CandidateArtifact, ModelBenchmarkTask], Any] | None = None,
        record: bool = False,
    ) -> ModelBenchmarkReport:
        candidates = models
        if candidates is None:
            discovered = self.discover(ecosystems=('ollama', 'huggingface', 'openrouter'), include_builtin=False)
            candidates = [c for c in discovered if c.artifact_class == 'ai_model']
        report = benchmark_model_candidates(
            candidates,
            tasks=tasks,
            env=env or self.inventory(include_ollama=False),
            policy=policy or self.policy,
            runner=runner,
        )
        if record:
            self.store.record_model_benchmark(report)
        return report

    def bootstrap_default_capabilities(
        self,
        *,
        env: EnvironmentInventory | None = None,
        policy: GovernancePolicy | None = None,
    ) -> dict[str, Any]:
        """Qualify and record the built-in competing implementations if not yet registered."""
        inv = env or self.inventory(include_ollama=False)
        pol = policy or self.policy
        pairs = [
            ('lgpd.regex_checksum', None),
            ('lgpd.contextual_nlp', 'lgpd.regex_checksum'),
            ('rerank.bm25_lexical', None),
            ('rerank.tfidf_phrase', 'rerank.bm25_lexical'),
            ('tabular.stdlib_openpyxl', None),
            ('tabular.streaming_typed', 'tabular.stdlib_openpyxl'),
        ]
        promoted: list[str] = []
        skipped: list[str] = []
        for cid, base_id in pairs:
            if cid in self.store.snapshot().get('approved_candidates',{}) or cid in self.store._state.get('blocked_candidates',{}):
                skipped.append(cid)
                continue
            cand = get_builtin_candidate(cid)
            if cand is None:
                continue
            base_cand = get_builtin_candidate(base_id) if base_id else None
            qual = self.qualify(cand, env=inv, policy=pol, baseline_candidate=base_cand)
            if qual.qualified:
                self.store.approve_and_record(cand, qual, note=f'Bootstrap inicial: {cid}')
                promoted.append(cid)
        return {
            'promoted': promoted,
            'skipped': skipped,
            'active_revision': self.store.active_revision,
        }

    def status(self, *, include_ollama: bool = False) -> dict[str, Any]:
        """Return a UI-ready overview of hardware, environment, approved items, taxonomy & audit log."""
        inv = self.inventory(include_ollama=include_ollama)
        discovered = self.discover(allow_network=False)
        taxonomy_counts: dict[str, int] = {
            'executable_capability': 0,
            'ai_model': 0,
            'agent_instruction': 0,
            'dev_skill': 0,
        }
        for item in discovered:
            taxonomy_counts[item.artifact_class] = taxonomy_counts.get(item.artifact_class, 0) + 1

        return {
            'registry_path': str(self.store.path),
            'active_revision': self.store.active_revision,
            'hardware': inv.hardware,
            'environment': {
                'cpu_count': inv.cpu_count,
                'disk_free_gib': inv.disk_free_gib,
                'disk_total_gib': inv.disk_total_gib,
                'os_platform': inv.os_platform,
                'python_version': inv.python_version,
                'installed_packages_count': len(inv.installed_packages),
                'cli_runtimes': inv.cli_runtimes,
                'ollama_available': inv.ollama_available,
                'ollama_models': inv.ollama_models,
            },
            'approved_capabilities': self.store.list_approved(artifact_class='executable_capability'),
            'approved_models': self.store.list_approved_models(),
            'taxonomy_summary': {
                'counts': taxonomy_counts,
                'executable_classes': sorted(list(('executable_capability', 'ai_model'))),
                'blocked_non_executable_classes': sorted(list(('agent_instruction', 'dev_skill'))),
                'non_executable_examples': [
                    c.to_dict() for c in discovered if not c.can_execute_in_product
                ],
            },
            'revisions': self.store.list_revisions(),
            'audit_log': self.store.audit_log()[-50:],
        }
