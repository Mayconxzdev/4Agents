"""Portas de segurança da produção audiovisual (não confundir sinal com fala)."""
from __future__ import annotations

import sys
from unittest.mock import patch

import pytest

from sgi import course_multimedia as av


def test_nao_inventa_idioma_sem_transcricao(monkeypatch, tmp_path):
    monkeypatch.setattr(av, "verify_wav_is_intelligible_speech", lambda *args: True)
    if "faster_whisper" in sys.modules:
        monkeypatch.delitem(sys.modules, "faster_whisper")
    assert av.verify_wav_is_portuguese_br(tmp_path / "sem_asr.wav") is False


def test_nao_inventa_correspondencia_ao_roteiro_sem_transcricao(monkeypatch, tmp_path):
    monkeypatch.setattr(av, "verify_wav_is_real_speech", lambda *args: True)
    if "faster_whisper" in sys.modules:
        monkeypatch.delitem(sys.modules, "faster_whisper")
    assert av.verify_wav_matches_script(tmp_path / "sem_asr.wav", "Treinamento NR-12") is False


def test_roteador_tts_exige_preco_verificado_e_cota(monkeypatch, tmp_path):
    from sgi import consultation
    base = {
        "name": "externo",
        "local": False,
        "capabilities": ["tts"],
        "model": "modelo-tts",
        "key_env": "TEST_KEY",
        "base_url": "https://tts.invalid",
        "quota_limit": 100,
        "quota_used": 0,
    }
    monkeypatch.setattr(consultation, "configured_providers", lambda *_: [base])
    monkeypatch.setattr(av, "get_secret", lambda *_: "CHAVE_TESTE")
    assert av._cloud_tts_providers(str(tmp_path)) == []
    base["cost_per_char"] = 0
    assert av._cloud_tts_providers(str(tmp_path)) == []
    base["tts_zero_cost_verified"] = True
    assert len(av._cloud_tts_providers(str(tmp_path))) == 1
    base["quota_limit"] = 0
    assert av._cloud_tts_providers(str(tmp_path)) == []


def test_tts_direto_nao_envia_com_preco_desconhecido(monkeypatch, tmp_path):
    import httpx

    def proibido(*args, **kwargs):
        raise AssertionError("Uma chamada HTTP não autorizada foi realizada")

    monkeypatch.setattr(httpx, "Client", proibido)
    prov = [{
        "name": "teste",
        "base_url": "https://tts.invalid",
        "key": "nao-real",
        "capabilities": ["tts"],
        "model": "tts-demo",
        "quota_limit": 10,
    }]
    with pytest.raises(RuntimeError):
        av._synthesize_wav_cloud_tts(
            "Não enviar", tmp_path / "saida.wav", prov,
            allow_external=True,
            data_classification="public",
            consent=False,
        )


def test_documento_privado_nunca_vai_para_tts_nuvem(tmp_path):
    with pytest.raises(RuntimeError, match="públicos"):
        av._synthesize_wav_cloud_tts(
            "Documento interno", tmp_path / "saida.wav", [],
            allow_external=True,
            data_classification="local",
            consent=True,
        )


def test_video_com_fallback_silencioso_nao_e_declarado_narrado(monkeypatch):
    monkeypatch.setattr(av.shutil, "which", lambda binary: "ffmpeg" if binary == "ffmpeg" else None)
    monkeypatch.setattr(av, "render_slide_frame_png", lambda **kwargs: b"PNG-TESTE")
    monkeypatch.setattr(av, "synthesize_wav_batch", lambda *args, **kwargs: [(3.0, "silent_timed_wav")])
    result = av.build_course_video_mp4(
        {"title": "Curso de segurança"},
        [{"spoken_text": "Conteúdo real do curso", "slide_title": "Aula"}],
        "Empresa fictícia", {},
    )
    assert result["available"] is False
    assert result["mp4_bytes"] is None
    assert result["narration_verified"] is False


def test_video_com_tom_nao_e_declarado_narrado(monkeypatch):
    monkeypatch.setattr(av.shutil, "which", lambda binary: "ffmpeg" if binary == "ffmpeg" else None)
    monkeypatch.setattr(av, "render_slide_frame_png", lambda **kwargs: b"PNG-TESTE")
    monkeypatch.setattr(av, "synthesize_wav_batch", lambda *args, **kwargs: [(3.0, "ffmpeg_tone")])
    result = av.build_course_video_mp4(
        {"title": "Curso de segurança"},
        [{"spoken_text": "Conteúdo real do curso", "slide_title": "Aula"}],
        "Empresa fictícia", {},
    )
    assert result["available"] is False
    assert result["mp4_bytes"] is None


def test_tts_nuvem_inacessivel_ate_com_consentimento_e_preco_zero(monkeypatch, tmp_path):
    """Vídeo narrado está fora do freela: nenhuma rede, mesmo em chamadas diretas."""
    import httpx

    def network_forbidden(*args, **kwargs):
        raise AssertionError("TTS cloud fora do escopo tentou abrir HTTP")

    monkeypatch.setattr(httpx, "Client", network_forbidden)
    provider = [{
        "name": "simulacao",
        "base_url": "https://tts.invalid",
        "key": "fake",
        "model": "modelo-tts",
        "capabilities": ["tts"],
        "cost_per_char": 0,
        "tts_zero_cost_verified": True,
        "quota_limit": 10000,
        "quota_used": 0,
    }]
    with pytest.raises(RuntimeError, match="desabilitado"):
        av._synthesize_wav_cloud_tts(
            "Conteúdo público autorizado, somente para teste",
            tmp_path / "nunca.wav",
            provider,
            allow_external=True,
            data_classification="public",
            consent=True,
        )
    assert not (tmp_path / "nunca.wav").exists()
