"""Missão 20B — Produção audiovisual.

Valida geração de vídeo MP4 do curso (ffmpeg), roteiro de narração sincronizado,
legendas SRT/VTT, áudio WAV offline (SAPI/silencioso), pacote SCORM 1.2 de vídeo
e sincronização de áudio com slides.
"""

from __future__ import annotations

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
    """Quando SAPI ou outra rota de TTS está disponível, a narração não deve ser silenciosa."""
    if not sys.platform.startswith('win'):
        pytest.skip('SAPI TTS requer Windows')
    segments = [
        ('Narração real em português brasileiro para teste.', Path('.sgi_test_data') / 'audio_real_01.wav', 3.0),
    ]
    try:
        results = synthesize_wav_batch(segments, allow_tts=True)
        assert len(results) == 1
        (dur, engine) = results[0]
        assert dur > 0
        # O engine não deve ser silent_timed_wav (deve ser windows_sapi, cloud_tts ou ffmpeg_tone)
        assert engine != 'silent_timed_wav', f'Esperado engine de fala real, obteve {engine}'
        path = segments[0][1]
        assert path.exists()
        assert path.read_bytes()[:4] == b'RIFF'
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
