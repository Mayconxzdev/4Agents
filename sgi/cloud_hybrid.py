"""Adaptive Free Cloud Hybrid Ecosystem for Portal SGI.

Provides dynamic remote provider/model discovery, billing tier classification
(recurring free quota vs temporary credits vs paid), strict zero-cost enforcement,
RPM/TPM/RPD/TPD quota tracking, circuit breakers, contextual selection by task and
modality, bounded result caching, context compression, Windows credential helpers,
guided free-tier onboarding, and comparative multi-agent benchmarking.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
import time
from typing import Any, Callable, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .provider_settings import OCR_FREE_VAULT_NAME, get_secret, load as load_providers, store_secret
from .cloud_price_policy import advertised_chat_is_free, explicit_zero
from .cloud_gate import OPENROUTER, OCR_SPACE, OCR_LIMITS, OPENROUTER_LIMITS, CloudMeter, chat_eligible, official_origin, openrouter_free_sku

BillingTier = Literal['franquia_recorrente', 'creditos_temporarios', 'pago']
Modality = Literal['text', 'vision', 'ocr', 'embeddings', 'rerank', 'audio_stt', 'audio_tts', 'image']
CircuitState = Literal['closed', 'open', 'half_open']

DEFAULT_MAX_COST_USD = 0.0
_CACHE_TTL_SECONDS = 6 * 3600
_CACHE_MAX_ENTRIES = 250
_CATALOG_TTL_SECONDS = 12 * 3600
_LOCK = RLock()
_REFRESH_LOCK = RLock()

OPENROUTER_MODELS_URL = 'https://openrouter.ai/api/v1/models'

ENV_VAR_BY_PROVIDER: dict[str, tuple[str, ...]] = {
    'gemini': ('GEMINI_API_KEY', 'GOOGLE_API_KEY'),
    'groq': ('GROQ_API_KEY',),
    'openrouter': ('OPENROUTER_API_KEY',),
    'cloudflare': ('CLOUDFLARE_API_TOKEN', 'CF_API_TOKEN'),
    'huggingface': ('HF_TOKEN', 'HUGGINGFACEHUB_API_TOKEN', 'HUGGINGFACE_API_KEY'),
    'nvidia': ('NVIDIA_API_KEY', 'NGC_API_KEY'),
    'sambanova': ('SAMBANOVA_API_KEY',),
    'cohere': ('COHERE_API_KEY', 'CO_API_KEY'),
    'cerebras': ('CEREBRAS_API_KEY',),
    'mistral': ('MISTRAL_API_KEY',),
    'chutes': ('CHUTES_API_KEY',),
    'ocr_space': ('OCR_SPACE_API_KEY',),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.stem + '-', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _read_json_safe(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return default


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively (~3.5 chars/token for Portuguese text)."""
    clean = (text or '').strip()
    if not clean:
        return 0
    return max(1, int(len(clean) / 3.5) + 8)


# ---------------------------------------------------------------------------
# Contracts: Dynamic Providers, Models, Limits & Privacy Metadata
# ---------------------------------------------------------------------------

class CloudRateLimits(BaseModel):
    model_config = ConfigDict(extra='ignore')

    rpm: int | None = Field(default=None, ge=1)
    tpm: int | None = Field(default=None, ge=1)
    rpd: int | None = Field(default=None, ge=1)
    tpd: int | None = Field(default=None, ge=1)
    monthly_requests: int | None = Field(default=None, ge=1)
    neurons_per_day: int | None = Field(default=None, ge=1)
    notes: str = ''


class PrivacyPolicyMeta(BaseModel):
    model_config = ConfigDict(extra='ignore')

    zero_data_retention: bool = False
    trains_on_free: bool | None = None
    commercial_ok: bool | None = None
    card_required: bool | None = None
    data_residency: str = 'global'
    policy_summary: str = ''


class CloudModelRecord(BaseModel):
    model_config = ConfigDict(extra='ignore')

    id: str
    name: str = ''
    provider_id: str
    modalities: list[Modality] = Field(default_factory=lambda: ['text'])
    context_length: int = Field(default=32768, ge=0)
    supports_json: bool = True
    supports_tools: bool = False
    supported_parameters: list[str] = Field(default_factory=list)
    pt_br_score: float = Field(default=0.0, ge=0.0, le=1.0)
    quality_tier: Literal['fast', 'balanced', 'reasoning', 'specialized'] = 'balanced'
    cost_in_per_1m: float | None = Field(default=None, ge=0.0)
    cost_out_per_1m: float | None = Field(default=None, ge=0.0)
    recommended_tasks: list[str] = Field(default_factory=list)
    explicit_free_image: bool = False
    vision_zdr_tags: list[str] = Field(default_factory=list)


class CloudProviderRecord(BaseModel):
    model_config = ConfigDict(extra='ignore')

    id: str
    name: str
    base_url: str
    api_style: Literal['compatible', 'openai-responses', 'anthropic', 'ollama', 'custom_rest'] = 'compatible'
    billing_tier: BillingTier = 'franquia_recorrente'
    modalities: list[Modality] = Field(default_factory=lambda: ['text'])
    rate_limits: CloudRateLimits = Field(default_factory=CloudRateLimits)
    privacy: PrivacyPolicyMeta = Field(default_factory=PrivacyPolicyMeta)
    signup_url: str = ''
    docs_url: str = ''
    trial_expires_at: str | None = None
    credits_remaining_usd: float | None = None
    default_model: str = ''
    models: list[CloudModelRecord] = Field(default_factory=list)
    source_feed: str = 'seed_2026'
    updated_at: str = Field(default_factory=lambda: _utc_now().isoformat(timespec='seconds'))


class CloudCatalogSnapshot(BaseModel):
    model_config = ConfigDict(extra='ignore')

    version: str = '3.0.0'
    updated_at: str
    sources_checked: list[str] = Field(default_factory=list)
    providers: list[CloudProviderRecord] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Baseline Seed Catalog (Overridden & Enriched by Live Discovery Feeds)
# ---------------------------------------------------------------------------

def _seed_providers() -> list[CloudProviderRecord]:
    return [
        CloudProviderRecord(
            id='gemini',
            name='Google Gemini (AI Studio)',
            base_url='https://generativelanguage.googleapis.com/v1beta/openai',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'vision', 'embeddings', 'audio_stt', 'audio_tts'],
            rate_limits=CloudRateLimits(rpm=15, tpm=250000, rpd=1000, notes='Free tier sem cartão; variação por modelo no AI Studio'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=True,
                commercial_ok=True,
                card_required=False,
                data_residency='us-global',
                policy_summary='Tier gratuito permite uso fora de EEA/CH/UK, mas pode revisar/treinar prompts gratuitos; usar apenas para fontes públicas.',
            ),
            signup_url='https://aistudio.google.com/apikey',
            docs_url='https://ai.google.dev/gemini-api/docs/rate-limits',
        ),
        CloudProviderRecord(
            id='groq',
            name='Groq Cloud (LPU)',
            base_url='https://api.groq.com/openai/v1',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'vision', 'audio_stt'],
            rate_limits=CloudRateLimits(rpm=30, tpm=8000, rpd=1000, tpd=200000, notes='Limites gratuitos variam por modelo; sem cartão'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=None,
                commercial_ok=True,
                card_required=False,
                policy_summary='Franquia recorrente gratuita de baixíssima latência; usar somente com documentos públicos.',
            ),
            signup_url='https://console.groq.com/keys',
            docs_url='https://console.groq.com/docs/rate-limits',
        ),
        CloudProviderRecord(
            id='openrouter',
            name='OpenRouter (:free pool)',
            base_url='https://openrouter.ai/api/v1',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'vision'],
            rate_limits=CloudRateLimits(rpm=20, rpd=50, notes='50 req/dia padrão (:free); 1000 req/dia em contas com histórico de créditos'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=True,
                trains_on_free=False,
                commercial_ok=True,
                card_required=False,
                policy_summary='Roteador unificado com política ZDR opcional (provider.zdr) e modelos :free sem cobrança.',
            ),
            signup_url='https://openrouter.ai/keys',
            docs_url='https://openrouter.ai/docs/api_reference/limits',
            default_model='openrouter/free',
            models=[
                CloudModelRecord(id='openrouter/free', name='OpenRouter Auto Free Router', provider_id='openrouter', modalities=['text', 'vision'], context_length=200000, supports_tools=True, pt_br_score=0.0, quality_tier='balanced', recommended_tasks=['planning', 'drafting', 'long_generation', 'vision']),
            ],
        ),
        CloudProviderRecord(
            id='cloudflare',
            name='Cloudflare Workers AI',
            base_url='https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'embeddings', 'audio_stt', 'image'],
            rate_limits=CloudRateLimits(rpm=300, neurons_per_day=10000, notes='10.000 Neurons/dia gratuitos sem cartão'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=False,
                commercial_ok=True,
                card_required=False,
                policy_summary='Execução serverless na borda; franquia diária renovada às 00:00 UTC.',
            ),
            signup_url='https://dash.cloudflare.com/profile/api-tokens',
            docs_url='https://developers.cloudflare.com/workers-ai/platform/limits/',
        ),
        CloudProviderRecord(
            id='huggingface',
            name='Hugging Face Inference Providers',
            base_url='https://router.huggingface.co/v1',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'vision', 'embeddings', 'rerank', 'ocr'],
            rate_limits=CloudRateLimits(rpm=30, notes='Franquia mensal gratuita recorrente para contas gratuitas; respeitar limite 402/429'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=False,
                commercial_ok=True,
                card_required=False,
                policy_summary='Roteador serverless OpenAI-compatible para modelos abertos no Hugging Face Hub.',
            ),
            signup_url='https://huggingface.co/settings/tokens',
            docs_url='https://huggingface.co/docs/inference-providers/index',
        ),
        CloudProviderRecord(
            id='nvidia',
            name='NVIDIA NIM (build.nvidia.com)',
            base_url='https://integrate.api.nvidia.com/v1',
            api_style='compatible',
            billing_tier='creditos_temporarios',
            modalities=['text', 'vision', 'ocr', 'embeddings', 'rerank'],
            rate_limits=CloudRateLimits(rpm=40, notes='Créditos/sandbox gratuitos de avaliação; proibido uso com dados confidenciais'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=True,
                commercial_ok=False,
                card_required=False,
                policy_summary='Uso restrito a prototipagem e avaliação (sem dados pessoais ou confidenciais).',
            ),
            signup_url='https://build.nvidia.com/',
            docs_url='https://docs.api.nvidia.com/nim/',
        ),
        CloudProviderRecord(
            id='sambanova',
            name='SambaNova Cloud',
            base_url='https://api.sambanova.ai/v1',
            api_style='compatible',
            billing_tier='franquia_recorrente',
            modalities=['text', 'vision'],
            rate_limits=CloudRateLimits(rpm=20, rpd=20, tpd=200000, notes='Free Tier sem cartão: 20 RPM, 20 RPD, 200k TPD (modelos Preview para avaliação)'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=None,
                commercial_ok=False,
                card_required=False,
                policy_summary='Free Tier de avaliação (sem SLA de produção).',
            ),
            signup_url='https://cloud.sambanova.ai/apis',
            docs_url='https://docs.sambanova.ai/docs/en/models/rate-limits',
        ),
        CloudProviderRecord(
            id='cohere',
            name='Cohere (Trial Free)',
            base_url='https://api.cohere.ai/compatibility/v1',
            api_style='compatible',
            billing_tier='creditos_temporarios',
            modalities=['text', 'embeddings', 'rerank'],
            rate_limits=CloudRateLimits(rpm=20, monthly_requests=1000, notes='Trial key: 20 RPM e 1.000 chamadas/mês (não comercial)'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=True,
                commercial_ok=False,
                card_required=False,
                policy_summary='Chave trial gratuita não comercial (1.000 chamadas/mês).',
            ),
            signup_url='https://dashboard.cohere.com/api-keys',
            docs_url='https://docs.cohere.com/docs/rate-limits',
        ),
        CloudProviderRecord(
            id='cerebras',
            name='Cerebras Inference',
            base_url='https://api.cerebras.ai/v1',
            api_style='compatible',
            billing_tier='creditos_temporarios',
            modalities=['text'],
            rate_limits=CloudRateLimits(rpm=30, tpm=60000, rpd=14400, notes='Classificado como crédito trial/cartão desde final de 2026; exige teto custo 0'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=None,
                commercial_ok=False,
                card_required=True,
                policy_summary='Créditos temporários; verificar expiração e nunca liberar sem créditos confirmados.',
            ),
            signup_url='https://cloud.cerebras.ai/',
            docs_url='https://inference-docs.cerebras.ai/',
        ),
        CloudProviderRecord(
            id='mistral',
            name='Mistral AI (La Plateforme)',
            base_url='https://api.mistral.ai/v1',
            api_style='compatible',
            billing_tier='pago',
            modalities=['text', 'ocr', 'embeddings', 'audio_stt'],
            rate_limits=CloudRateLimits(rpm=30, notes='Modo Free API retorna 402 sem plano/créditos pré-pagos; excelente OCR quando houver créditos gratuitos'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=False,
                trains_on_free=True,
                commercial_ok=True,
                card_required=True,
                policy_summary='API comercial exige pay-as-you-go (ZDR opcional); bloqueado quando max_cost=0 e sem créditos gratuitos.',
            ),
            signup_url='https://console.mistral.ai/api-keys/',
            docs_url='https://docs.mistral.ai/admin/billing-usage/usage-limits/',
        ),
        CloudProviderRecord(
            id='chutes',
            name='Chutes AI (Serverless)',
            base_url='https://llm.chutes.ai/v1',
            api_style='compatible',
            billing_tier='pago',
            modalities=['text', 'vision', 'image', 'audio_tts'],
            rate_limits=CloudRateLimits(rpm=30, notes='Modelos abertos serverless com suporte opcional a TEE (computação confidencial); custo zero apenas se saldo promocional gratuito estiver configurado'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=True,
                trains_on_free=False,
                commercial_ok=True,
                card_required=False,
                policy_summary='Suporta nós TEE (Trusted Execution Environment); pago por uso salvo crédito promocional gratuito.',
            ),
            signup_url='https://chutes.ai/',
            docs_url='https://chutes.ai/docs',
        ),
        CloudProviderRecord(
            id='ocr_space',
            name='OCR.space (Free OCR REST)',
            base_url=OCR_SPACE,
            api_style='custom_rest',
            billing_tier='franquia_recorrente',
            modalities=['ocr'],
            rate_limits=CloudRateLimits(rpd=500, notes='500 requisições/dia gratuitas por IP; aceita PDF e imagens (somente documentos públicos)'),
            privacy=PrivacyPolicyMeta(
                zero_data_retention=True,
                trains_on_free=False,
                commercial_ok=True,
                card_required=False,
                policy_summary='API gratuita recorrente para OCR em documentos públicos.',
            ),
            signup_url='https://ocr.space/ocrapi/freekey',
            docs_url='https://ocr.space/OCRAPI',
            default_model='ocr-space-free',
            models=[
                CloudModelRecord(id='ocr-space-free', name='OCR.space Free (português)', provider_id='ocr_space', modalities=['ocr'], context_length=0, supports_json=False, pt_br_score=0.0, quality_tier='specialized', recommended_tasks=['ocr']),
            ],
        ),
    ]


def _catalog_file(folder: Path | str | None) -> Path | None:
    if folder is None:
        return None
    return Path(folder) / 'cloud_catalog.json'


def load_cloud_catalog(folder: Path | str | None = None) -> CloudCatalogSnapshot:
    """Load persisted dynamic cloud catalog or initialize from the verified seed."""
    cpath = _catalog_file(folder)
    if cpath and cpath.is_file():
        raw = _read_json_safe(cpath, None)
        if isinstance(raw, dict):
            try:
                return CloudCatalogSnapshot.model_validate(raw)
            except Exception:
                pass
    return CloudCatalogSnapshot(
        updated_at=_utc_now().isoformat(timespec='seconds'),
        sources_checked=['seed_2026'],
        providers=_seed_providers(),
    )


def _openrouter_models(rows):
    models = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        model = row.get('id')
        pricing = row.get('pricing')
        if not openrouter_free_sku(model) or not advertised_chat_is_free(pricing):
            continue
        try:
            context_length = max(0, int(row.get('context_length') or 0))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        architecture = row.get('architecture')
        architecture = architecture if isinstance(architecture, dict) else {}
        inputs = architecture.get('input_modalities') or ['text']
        outputs = architecture.get('output_modalities') or ['text']
        if 'text' not in outputs or 'text' not in inputs:
            continue
        modalities = ['text']
        if 'image' in inputs:
            modalities.append('vision')
        parameters = row.get('supported_parameters')
        parameters = [item for item in parameters if isinstance(item, str)] if isinstance(parameters, list) else []
        models.append(CloudModelRecord(
            id=model, name=str(row.get('name') or model)[:120], provider_id='openrouter',
            modalities=modalities, context_length=context_length, pt_br_score=0.0,
            supports_tools='tools' in parameters, supported_parameters=parameters,
            cost_in_per_1m=0, cost_out_per_1m=0,
            explicit_free_image=explicit_zero(pricing.get('image')),
        ))
    return models[:100]


def _benchmark_quality(folder, task_kind):
    if folder is None:
        return {}
    report = _read_json_safe(Path(folder) / 'cloud_benchmark_summary.json', {})
    if not isinstance(report, dict) or report.get('transport') != 'live':
        return {}
    try:
        age = (_utc_now() - datetime.fromisoformat(report['executed_at'])).total_seconds()
        if not 0 <= age <= 7 * 86400:
            return {}
        return {(entry['provider'], entry['model']): float(case['quality_score'])
                for entry in report['entries'] if not entry['local']
                for case in entry['cases'] if case['task_kind'] == task_kind and not case['error']}
    except (KeyError, TypeError, ValueError):
        return {}


def catalog_origin(base_url):
    from .adaptive_ai import KNOWN_CLOUD_PROVIDERS
    endpoints = {**KNOWN_CLOUD_PROVIDERS, **{p.base_url: p.id for p in _seed_providers()}}
    return next((pid for endpoint, pid in endpoints.items() if '{' not in endpoint
                 and pid != 'ocr_space' and official_origin(base_url, endpoint)), None)


def refresh_cloud_catalog(
    folder: Path | str | None = None, *, allow_network: bool = True,
    probe_configured: bool = True, timeout: float = 8.0,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
) -> CloudCatalogSnapshot:
    """Refresh official model listings without delegating billing or egress policy."""
    last = load_cloud_catalog(folder)
    if not allow_network:
        return last
    from .adaptive_ai import list_cloud_models

    by_id = {p.id: p for p in _seed_providers()}
    sources = ['official_reference']
    prior_router = next((p for p in last.providers if p.id == 'openrouter'
                         and p.source_feed == 'openrouter_official'), None)
    if prior_router is not None:
        by_id['openrouter'] = by_id['openrouter'].model_copy(update={
            'models': prior_router.models, 'source_feed': prior_router.source_feed,
            'updated_at': prior_router.updated_at,
        })
        sources.append('openrouter_official_cached')
    try:
        with client_factory(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            response = client.get(OPENROUTER_MODELS_URL)
            response.raise_for_status()
            models = _openrouter_models(response.json(parse_float=Decimal)['data'])
            candidates = {m.id: m for m in models if 'vision' in m.modalities and m.explicit_free_image and m.id != 'openrouter/free'}
            if candidates:
                try:
                    zdr_response = client.get(OPENROUTER + '/endpoints/zdr')
                    zdr_response.raise_for_status()
                    for row in zdr_response.json(parse_float=Decimal)['data']:
                        if not isinstance(row, dict):
                            continue
                        model = candidates.get(row.get('model_id'))
                        tag = row.get('tag')
                        prices = row.get('pricing')
                        if (model and isinstance(tag, str) and re.fullmatch(r'[a-zA-Z0-9_.:/-]{1,100}', tag)
                                and row.get('safety_retention') is False and advertised_chat_is_free(prices)
                                and explicit_zero(prices.get('image'))):
                            if tag not in model.vision_zdr_tags:
                                model.vision_zdr_tags.append(tag)
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                    for model in candidates.values():
                        model.vision_zdr_tags.clear()
        by_id['openrouter'] = by_id['openrouter'].model_copy(update={
            'models': models, 'source_feed': 'openrouter_official',
            'updated_at': _utc_now().isoformat(timespec='seconds'),
        })
        sources = ['official_reference', 'openrouter_official']
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass

    if probe_configured and folder is not None:
        for entry in load_providers(folder):
            if entry.get('local'):
                continue
            base = entry.get('base_url', '')
            pid = catalog_origin(base)
            if pid not in by_id or pid == 'openrouter':
                continue
            key = _resolve_provider_secret(folder, entry)
            if not key:
                continue
            try:
                listing = list_cloud_models(base, key, client_factory=client_factory)
            except (ValueError, httpx.HTTPError):
                continue
            if listing:
                by_id[pid] = by_id[pid].model_copy(update={
                    'models': [CloudModelRecord(id=row['id'], name=row['label'], provider_id=pid,
                                                cost_in_per_1m=None, cost_out_per_1m=None)
                               for row in listing[:100]],
                    'source_feed': 'provider_models_live',
                })
                sources.append(pid + '_models')
    snapshot = CloudCatalogSnapshot(updated_at=_utc_now().isoformat(timespec='seconds'),
                                    sources_checked=list(dict.fromkeys(sources)),
                                    providers=list(by_id.values()))
    path = _catalog_file(folder)
    if path is not None:
        with _LOCK:
            _atomic_write_json(path, snapshot.model_dump(mode='json'))
    return snapshot


def vision_route_tags(folder, model):
    """Only explicit zero-price vision and retention-safe endpoint evidence, with TTL."""
    if folder is None or model == 'openrouter/free':
        return []
    rec = next((p for p in load_cloud_catalog(folder).providers if p.id == 'openrouter'
                and p.source_feed == 'openrouter_official'), None)
    if rec is None:
        return []
    try:
        age = (_utc_now() - datetime.fromisoformat(rec.updated_at)).total_seconds()
        if not 0 <= age <= _CATALOG_TTL_SECONDS:
            return []
    except (ValueError, TypeError):
        return []
    return next((list(m.vision_zdr_tags) for m in rec.models if m.id == model and 'vision' in m.modalities
                 and m.explicit_free_image and m.cost_in_per_1m == m.cost_out_per_1m == 0), [])


def vision_route_qualified(folder, model):
    return bool(vision_route_tags(folder, model))


def expand_free_routes(providers, folder, task_kind='drafting', *, modality='text'):
    """Expand the authorized gateway into current compatible SKUs and a free-router fallback."""
    snapshot = load_cloud_catalog(folder)
    rec = next((p for p in snapshot.providers if p.id == 'openrouter'
                and p.source_feed == 'openrouter_official'), None)
    result = []
    quality = _benchmark_quality(folder, task_kind)
    for provider in providers:
        result.append(provider)
        if not (rec and chat_eligible(provider) and provider['model'] == 'openrouter/free'):
            continue
        models = sorted((model for model in rec.models if model.id != 'openrouter/free'
                         and openrouter_free_sku(model.id) and model.cost_in_per_1m == model.cost_out_per_1m == 0
                         and (modality != 'vision' or vision_route_qualified(folder, model.id))),
                        key=lambda model: (
                            -quality.get((provider['name'], model.id), 0.0),
                            'response_format' not in model.supported_parameters,
                            'reasoning' in model.supported_parameters and task_kind == 'planning',
                            -model.context_length, model.id,
                        ))
        result.extend({**provider, 'model': model.id, 'automatic_model': True} for model in models[:2])
    return result


def refresh_free_routes(providers, folder):
    """Opportunistic bounded refresh for an explicitly authorized cloud job."""
    if not any(p.get('model') == 'openrouter/free' and chat_eligible(p)
               and get_secret(folder, p['key_env'], False) for p in providers):
        return
    if not _REFRESH_LOCK.acquire(blocking=False):
        return
    try:
        cached = load_cloud_catalog(folder)
        if cached.updated_at and cached.sources_checked != ['seed_2026']:
            updated = datetime.fromisoformat(cached.updated_at)
            if (_utc_now() - updated).total_seconds() < _CATALOG_TTL_SECONDS:
                return
        refresh_cloud_catalog(folder, probe_configured=False, timeout=4.0)
    except (ValueError, OSError):
        pass
    finally:
        _REFRESH_LOCK.release()


def infer_provider_id(base_url: str, name: str | None = None) -> str:
    host = (urlparse(base_url or '').hostname or '').lower()
    host_map = {
        'generativelanguage.googleapis.com': 'gemini',
        'api.groq.com': 'groq',
        'openrouter.ai': 'openrouter',
        'api.cloudflare.com': 'cloudflare',
        'router.huggingface.co': 'huggingface',
        'integrate.api.nvidia.com': 'nvidia',
        'api.sambanova.ai': 'sambanova',
        'api.cohere.ai': 'cohere',
        'api.cerebras.ai': 'cerebras',
        'api.mistral.ai': 'mistral',
        'llm.chutes.ai': 'chutes',
        'api.ocr.space': 'ocr_space',
        'api.openai.com': 'openai',
        'api.anthropic.com': 'anthropic',
        'api.deepseek.com': 'deepseek',
        'api.together.xyz': 'together',
        'api.x.ai': 'xai',
    }
    if host in host_map:
        return host_map[host]
    return host or 'custom'


def _resolve_provider_secret(folder: Path | str | None, provider: dict[str, Any]) -> str:
    if not provider.get('local') and not catalog_origin(provider.get('base_url', '')):
        return ''
    key_ref = str(provider.get('key_env') or '')
    return get_secret(folder, key_ref, bool(provider.get('local'))) if key_ref else ''


# ---------------------------------------------------------------------------
# Circuit Breaker & Observed Performance Telemetry
# ---------------------------------------------------------------------------

class CircuitBreakerManager:
    """Per-endpoint circuit breaker with cooldown recovery and EWMA latency."""

    def __init__(self, folder: Path | str | None = None, *, failure_threshold: int = 2, cooldown_seconds: float = 45.0):
        self.path = (Path(folder) / 'cloud_circuit_state.json') if folder else None
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = float(cooldown_seconds)
        self._entries: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path is None:
            return {}
        raw = _read_json_safe(self.path, {})
        return raw if isinstance(raw, dict) else {}

    def _save(self) -> None:
        if self.path is None:
            return
        _atomic_write_json(self.path, self._entries)

    def _key(self, provider_name: str, model: str) -> str:
        return f'{provider_name}::{model}'

    def allow_request(self, provider_name: str, model: str) -> tuple[bool, CircuitState]:
        k = self._key(provider_name, model)
        with _LOCK:
            item = self._entries.get(k)
            if not item:
                return True, 'closed'
            state = item.get('state', 'closed')
            if state == 'open':
                opened_until = float(item.get('opened_until') or 0.0)
                if time.time() >= opened_until:
                    item['state'] = 'half_open'
                    self._save()
                    return True, 'half_open'
                return False, 'open'
            return True, state

    def record_success(self, provider_name: str, model: str, latency_ms: float) -> None:
        k = self._key(provider_name, model)
        with _LOCK:
            item = self._entries.setdefault(k, {})
            prev_lat = float(item.get('ewma_latency_ms') or latency_ms or 0.0)
            ewma = latency_ms if prev_lat <= 0 else (0.7 * prev_lat + 0.3 * latency_ms)
            item.update({
                'state': 'closed',
                'consecutive_failures': 0,
                'opened_until': 0.0,
                'ewma_latency_ms': round(ewma, 1),
                'success_count': int(item.get('success_count') or 0) + 1,
                'last_ok_at': _utc_now().isoformat(timespec='seconds'),
            })
            self._save()

    def record_failure(self, provider_name: str, model: str, *, cooldown_override: float | None = None, error: str = '') -> CircuitState:
        k = self._key(provider_name, model)
        with _LOCK:
            item = self._entries.setdefault(k, {})
            fails = int(item.get('consecutive_failures') or 0) + 1
            item['consecutive_failures'] = fails
            item['failure_count'] = int(item.get('failure_count') or 0) + 1
            item['last_error'] = error[:180]
            if fails >= self.failure_threshold or (cooldown_override is not None and cooldown_override > 0):
                cd = float(cooldown_override if cooldown_override is not None else self.cooldown_seconds)
                item['state'] = 'open'
                item['opened_until'] = time.time() + cd
            else:
                item['state'] = 'closed'
            self._save()
            return item['state']

    def ewma_latency_ms(self, provider_name: str, model: str) -> float:
        with _LOCK:
            item = self._entries.get(self._key(provider_name, model)) or {}
            return float(item.get('ewma_latency_ms') or 0.0)


# ---------------------------------------------------------------------------
# Bounded Privacy-Safe Result Cache + Context Compression
# ---------------------------------------------------------------------------

class CloudResultCache:
    """Bounded TTL cache keyed strictly by company, schema, prompt and exact source hashes."""

    def __init__(self, folder: Path | str | None = None, *, ttl_seconds: int = _CACHE_TTL_SECONDS, max_entries: int = _CACHE_MAX_ENTRIES):
        self.path = (Path(folder) / 'cloud_result_cache.json') if folder else None
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries

    @staticmethod
    def build_key(
        *,
        company_id: int | str,
        scope_id: int | str | None,
        schema_name: str,
        prompt: str,
        sources: list[dict[str, Any]],
        privacy_mode: str,
        task_kind: str,
    ) -> str:
        raw = json.dumps({
            'v': 2, 'company': company_id, 'scope': scope_id, 'schema': schema_name,
            'prompt': prompt, 'sources': sources, 'privacy': privacy_mode, 'task': task_kind,
        }, ensure_ascii=False, sort_keys=True)
        return sha256(raw.encode('utf-8')).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        if self.path is None or not key:
            return None
        with _LOCK:
            store = _read_json_safe(self.path, {})
            if not isinstance(store, dict):
                return None
            entry = store.get(key)
            if not isinstance(entry, dict):
                return None
            if (time.time() - float(entry.get('stored_at') or 0)) > self.ttl_seconds:
                store.pop(key, None)
                _atomic_write_json(self.path, store)
                return None
            return dict(entry.get('value') or {})

    def put(self, key: str, value: dict[str, Any]) -> None:
        if self.path is None or not key:
            return
        with _LOCK:
            store = _read_json_safe(self.path, {})
            if not isinstance(store, dict):
                store = {}
            now = time.time()
            # Prune expired
            store = {
                k: v for k, v in store.items()
                if isinstance(v, dict) and (now - float(v.get('stored_at') or 0)) <= self.ttl_seconds
            }
            store[key] = {'stored_at': now, 'value': value}
            if len(store) > self.max_entries:
                ordered = sorted(store.items(), key=lambda kv: float(kv[1].get('stored_at') or 0))
                store = dict(ordered[-self.max_entries:])
            _atomic_write_json(self.path, store)


def reduce_context_for_budget(
    prompt: str,
    sources: list[dict[str, Any]],
    *,
    max_chars_total: int = 18000,
    max_per_source: int = 1600,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compress and prioritize relevant source passages to respect free-tier TPM limits."""
    if not sources:
        return [], {'original_chars': 0, 'reduced_chars': 0, 'sources_kept': 0, 'sources_total': 0}

    q_tokens = {tok for tok in re.findall(r'[a-zA-ZÀ-ÿ0-9]{4,}', (prompt or '').casefold())}
    orig_chars = sum(len(str(s.get('text') or '')) for s in sources)
    scored: list[tuple[int, int, dict[str, Any]]] = []
    seen_snippets: set[str] = set()

    for idx, src in enumerate(sources):
        text = str(src.get('text') or '')
        # Deduplicate repeated boilerplate lines
        dedup_lines: list[str] = []
        for ln in text.splitlines():
            clean = ' '.join(ln.split())
            if not clean:
                continue
            sig = clean.casefold()
            if sig not in seen_snippets:
                seen_snippets.add(sig)
                dedup_lines.append(clean)
        compact_text = '\n'.join(dedup_lines)[:max_per_source] or text[:max_per_source]
        low = compact_text.casefold()
        hits = sum(1 for t in q_tokens if t in low)
        scored.append((-hits, idx, {**src, 'text': compact_text}))

    scored.sort(key=lambda item: (item[0], item[1]))
    kept: list[dict[str, Any]] = []
    used = 0
    for _, _, item in scored:
        sz = len(item['text'])
        if kept and used + sz > max_chars_total:
            continue
        kept.append(item)
        used += sz
    # Restore deterministic source ID order
    kept.sort(key=lambda s: int(s.get('id') or 0))
    return kept, {
        'original_chars': orig_chars,
        'reduced_chars': sum(len(s['text']) for s in kept),
        'sources_kept': len(kept),
        'sources_total': len(sources),
    }


def batch_execute_tasks(items: list[Any], fn: Callable[[Any], Any], *, batch_size: int = 5) -> list[Any]:
    """Process items in bounded chunks to avoid bursting free-tier RPM/TPM windows."""
    results: list[Any] = []
    step = max(1, int(batch_size))
    for i in range(0, len(items), step):
        for item in items[i:i + step]:
            results.append(fn(item))
    return results


# ---------------------------------------------------------------------------
# Contextual Cloud-Hybrid Scoring & Selection
# ---------------------------------------------------------------------------

def select_hybrid_providers(
    providers: list[dict[str, Any]],
    profile: Any,
    *,
    company: Any = None,
    sources: list[dict[str, Any]] | None = None,
    options: dict[str, Any] | None = None,
    folder: Path | str | None = None,
    modality: Modality = 'text',
    estimated_tokens: int = 1200,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Rank local + authorized free cloud providers by privacy, zero-cost, quota, circuit breaker, task & speed."""
    opts = options or {}
    srcs = list(sources or ())
    require_zdr = bool(opts.get('require_zdr', False))
    require_commercial = bool(opts.get('require_commercial_ok', False))
    external_allowed = bool(
        not getattr(profile, 'local_only', False)
        and not opts.get('local_only')
        and getattr(company, 'external_ai_allowed', False)
        and opts.get('allow_external')
        and all(s.get('confidentiality') == 'público' for s in srcs)
    )

    catalog = load_cloud_catalog(folder)
    cat_by_id = {p.id: p for p in catalog.providers}
    breakers = CircuitBreakerManager(folder)
    task_kind = str(getattr(profile, 'kind', None) or opts.get('task_kind') or 'drafting')
    benchmark = _benchmark_quality(folder, task_kind)

    scored_rows: list[tuple[tuple[Any, ...], dict[str, Any], dict[str, Any]]] = []
    for p in providers:
        is_local = bool(p.get('local'))
        pname = str(p.get('name') or '')
        model = str(p.get('model') or '')

        if is_local:
            tier = 0 if p.get('preferred') else 1
            rank_score = float(p.get('rank_score') or 0.0)
            size = int(p.get('size') or 0)
            key = (
                tier,
                0,
                -rank_score,
                float(size) if task_kind == 'planning' else -float(size),
                pname,
            )
            scored_rows.append((key, p, {
                'provider': pname,
                'model': model,
                'local': True,
                'eligible': True,
                'billing_tier': 'local_offline',
                'circuit_state': 'closed',
                'reason': 'provedor local privado',
            }))
            continue

        if not external_allowed:
            scored_rows.append(((99, 0, 0.0, 0.0, pname), p, {
                'provider': pname,
                'model': model,
                'local': False,
                'eligible': False,
                'reason': 'bloqueado por privacidade ou autorização externa ausente',
            }))
            continue

        if not chat_eligible(p, modality, folder=folder):
            scored_rows.append(((99, 0, 0.0, 0.0, pname), p, {
                'provider': pname, 'model': model, 'local': False, 'eligible': False,
                'reason': 'rota sem garantia oficial de custo zero para esta capacidade',
            }))
            continue

        cat_rec = cat_by_id['openrouter']
        m_rec = next((m for m in cat_rec.models if m.id == model), None)
        if ((require_commercial and cat_rec.privacy.commercial_ok is not True)
                or (require_zdr and not cat_rec.privacy.zero_data_retention)
                or (m_rec and m_rec.context_length and estimated_tokens + getattr(profile, 'max_tokens', 0) > m_rec.context_length)):
            scored_rows.append(((98, 0, 0.0, 0.0, pname), p, {
                'provider': pname, 'model': model, 'local': False, 'eligible': False,
                'reason': 'contexto ou política de dados incompatível',
            }))
            continue
        avail_mods = set(m_rec.modalities if m_rec else cat_rec.modalities)

        # Circuit breaker gate
        cb_ok, cb_state = breakers.allow_request(pname, model)
        if not cb_ok:
            scored_rows.append(((94, 0, 0.0, 0.0, pname), p, {
                'provider': pname,
                'model': model,
                'local': False,
                'eligible': False,
                'circuit_state': cb_state,
                'reason': 'circuit breaker aberto após falhas recentes',
            }))
            continue

        # Contextual scoring: recurring free > temporary credits, ZDR/commercial > unknown, task match, EWMA speed
        tier_rank = -1 if opts.get('prefer_cloud') else 2
        task_bonus = -2.0 if model == 'openrouter/free' else 0.0
        if m_rec:
            if task_kind in m_rec.recommended_tasks:
                task_bonus += 15.0
            if task_kind == 'planning' and m_rec.quality_tier == 'fast':
                task_bonus += 10.0
            elif task_kind in ('drafting', 'long_generation') and m_rec.quality_tier in ('balanced', 'reasoning'):
                task_bonus += 10.0
            if m_rec.context_length and task_kind == 'long_generation':
                task_bonus += min(5.0, m_rec.context_length / 32000)
        if modality in avail_mods:
            task_bonus += 12.0
        if cat_rec.privacy.zero_data_retention:
            task_bonus += 5.0
        if cat_rec.privacy.commercial_ok is True:
            task_bonus += 4.0
        measured = benchmark.get((pname, model))
        if measured is not None:
            task_bonus += (max(0.0, min(100.0, measured)) - 50.0) / 5.0
        ewma_ms = breakers.ewma_latency_ms(pname, model)
        latency_penalty = min(8.0, ewma_ms / 1500.0) if ewma_ms > 0 else 0.0
        half_open_penalty = 1 if cb_state == 'half_open' else 0
        final_score = round(task_bonus - latency_penalty, 2)

        scored_rows.append(((tier_rank, half_open_penalty, -final_score, ewma_ms, pname), p, {
            'provider': pname,
            'model': model,
            'local': False,
            'eligible': True,
            'billing_tier': cat_rec.billing_tier,
            'circuit_state': cb_state,
            'contextual_score': final_score,
            'benchmark_quality': measured,
            'ewma_latency_ms': ewma_ms,
            'reason': f'nuvem gratuita autorizada ({cat_rec.billing_tier}, score={final_score:.1f})',
        }))

    scored_rows.sort(key=lambda item: item[0])
    ordered = [row[1] for row in scored_rows]
    trace = [row[2] for row in scored_rows]
    return ordered, trace


# ---------------------------------------------------------------------------
# Guided Free-Cloud Onboarding & Automatic Availability Diagnostics
# ---------------------------------------------------------------------------

def guided_free_cloud_catalog(folder: Path | str | None = None) -> list[dict[str, Any]]:
    """Return user-friendly provider cards sorted by recurring free tier first."""
    snap = load_cloud_catalog(folder)
    from .cloud_ocr import credential as ocr_credential
    from .consultation import configured_providers

    saved = [p for p in configured_providers(folder) if not p.get('local')]
    saved_by_id = {catalog_origin(p['base_url']): p for p in saved}
    cards: list[dict[str, Any]] = []
    for p in snap.providers:
        env_present = any(bool(os.environ.get(e, '').strip()) for e in ENV_VAR_BY_PROVIDER.get(p.id, ()))
        saved_entry = saved_by_id.get(p.id)
        has_vault = bool(saved_entry and _resolve_provider_secret(folder, saved_entry))
        if p.id == 'ocr_space':
            has_vault = bool(ocr_credential(folder))
        enabled = p.id in ('openrouter', 'ocr_space')
        cards.append({
            'id': p.id,
            'name': p.name,
            'base_url': p.base_url,
            'api_style': p.api_style,
            'billing_tier': p.billing_tier,
            'billing_label': {
                'franquia_recorrente': 'Franquia gratuita recorrente (R$ 0)',
                'creditos_temporarios': 'Créditos temporários / trial (R$ 0)',
                'pago': 'Pago por uso (bloqueado no padrão R$ 0)',
            }[p.billing_tier],
            'modalities': list(p.modalities),
            'default_model': p.default_model,
            'signup_url': p.signup_url,
            'card_required': p.privacy.card_required,
            'commercial_ok': p.privacy.commercial_ok,
            'zero_data_retention': p.privacy.zero_data_retention,
            'rate_summary': p.rate_limits.notes or f"RPM={p.rate_limits.rpm or '—'} · RPD={p.rate_limits.rpd or '—'}",
            'runtime_supported': enabled,
            'configured': bool(saved_entry or (p.id == 'ocr_space' and has_vault)),
            'has_credential': has_vault,
            'credential_source': 'cofre_windows' if has_vault else ('variavel_ambiente' if env_present else 'nao_configurada'),
        })
    cards.sort(key=lambda c: (not c['runtime_supported'], c['billing_tier'] != 'franquia_recorrente', c['billing_tier'] == 'pago', not c['has_credential'], c['name']))
    return cards


def modality_status(folder: Path | str | None = None) -> dict[str, Any]:
    """Compose the modality contracts with what this installation actually observed.

    States are derived, never assumed: ``announced`` comes from the guided
    catalogue, ``configured`` requires a usable credential, ``eligible``
    requires the zero-cost policy to qualify the route, ``tested`` requires a
    live synthetic probe receipt, and a configured route that fails
    qualification is reported ``unavailable`` with a reason.
    """
    from .cloud_ocr import configured as ocr_configured
    from .cloud_probe import read_synthetic_probes
    from .consultation import configured_providers
    from .modality_contracts import modality_availability, modality_matrix

    cards = guided_free_cloud_catalog(folder)
    announced = {m for card in cards for m in card.get('modalities') or ()}
    configured: set[str] = set()
    for card in cards:
        env_present = any(os.environ.get(name, '').strip()
                          for name in ENV_VAR_BY_PROVIDER.get(card['id'], ()))
        if card.get('has_credential') or env_present:
            configured.update(card.get('modalities') or ())
    if 'text' in announced:
        announced.add('json')
    if 'text' in configured:
        configured.add('json')

    eligible: set[str] = set()
    for provider in configured_providers(folder):
        if provider.get('local') or not get_secret(folder, provider['key_env'], False):
            continue
        if chat_eligible(provider, 'text') and chat_eligible(provider, 'json'):
            eligible.update(('text', 'json'))
            break

    snapshot = load_cloud_catalog(folder)
    vision_models = [model.id for provider in snapshot.providers if provider.id == 'openrouter'
                     for model in provider.models
                     if 'vision' in model.modalities and model.explicit_free_image
                     and model.cost_in_per_1m == model.cost_out_per_1m == 0]
    if any(vision_route_qualified(folder, model) for model in vision_models):
        eligible.add('vision')

    if ocr_configured(folder):
        configured.add('ocr')
        eligible.add('ocr')  # OCR.space free endpoint is the only supported path.

    tested = set(read_synthetic_probes(folder))

    reasons = {modality: 'Rota configurada sem qualificação de custo zero vigente.'
               for modality in configured - eligible}
    unavailable = set(reasons)
    return {
        'matrix': modality_matrix(),
        'availability': modality_availability(
            announced=announced, configured=configured, eligible=eligible,
            tested=tested, unavailable=unavailable, reasons=reasons,
        ),
    }


def configure_free_cloud_bundle(
    folder: Path | str,
    credentials: dict[str, str],
    *,
    model_overrides: dict[str, str] | None = None,
    validate_live: bool = False,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
) -> dict[str, Any]:
    """Store multiple free-tier provider credentials securely in Windows Vault and providers.json."""
    from .adaptive_ai import configure_cloud, test_provider_connection

    by_id = {p.id: p for p in _seed_providers() if p.id in ('openrouter', 'ocr_space')}
    overrides = model_overrides or {}
    saved_items: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    for pid, raw_key in (credentials or {}).items():
        pid_norm = pid.strip().lower()
        key = (raw_key or '').strip()
        if not key:
            continue
        rec = by_id.get(pid_norm)
        if rec is None:
            errors[pid_norm] = 'Serviço ainda sem execução comprovadamente gratuita.'
            continue
        if rec.api_style == 'custom_rest':
            from .cloud_ocr import _accept_key
            if not _accept_key(key):
                errors[pid_norm] = 'Informe uma chave própria do plano OCR.space Free.'
                continue
            # Store specialized REST API key (e.g., OCR.space) directly in vault
            try:
                store_secret(folder, OCR_FREE_VAULT_NAME, key)
                saved_items.append({'provider_id': pid_norm, 'model': rec.default_model, 'billing_tier': rec.billing_tier, 'style': 'custom_rest'})
            except ValueError as exc:
                errors[pid_norm] = str(exc)
            continue
        model = (overrides.get(pid_norm) or rec.default_model or '').strip()
        if not model:
            errors[pid_norm] = 'Nenhum modelo padrão definido.'
            continue
        if validate_live:
            try:
                test_provider_connection(rec.base_url, model, key, api_style=rec.api_style, client_factory=client_factory)
            except Exception as exc:
                errors[pid_norm] = str(exc)
                continue
        try:
            entry = configure_cloud(folder, rec.base_url, model, key, name=pid_norm, api_style=rec.api_style)
            saved_items.append({**entry, 'billing_tier': rec.billing_tier})
        except Exception as exc:
            errors[pid_norm] = str(exc)

    return {'saved': saved_items, 'errors': errors}


def cloud_availability_diagnostics(
    folder: Path | str | None = None,
    *,
    live: bool = False,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
) -> dict[str, Any]:
    """Run non-destructive availability, quota headroom and circuit-breaker diagnostics."""
    from .adaptive_ai import test_provider_connection
    from .cloud_ocr import credential as ocr_credential, _accept_key
    from .consultation import configured_providers

    snap = load_cloud_catalog(folder)
    providers = configured_providers(folder)
    saved = {catalog_origin(p['base_url']): p for p in providers if not p['local']}
    rows = []
    with CloudMeter(folder) as meter:
        for rec in snap.providers:
            entry = saved.get(rec.id)
            model = entry['model'] if entry else rec.default_model
            key = (ocr_credential(folder) if rec.id == 'ocr_space'
                   else _resolve_provider_secret(folder, entry) if entry else '')
            limits = {'openrouter': OPENROUTER_LIMITS, 'ocr_space': OCR_LIMITS}.get(rec.id, {})
            usage = meter.diagnostics(rec.id, limits)
            supported = rec.id == 'ocr_space' or bool(entry and chat_eligible(entry))
            has_key = _accept_key(key) if rec.id == 'ocr_space' else bool(key)
            live_ok, detail = None, 'Inferência ainda não testada.'
            if live and supported and has_key and rec.id == 'openrouter':
                try:
                    probe = test_provider_connection(OPENROUTER, model, key, client_factory=client_factory)
                    live_ok, detail = True, probe['reply']
                except ValueError as exc:
                    live_ok, detail = False, str(exc)
            if rec.id == 'ocr_space' and has_key:
                detail = 'Chave registrada. A validação requer OCR de um documento público.'
            if not supported:
                detail = 'Serviço apenas catalogado ou modelo fora da política de custo zero.'
            rows.append({
                'id':rec.id, 'name':rec.name, 'billing_tier':rec.billing_tier,
                'modalities':list(rec.modalities), 'model':model, 'has_credential':has_key,
                'quota_usage':usage, 'quota_ok':not usage['paused'] and not usage['exhausted'],
                'live_ok':live_ok, 'live_detail':detail,
                'usable':bool(supported and has_key and not usage['paused'] and not usage['exhausted']
                              and live_ok is not False),
            })
    ready = [row for row in rows if row['usable']]
    return {
        'checked_at':_utc_now().isoformat(timespec='seconds'), 'catalog_updated_at':snap.updated_at,
        'catalog_sources':snap.sources_checked, 'default_max_cost_usd':DEFAULT_MAX_COST_USD,
        'ready_cloud_providers':len(ready),
        'recurring_free_ready':sum(row['billing_tier']=='franquia_recorrente' for row in ready),
        'local_ollama_models':[p['model'] for p in providers if p['local'] and p.get('api_style')=='ollama'],
        'works_without_local_ollama':any(row['id']=='openrouter' for row in ready),
        'offline_deterministic_ready':True, 'providers':rows,
    }


# ---------------------------------------------------------------------------
# Comparative 4-Agent Benchmark Harness (Cloud Free vs Local)
# ---------------------------------------------------------------------------

class AgentBenchmarkOutput(BaseModel):
    summary: str
    items: list[str] = Field(min_length=1)
    source_ids: list[int] = Field(default_factory=list)


_FOUR_AGENT_BENCHMARK_CASES: tuple[dict[str, Any], ...] = (
    {
        'agent': 'Agente 01 (Qualidade/ISO)',
        'task_kind': 'analysis',
        'prompt': 'Identifique 2 requisitos de controle documental e ação corretiva 5W2H no procedimento fornecido.',
        'sources': [{'id': 1, 'title': 'POP Controle Documental', 'text': 'Todo documento deve indicar revisão vigente. Desvios críticos abrem plano 5W2H em 48h.', 'confidentiality': 'público'}],
        'expected_terms': ('revis', '5w2h'),
    },
    {
        'agent': 'Agente 02 (SST/NRs)',
        'task_kind': 'planning',
        'prompt': 'Liste 2 controles obrigatórios citados na fonte para prensas NR-12 e bloqueio LOTO.',
        'sources': [{'id': 2, 'title': 'Instrução Prensas NR-12', 'text': 'Prensas hidráulicas exigem cortina de luz ativa e bloqueio elétrico LOTO na troca de ferramenta.', 'confidentiality': 'público'}],
        'expected_terms': ('cortina', 'loto'),
    },
    {
        'agent': 'Agente 03 (GED/Dados)',
        'task_kind': 'drafting',
        'prompt': 'Resuma o desvio do indicador de entregas abaixo da meta de 95% e cite a fonte.',
        'sources': [{'id': 3, 'title': 'KPI Entregas Nov/2026', 'text': 'Entregas no prazo caíram para 84,5% em novembro, abaixo da meta de 95%, com 11 avarias.', 'confidentiality': 'público'}],
        'expected_terms': ('84,5', '95'),
    },
    {
        'agent': 'Agente 04 (Capacitação)',
        'task_kind': 'long_generation',
        'prompt': 'Estruture 2 tópicos práticos de curso curto sobre inspeção pré-turno com base na fonte.',
        'sources': [{'id': 4, 'title': 'Ementa Pré-Turno', 'text': 'Módulo prático cobre checklist pré-turno de máquinas, uso de EPI auditivo e bloqueio imediato em falha.', 'confidentiality': 'público'}],
        'expected_terms': ('checklist', 'epi'),
    },
)


def benchmark_cloud_agents(
    folder: Path | str,
    providers: list[dict[str, Any]] | None = None,
    *,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
    max_providers: int = 5,
) -> dict[str, Any]:
    """Benchmark available local & authorized zero-cost cloud providers across all 4 SGI agents."""
    from types import SimpleNamespace
    from .ai_router import TaskProfile, route_call
    from .consultation import configured_providers
    from .quality_gate import review_generated

    all_provs = list(providers if providers is not None else configured_providers(folder))
    if client_factory is httpx.Client:
        refresh_free_routes(all_provs, folder)
    all_provs = expand_free_routes(all_provs, folder)
    comp = SimpleNamespace(id=0, name='Avaliação técnica SGI', external_ai_allowed=True)
    entries: list[dict[str, Any]] = []

    eligible = [p for p in all_provs if p.get('local') or
                (chat_eligible(p) and _resolve_provider_secret(folder, p))]
    for prov in eligible[:max_providers]:
        case_results: list[dict[str, Any]] = []
        latencies: list[float] = []
        scores: list[float] = []
        for case in _FOUR_AGENT_BENCHMARK_CASES:
            t0 = time.perf_counter()
            ok = False
            err = ''
            q_score = 0.0
            meta = {}
            warnings = []
            try:
                profile = TaskProfile(kind=case['task_kind'], local_only=bool(prov.get('local')), max_tokens=600, stream=False)
                data, meta = route_call(
                    AgentBenchmarkOutput,
                    case['prompt'],
                    case['sources'],
                    {'allow_external': True, '_data_dir': folder, 'max_cost_usd': 0.0,
                     'disable_cache': True, 'benchmark_single_model': True},
                    comp,
                    [prov],
                    profile=profile,
                    client_factory=client_factory,
                    max_retries=0,
                )
                txt = (str(data.get('summary', '')) + ' ' + ' '.join(data.get('items', ()))).casefold()
                hits = sum(1 for term in case['expected_terms'] if term in txt.replace('84.5', '84,5'))
                cited = case['sources'][0]['id'] in data.get('source_ids', ())
                warnings = review_generated(data, case['sources'])
                q_score = round(65.0 * hits / len(case['expected_terms']) + 20.0 * cited + 15.0 * (not warnings), 1)
                ok = bool(hits == len(case['expected_terms']) and cited and not warnings)
            except Exception as exc:
                err = f'{type(exc).__name__}: {exc}'
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            latencies.append(dt_ms)
            scores.append(q_score)
            case_results.append({
                'agent': case['agent'],
                'task_kind': case['task_kind'],
                'ok': ok,
                'latency_ms': dt_ms,
                'quality_score': q_score,
                'warnings': warnings,
                'tokens_reported': meta.get('tokens_reported'),
                'model_reported': meta.get('model_reported'),
                'error': err[:180],
            })
        entries.append({
            'provider': prov.get('name'),
            'model': prov.get('model'),
            'local': bool(prov.get('local')),
            'cost_limit_usd': 0.0,
            'passed_cases': sum(1 for c in case_results if c['ok']),
            'total_cases': len(case_results),
            'avg_latency_ms': round(sum(latencies) / max(1, len(latencies)), 1),
            'avg_quality_score': round(sum(scores) / max(1, len(scores)), 1),
            'cases': case_results,
        })

    entries.sort(key=lambda e: (-e['passed_cases'], -e['avg_quality_score'], e['avg_latency_ms']))
    report = {
        'executed_at': _utc_now().isoformat(timespec='seconds'),
        'transport': 'live' if client_factory is httpx.Client else 'test_transport',
        'corpus': 'quatro exercícios SGI com insumos sintéticos públicos',
        'skipped_providers': [p['name'] for p in all_provs if p not in eligible],
        'entries': entries,
    }
    if client_factory is httpx.Client and any(not result['local'] for result in entries):
        with _LOCK:
            _atomic_write_json(Path(folder) / 'cloud_benchmark_summary.json', report)
    return report
