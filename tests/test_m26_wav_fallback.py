"""Regressão do GitHub Windows Runner: sem FFmpeg, tamanho do WAV não indica voz."""
from __future__ import annotations

from math import sin, pi
from struct import pack
import wave

import pytest

from sgi import course_multimedia as audio


@pytest.fixture
def without_ffmpeg(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda command: None)


def test_silent_16_bit_wav_rejected_without_ffmpeg(without_ffmpeg, tmp_path):
    path = tmp_path / "silent.wav"
    audio._write_silent_wav(path, 3.0)
    assert path.stat().st_size > 2000
    assert not audio.verify_wav_is_not_silent(path)
    assert not audio.verify_wav_has_speech(path)
    assert audio.classify_audio_quality(path)["level"] == 1


def test_real_signal_detected_without_ffmpeg_but_not_claimed_speech(without_ffmpeg, tmp_path):
    path = tmp_path / "sine.wav"
    sample_rate = 16000
    samples = b"".join(
        pack("<h", round(15000 * sin(2 * pi * 440 * frame / sample_rate)))
        for frame in range(sample_rate)
    )
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(samples)
    assert audio.verify_wav_is_not_silent(path)
    assert not audio.verify_wav_has_speech(path)


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_pcm_sample_widths_do_not_mistake_silence_for_sound(without_ffmpeg, tmp_path, width):
    path = tmp_path / f"silent-{width * 8}bit.wav"
    frames = bytes([128]) * 1600 if width == 1 else bytes(width * 1600)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(width)
        output.setframerate(1600)
        output.writeframes(frames)
    assert path.stat().st_size > 1000
    assert not audio.verify_wav_is_not_silent(path)


def test_corrupted_pcm_header_fails_closed(without_ffmpeg, tmp_path):
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"RIFF" + bytes(4) + b"WAVE" + bytes(2500))
    assert not audio.verify_wav_is_not_silent(path)


def test_ffmpeg_without_volume_measurement_fails_closed(monkeypatch, tmp_path):
    class FakeProcess:
        stdout = b""
        stderr = b"ffmpeg: invalid volume data"
    monkeypatch.setattr(audio.subprocess, "run", lambda *args, **kwargs: FakeProcess())
    path = tmp_path / "silent.wav"
    audio._write_silent_wav(path, 1.0)
    assert not audio.verify_wav_is_not_silent(path, ffmpeg_bin="ffmpeg-mock")
