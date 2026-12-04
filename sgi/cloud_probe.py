"""Explicit, minimal synthetic tests of configured free routes (no customer data)."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
import json

import httpx
from pydantic import BaseModel, ConfigDict
from .cloud_gate import CloudMeter, chat_eligible, credential_scope
from .provider_settings import get_secret


class ProbeAnswer(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code: str


def _config(folder, modality):
    if modality == 'ocr':
        from .cloud_ocr import credential, configured
        return ('ocr_space', 'free', credential(folder), None) if configured(folder) else None
    if modality != 'json':
        return None
    from .consultation import configured_providers
    for provider in configured_providers(folder):
        if not provider['local'] and chat_eligible(provider, 'json'):
            key = get_secret(folder, provider['key_env'], False)
            if key:
                return ('openrouter', provider['model'], key, provider)
    return None


def _fingerprint(config):
    provider, model, key, _ = config
    return credential_scope(provider, key) + ':' + model


def _table(meter):
    meter.connection.execute("""CREATE TABLE IF NOT EXISTS synthetic_probe (
        modality TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, receipt TEXT NOT NULL
    )""")


def read_synthetic_probes(folder, *, include_simulated=False):
    if not (Path(folder) / 'cloud_usage.sqlite3').is_file():
        return {}
    with CloudMeter(folder) as meter:
        _table(meter)
        rows = meter.connection.execute('SELECT modality,fingerprint,receipt FROM synthetic_probe').fetchall()
    result = {}
    for modality, fingerprint, raw in rows:
        config = _config(folder, modality)
        if not config or _fingerprint(config) != fingerprint:
            continue
        receipt = json.loads(raw)
        if include_simulated or receipt.get('transport') == 'live':
            result[modality] = receipt
    return result


def run_synthetic_probe(folder, modality, *, confirmed=False, client_factory=httpx.Client):
    if confirmed is not True:
        raise ValueError('Confirme o teste de dados sinteticos.')
    config = _config(folder, modality)
    if not config:
        raise ValueError('Configure uma rota gratuita compativel antes do teste.')
    provider, model, key, entry = config
    started = monotonic()
    reported_cost = None
    reported_tokens = None
    if modality == 'json':
        from .ai_router import TaskProfile, route_call
        result, meta = route_call(
            ProbeAnswer, 'Retorne o objeto JSON com code igual a SGI-7315. Nada mais.',
            [], {'_data_dir':folder, 'allow_external':True, 'prefer_cloud':True,
                 'modality':'json', 'benchmark_single_model':True, 'disable_cache':True,
                 '_confirm_public':lambda: _config(folder, modality) == config},
            SimpleNamespace(id=0, external_ai_allowed=True), [entry],
            profile=TaskProfile(kind='planning', max_tokens=80, stream=False),
            client_factory=client_factory, max_retries=0)
        if result['code'] != 'SGI-7315':
            raise ValueError('O teste sintetico retornou conteudo incorreto.')
        reported_cost = meta.get('cost_reported_usd')
        reported_tokens = meta.get('tokens_reported')
    else:
        from PIL import Image, ImageDraw, ImageFont
        from .cloud_ocr import recognize_public
        with TemporaryDirectory(prefix='sgi-probe-') as directory:
            path = Path(directory) / 'documento.png'
            image = Image.new('RGB', (640, 180), 'white')
            ImageDraw.Draw(image).text((35, 45), 'PORTAL 7315', fill='black',
                                        font=ImageFont.load_default(size=56))
            image.save(path)
            pages = recognize_public(path, 'público', key, folder,
                expected_hash=sha256(path.read_bytes()).hexdigest(),
                authorize=lambda: _config(folder, modality) == config,
                client_factory=client_factory)
            if 'PORTAL7315' not in ''.join(''.join(pages).upper().split()):
                raise ValueError('O teste sintetico OCR retornou conteudo incorreto.')
    if _config(folder, modality) != config:
        raise ValueError('Configuracao alterada durante o teste.')
    receipt = {'modality':modality,'provider':provider,'model':model,'state':'tested',
               'transport':'live' if client_factory is httpx.Client else 'simulated',
               'tested_at':datetime.now(timezone.utc).isoformat(),
               'latency_ms':round((monotonic()-started)*1000,1),
               'tokens_reported':reported_tokens,'cost_reported_usd':reported_cost,
               'message':'Resposta sintetica conferida. Cota e faturamento da conta nao sao comprovados pelo teste.'}
    with CloudMeter(folder) as meter:
        _table(meter)
        with meter._write() as db:
            db.execute('INSERT OR REPLACE INTO synthetic_probe VALUES (?,?,?)',
                       (modality,_fingerprint(config),json.dumps(receipt,ensure_ascii=False)))
    return receipt
