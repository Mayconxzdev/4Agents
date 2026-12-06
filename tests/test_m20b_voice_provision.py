"""Capacidade de voz opcional detectada sem variáveis globais nem dados privados."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sgi import voice_config, tts_local, asr_local


@pytest.fixture
def config_file(monkeypatch, tmp_path):
    path = tmp_path / "config.json"
    monkeypatch.setenv("SGI_VOICE_CONFIG_PATH", str(path))
    for key in (
        "SGI_TINY_VOCA_HOME", "SGI_TINY_VOCA_PYTHON",
        "SGI_ESPEAK_NG_BIN", "SGI_ASR_PYTHON", "SGI_ASR_MODEL_DIR",
    ):
        monkeypatch.delenv(key, raising=False)
    return path


def test_voice_config_ausente_nao_cria_dependencias(config_file):
    assert voice_config.load_voice_config() == {}
    assert tts_local.configured() is False
    assert asr_local.configured() is False


def test_config_corrompida_falha_fechado(config_file):
    for bad in ('{', '{"schema_version":0,"python":"program.exe"}',
                '{"schema_version":1,"python":null}'):
        config_file.write_text(bad, encoding="utf-8")
        assert not voice_config.load_voice_config().get("python")


def test_config_muito_grande_e_ignorada(config_file):
    config_file.write_text(" " * 16400 + '{}', encoding="utf-8")
    assert voice_config.load_voice_config() == {}


def test_config_com_bom_versao_e_caminhos(config_file):
    data = {
        "schema_version": 1,
        "python": r"C:\Voice\venv\python.exe",
        "model_root": r"C:\Voice\source",
        "espeak": r"C:\Voice\espeak-ng.exe",
        "asr_model": r"C:\Voice\asr",
        "secret_api_key": "NUNCA",
    }
    config_file.write_text("\ufeff" + json.dumps(data), encoding="utf-8")
    cfg = voice_config.load_voice_config()
    assert cfg["python"] == data["python"]
    assert "secret_api_key" not in cfg
    assert voice_config.voice_path("asr_model", "SGI_ASR_MODEL_DIR") == data["asr_model"]


def test_variavel_sessao_tem_precedencia_sobre_config(monkeypatch, config_file):
    config_file.write_text('{"schema_version":1,"python":"persistido"}', encoding="utf-8")
    monkeypatch.setenv("SGI_TINY_VOCA_PYTHON", "explicito")
    assert voice_config.voice_path("python", "SGI_TINY_VOCA_PYTHON") == "explicito"


def test_detecta_neural_e_asr_via_config_persistida(config_file, tmp_path):
    source = tmp_path / "source"
    model = source / "model"
    model.mkdir(parents=True)
    (source / "speak.py").write_text("print('modelo de teste')", encoding="utf-8")
    (model / "tiny-voca-ptbr.onnx").write_bytes(b"modelo ficticio")
    py = tmp_path / "python.exe"
    py.write_bytes(b"placeholder")
    espeak = tmp_path / "espeak-ng.exe"
    espeak.write_bytes(b"placeholder")
    asr = tmp_path / "asr"
    asr.mkdir()
    for filename in ("model.bin", "config.json", "tokenizer.json"):
        (asr / filename).write_bytes(b"fixture")
    config_file.write_text(json.dumps({
        "schema_version": 1, "model_root": str(source),
        "python": str(py), "espeak": str(espeak), "asr_model": str(asr),
    }), encoding="utf-8")
    assert tts_local.configured() is True
    assert asr_local.configured() is True
    with pytest.raises(RuntimeError, match="manifesto"):
        tts_local.synthesize_ptbr_local("Testar integridade", tmp_path / "test.wav")


def test_config_persistida_nao_ativa_asr_sem_pesos(config_file, tmp_path):
    py = tmp_path / "python.exe"
    py.write_bytes(b"fixture")
    config_file.write_text(json.dumps({
        "schema_version": 1, "python": str(py), "asr_model": str(tmp_path),
    }), encoding="utf-8")
    assert asr_local.configured() is False


def test_opcao_presente_na_interface_windows(tmp_path, monkeypatch):
    import sys
    if sys.platform != 'win32':
        pytest.skip('Interface Windows requer ambiente desktop e PySide6')
    pytest.importorskip('PySide6')
    from native_main import Window
    from sgi.native_service import Service
    from PySide6.QtWidgets import QPushButton, QApplication, QCheckBox

    monkeypatch.setenv("PORTAL_SGI_DATA", str(tmp_path / "data"))
    # Não iniciar discovery de IA em thread durante a simples inspeção da UI.
    monkeypatch.setattr(Window, "async_run", lambda self, *args, **kwargs: None)
    app = QApplication.instance() or QApplication([])
    service = Service(tmp_path / "dados")
    window = None
    try:
        window = Window(service)
        window.settings()
        actions = window.findChildren(QPushButton)
        voice_button = next(b for b in actions if b.text() == 'Preparar voz pt-BR gratuitamente')
        assert callable(window.open_voice_setup)
        # Vídeo narrado está fora do freela; o botão é extra avançado, nunca obrigatório.
        assert voice_button.parentWidget().isHidden() is True
        advanced = next(c for c in window.findChildren(QCheckBox) if 'Mostrar opções técnicas avançadas' in c.text())
        advanced.setChecked(True)
        assert voice_button.parentWidget().isHidden() is False
    finally:
        if window is not None:
            window.close()
        app.processEvents()
        service.close()
