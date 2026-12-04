import json
from types import SimpleNamespace

import httpx
import pytest


def test_probe_needs_explicit_confirmation_and_a_qualified_configuration(tmp_path, monkeypatch):
    from sgi.cloud_probe import run_synthetic_probe

    calls = []
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(calls.append), **kwargs)
    with pytest.raises(ValueError, match='Confirme'):
        run_synthetic_probe(tmp_path, 'json', confirmed=False, client_factory=factory)
    with pytest.raises(ValueError, match='Configure'):
        run_synthetic_probe(tmp_path, 'json', confirmed=True, client_factory=factory)
    assert calls == []


def test_synthetic_json_probe_is_free_and_never_persists_key_or_response(tmp_path, monkeypatch):
    from sgi.cloud_probe import read_synthetic_probes, run_synthetic_probe
    from sgi.consultation import configured_providers

    key = 'probe-test-secret-please-never-store'
    monkeypatch.setenv('OPENROUTER_API_KEY', key)
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)
    provider, = configured_providers(tmp_path)
    requests = []

    def respond(request):
        requests.append(request)
        body = json.loads(request.content)
        assert request.url.host == 'openrouter.ai'
        assert body['model'] == provider['model']
        assert body['provider']['max_price']['image'] == 0
        assert body['provider']['zdr'] is True
        assert key not in request.content.decode()
        return httpx.Response(200, json={
            'model': provider['model'],
            'choices': [{'message': {'content': '{"code":"SGI-7315"}'}}],
            'usage': {'total_tokens': 100, 'cost': 0},
        })

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(respond), **kwargs)
    receipt = run_synthetic_probe(tmp_path, 'json', confirmed=True, client_factory=factory)
    assert receipt['state'] == 'tested'
    assert receipt['transport'] == 'simulated'
    assert receipt['tokens_reported'] == 100
    assert len(requests) == 1
    assert read_synthetic_probes(tmp_path) == {}
    history = read_synthetic_probes(tmp_path, include_simulated=True)
    assert history['json']['state'] == 'tested'
    raw = (tmp_path / 'cloud_usage.sqlite3').read_bytes()
    assert key.encode() not in raw and b'SGI-7315' not in raw
    monkeypatch.setenv('OPENROUTER_API_KEY', 'second-secret')
    assert read_synthetic_probes(tmp_path, include_simulated=True) == {}


def test_ocr_probe_only_sends_generated_image_and_keeps_quota_guard(tmp_path, monkeypatch):
    from sgi.cloud_probe import run_synthetic_probe

    key = 'diagnostic-fixture-key'
    monkeypatch.setenv('OCR_SPACE_API_KEY', key)
    contents = []

    def respond(request):
        assert str(request.url) == 'https://api.ocr.space/parse/image'
        assert request.headers['apikey'] == key
        contents.append(request.content)
        return httpx.Response(200, json={
            'IsErroredOnProcessing': False,
            'ParsedResults': [{'FileParseExitCode': 1, 'ParsedText': 'PORTAL 7315'}],
        })

    factory = lambda **kwargs: httpx.Client(transport=httpx.MockTransport(respond), **kwargs)
    receipt = run_synthetic_probe(tmp_path, 'ocr', confirmed=True, client_factory=factory)
    assert receipt['state'] == 'tested'
    assert len(contents) == 1 and b'\x89PNG' in contents[0]
    assert key.encode() not in contents[0] and b'filename="documento.png"' in contents[0]


def test_gui_tester_confirms_and_runs_async_without_model_selection(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from native_main import Window
    from native_review_ui import ai_setup_wizard
    from sgi.native_service import Service

    app = QApplication.instance() or QApplication([])
    service = Service(tmp_path)
    # Isolate the startup scan: let the Qt worker complete before mocking the
    # wizard's separate asynchronous operation. Otherwise closeEvent opens a
    # modal warning and the headless test hangs.
    from time import monotonic, sleep
    monkeypatch.setattr(service, 'discover_ai', lambda *a, **kw: [])
    window = Window(service)
    deadline = monotonic() + 5
    while window.pending and monotonic() < deadline:
        app.processEvents()
        sleep(.01)
    assert not window.pending, 'startup worker did not settle'
    pending = []
    confirmed = []
    monkeypatch.setattr(window, 'async_run', lambda work, done, *_: pending.append((work, done)))
    monkeypatch.setattr(service, 'cloud_test_synthetic',
                        lambda modality, *, confirmed=False: {
                            'modality': modality, 'state': 'tested', 'latency_ms': 12,
                            'message': f'Resposta confirmada={confirmed}.',
                        })
    try:
        dialog = ai_setup_wizard(window, initial_tab=1)
        monkeypatch.setattr(QMessageBox, 'question',
                            lambda *_a, **_k: confirmed.append('asked') or QMessageBox.No)
        dialog.synthetic_json_button.click()
        assert confirmed == ['asked'] and pending == []
        monkeypatch.setattr(QMessageBox, 'question', lambda *_a, **_k: QMessageBox.Yes)
        dialog.synthetic_json_button.click()
        work, done = pending.pop()
        assert not dialog.synthetic_json_button.isEnabled()
        done(work())
        assert dialog.synthetic_json_button.isEnabled()
        assert 'confirmada=True' in dialog.synthetic_status.text()
        dialog.reject()
        app.processEvents()
    finally:
        window.close()
        service.close()
