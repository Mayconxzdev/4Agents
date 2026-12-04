"""Missão 13A: a matriz de modalidades só afirma o que a instalação observou."""

import pytest

from sgi.cloud_hybrid import modality_status

STATES = {'text', 'json', 'vision', 'embeddings', 'rerank', 'ocr', 'audio_stt', 'audio_tts', 'image'}


def states(folder):
    return {name: item['state'] for name, item in modality_status(folder)['availability'].items()}


def test_matrix_covers_every_contract_and_starts_announced_only(tmp_path):
    result = modality_status(tmp_path / 'portal')
    assert set(result['availability']) == STATES
    assert set(result['matrix']['modalities']) == STATES
    observed = {name: item['state'] for name, item in result['availability'].items()}
    assert observed['text'] == 'announced'
    assert observed['json'] == 'announced'
    assert observed['ocr'] == 'announced'
    assert 'configured' not in observed.values()


def test_ocr_credential_moves_only_ocr_to_eligible(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_SPACE_API_KEY', 'fixture-ocr-key')
    observed = states(tmp_path / 'portal')
    assert observed['ocr'] == 'eligible'
    assert observed['text'] == 'announced'
    assert observed['vision'] == 'announced'


def test_live_synthetic_probe_is_the_only_tested_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_SPACE_API_KEY', 'fixture-ocr-key')
    monkeypatch.setattr('sgi.cloud_probe.read_synthetic_probes',
                        lambda folder, include_simulated=False: {'ocr': {'transport': 'live'}})
    assert states(tmp_path / 'portal')['ocr'] == 'tested'


@pytest.fixture
def chat_provider(monkeypatch):
    provider = {'name': 'OpenRouter', 'base_url': 'https://openrouter.ai/api/v1', 'local': False,
                'key_env': 'OPENROUTER_API_KEY', 'model': 'free/model'}
    monkeypatch.setenv('OPENROUTER_API_KEY', 'fixture-openrouter')
    monkeypatch.setattr('sgi.consultation.configured_providers', lambda folder: [provider])
    return provider


def test_qualified_chat_route_is_eligible_but_not_tested(tmp_path, chat_provider, monkeypatch):
    monkeypatch.setattr('sgi.cloud_hybrid.chat_eligible',
                        lambda provider, modality='text', folder=None: True)
    observed = states(tmp_path / 'portal')
    assert observed['text'] == 'eligible'
    assert observed['json'] == 'eligible'
    assert observed['vision'] == 'unavailable'
    reason = modality_status(tmp_path / 'portal')['availability']['vision']['reason']
    assert 'custo zero' in reason


def test_configured_but_unqualified_route_fails_closed(tmp_path, chat_provider, monkeypatch):
    monkeypatch.setattr('sgi.cloud_hybrid.chat_eligible',
                        lambda provider, modality='text', folder=None: False)
    result = modality_status(tmp_path / 'portal')
    observed = {name: item['state'] for name, item in result['availability'].items()}
    assert observed['text'] == 'unavailable'
    assert observed['json'] == 'unavailable'
    assert 'custo zero' in result['availability']['text']['reason']
