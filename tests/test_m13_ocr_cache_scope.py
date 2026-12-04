"""Missão 13A: o cache de OCR precisa separar credencial, empresa, escopo e documento."""

import re

from sgi.cloud_hybrid import CloudResultCache
from sgi.cloud_ocr import cache_identity

_DIGEST = 'a' * 64


def build(**overrides):
    values = dict(company_id=1, scope_id=7, document_id=11, document_sha256=_DIGEST, key='chave-a')
    values.update(overrides)
    return cache_identity(CloudResultCache(None), **values)


def test_identity_is_stable_and_hashed():
    first = build()
    assert first == build()
    assert re.fullmatch(r'[0-9a-f]{64}', first)
    assert 'chave-a' not in first


def test_credential_scope_separates_cached_ocr_results():
    assert build(key='chave-a') != build(key='chave-b')


def test_tenant_scope_and_document_stay_isolated():
    base = build()
    assert build(company_id=2) != base
    assert build(scope_id=8) != base
    assert build(document_id=12) != base
    assert build(document_sha256='b' * 64) != base


def test_cache_never_returns_another_credential_entry(tmp_path):
    cache = CloudResultCache(tmp_path)
    old_key = build(key='chave-a')
    new_key = build(key='chave-b')
    cache.put(old_key, {'pages': ['texto reconhecido']})
    assert cache.get(old_key) == {'pages': ['texto reconhecido']}
    assert cache.get(new_key) is None
    cache.put(new_key, {'pages': ['outro texto']})
    assert cache.get(old_key) == {'pages': ['texto reconhecido']}
    assert cache.get(new_key) == {'pages': ['outro texto']}
