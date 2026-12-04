"""Fail-closed admission at the remote inference boundary."""

from contextlib import contextmanager
from base64 import b64encode
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlsplit

OPENROUTER = 'https://openrouter.ai/api/v1'
OCR_SPACE = 'https://api.ocr.space/parse/image'
OPENROUTER_LIMITS = {'rpm': 20, 'rpd': 50, 'tpm': 64000, 'tpd': 400000}
OCR_LIMITS = {'rpm': 12, 'rpd': 500, 'monthly_requests': 25000}
VISION_MAX_BYTES = 1_000_000
VISION_TOKEN_RESERVE = 4096
_FREE_SKU = re.compile(r'[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*:free', re.ASCII)


class CloudPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class PublicVisionImage:
    data: bytes = field(repr=False)
    media_type: str
    sha256: str

    def __post_init__(self):
        signatures = {'image/png': b'\x89PNG\r\n\x1a\n', 'image/jpeg': b'\xff\xd8\xff'}
        signature = signatures.get(self.media_type)
        if (not signature or not isinstance(self.data, bytes) or len(self.data) > VISION_MAX_BYTES
                or not self.data.startswith(signature) or sha256(self.data).hexdigest() != self.sha256):
            raise CloudPolicyError('Imagem fora do contrato de transmissão ou com hash divergente.')

    def message_part(self):
        encoded = b64encode(self.data).decode('ascii')
        return {'type': 'image_url', 'image_url': {'url': f'data:{self.media_type};base64,{encoded}'}}


def official_origin(value, expected):
    try:
        url, trusted = urlsplit(value), urlsplit(expected)
        return (url.scheme == 'https' and url.hostname == trusted.hostname and url.port in (None, 443)
                and url.username is None and url.password is None and not url.query and not url.fragment
                and url.path.rstrip('/') == trusted.path)
    except (ValueError, TypeError):
        return False


def local_origin(value):
    try:
        url = urlsplit(value)
        return (url.scheme in ('http', 'https') and url.hostname in ('127.0.0.1', 'localhost', '::1')
                and url.username is None and url.password is None and not url.query and not url.fragment)
    except (ValueError, TypeError):
        return False


def openrouter_free_sku(model):
    return isinstance(model, str) and (model == 'openrouter/free' or _FREE_SKU.fullmatch(model) is not None)


def chat_eligible(provider, modality='text', *, folder=None):
    if (not official_origin(provider.get('base_url',''), OPENROUTER)
            or provider.get('api_style', 'compatible') != 'compatible'
            or modality not in ('text', 'json', 'vision') or not openrouter_free_sku(provider.get('model'))):
        return False
    if not all(provider.get(key, 0) in (0, '0', '0.0', None) for key in ('cost_in_per_1m','cost_out_per_1m')):
        return False
    if modality == 'vision':
        from .cloud_hybrid import vision_route_qualified
        return vision_route_qualified(folder, provider['model'])
    return True


def openrouter_guardrails():
    return {'max_price': {'prompt': 0, 'completion': 0, 'request': 0, 'image': 0},
            'data_collection': 'deny', 'zdr': True}


class CloudMeter:
    """Pre-reserve each dispatch, including retry, repair and uncertain requests."""

    def __init__(self, folder=None):
        self.path = str(Path(folder) / 'cloud_usage.sqlite3') if folder is not None else ':memory:'
        if folder is not None:
            Path(folder).mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS reservation (
                provider TEXT NOT NULL, created REAL NOT NULL, tokens INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS cloud_reservation ON reservation(provider, created);
            CREATE TABLE IF NOT EXISTS cooldown (
                provider TEXT PRIMARY KEY, until REAL NOT NULL
            );
        """)

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def _write(self):
        db = self.connection
        db.execute('BEGIN IMMEDIATE')
        try:
            yield db
        except BaseException:
            db.rollback()
            raise
        else:
            db.commit()

    @staticmethod
    def _buckets(provider, account_scope, model):
        if not account_scope:
            return (provider,)
        account = f'{provider}@{account_scope}'
        return (provider, account, f'{account}/{model}') if model else (provider, account)

    def reserve(self, provider, tokens, limits, *, account_scope=None, model=None):
        if tokens < 0:
            raise CloudPolicyError('A reserva de tokens deve ser positiva ou zero.')
        now = time.time()
        current = datetime.fromtimestamp(now, tz=timezone.utc)
        midnight = current.replace(hour=0, minute=0, second=0, microsecond=0)
        month = midnight.replace(day=1).timestamp()
        cutoff = now - 60
        buckets = self._buckets(provider, account_scope, model)
        with self._write() as db:
            block = db.execute('SELECT until FROM cooldown WHERE provider=?',(provider,)).fetchone()
            if block and block[0] > now:
                raise CloudPolicyError('Cota ou cobrança recusada pelo serviço. Aguarde a liberação.')
            db.execute('DELETE FROM reservation WHERE created<?',(min(month, cutoff),))
            for bucket in buckets:
                usage = self._usage(bucket, cutoff, midnight.timestamp(), month)
                debit = {'rpm':1,'tpm':tokens,'rpd':1,'tpd':tokens,'monthly_requests':1}
                for label, limit in limits.items():
                    if usage[label] + debit[label] > limit:
                        raise CloudPolicyError(f'Cota gratuita {label.upper()} atingida.')
            db.executemany('INSERT INTO reservation VALUES (?,?,?)',
                           ((bucket,now,tokens) for bucket in buckets))

    def note_response(self, provider, status, headers):
        now = time.time()
        remaining = headers.get('x-ratelimit-remaining-requests')
        tokens = headers.get('x-ratelimit-remaining-tokens')
        if status not in (402, 429) and remaining != '0' and tokens != '0':
            return
        retry = headers.get('retry-after','')
        try:
            delay = float(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp()-now
        except (ValueError, TypeError, OverflowError):
            delay = 60
        if status == 402 or headers.get('x-ratelimit-remaining-requests-day') == '0':
            tomorrow = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)+timedelta(days=1)
            delay = max(delay, tomorrow.timestamp()-now)
        with self._write() as db:
            db.execute("""INSERT INTO cooldown VALUES (?,?) ON CONFLICT(provider)
                       DO UPDATE SET until = MAX(until, excluded.until)""",(provider,now+max(1,min(delay,86400))))

    def _usage(self, provider, cutoff, day, month):
        values = self.connection.execute("""SELECT COUNT(CASE WHEN created>=? THEN 1 END),
            COALESCE(SUM(CASE WHEN created>=? THEN tokens END),0),
            COUNT(CASE WHEN created>=? THEN 1 END), COALESCE(SUM(CASE WHEN created>=? THEN tokens END),0),
            COUNT(CASE WHEN created>=? THEN 1 END)
            FROM reservation WHERE provider=? AND created>=?""",
            (cutoff, cutoff, day, day, month, provider, min(month, cutoff))).fetchone()
        return dict(zip(('rpm', 'tpm', 'rpd', 'tpd', 'monthly_requests'), values, strict=True))

    def diagnostics(self, provider, limits=None, *, account_scope=None, model=None):
        now = time.time()
        midnight = datetime.fromtimestamp(now, tz=timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff, day, month = now-60, midnight.timestamp(), midnight.replace(day=1).timestamp()
        block = self.connection.execute('SELECT until FROM cooldown WHERE provider=?',(provider,)).fetchone()
        bucket = self._buckets(provider, account_scope, model)[-1]
        usage = self._usage(bucket, cutoff, day, month)
        return {**{f'{key}_used': count for key, count in usage.items()},
                'limits': limits or {}, 'paused': bool(block and block[0] > now),
                'exhausted': any(usage[key] >= limit for key, limit in (limits or {}).items())}


def credential_scope(provider, key):
    return sha256(f'{provider}\0{key}'.encode()).hexdigest()


def admit_chat(meter, provider, messages, profile, options, key):
    modality = options.get('modality','text')
    if not chat_eligible(provider, modality, folder=options.get('_data_dir')):
        raise CloudPolicyError('Rota remota sem garantia oficial de custo zero.')
    confirm = options.get('_confirm_public')
    image = options.get('_vision_image')
    if modality == 'vision' and (not isinstance(image, PublicVisionImage) or not callable(confirm)):
        raise CloudPolicyError('Visão remota exige imagem pública limitada e autorização vigente.')
    if modality != 'vision' and image is not None:
        raise CloudPolicyError('Imagem proibida nesta modalidade.')
    if confirm is not None and not confirm():
        raise CloudPolicyError('A autorização de envio público mudou durante o trabalho.')
    # Bytes are a conservative upper bound for UTF-8 byte-fallback tokenizers.
    payload_size = len(json.dumps(messages,ensure_ascii=False,separators=(',',':')).encode('utf8'))
    media_tokens = VISION_TOKEN_RESERVE if image is not None else 0
    meter.reserve('openrouter',payload_size+media_tokens+profile.max_tokens+128,OPENROUTER_LIMITS,
                  account_scope=credential_scope('openrouter', key), model=provider['model'])
