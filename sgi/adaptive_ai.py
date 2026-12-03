"""Hardware-aware discovery, ranking, live catalog search, and universal provider config."""
from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from threading import RLock
from typing import Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel

from .consultation import configured_providers
from .provider_settings import (
    delete_secret,
    environment_override,
    get_local_mode as _load_local_mode,
    save,
    set_local_mode as _save_local_mode,
    store_secret,
    valid_name,
)

CLOUD_PRESETS = [
    {
        'id': 'gemini',
        'name': 'Google Gemini',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai',
        'api_style': 'compatible',
    },
    {
        'id': 'openai',
        'name': 'OpenAI',
        'base_url': 'https://api.openai.com/v1',
        'api_style': 'openai-responses',
    },
    {
        'id': 'anthropic',
        'name': 'Anthropic (Claude)',
        'base_url': 'https://api.anthropic.com/v1',
        'api_style': 'anthropic',
    },
    {
        'id': 'groq',
        'name': 'Groq',
        'base_url': 'https://api.groq.com/openai/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'openrouter',
        'name': 'OpenRouter',
        'base_url': 'https://openrouter.ai/api/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'deepseek',
        'name': 'DeepSeek',
        'base_url': 'https://api.deepseek.com/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'mistral',
        'name': 'Mistral AI',
        'base_url': 'https://api.mistral.ai/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'xai',
        'name': 'xAI (Grok)',
        'base_url': 'https://api.x.ai/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'cerebras',
        'name': 'Cerebras',
        'base_url': 'https://api.cerebras.ai/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'together',
        'name': 'Together AI',
        'base_url': 'https://api.together.xyz/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'huggingface',
        'name': 'Hugging Face Inference',
        'base_url': 'https://router.huggingface.co/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'nvidia',
        'name': 'NVIDIA NIM (Trial)',
        'base_url': 'https://integrate.api.nvidia.com/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'sambanova',
        'name': 'SambaNova Cloud',
        'base_url': 'https://api.sambanova.ai/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'cohere',
        'name': 'Cohere (Trial Free)',
        'base_url': 'https://api.cohere.ai/compatibility/v1',
        'api_style': 'compatible',
    },
    {
        'id': 'chutes',
        'name': 'Chutes AI (Serverless)',
        'base_url': 'https://llm.chutes.ai/v1',
        'api_style': 'compatible',
    },
]
KNOWN_CLOUD_PROVIDERS = {preset['base_url']: preset['id'] for preset in CLOUD_PRESETS}
OLLAMA_URL = 'http://127.0.0.1:11434'
OLLAMA_SEARCH_URL = 'https://ollama.com/search'
MODEL_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}\Z')
TRANSLATION_MODEL = re.compile(r'translat(?:e|ion)|tradutor', re.I)
_VIRTUAL_GPU_RE = re.compile(
    r'microsoft\s+(?:remote|basic)|adaptador\s+de\s+v[ií]deo\s+b[aá]sico|citrix|vmware|virtualbox|parsec|rdp',
    re.I,
)
_PARAM_SIZE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*([kmb])', re.I)
_VERSION_TOKEN_RE = re.compile(r'(\d+(?:\.\d+)*)')
_EPOCH_2020 = datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp()
_settings_lock = RLock()


def ram_gib():
    """Return total system RAM in GiB."""
    if sys.platform == 'win32':
        class Mem(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (x, ctypes.c_ulonglong)
                for x in ('total', 'avail', 'page', 'availpage', 'virt', 'availvirt', 'extended')
            ]

        m = Mem()
        m.length = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.total / 2**30
    try:
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30
    except (ValueError, AttributeError, OSError):
        return 0.0


def _nvidia_smi_gpus():
    """Detect NVIDIA GPUs and total VRAM via nvidia-smi."""
    try:
        proc = subprocess.run(
            ['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=5,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 or not proc.stdout:
        return []
    gpus = []
    for line in proc.stdout.splitlines():
        parts = [part.strip() for part in line.split(',')]
        if len(parts) < 2:
            continue
        name = parts[0]
        try:
            vram_mib = float(parts[1])
        except ValueError:
            continue
        if name and vram_mib > 0:
            gpus.append({'name': name, 'vram_gib': round(vram_mib / 1024.0, 2), 'source': 'nvidia-smi'})
    return gpus


def _cim_gpus():
    """Fallback Windows GPU detection via PowerShell Win32_VideoController."""
    if sys.platform != 'win32':
        return []
    try:
        proc = subprocess.run(
            [
                'powershell',
                '-NoProfile',
                '-Command',
                '[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; '
                'Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress',
            ],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=8,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 or not (proc.stdout or '').strip():
        return []
    try:
        raw = json.loads(proc.stdout)
    except ValueError:
        return []
    rows = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    gpus = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get('Name') or '').strip()
        if not name or _VIRTUAL_GPU_RE.search(name):
            continue
        adapter_ram = row.get('AdapterRAM')
        try:
            ram_bytes = int(adapter_ram) if adapter_ram is not None else 0
        except (TypeError, ValueError):
            ram_bytes = 0
        if ram_bytes <= 0:
            continue
        gpus.append({'name': name, 'vram_gib': round(ram_bytes / (2**30), 2), 'source': 'cim'})
    return gpus


def hardware_profile():
    """Measure real RAM and GPU/VRAM and compute effective local model memory budget."""
    ram = float(ram_gib() or 0.0)
    gpus = _nvidia_smi_gpus()
    if not gpus:
        gpus = _cim_gpus()

    dedicated = [g for g in gpus if (g.get('vram_gib') or 0) >= 1.0]
    vram_gib = max((float(g['vram_gib']) for g in dedicated), default=0.0)
    has_gpu = bool(dedicated)
    gpu_name = ', '.join(g['name'] for g in dedicated) if dedicated else ''
    if has_gpu:
        budget_gib = max(1.4, ram * 0.35, vram_gib * 0.85)
    else:
        budget_gib = max(1.4, ram * 0.35)
    return {
        'ram_gib': round(ram, 2),
        'gpu_name': gpu_name,
        'vram_gib': round(vram_gib, 2),
        'has_dedicated_gpu': has_gpu,
        'gpus': gpus,
        'budget_gib': round(budget_gib, 2),
        'budget_bytes': int(budget_gib * (2**30)),
        'accelerator': 'gpu' if has_gpu else 'cpu',
    }


def cloud_ollama_model(tag):
    """Return True when an Ollama tag points to a remote/cloud host."""
    return bool(
        tag.get('remote_host')
        or tag.get('remote_model')
        or re.search(r'(^|[:/-])cloud($|[-/])', tag.get('name', ''), re.I)
    )


def validate_local_model_id(model):
    """Validate and canonicalize a local Ollama model tag."""
    if not MODEL_ID.fullmatch(model) or '..' in model or '//' in model or cloud_ollama_model({'name': model}):
        raise ValueError('Informe a tag de um modelo executável localmente no Ollama.')
    return model if ':' in model.rsplit('/', 1)[-1] else model + ':latest'


def _tags(client, base=OLLAMA_URL):
    response = client.get(base.rstrip('/').removesuffix('/v1') + '/api/tags')
    response.raise_for_status()
    return response.json()['models']


def ensure_local_ollama_tag(client, model, base=OLLAMA_URL):
    """Ensure the requested local tag is still installed and not redirected remotely."""
    canonical = validate_local_model_id(model)
    tag = next((row for row in _tags(client, base) if (row.get('name') or row.get('model')) in {model, canonical}), None)
    if tag is None:
        raise ValueError('Modelo local não está mais instalado. Atualize a detecção de IA.')
    if cloud_ollama_model(dict(tag, name=model)):
        raise ValueError('O modelo agora aponta para um serviço remoto e foi bloqueado no modo local.')


def installed():
    """Return raw installed tags from local Ollama."""
    with httpx.Client(timeout=4, trust_env=False) as client:
        return _tags(client)


def _parse_iso_epoch(value):
    text = str(value or '').strip()
    if not text:
        return 0.0
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    # Normalize >6 fractional second digits (e.g. Go/Ollama nanoseconds) for Python <3.11 compatibility.
    text = re.sub(r'\.(\d{6})\d+', r'.\1', text)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return 0.0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _parse_param_billions(param_size, byte_size=0):
    match = _PARAM_SIZE_RE.search(str(param_size or ''))
    if match:
        val = float(match.group(1))
        unit = match.group(2).lower()
        if unit == 'b':
            return val
        if unit == 'm':
            return val / 1000.0
        if unit == 'k':
            return val / 1_000_000.0
    if byte_size and byte_size > 0:
        return float(byte_size) / (2**30)
    return 0.0


def _extract_context_length(tag, show_details, model_info):
    candidates = []
    for src in (tag.get('details') or {}, show_details or {}):
        val = src.get('context_length')
        if isinstance(val, (int, float)) and val > 0:
            candidates.append(int(val))
    for key, val in (model_info or {}).items():
        if key.endswith('.context_length') and isinstance(val, (int, float)) and val > 0:
            candidates.append(int(val))
    return max(candidates, default=0)


def _universal_rank_score(model, budget):
    """Compute a model-agnostic quality score from metadata only (no hardcoded names)."""
    caps = set(model.get('capabilities') or [])
    score = 0.0
    if 'tools' in caps:
        score += 300.0
    if 'thinking' in caps:
        score += 300.0
    if 'vision' in caps:
        score += 200.0

    ctx = int(model.get('context_length') or 0)
    if ctx > 0:
        score += min(ctx, 1_000_000) / 1024.0

    epoch = _parse_iso_epoch(model.get('modified_at'))
    if epoch > _EPOCH_2020:
        score += min((epoch - _EPOCH_2020) / 86400.0, 3650.0) * 0.1

    size = int(model.get('size') or 0)
    param_b = _parse_param_billions(model.get('parameter_size'), size)
    if param_b > 0:
        score += min(param_b, 128.0) * 15.0

    if budget > 0 and size > 0 and size <= budget * 0.85:
        score += 10.0

    return round(score, 2)


def model_inventory(*, client_factory=httpx.Client, memory=None, hardware=None):
    """Classify installed Ollama tags using live metadata without loading weights."""
    if hardware is not None:
        budget = int(hardware['budget_bytes'])
    elif memory is not None:
        budget = int(max(1.4, float(memory) * 0.35) * (2**30))
    else:
        budget = int(hardware_profile()['budget_bytes'])

    models = []
    with client_factory(timeout=4, trust_env=False, follow_redirects=False) as client:
        for tag in _tags(client):
            name = tag.get('name') or tag.get('model') or ''
            if not MODEL_ID.fullmatch(name):
                continue
            tag_details = tag.get('details') if isinstance(tag.get('details'), dict) else {}
            model = dict(
                tag,
                name=name,
                role='indisponível',
                fits=False,
                capabilities=[],
                modified_at=str(tag.get('modified_at') or ''),
                parameter_size=str(tag_details.get('parameter_size') or ''),
                family=str(tag_details.get('family') or ''),
                families=list(tag_details.get('families') or []),
                context_length=int(tag_details.get('context_length') or 0),
                rank_score=0.0,
            )
            models.append(model)
            if cloud_ollama_model(model):
                model['role'] = 'remoto'
                continue
            try:
                response = client.post(OLLAMA_URL + '/api/show', json={'model': name})
                response.raise_for_status()
                details = response.json()
            except (httpx.HTTPError, ValueError):
                continue

            caps = [str(c).strip().lower() for c in (details.get('capabilities') or []) if str(c).strip()]
            info = details.get('model_info') or {}
            show_details = details.get('details') if isinstance(details.get('details'), dict) else {}

            family = str(
                show_details.get('family')
                or tag_details.get('family')
                or info.get('general.architecture')
                or ''
            )
            families = list(
                show_details.get('families')
                or tag_details.get('families')
                or ([family] if family else [])
            )
            param_size = str(
                show_details.get('parameter_size')
                or tag_details.get('parameter_size')
                or info.get('general.size_label')
                or ''
            )
            if not param_size and isinstance(info.get('general.parameter_count'), (int, float)):
                count = float(info['general.parameter_count'])
                if count >= 1e9:
                    param_size = f'{count / 1e9:.1f}B'
                elif count >= 1e6:
                    param_size = f'{count / 1e6:.0f}M'

            ctx_len = _extract_context_length(tag, show_details, info)
            modified_at = str(tag.get('modified_at') or details.get('modified_at') or '')

            label = ' '.join(
                str(info.get(key, ''))
                for key in ('general.name', 'general.basename', 'general.finetune', 'general.architecture')
            )
            model['capabilities'] = list(dict.fromkeys(caps))
            model['family'] = family
            model['families'] = families
            model['parameter_size'] = param_size
            model['context_length'] = ctx_len
            model['modified_at'] = modified_at

            if TRANSLATION_MODEL.search(name + ' ' + label):
                model['role'] = 'tradução'
            elif 'embedding' in caps and 'completion' not in caps:
                model['role'] = 'busca semântica'
            elif 'vision' in caps and 'completion' not in caps:
                model['role'] = 'visão'
            elif 'completion' in caps:
                model['role'] = 'texto'
            elif 'embedding' in caps:
                model['role'] = 'busca semântica'
            else:
                model['role'] = 'especializado'

            size = int(tag.get('size') or 0)
            model['fits'] = 0 < size <= budget
            model['rank_score'] = _universal_rank_score(model, budget) if model['role'] == 'texto' else 0.0
    return models


def get_local_mode(folder):
    """Return local model selection mode ('auto' or 'pinned') and preferred model."""
    return _load_local_mode(folder)


def set_local_mode(folder, mode='auto', preferred_model=''):
    """Persist local mode preference and sync preferred flag in providers.json."""
    mode = (mode or 'auto').strip().lower()
    preferred = (preferred_model or '').strip()
    if mode == 'pinned':
        if not MODEL_ID.fullmatch(preferred) or '..' in preferred or '//' in preferred or cloud_ollama_model({'name': preferred}):
            raise ValueError('Informe a tag válida de um modelo local para fixar.')
    prefs = _save_local_mode(folder, mode=mode, preferred_model=preferred)

    if not environment_override():
        with _settings_lock:
            existing = configured_providers(folder)
            changed = False
            updated = []
            for p in existing:
                item = dict(p)
                if item.get('local') and item.get('api_style') == 'ollama':
                    is_pref = prefs['mode'] == 'pinned' and item.get('model') == prefs['preferred_model']
                    if is_pref:
                        if not item.get('preferred') or item.get('local_mode') != 'pinned':
                            changed = True
                        item['preferred'] = True
                        item['local_mode'] = 'pinned'
                    else:
                        if item.get('preferred') or item.get('local_mode'):
                            changed = True
                        item.pop('preferred', None)
                        item['local_mode'] = prefs['mode']
                updated.append(item)
            if prefs['mode'] == 'pinned':
                updated.sort(key=lambda p: (not p.get('local'), not bool(p.get('preferred'))))
            if changed or updated != existing:
                configured_providers(explicit=updated)
                save(folder, updated)
    return prefs


def _is_valid_manual_local(provider, by_name):
    if provider.get('discovered'):
        return False
    if provider.get('api_style') != 'ollama':
        return True
    name = provider.get('name', '')
    if name == 'ollama-local' or name.startswith('ollama-'):
        return False
    meta = by_name.get(provider.get('model', ''))
    return bool(meta and meta.get('role') == 'texto' and meta.get('fits'))


def detect(folder, *, client_factory=httpx.Client, memory=None, inventory=None):
    """Discover, sanitize, and rank local Ollama models in providers.json."""
    existing = configured_providers(folder)
    if environment_override():
        return [p['model'] for p in existing if p['local']]
    if inventory is None:
        try:
            inventory = model_inventory(client_factory=client_factory, memory=memory)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return [p['model'] for p in existing if p['local'] and p.get('api_style') != 'ollama']

    by_name = {m['name']: m for m in inventory if m.get('name')}
    eligible = [m for m in inventory if m.get('role') == 'texto' and m.get('fits')]
    embed = max(
        (
            m
            for m in inventory
            if m.get('role') == 'busca semântica' and m.get('fits') and (m.get('size') or 0) <= 2 * 2**30
        ),
        key=lambda m: (m.get('size') or 0, m['name']),
        default=None,
    )
    local_mode = get_local_mode(folder)
    pinned_model = local_mode['preferred_model'] if local_mode['mode'] == 'pinned' else ''

    with _settings_lock:
        existing = configured_providers(folder)
        # Auto-sanitize: drop legacy/invalid/translator/embedding/missing Ollama entries.
        manual = [
            p
            for p in existing
            if (not p.get('local')) or _is_valid_manual_local(p, by_name)
        ]
        if len(manual) == 8:
            return [p['model'] for p in manual if p['local']]

        unique = {}
        for model in sorted(
            eligible,
            key=lambda m: (
                -float(m.get('rank_score') or 0.0),
                -len(set(m.get('capabilities') or []) & {'tools', 'thinking', 'vision'}),
                -(m.get('size') or 0),
                m['name'],
            ),
        ):
            unique.setdefault(model.get('digest') or model['name'], model)
        ranked = list(unique.values())

        # Ensure a small fast model is also retained alongside the best primary model when space permits.
        fast = min(ranked, key=lambda m: (m.get('size') or 0, m['name']), default=None)
        pinned_entry = next((m for m in ranked if m['name'] == pinned_model), None) if pinned_model else None

        selected = []
        seen_names = set()
        for candidate in ([pinned_entry] if pinned_entry else []) + ranked[:3] + ([fast] if fast else []):
            if candidate and candidate['name'] not in seen_names:
                seen_names.add(candidate['name'])
                selected.append(candidate)

        limit = max(0, 8 - len(manual))
        chosen = selected[: min(4, limit)]
        primary_name = pinned_entry['name'] if pinned_entry else (ranked[0]['name'] if ranked else '')

        auto = []
        for m in chosen:
            old_primary = next((p for p in existing if p['name'] == 'ollama-local' and p['model'] == m['name']), None)
            name = (
                'ollama-local'
                if old_primary
                else 'ollama-' + hashlib.sha256(m['name'].encode()).hexdigest()[:12]
            )
            entry = {
                'name': name,
                'base_url': OLLAMA_URL + '/v1',
                'model': m['name'],
                'key_env': 'SGI_LOCAL_API_KEY',
                'local': True,
                'api_style': 'ollama',
                'discovered': True,
                'size': int(m.get('size') or 0),
                'capabilities': list(m.get('capabilities') or []),
                'context_length': int(m.get('context_length') or 0),
                'modified_at': str(m.get('modified_at') or ''),
                'parameter_size': str(m.get('parameter_size') or ''),
                'family': str(m.get('family') or ''),
                'rank_score': float(m.get('rank_score') or 0.0),
                'local_mode': local_mode['mode'],
                'embedding_model': embed['name'] if embed else '',
            }
            if pinned_entry and m['name'] == pinned_entry['name']:
                entry['preferred'] = True
            auto.append(entry)

        auto.sort(key=lambda p: (not bool(p.get('preferred')), p['model'] != primary_name))
        updated = manual + auto
        if updated != existing:
            configured_providers(explicit=updated)
            save(folder, updated)
    return list(dict.fromkeys(p['model'] for p in updated if p['local']))


def embedding_model(folder):
    """Return configured local embedding model tag, if any."""
    return os.environ.get('SGI_SEMANTIC_MODEL') or next(
        (p['embedding_model'] for p in configured_providers(folder) if p.get('embedding_model')),
        None,
    )


class _OllamaSearchParser(HTMLParser):
    """Parse model cards from https://ollama.com/search HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self._in_li = False
        self._li_depth = 0
        self._current = None
        self._in_h2 = False
        self._in_p = False
        self._p_buf = []
        self._span_stack = []
        self._in_downloads = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        cls = attr.get('class') or ''
        if tag == 'li':
            if not self._in_li:
                self._in_li = True
                self._li_depth = 1
                self._current = {
                    'name': '',
                    'description': '',
                    'sizes': [],
                    'capabilities': [],
                    'pulls': '',
                    'updated': '',
                    'updated_title': '',
                    'is_cloud': False,
                    'url': '',
                }
            else:
                self._li_depth += 1
            return

        if not self._in_li or self._current is None:
            return

        if tag == 'a':
            href = attr.get('href') or ''
            if href.startswith('/library/') and not self._current['url']:
                slug = href.removeprefix('/library/').strip('/')
                if slug and '/' not in slug:
                    self._current['url'] = 'https://ollama.com/library/' + slug
                    if not self._current['name']:
                        self._current['name'] = slug
        elif tag == 'h2':
            self._in_h2 = True
            title = (attr.get('title') or '').strip()
            if title:
                self._current['name'] = title
        elif tag == 'p':
            self._in_p = True
            self._p_buf = []
        elif tag == 'span':
            title = (attr.get('title') or '').strip()
            kind = 'other'
            if title.lower().startswith('updated '):
                kind = 'updated'
                self._current['updated_title'] = title
            elif 'downloads' in title.lower():
                kind = 'downloads_wrap'
                self._in_downloads = True
            elif 'bg-indigo-50' in cls or 'text-indigo-600' in cls:
                kind = 'capability'
            elif 'bg-cyan-50' in cls or 'text-cyan-500' in cls:
                kind = 'cloud'
            elif 'bg-[#ddf4ff]' in cls or 'text-blue-600' in cls:
                kind = 'size'
            elif self._in_downloads:
                kind = 'downloads_val'
            self._span_stack.append((kind, []))

    def handle_endtag(self, tag):
        if not self._in_li or self._current is None:
            return
        if tag == 'li':
            self._li_depth -= 1
            if self._li_depth <= 0:
                if self._current['name'] and self._current['url']:
                    self.items.append(self._current)
                self._in_li = False
                self._current = None
                self._span_stack.clear()
                self._in_h2 = False
                self._in_p = False
                self._in_downloads = False
        elif tag == 'h2':
            self._in_h2 = False
        elif tag == 'p':
            if self._in_p:
                desc = ' '.join(''.join(self._p_buf).split())
                if desc and not self._current['description']:
                    self._current['description'] = desc
            self._in_p = False
            self._p_buf = []
        elif tag == 'span' and self._span_stack:
            kind, buf = self._span_stack.pop()
            text = ' '.join(''.join(buf).split())
            if kind == 'updated' and text and not self._current['updated']:
                self._current['updated'] = text
            elif kind == 'downloads_wrap':
                self._in_downloads = False
            elif kind == 'downloads_val' and text and not self._current['pulls']:
                self._current['pulls'] = text
            elif kind == 'capability' and text:
                cap = text.lower()
                if cap not in self._current['capabilities']:
                    self._current['capabilities'].append(cap)
            elif kind == 'cloud' and text.lower() == 'cloud':
                self._current['is_cloud'] = True
            elif kind == 'size' and text:
                if text not in self._current['sizes']:
                    self._current['sizes'].append(text)

    def handle_data(self, data):
        if not self._in_li or self._current is None:
            return
        if self._in_h2 and not self._current['name']:
            txt = data.strip()
            if txt:
                self._current['name'] = txt
        if self._in_p:
            self._p_buf.append(data)
        if self._span_stack:
            self._span_stack[-1][1].append(data)


def search_ollama_catalog(query='', sort='popular', *, client_factory=httpx.Client):
    """Query the live public Ollama catalog (https://ollama.com/search) without static lists."""
    q = (query or '').strip()
    sort_norm = (sort or 'popular').strip().lower()
    if sort_norm in ('recent', 'recentes'):
        sort_norm = 'newest'
    if sort_norm not in ('popular', 'newest'):
        sort_norm = 'popular'

    params = {'sort': sort_norm}
    if q:
        params['q'] = q

    try:
        with client_factory(timeout=12, follow_redirects=True, trust_env=False) as client:
            response = client.get(OLLAMA_SEARCH_URL, params=params)
            response.raise_for_status()
            html_text = response.text
    except httpx.HTTPStatusError as exc:
        raise ValueError(f'Catálogo do Ollama indisponível (HTTP {exc.response.status_code}).') from exc
    except httpx.TimeoutException as exc:
        raise ValueError('Tempo limite excedido ao consultar o catálogo do Ollama.') from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError('Não foi possível consultar o catálogo ao vivo do Ollama.') from exc

    parser = _OllamaSearchParser()
    parser.feed(html_text)
    parser.close()
    return parser.items


def _validate_base_url(base_url):
    base = (base_url or '').strip().rstrip('/')
    u = urlparse(base)
    loop = u.hostname in ('127.0.0.1', 'localhost', '::1')
    if not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError('URL de provedor inválida.')
    if loop:
        if u.scheme not in ('http', 'https'):
            raise ValueError('URL local de provedor deve usar http ou https.')
    elif u.scheme != 'https':
        raise ValueError('Provedor externo exige HTTPS.')
    return base, loop, u


def _infer_api_style(base_url, api_style=None):
    style = (api_style or '').strip().lower()
    if style and style != 'auto':
        if style not in ('compatible', 'ollama', 'openai-responses', 'anthropic'):
            raise ValueError('Protocolo de IA inválido.')
        return style
    host = (urlparse(base_url).hostname or '').lower()
    if host == 'api.openai.com':
        return 'openai-responses'
    if host == 'api.anthropic.com':
        return 'anthropic'
    return 'compatible'


def _version_sort_key(model_id):
    return tuple(int(part) for token in _VERSION_TOKEN_RE.findall(str(model_id or '')) for part in token.split('.'))


def list_cloud_models(base, key='', *, client_factory=httpx.Client):
    """Query live model catalog from Gemini, Anthropic, OpenAI, or any OpenAI-compatible URL."""
    base, loop, u = _validate_base_url(base)
    host = (u.hostname or '').lower()
    provider = KNOWN_CLOUD_PROVIDERS.get(base)
    if not provider:
        if host == 'generativelanguage.googleapis.com':
            provider = 'gemini'
        elif host == 'api.anthropic.com':
            provider = 'anthropic'
        elif host == 'openrouter.ai':
            provider = 'openrouter'
        else:
            provider = 'compatible'

    from .cloud_hybrid import catalog_origin
    if not loop and not catalog_origin(base):
        raise ValueError('Consulta de modelos indisponível para uma origem não qualificada.')

    key = (key or '').strip()
    if len(key) > 4096:
        raise ValueError('Chave de API inválida.')
    if not key and not loop and host != 'openrouter.ai' and base in KNOWN_CLOUD_PROVIDERS:
        raise ValueError('Informe a chave de API para consultar o catálogo deste provedor.')

    models = {}
    try:
        with client_factory(timeout=12, follow_redirects=False, trust_env=False) as client:
            if provider == 'gemini':
                headers = {'x-goog-api-key': key} if key else {}
                params = {'pageSize': 100}
                seen = set()
                while True:
                    endpoint = base.removesuffix('/openai').rstrip('/') + '/models'
                    response = client.get(endpoint, headers=headers, params=params)
                    response.raise_for_status()
                    data = response.json()
                    for item in data.get('models', []):
                        name = (item.get('name') or '').removeprefix('models/')
                        if MODEL_ID.fullmatch(name) and 'generateContent' in item.get('supportedGenerationMethods', []):
                            models[name] = {
                                'id': name,
                                'label': item.get('displayName') or name,
                                'created': 0,
                                '_ver': _version_sort_key(item.get('version') or name),
                            }
                    page = data.get('nextPageToken')
                    if not page or page in seen or len(seen) >= 19:
                        break
                    seen.add(page)
                    params['pageToken'] = page
            elif provider == 'anthropic':
                headers = {'anthropic-version': '2023-06-01'}
                if key:
                    headers['x-api-key'] = key
                endpoint = (base + '/models') if base.endswith('/v1') else (base + '/v1/models')
                params = {'limit': 100}
                seen = set()
                while True:
                    response = client.get(endpoint, headers=headers, params=params)
                    response.raise_for_status()
                    data = response.json()
                    for item in data.get('data', []):
                        name = item.get('id') or ''
                        if MODEL_ID.fullmatch(name):
                            created = int(_parse_iso_epoch(item.get('created_at')))
                            models[name] = {
                                'id': name,
                                'label': item.get('display_name') or name,
                                'created': created,
                                '_ver': _version_sort_key(name),
                            }
                    if not data.get('has_more') or not data.get('last_id') or data['last_id'] in seen or len(seen) >= 19:
                        break
                    seen.add(data['last_id'])
                    params['after_id'] = data['last_id']
            else:
                headers = {'Authorization': 'Bearer ' + key} if key else {}
                response = client.get(base + '/models', headers=headers)
                response.raise_for_status()
                payload = response.json()
                rows = payload.get('data', []) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
                if provider == 'openrouter':
                    from .cloud_hybrid import _openrouter_models
                    free_ids = {model.id for model in _openrouter_models(rows)}
                    rows = [row for row in rows if isinstance(row, dict) and row.get('id') in free_ids]
                    if 'openrouter/free' not in free_ids:
                        rows.append({'id': 'openrouter/free', 'name': 'Roteamento gratuito automático'})
                for item in rows:
                    if not isinstance(item, dict):
                        continue
                    name = item.get('id') or ''
                    architecture = item.get('architecture') or {}
                    outputs = architecture.get('output_modalities') or []
                    non_text = re.search(
                        r'embedd|whisper|transcrib|moderation|(?:^|[-/])(?:tts|dall-e|image|audio|realtime)(?:$|[-_])',
                        name,
                        re.I,
                    )
                    if MODEL_ID.fullmatch(name) and ('text' in outputs if outputs else not non_text) and item.get('active', True):
                        created = item.get('created')
                        created_ts = created if isinstance(created, int) else int(_parse_iso_epoch(item.get('created_at')))
                        models[name] = {
                            'id': name,
                            'label': item.get('name') or name,
                            'created': created_ts,
                            '_ver': _version_sort_key(name),
                        }
    except httpx.HTTPStatusError as exc:
        raise ValueError(f'Catálogo indisponível no provedor (HTTP {exc.response.status_code}).') from exc
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError('Não foi possível consultar o catálogo do provedor.') from exc

    ordered = sorted(
        models.values(),
        key=lambda item: (-item.get('created', 0), tuple(-x for x in item.get('_ver', ())), item['id'].casefold()),
    )
    for item in ordered:
        item.pop('_ver', None)
    return ordered


def configure_cloud(folder, base, model, key='', name=None, api_style=None):
    """Save any valid cloud (HTTPS) or local loopback OpenAI/Anthropic-compatible provider."""
    if environment_override():
        raise ValueError('Configuração por variáveis de ambiente está ativa.')
    base, loop, u = _validate_base_url(base)
    model = (model or '').strip()
    if not MODEL_ID.fullmatch(model):
        raise ValueError('Informe um identificador de modelo válido.')

    resolved_style = _infer_api_style(base, api_style)
    if resolved_style == 'openai-responses' and (loop or u.hostname != 'api.openai.com'):
        raise ValueError('O protocolo Responses exige o endpoint oficial da OpenAI.')
    if resolved_style == 'ollama' and (not loop or u.path.rstrip('/') not in ('', '/v1')):
        raise ValueError('Ollama nativo exige endereço local raiz ou /v1.')

    default_name = KNOWN_CLOUD_PROVIDERS.get(base) or re.sub(r'[^a-zA-Z0-9_-]+', '-', u.netloc).strip('-')[:40] or 'custom'
    provider_name = (name or '').strip() or default_name
    if not valid_name(provider_name):
        raise ValueError('Nome de provedor inválido. Use letras, números, hífen ou sublinhado.')

    key = (key or '').strip()
    if not loop and not key:
        raise ValueError('Informe a chave de API do provedor.')

    if key:
        key_env = f'vault:{provider_name}'
    else:
        key_env = 'SGI_LOCAL_API_KEY'

    p = {
        'name': provider_name,
        'base_url': base,
        'model': model,
        'key_env': key_env,
        'local': loop,
        'api_style': resolved_style,
    }
    with _settings_lock:
        new = [x for x in configured_providers(folder) if x['name'] != p['name']] + [p]
        configured_providers(explicit=new)
        if key:
            store_secret(folder, p['name'], key)
        save(folder, new)
    return p


def remove_provider(folder, name):
    """Remove a saved provider by name and clean up any stored vault credential."""
    if environment_override():
        raise ValueError('Configuração por variáveis de ambiente está ativa.')
    target = (name or '').strip()
    if not target:
        return False
    with _settings_lock:
        existing = configured_providers(folder)
        updated = [p for p in existing if p.get('name') != target]
        if len(updated) == len(existing):
            return False
        configured_providers(explicit=updated)
        save(folder, updated)
    delete_secret(folder, target)
    return True


class ConnectionProbe(BaseModel):
    ok: Literal[True]


def test_provider_connection(base_url, model, api_key='', *, api_style=None, client_factory=httpx.Client):
    """Test local inference or authenticated remote metadata without paid inference."""
    base, loop, u = _validate_base_url(base_url)
    model = (model or '').strip()
    style = _infer_api_style(base, api_style)
    if style == 'compatible' and u.hostname == 'api.openai.com':
        style = 'openai-responses'
    elif style == 'compatible' and u.hostname == 'api.anthropic.com':
        style = 'anthropic'

    if style == 'ollama' and (not loop or u.path.rstrip('/') not in ('', '/v1')):
        raise ValueError('Ollama nativo exige endereço local raiz ou /v1.')
    if style == 'openai-responses' and (loop or u.hostname != 'api.openai.com'):
        raise ValueError('O protocolo Responses exige o endpoint oficial da OpenAI.')
    if not MODEL_ID.fullmatch(model):
        raise ValueError('Identificador de modelo inválido.')
    if not loop and not (api_key or '').strip():
        raise ValueError('Informe a chave de API do provedor.')

    if not loop:
        from .cloud_gate import OPENROUTER, chat_eligible, official_origin
        from .cloud_hybrid import catalog_origin
        if not catalog_origin(base):
            raise ValueError('Origem externa sem qualificação para teste com credencial.')
        started = time.monotonic()
        if official_origin(base, OPENROUTER):
            try:
                with client_factory(timeout=12, follow_redirects=False, trust_env=False) as client:
                    response = client.get(OPENROUTER + '/key', headers={'Authorization': 'Bearer ' + api_key.strip()})
                    response.raise_for_status()
                    if not isinstance(response.json().get('data'), dict):
                        raise ValueError('O serviço devolveu metadados de conta inválidos.')
            except httpx.HTTPStatusError as exc:
                raise ValueError(f'OpenRouter retornou HTTP {exc.response.status_code} ao verificar a chave.') from exc
            except httpx.HTTPError as exc:
                raise ValueError('Conexão com os metadados do OpenRouter indisponível.') from exc
            if not chat_eligible({'base_url': base, 'model': model, 'api_style': style}):
                raise ValueError('O modelo selecionado não oferece garantia oficial de custo zero.')
            if model != 'openrouter/free':
                if not any(row['id'] == model for row in list_cloud_models(base, api_key, client_factory=client_factory)):
                    raise ValueError('O modelo selecionado não consta no catálogo atual.')
        else:
            models = list_cloud_models(base, api_key, client_factory=client_factory)
            if not any(row['id'] == model for row in models):
                raise ValueError('O modelo selecionado não consta no catálogo acessível.')
        return {'ok': True, 'model': model, 'latency_ms': int((time.monotonic()-started)*1000),
                'reply': 'Catálogo e credencial verificados. Geração ainda não testada.',
                'mode': 'metadata', 'eligible_zero_cost': official_origin(base, OPENROUTER)}

    from .ai_router import TaskProfile, _invoke_with_retries, _validate_output

    timeout = httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0)
    provider = {'name': 'conexão', 'base_url': base, 'model': model, 'local': loop, 'api_style': style}
    profile = TaskProfile(kind='planning', max_tokens=512, num_ctx=2048, stream=False)
    messages = [{'role': 'user', 'content': 'Teste de conexão. Retorne apenas este objeto JSON: {"ok": true}.'}]
    t0 = time.monotonic()
    try:
        with client_factory(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            raw = _invoke_with_retries(
                client,
                provider,
                (api_key or '').strip() or 'local',
                messages,
                ConnectionProbe,
                ConnectionProbe.model_json_schema(),
                profile,
                has_fallback=False,
                max_retries=0,
                base_delay=0,
                jitter=0,
                sleep_fn=time.sleep,
                is_cancelled=None,
                on_progress=None,
                attempts=[],
                attempt_kind='probe',
            )
            _validate_output(ConnectionProbe, raw, [])
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        if code in (401, 403):
            raise ValueError(f'Credencial recusada pelo provedor (HTTP {code}).') from exc
        if code == 404:
            raise ValueError('Modelo ou endpoint não encontrado (HTTP 404).') from exc
        if code == 429:
            raise ValueError('Limite de cota/requisições atingido (HTTP 429).') from exc
        raise ValueError(f'Provedor retornou erro HTTP {code}.') from exc
    except httpx.TimeoutException as exc:
        raise ValueError('Tempo limite excedido ao conectar ao provedor de IA.') from exc
    except httpx.HTTPError as exc:
        raise ValueError('Falha de conexão com o provedor.') from exc
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise ValueError('O modelo não respondeu corretamente ao teste estruturado.') from exc
    return {'ok': True, 'model': model, 'latency_ms': int((time.monotonic() - t0) * 1000), 'reply': 'OK'}


test_provider_connection.__test__ = False


def install_model(model):
    """Download a validated local Ollama model tag."""
    model = validate_local_model_id(model)
    exe = shutil.which('ollama') or str(Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Ollama/ollama.exe')
    if not Path(exe).is_file():
        raise ValueError('Instale Ollama a partir do site oficial antes de baixar um modelo.')
    subprocess.run(
        [exe, 'pull', model],
        check=True,
        timeout=1800,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if model not in {x['name'] for x in installed()}:
        raise ValueError('Modelo não encontrado após instalação.')
