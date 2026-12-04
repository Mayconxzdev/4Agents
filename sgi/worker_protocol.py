"""Versioned contract and minimal authentication for the Mission 14 worker.

The envelope is written by the Portal next to a staged input; the worker signs
nothing and only trusts an envelope whose HMAC matches the local secret. The
protocol carries identity, tenant scope, limits and a checksum, never the
database or the private acervo.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest, new as hmac_new
from pathlib import Path
import json
import os
import secrets
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROTOCOL_VERSION = 1
WORKER_VERSION = '1.0.0'

Capability = Literal['pdf_rasterize']
Privacy = Literal['public', 'internal']
TaskStatus = Literal['ok', 'failed', 'cancelled']


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')


def task_identity(company_id: int, job_id: int, node: str, attempt: int, input_sha256: str) -> str:
    return sha256(f'{company_id}|{job_id}|{node}|{attempt}|{input_sha256}'.encode()).hexdigest()


def file_checksum(path: Path) -> str:
    digest = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def load_or_create_secret(folder: Path) -> bytes:
    path = Path(folder) / 'worker' / 'secret.key'
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raw = path.read_bytes()
        if len(raw) >= 32:
            return raw
    raw = secrets.token_bytes(32)
    path.write_bytes(raw)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return raw


class Envelope(BaseModel):
    """What the host authorizes the worker to do. No database path, no acervo."""
    model_config = ConfigDict(extra='forbid')

    protocol: int = PROTOCOL_VERSION
    task_id: str
    company_id: int
    scope_id: int | None = None
    job_id: int
    node: str
    capability: Capability = 'pdf_rasterize'
    attempt: int = 1
    privacy: Privacy = 'internal'
    dpi: int = Field(default=144, ge=72, le=300)
    max_pages: int = Field(default=30, ge=1, le=200)
    input_name: str
    input_sha256: str
    expires_at: datetime | None = None
    token: str = ''

    def signed_payload(self) -> dict:
        data = self.model_dump(mode='json')
        data.pop('token', None)
        return data

    def sign(self, secret: bytes) -> 'Envelope':
        self.token = hmac_new(secret, canonical(self.signed_payload()), 'sha256').hexdigest()
        return self

    def verified(self, secret: bytes) -> bool:
        expected = hmac_new(secret, canonical(self.signed_payload()), 'sha256').hexdigest()
        return bool(self.token) and compare_digest(self.token, expected)

    def expired(self, now: datetime | None = None) -> bool:
        return self.expires_at is not None and (now or utc_now()) > self.expires_at


class Artifact(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str
    sha256: str
    bytes: int = Field(ge=0)


class Receipt(BaseModel):
    """Worker response. The host verifies the artifacts itself; this is telemetry."""
    model_config = ConfigDict(extra='forbid')
    protocol: int = PROTOCOL_VERSION
    task_id: str
    attempt: int
    status: TaskStatus
    worker_version: str = WORKER_VERSION
    artifacts: list[Artifact] = Field(default_factory=list)
    pages_done: int = 0
    duration_ms: int = 0
    error: str = ''

    def artifact_checksums(self) -> dict[str, str]:
        return {artifact.name: artifact.sha256 for artifact in self.artifacts}


class WorkerError(Exception):
    def __init__(self, code: str, message: str = ''):
        super().__init__(message or code)
        self.code = code


class WorkerCancelled(WorkerError):
    def __init__(self):
        super().__init__('cancelled', 'Tarefa cancelada pelo Portal.')


class PolicyRefusal(WorkerError):
    def __init__(self, message: str):
        super().__init__('policy_refused', message)
