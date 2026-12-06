"""Verificação N3 de narração: idioma + roteiro por ASR local independente."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

from sgi import asr_local


def _video(tmp_path: Path) -> Path:
    f = tmp_path / "clipe.mp4"
    f.write_bytes(b"\x00" * 2048)
    return f


def _asr_env(monkeypatch, tmp_path: Path):
    py = tmp_path / "python.exe"
    py.write_bytes(b"fake")
    model = tmp_path / "model"
    model.mkdir()
    for filename in ("model.bin", "config.json", "tokenizer.json"):
        (model / filename).write_bytes(b"fake")
    monkeypatch.setenv("SGI_ASR_PYTHON", str(py))
    monkeypatch.setenv("SGI_ASR_MODEL_DIR", str(model))


def _result(text: str, *, language="pt", confidence=0.98):
    return SimpleNamespace(
        returncode=0,
        stdout=json.dumps({
            "language": language,
            "language_probability": confidence,
            "text": text,
        }, ensure_ascii=False).encode("utf-8"),
        stderr=b"",
    )


def test_asr_nao_configurado_falha_fechado(monkeypatch, tmp_path):
    monkeypatch.delenv("SGI_ASR_PYTHON", raising=False)
    monkeypatch.delenv("SGI_ASR_MODEL_DIR", raising=False)
    assert asr_local.configured() is False
    outcome = asr_local.verify_narration(_video(tmp_path), "Bem-vindos ao curso de segurança")
    assert outcome["verified"] is False


def test_comparacao_textual_aceita_acentos_e_pequenas_variacoes():
    expected = "Bem-vindos ao treinamento de segurança do trabalho. Identifique os riscos e medidas preventivas."
    actual = "Bem vindos ao treinamento de seguranca do trabalho identifique riscos e medidas preventivas"
    score = asr_local.compare_transcript(actual, expected)
    assert score["matched"] is True
    assert score["word_recall"] >= 0.70
    assert score["similarity"] >= 0.75


def test_comparacao_rejeita_discurso_nao_relacionado():
    score = asr_local.compare_transcript(
        "Pense nas frutas e cozinhe arroz com água.",
        "Treinamento sobre segurança em máquinas, bloqueio de energia e prevenção de acidentes.",
    )
    assert score["matched"] is False


def test_asr_aceita_fala_em_portugues_que_corresponde_ao_roteiro(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    expected = "Hoje vamos aprender a reconhecer riscos e aplicar medidas preventivas."
    transcript = "Hoje vamos aprender a reconhecer riscos e aplicar medidas preventivas."
    def fake_run(args, **kwargs):
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        assert expected not in args  # roteiro não é enviado em argumentos ao worker
        return _result(transcript)
    monkeypatch.setattr(asr_local.subprocess, "run", fake_run)
    status = asr_local.verify_narration(_video(tmp_path), expected)
    assert status["verified"] is True
    assert status["language"] == "pt"
    assert status["language_probability"] == 0.98
    assert "text" not in status  # não persistir transcrição do cliente


def test_asr_rejeita_idioma_errado(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        asr_local.subprocess, "run",
        lambda *_a, **_k: _result("Hoje vamos aprender segurança", language="en", confidence=.97),
    )
    assert asr_local.verify_narration(_video(tmp_path), "Hoje vamos aprender segurança")["verified"] is False


def test_asr_rejeita_ruido_ou_tom_sem_texto(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        asr_local.subprocess, "run",
        lambda *_a, **_k: _result("", language="pt", confidence=.95),
    )
    assert asr_local.verify_narration(_video(tmp_path), "A segurança depende de medidas preventivas")["verified"] is False


def test_asr_rejeita_transcricao_divergente(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        asr_local.subprocess, "run",
        lambda *_a, **_k: _result("Vamos preparar sopa de legumes para o almoço"),
    )
    assert asr_local.verify_narration(_video(tmp_path), "A segurança depende de medidas preventivas e isolamento")["verified"] is False


def test_asr_rejeita_erro_externo(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    monkeypatch.setattr(asr_local.subprocess, "run", lambda *_a, **_k: SimpleNamespace(returncode=1, stdout=b"",stderr=b"failure"))
    status = asr_local.verify_narration(_video(tmp_path), "Um roteiro válido para verificar")
    assert status["verified"] is False
    assert status["reason"] == "ASR externo falhou"


def test_asr_valida_integridade_das_entradas(monkeypatch, tmp_path):
    _asr_env(monkeypatch, tmp_path)
    assert asr_local.verify_narration(tmp_path / "ausente.mp4", "Roteiro de teste")["verified"] is False
    assert asr_local.verify_narration(_video(tmp_path), "")["verified"] is False
