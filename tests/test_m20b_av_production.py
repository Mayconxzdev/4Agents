"""Missão 20B — Produção audiovisual.

Valida geração de vídeo MP4 do curso (ffmpeg), roteiro de narração sincronizado,
legendas SRT/VTT, áudio WAV offline (SAPI/silencioso), pacote SCORM 1.2 de vídeo
e sincronização de áudio com slides.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import sys

from sgi.course_multimedia import (
    build_course_video_mp4,
    generate_subtitles_and_transcript,
    synthesize_wav_batch,
    build_scorm12_package,
)
from sgi.course_pedagogy import build_learning_graph, build_narration_script, resolve_course_branding


_COMPANY = SimpleNamespace(name='Acme Indústria Ltda')


# ---------------------------------------------------------------------------
# Roteiro de narração sincronizado
# ---------------------------------------------------------------------------

def test_build_narration_script_for_video():
    course_data = {
        'title': 'Treinamento NR-12',
        'duration_hours': 1.0,
        'audience': 'operacional',
        'modules': [
            {'title': 'M1 - Segurança em máquinas', 'minutes': 30},
            {'title': 'M2 - EPI e proteção', 'minutes': 30},
        ],
        'questions': [],
    }
    script = build_narration_script(course_data, _COMPANY)
    assert isinstance(script, list)
    assert len(script) >= 1
    for seg in script:
        assert 'start_sec' in seg
        assert 'end_sec' in seg
        assert 'duration_sec' in seg
        assert 'spoken_text' in seg


# ---------------------------------------------------------------------------
# Legendas SRT/VTT + transcrição
# ---------------------------------------------------------------------------

def test_generate_subtitles_for_video():
    segments = [
        {'start_sec': 0.0, 'end_sec': 5.0, 'duration_sec': 5.0,
         'spoken_text': 'Bem-vindo ao treinamento de segurança.', 'visual_description': 'Slide de abertura', 'slide_title': 'Abertura'},
        {'start_sec': 5.0, 'end_sec': 10.0, 'duration_sec': 5.0,
         'spoken_text': 'Vamos falar sobre proteção de máquinas.', 'visual_description': 'Máquina com proteção', 'slide_title': 'Máquinas'},
    ]
    result = generate_subtitles_and_transcript(segments, 'Treinamento NR-12')
    assert 'WEBVTT' in result['vtt']
    assert '-->' in result['srt']
    assert 'Bem-vindo' in result['transcript_txt']
    assert result['srt'].endswith('\n')


# ---------------------------------------------------------------------------
# Áudio WAV offline (batch)
# ---------------------------------------------------------------------------

def test_synthesize_wav_batch_offline():
    segments = [
        ('Primeira narração do curso.', Path('.sgi_test_data') / 'audio_01.wav', 3.0),
        ('Segunda narração do curso.', Path('.sgi_test_data') / 'audio_02.wav', 3.0),
    ]
    try:
        results = synthesize_wav_batch(segments, allow_tts=False)
        assert len(results) == 2
        for (dur, engine) in results:
            assert dur > 0
            assert engine == 'silent_timed_wav'
        for (_, path, _) in segments:
            assert path.exists()
            assert path.read_bytes()[:4] == b'RIFF'
    finally:
        for (_, path, _) in segments:
            if path.exists():
                path.unlink()


def test_synthesize_wav_real_tts_when_available():
    """Quando SAPI ou outra rota de TTS real está disponível, a narração não deve ser silenciosa nem tom puro.

    O engine deve ser windows_sapi ou cloud_tts — nunca ffmpeg_tone (tom de 440 Hz)
    nem silent_timed_wav (silêncio).

    Se nenhum engine de fala real estiver disponível (sem SAPI funcional, sem cloud TTS
    configurado), o teste verifica que o resultado é silent_timed_wav (último recurso
    documentado) e nunca ffmpeg_tone classificado como fala real.
    """
    segments = [
        ('Narração real em português brasileiro para teste.', Path('.sgi_test_data') / 'audio_real_01.wav', 3.0),
    ]
    try:
        results = synthesize_wav_batch(segments, allow_tts=True)
        assert len(results) == 1
        (dur, engine) = results[0]
        assert dur > 0
        # ffmpeg_tone nunca deve ser aceito como narração real
        assert engine != 'ffmpeg_tone', f'ffmpeg_tone é tom de 440 Hz, não narração real: {engine}'
        path = segments[0][1]
        assert path.exists()
        assert path.read_bytes()[:4] == b'RIFF'
        # O eSpeak NG produz fala real em pt-BR; o método heurístico de
        # energia não substitui uma transcrição independente.
        if engine in ('windows_sapi', 'espeak_ng_ptbr', 'tiny_voca_ptbr_local') or engine.startswith('cloud_tts:'):
            from sgi.course_multimedia import verify_wav_is_not_silent
            ffmpeg_bin = shutil.which('ffmpeg')
            assert verify_wav_is_not_silent(path, ffmpeg_bin), 'Áudio sintetizado está silencioso'
        else:
            assert engine == 'silent_timed_wav', f'Engine inesperado: {engine}'
    finally:
        for (_, path, _) in segments:
            if path.exists():
                path.unlink()


# ---------------------------------------------------------------------------
# Testes negativos: áudio não é fala real
# ---------------------------------------------------------------------------

def test_verify_wav_rejects_pure_tone(tmp_path):
    """Um tom senoidal de 440 Hz não é fala real."""
    from sgi.course_multimedia import (
        verify_wav_is_valid, verify_wav_is_not_silent, verify_wav_has_speech,
        classify_audio_quality,
    )
    import shutil
    ffmpeg_bin = shutil.which('ffmpeg')
    if not ffmpeg_bin:
        pytest.skip('ffmpeg necessário para gerar tom de teste')
    tone_path = tmp_path / 'tone_440.wav'
    subprocess.run(
        [ffmpeg_bin, '-y', '-v', 'error',
         '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3',
         '-ar', '22050', '-ac', '1', '-sample_fmt', 's16',
         str(tone_path)],
        capture_output=True, timeout=20, check=True,
    )
    assert tone_path.is_file()
    assert verify_wav_is_valid(tone_path)
    assert verify_wav_is_not_silent(tone_path, ffmpeg_bin)  # não é silêncio
    assert not verify_wav_has_speech(tone_path, ffmpeg_bin)  # mas não é fala real
    classification = classify_audio_quality(tone_path, ffmpeg_bin)
    assert classification['level'] == 2  # válido + não silencioso, mas não fala real
    assert not classification['real_speech']


def test_verify_wav_rejects_silence(tmp_path):
    """Áudio silencioso não é fala real."""
    from sgi.course_multimedia import (
        verify_wav_is_valid, verify_wav_is_not_silent, verify_wav_has_speech,
        classify_audio_quality, _write_silent_wav,
    )
    import shutil
    ffmpeg_bin = shutil.which('ffmpeg')
    silent_path = tmp_path / 'silent.wav'
    _write_silent_wav(silent_path, 3.0)
    assert silent_path.is_file()
    assert verify_wav_is_valid(silent_path)
    assert not verify_wav_is_not_silent(silent_path, ffmpeg_bin)
    assert not verify_wav_has_speech(silent_path, ffmpeg_bin)
    classification = classify_audio_quality(silent_path, ffmpeg_bin)
    assert classification['level'] == 1  # apenas válido, não é não-silencioso


def test_verify_wav_rejects_invalid_file(tmp_path):
    """Arquivo que não é WAV não passa em nenhuma verificação."""
    from sgi.course_multimedia import (
        verify_wav_is_valid, verify_wav_is_not_silent, verify_wav_has_speech,
        classify_audio_quality,
    )
    import shutil
    ffmpeg_bin = shutil.which('ffmpeg')
    invalid_path = tmp_path / 'not_a_wav.txt'
    invalid_path.write_text('este não é um arquivo de áudio')
    assert not verify_wav_is_valid(invalid_path)
    assert not verify_wav_is_not_silent(invalid_path, ffmpeg_bin)
    assert not verify_wav_has_speech(invalid_path, ffmpeg_bin)
    classification = classify_audio_quality(invalid_path, ffmpeg_bin)
    assert classification['level'] == 0


def test_synthesize_wav_batch_never_returns_tone_as_real_tts(tmp_path):
    """O batch nunca deve retornar ffmpeg_tone como se fosse narração real quando allow_tts=True."""
    from sgi.course_multimedia import synthesize_wav_batch
    segments = [
        ('Texto de teste para narração.', tmp_path / 'audio_neg.wav', 3.0),
    ]
    try:
        results = synthesize_wav_batch(segments, allow_tts=True)
        assert len(results) == 1
        (dur, engine) = results[0]
        # Se não há SAPI nem cloud TTS configurado, o resultado será silent_timed_wav
        # (último recurso), nunca ffmpeg_tone classificado como fala real
        assert engine in ('windows_sapi', 'espeak_ng_ptbr', 'tiny_voca_ptbr_local', 'silent_timed_wav') or engine.startswith('cloud_tts:'), f'Engine inesperado: {engine}'
        if engine == 'ffmpeg_tone':
            pytest.fail('ffmpeg_tone não deve ser usado como narração real')
    finally:
        for (_, path, _) in segments:
            if path.exists():
                path.unlink()


# ---------------------------------------------------------------------------
# Vídeo MP4 do curso (ffmpeg — pode não estar instalado)
# ---------------------------------------------------------------------------

def test_build_course_video_mp4_no_ffmpeg():
    course_data = {
        'title': 'Treinamento NR-12',
        'duration_hours': 1.0,
        'audience': 'operacional',
        'modules': [
            {'title': 'M1 - Segurança', 'minutes': 30},
        ],
        'questions': [],
    }
    palette = resolve_course_branding(_COMPANY, 'operacional')
    lg = build_learning_graph(course_data, sources=[])
    narration = build_narration_script(course_data, _COMPANY)

    result = build_course_video_mp4(course_data, narration, 'Acme Indústria Ltda', palette)
    assert 'available' in result
    if not result['available']:
        # ffmpeg não instalado: documentar como pendente, não regressão
        assert result['mp4_bytes'] is None
        assert 'ffmpeg' in result.get('reason', '').lower() or 'não' in result.get('reason', '').lower()
    else:
        assert result['mp4_bytes'] is not None


# ---------------------------------------------------------------------------
# Pacote SCORM 1.2 de vídeo
# ---------------------------------------------------------------------------

def test_build_scorm12_package_video():
    course_data = {
        'title': 'Treinamento NR-12',
        'audience': 'operacional',
        'duration_hours': 1.0,
        'objectives': 'Operar máquinas com segurança.',
        'modules': [{'title': 'M1', 'minutes': 60}],
        'questions': [],
    }
    lg = build_learning_graph(course_data, sources=[])
    narration = build_narration_script(course_data, _COMPANY)
    palette = resolve_course_branding(_COMPANY, 'operacional')
    diagrams = {'grafo-aprendizagem.png': b'\x89PNG\r\n\x1a\nfake'}

    zip_bytes = build_scorm12_package(course_data, lg, narration, 'Acme Indústria Ltda', palette, diagrams=diagrams)
    assert zip_bytes[:2] == b'PK'
