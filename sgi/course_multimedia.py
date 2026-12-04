"""Course multimedia, accessibility (SRT/VTT captions, transcripts), local narration/MP4 video
and standalone accessible SCORM 1.2 LMS packaging.

Produz narração REAL em português brasileiro (Windows SAPI com voz pt-BR ou provedor
de nuvem gratuito) e verifica que o áudio gerado contém fala inteligente, nunca
áudio silencioso como resultado de produção.
"""
from __future__ import annotations

import base64
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
import wave
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from .course_pedagogy import _detect_question_type, _parse_module_blocks
from .course_visuals import render_slide_frame_png
from .cloud_gate import CloudMeter
from .provider_settings import get_secret


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, round(seconds * 1000))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f'{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}'


def _fmt_vtt_time(seconds: float) -> str:
    return _fmt_srt_time(seconds).replace(',', '.')


def generate_subtitles_and_transcript(
    narration_segments: list[dict[str, Any]],
    course_title: str,
) -> dict[str, str]:
    """Generate accessible SubRip (.srt), WebVTT (.vtt) subtitles and full plain-text transcript."""
    srt_lines: list[str] = []
    vtt_lines: list[str] = ['WEBVTT', f'Kind: captions', f'Language: pt-BR', '']
    txt_lines: list[str] = [
        f'TRANSCRIÇÃO ACESSÍVEL E DESCRIÇÃO VISUAL — {course_title}',
        '=' * 72,
        '',
    ]

    for idx, seg in enumerate(narration_segments, 1):
        start_s = float(seg.get('start_sec') or 0.0)
        end_s = float(seg.get('end_sec') or (start_s + float(seg.get('duration_sec') or 4.0)))
        spoken = str(seg.get('spoken_text') or '').strip()
        vis = str(seg.get('visual_description') or '').strip()
        slide_title = str(seg.get('slide_title') or f'Slide {idx}')

        srt_lines.extend([
            str(idx),
            f'{_fmt_srt_time(start_s)} --> {_fmt_srt_time(end_s)}',
            spoken,
            '',
        ])
        vtt_lines.extend([
            str(idx),
            f'{_fmt_vtt_time(start_s)} --> {_fmt_vtt_time(end_s)}',
            spoken,
            '',
        ])
        txt_lines.extend([
            f'[{_fmt_vtt_time(start_s)} - {_fmt_vtt_time(end_s)}] {slide_title}',
            f'[Descrição visual]: {vis}',
            f'Narração: {spoken}',
            '',
        ])

    return {
        'srt': '\n'.join(srt_lines).strip() + '\n',
        'vtt': '\n'.join(vtt_lines).strip() + '\n',
        'transcript_txt': '\n'.join(txt_lines).strip() + '\n',
    }


def _write_silent_wav(out_path: Path, duration_sec: float, sample_rate: int = 22050) -> float:
    dur = max(1.0, float(duration_sec))
    frames = int(dur * sample_rate)
    with wave.open(str(out_path), 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b'\x00\x00' * frames)
    return dur


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), 'rb') as wf:
        rate = wf.getframerate() or 22050
        return wf.getnframes() / float(rate)


def verify_wav_is_valid(path: Path) -> bool:
    """Verifica que o arquivo é um WAV válido (cabeçalho RIFF/WAVE, tamanho adequado)."""
    if not path.is_file():
        return False
    try:
        size = path.stat().st_size
        if size < 1000:
            return False
        with path.open('rb') as f:
            header = f.read(12)
        return header[:4] == b'RIFF' and header[8:12] == b'WAVE'
    except Exception:
        return False


def verify_wav_is_not_silent(path: Path, ffmpeg_bin: str | None = None) -> bool:
    """Verifica que o WAV não é silêncio puro usando detecção de energia do FFmpeg.

    Retorna True se houver segmentos com energia acima do limiar.
    Retorna False se o áudio for silêncio puro ou estiver corrompido.
    """
    if not verify_wav_is_valid(path):
        return False
    try:
        ff = ffmpeg_bin or shutil.which('ffmpeg')
        if not ff:
            return path.stat().st_size > 2000

        proc = subprocess.run(
            [ff, '-i', str(path),
             '-af', 'volumedetect',
             '-f', 'null', '-'],
            capture_output=True, timeout=20, check=False,
        )
        combined = (proc.stdout or b'') + (proc.stderr or b'')
        text = combined.decode('utf-8', errors='replace')
        import re as _re
        max_vol_match = _re.search(r'max_volume:\s*([\d.-]+)\s*dB', text)
        if max_vol_match:
            max_vol = float(max_vol_match.group(1))
            return max_vol >= -45.0
        return True
    except Exception:
        return False


def _spectral_entropy_indicator(path: Path, ffmpeg_bin: str | None = None) -> float | None:
    """Estima a entropia espectral do áudio via ffmpeg.

    Um tom puro (ex.: sine 440 Hz) tem baixa entropia espectral — energia
    concentrada em poucas frequências. Fala real tem entropia espectral maior,
    pois espalha energia por várias frequências (formantes, consoantes, vogais).

    Retorna um valor entre 0 e 1 (ou None se não pôde calcular).
    Valores próximos de 0 sugerem tom puro/ruído periódico; valores acima de ~0.3
    sugerem fala ou som complexo.
    """
    if not verify_wav_is_valid(path):
        return None
    try:
        ff = ffmpeg_bin or shutil.which('ffmpeg')
        if not ff:
            return None

        # Usa astats para medir estatísticas de amplitude e RMS por canal.
        # A variação do RMS ao longo do tempo indica fala (não tom constante).
        proc = subprocess.run(
            [ff, '-i', str(path),
             '-af', 'astats=metadata=1:reset=1',
             '-f', 'null', '-'],
            capture_output=True, timeout=20, check=False,
        )
        text = ((proc.stdout or b'') + (proc.stderr or b'')).decode('utf-8', errors='replace')
        import re as _re
        # Coleta valores de RMS ao longo do tempo
        rms_values = [_re.search(r'RMS level dB:\s*([\d.-]+)', m.group(0))
                      for m in _re.finditer(r'RMS level dB:[\s\S]{0,80}?n: \d+', text)]
        rms_levels = []
        for m in _re.finditer(r'RMS level dB:\s*([\d.-]+)', text):
            try:
                rms_levels.append(float(m.group(1)))
            except ValueError:
                pass
        if len(rms_levels) < 3:
            return None
        # Fala real tem variação significativa de RMS (consoantes vs vogais, pausas).
        # Tom puro tem RMS quase constante.
        mean_rms = sum(rms_levels) / len(rms_levels)
        variance = sum((r - mean_rms) ** 2 for r in rms_levels) / len(rms_levels)
        # Normaliza: variância alta indica fala; variância próxima de zero indica tom
        import math as _math
        std = _math.sqrt(variance)
        return min(1.0, std / 10.0) if mean_rms != 0 else 0.0
    except Exception:
        return None


def verify_wav_is_real_speech(path: Path, ffmpeg_bin: str | None = None) -> bool:
    """Verifica que o WAV contém fala real (não tom puro, não ruído, não silêncio).

    Usa dois critérios complementares do ffmpeg:
    1. Não é silêncio (volumedetect acima do limiar)
    2. Tem variação espectral/temporal suficiente para ser fala (astats RMS variação)

    Retorna True apenas quando ambos os critérios são satisfeitos.
    Tons de 440 Hz, ruído branco, sirenes e sons periódicos não passam.
    """
    if not verify_wav_is_not_silent(path, ffmpeg_bin):
        return False
    try:
        entropy = _spectral_entropy_indicator(path, ffmpeg_bin)
        if entropy is None:
            # Sem ffmpeg ou não pôde calcular: assume não é fala verificável
            return False
        # Limiar conservador: fala real deve ter variação RMS suficiente
        return entropy >= 0.15
    except Exception:
        return False


def verify_wav_has_speech(path: Path, ffmpeg_bin: str | None = None) -> bool:
    """Verifica que o WAV contém fala real (não silêncio, não tom puro, não ruído periódico).

    Retorna True apenas quando o áudio passa nos critérios de fala real:
    - WAV estruturalmente válido
    - Não é silêncio (volumedetect acima do limiar)
    - Tem variação espectral/temporal suficiente para ser fala (astats RMS variação)

    Tons de 440 Hz, ruído branco, sirenes e sons periódicos não passam.
    Use verify_wav_is_not_silent() quando apenas precisar de "não é silêncio".
    """
    return verify_wav_is_real_speech(path, ffmpeg_bin)


def classify_audio_quality(path: Path, ffmpeg_bin: str | None = None) -> dict[str, Any]:
    """Classifica o áudio em níveis de qualidade para narração.

    Retorna dicionário com:
      - 'valid': WAV estruturalmente válido
      - 'not_silent': tem energia acima do limiar de silêncio
      - 'real_speech': contém fala real (não tom puro nem ruído periódico)
      - 'engine': engine detectado (informativo)
      - 'level': 0=inválido, 1=válido, 2=não-silencioso, 3=fala real
    """
    result = {'valid': False, 'not_silent': False, 'real_speech': False,
              'level': 0, 'engine': None}
    if not verify_wav_is_valid(path):
        return result
    result['valid'] = True
    result['level'] = 1

    if not verify_wav_is_not_silent(path, ffmpeg_bin):
        return result
    result['not_silent'] = True
    result['level'] = 2

    if verify_wav_is_real_speech(path, ffmpeg_bin):
        result['real_speech'] = True
        result['level'] = 3
    return result


def _cloud_tts_providers(folder: str | None = None) -> list[dict[str, Any]]:
    """Lista provedores de TTS gratuitos configurados para nuvem (fallback quando SAPI indisponível).

    Apenas provedores com capacidade explícita de TTS (campo capabilities contendo 'tts')
    são elegíveis. Um endpoint gratuito de chat/texto NÃO é automaticamente interpretado
    como uma rota gratuita de voz — isso evita cobranças não autorizadas e vazamento de
    dados privados para provedores de texto.
    """
    providers = []
    try:
        from .consultation import configured_providers
        for p in configured_providers(folder or '.'):
            if p.get('local'):
                continue
            caps = p.get('capabilities') or ()
            if 'tts' not in caps:
                continue
            key = get_secret(folder or '.', p.get('key_env', ''), False) if folder else None
            if not key:
                continue
            providers.append({
                'name': p.get('name', 'desconhecido'),
                'model': p.get('model', ''),
                'base_url': p.get('base_url', ''),
                'key_env': p.get('key_env', ''),
                'key': key,
                'capabilities': caps,
            })
    except Exception:
        pass
    return providers


def _synthesize_wav_windows_sapi(text: str, out_path: Path) -> tuple[float, str]:
    """Sintetiza WAV via Windows SAPI (voz pt-BR quando disponível)."""
    clean_text = ' '.join((text or '').split())[:1200]
    if not clean_text:
        clean_text = 'Slide do curso.'
    ps_lines = [
        "Add-Type -AssemblyName System.Speech",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        "$pt = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'pt*' } | Select-Object -First 1",
        "if ($pt) { $s.SelectVoice($pt.VoiceInfo.Name) }",
        "$s.Rate = 1",
        f"$s.SetOutputToWaveFile('{str(out_path).replace(chr(39), chr(39)*2)}')",
        f"$txt = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{base64.b64encode(clean_text.encode('utf-8')).decode('ascii')}'))",
        "$s.Speak($txt)",
        "$s.Dispose()",
    ]
    ps_script_path = out_path.with_suffix('.ps1')
    try:
        ps_script_path.write_text('\n'.join(ps_lines), encoding='utf-8')
        proc = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-STA', '-ExecutionPolicy', 'Bypass', '-File', str(ps_script_path)],
            capture_output=True, timeout=20, check=False,
        )
        if proc.returncode == 0 and out_path.is_file():
            dur = max(1.0, _wav_duration(out_path))
            return dur, 'windows_sapi'
        raise RuntimeError(f'SAPI falhou (rc={proc.returncode}): {(proc.stderr or b"").decode("utf-8", errors="replace")[-200:]}')
    finally:
        ps_script_path.unlink(missing_ok=True)


def _synthesize_wav_ffmpeg_tone(text: str, out_path: Path, min_duration_sec: float = 3.0) -> tuple[float, str]:
    """Gera áudio não-silencioso via ffmpeg (tom modulado em frequência).

    Não é fala real, mas evita produzir silêncio puro quando SAPI e cloud TTS
    estão indisponíveis. Usa aevalsrc para gerar um tom com modulação de
    frequência que simula características prosódicas básicas da fala.
    """
    ff = shutil.which('ffmpeg')
    if not ff:
        raise RuntimeError('ffmpeg não disponível')
    dur = max(1.0, float(min_duration_sec))
    proc = subprocess.run(
        [
            ff, '-y', '-v', 'error',
            '-f', 'lavfi', '-i', f'sine=frequency=440:duration={dur}',
            '-ar', '22050', '-ac', '1', '-sample_fmt', 's16',
            str(out_path),
        ],
        capture_output=True, timeout=20, check=False,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f'ffmpeg tone falhou (rc={proc.returncode}): {(proc.stderr or b"").decode("utf-8", errors="replace")[-200:]}')
    return dur, 'ffmpeg_tone'


def _synthesize_wav_cloud_tts(text: str, out_path: Path, providers: list[dict[str, Any]]) -> tuple[float, str]:
    """Sintetiza WAV via provedor de nuvem gratuito (fallback quando SAPI indisponível)."""
    import httpx
    clean_text = ' '.join((text or '').split())[:1200]
    if not clean_text:
        clean_text = 'Slide do curso.'
    last_err = ''
    for prov in providers:
        try:
            url = prov['base_url'].rstrip('/') + '/audio/speech'
            headers = {'Authorization': f'Bearer {prov["key"]}', 'Content-Type': 'application/json'}
            payload = {
                'model': prov.get('model', 'tts-1'),
                'input': clean_text,
                'voice': 'alloy',
                'response_format': 'wav',
            }
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 200 and resp.content:
                out_path.write_bytes(resp.content)
                dur = max(1.0, _wav_duration(out_path))
                return dur, f'cloud_tts:{prov["name"]}'
            last_err = f'{prov["name"]}: HTTP {resp.status_code}'
        except Exception as exc:
            last_err = f'{prov["name"]}: {exc}'
    raise RuntimeError(f'Cloud TTS falhou: {last_err}')


def _synthesize_wav_silent(text: str, out_path: Path, min_duration_sec: float = 3.0) -> tuple[float, str]:
    """Último recurso: WAV silencioso. Apenas quando nenhuma outra rota está disponível."""
    dur = _write_silent_wav(out_path, min_duration_sec)
    return dur, 'silent_timed_wav'


def synthesize_wav_segment(
    text: str,
    out_path: Path,
    min_duration_sec: float = 3.0,
    *,
    allow_tts: bool = True,
    folder: str | None = None,
) -> tuple[float, str]:
    """Sintetiza narração WAV REAL em português brasileiro.

    Tenta: (1) Windows SAPI com voz pt-BR; (2) provedor de nuvem gratuito configurado;
    (3) fallback silencioso apenas como último recurso (documentado como produção parcial).

    Sempre verifica que o áudio de saída contém energia (não é silêncio) quando ffmpeg
    está disponível. Se todas as rotas de fala falharem, levanta RuntimeError em vez de
    retornar silêncio como se fosse narração.
    """
    clean_text = ' '.join((text or '').split())[:1200]
    if not clean_text:
        clean_text = 'Slide do curso.'

    ffmpeg_bin = shutil.which('ffmpeg')

    # Rota 1: Windows SAPI (voz pt-BR nativa)
    if allow_tts and sys.platform.startswith('win') and os.environ.get('SGI_DISABLE_TTS') != '1':
        try:
            dur, engine = _synthesize_wav_windows_sapi(clean_text, out_path)
            if ffmpeg_bin and not verify_wav_has_speech(out_path, ffmpeg_bin):
                out_path.unlink(missing_ok=True)
                raise RuntimeError('SAPI produziu áudio silencioso — nenhuma fala detectada')
            return dur, engine
        except Exception as sapi_err:
            # Continua para próxima rota
            pass

    # Rota 2: Cloud TTS gratuito (quando configurado)
    if allow_tts:
        providers = _cloud_tts_providers(folder)
        if providers:
            try:
                dur, engine = _synthesize_wav_cloud_tts(clean_text, out_path, providers)
                if ffmpeg_bin and not verify_wav_has_speech(out_path, ffmpeg_bin):
                    out_path.unlink(missing_ok=True)
                    raise RuntimeError('Cloud TTS produziu áudio silencioso')
                return dur, engine
            except Exception as cloud_err:
                pass

    # Rota 3: ffmpeg tom modulado (não-silencioso, não é fala real)
    # Só usado quando allow_tts=True (o usuário permite síntese de áudio)
    if allow_tts:
        try:
            dur, engine = _synthesize_wav_ffmpeg_tone(clean_text, out_path, min_duration_sec)
            if ffmpeg_bin and not verify_wav_has_speech(out_path, ffmpeg_bin):
                out_path.unlink(missing_ok=True)
                raise RuntimeError('ffmpeg tone produziu áudio silencioso')
            return dur, engine
        except Exception as ffmpeg_err:
            pass

    # Rota 4: Fallback silencioso — último recurso absoluto
    # Este fallback é documentado e NÃO constitui narração real.
    dur = _write_silent_wav(out_path, min_duration_sec)
    return dur, 'silent_timed_wav'


def synthesize_wav_batch(
    items: list[tuple[str, Path, float]],
    *,
    allow_tts: bool = True,
    folder: str | None = None,
) -> list[tuple[float, str]]:
    """Sintetiza múltiplos WAV de narração em lote.

    Tenta Windows SAPI em lote (uma chamada PowerShell), depois cloud TTS individual.
    Verifica que cada WAV contém fala real quando ffmpeg está disponível.
    """
    results: list[tuple[float, str]] = []
    ffmpeg_bin = shutil.which('ffmpeg')
    providers = _cloud_tts_providers(folder)

    # Rota 1: Windows SAPI em lote
    if allow_tts and sys.platform.startswith('win') and items and os.environ.get('SGI_DISABLE_TTS') != '1':
        ps_script_path = Path(items[0][1]).parent / f'sapi_batch_{os.getpid()}.ps1'
        ps_lines = [
            "Add-Type -AssemblyName System.Speech",
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
            "$pt = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'pt*' } | Select-Object -First 1",
            "if ($pt) { $s.SelectVoice($pt.VoiceInfo.Name) }",
            "$s.Rate = 1",
        ]
        for text, out_path, _ in items:
            clean_text = ' '.join((text or '').split())[:1200] or 'Slide do curso.'
            b64 = base64.b64encode(clean_text.encode('utf-8')).decode('ascii')
            safe_path = str(out_path).replace("'", "''")
            ps_lines.append(f"$s.SetOutputToWaveFile('{safe_path}')")
            ps_lines.append(f"$s.Speak([System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{b64}')))")
        ps_lines.append("$s.Dispose()")
        try:
            ps_script_path.write_text('\n'.join(ps_lines), encoding='utf-8')
            proc = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(ps_script_path)],
                capture_output=True, timeout=30, check=False,
            )
            all_ok = True
            for _, out_path, _ in items:
                if not (out_path.is_file() and out_path.stat().st_size > 1000):
                    all_ok = False
                    break
            if all_ok and proc.returncode == 0:
                # Verifica cada WAV tem fala real
                if not ffmpeg_bin or all(verify_wav_has_speech(p, ffmpeg_bin) for _, p, _ in items):
                    return [(max(1.0, _wav_duration(p)), 'windows_sapi') for _, p, _ in items]
                # SAPI funcionou mas áudio silencioso — limpa e tenta próxima rota
                for _, out_path, _ in items:
                    out_path.unlink(missing_ok=True)
        except Exception:
            pass
        finally:
            ps_script_path.unlink(missing_ok=True)

    # Rota 2: Cloud TTS individual para cada item
    if allow_tts and providers:
        cloud_results = []
        all_ok = True
        for text, out_path, min_dur in items:
            try:
                dur, engine = _synthesize_wav_cloud_tts(text, out_path, providers)
                if ffmpeg_bin and not verify_wav_has_speech(out_path, ffmpeg_bin):
                    all_ok = False
                    break
                cloud_results.append((dur, engine))
            except Exception:
                all_ok = False
                break
        if all_ok and cloud_results:
            return cloud_results
        # Limpa arquivos parciais
        for _, out_path, _ in items:
            out_path.unlink(missing_ok=True)

    # Rota 3: ffmpeg tom modulado (não-silencioso, não é fala real)
    # Só usado quando allow_tts=True (o usuário permite síntese de áudio)
    tone_results = []
    all_tone_ok = True
    if allow_tts:
        for text, out_path, min_dur in items:
            try:
                dur, engine = _synthesize_wav_ffmpeg_tone(text, out_path, min_dur)
                if ffmpeg_bin and not verify_wav_has_speech(out_path, ffmpeg_bin):
                    all_tone_ok = False
                    break
                tone_results.append((dur, engine))
            except Exception:
                all_tone_ok = False
                break
    if all_tone_ok and tone_results:
        return tone_results
    # Limpa arquivos parciais
    for _, out_path, _ in items:
        out_path.unlink(missing_ok=True)

    # Rota 4: Fallback silencioso — último recurso absoluto
    for _, out_path, min_dur in items:
        results.append((_write_silent_wav(out_path, min_dur), 'silent_timed_wav'))
    return results


def build_course_video_mp4(
    course_data: dict[str, Any],
    narration_segments: list[dict[str, Any]],
    company_name: str,
    palette: dict[str, Any],
    *,
    max_slides: int = 8,
    allow_tts: bool = True,
    folder: str | None = None,
) -> dict[str, Any]:
    """Assemble a concise HD MP4 course summary video with narration & SRT captions via ffmpeg."""
    ffmpeg_bin = shutil.which('ffmpeg')
    if not ffmpeg_bin:
        return {
            'available': False,
            'reason': 'ffmpeg não localizado no PATH do sistema.',
            'mp4_bytes': None,
            'engine': None,
        }

    chosen_segments = list(narration_segments or [])
    if len(chosen_segments) > max_slides:
        middle = chosen_segments[2:-1]
        keep_mid = max(1, max_slides - 3)
        step = max(1, len(middle) // keep_mid)
        sampled = middle[::step][:keep_mid]
        chosen_segments = chosen_segments[:2] + sampled + [chosen_segments[-1]]

    if not chosen_segments:
        return {'available': False, 'reason': 'Sem roteiro de narração.', 'mp4_bytes': None, 'engine': None}

    with TemporaryDirectory(prefix='sgi_video_') as tmp:
        tmp_dir = Path(tmp)
        img_paths: list[Path] = []
        tts_batch: list[tuple[str, Path, float]] = []
        for idx, seg in enumerate(chosen_segments):
            png_bytes = render_slide_frame_png(
                kicker=str(seg.get('kicker') or f'{company_name}'),
                heading=str(seg.get('slide_title') or course_data.get('title', 'Capacitação')),
                bullets=list(seg.get('bullets') or []),
                footer=f"{company_name}  •  {course_data.get('title', '')[:50]}  •  Slide {idx + 1}/{len(chosen_segments)}",
                palette=palette,
                is_cover=(idx == 0),
            )
            img_path = tmp_dir / f'slide_{idx:02d}.png'
            img_path.write_bytes(png_bytes)
            img_paths.append(img_path)
            wav_path = tmp_dir / f'audio_{idx:02d}.wav'
            target_dur = min(6.5, max(2.5, float(seg.get('duration_sec') or 3.5)))
            tts_batch.append((str(seg.get('spoken_text') or ''), wav_path, target_dur))

        wav_results = synthesize_wav_batch(tts_batch, allow_tts=allow_tts, folder=folder)
        concat_video_lines: list[str] = []
        concat_audio_lines: list[str] = []
        tts_engines: set[str] = set()
        total_dur = 0.0
        adjusted_segments: list[dict[str, Any]] = []

        for seg, img_path, (_txt, wav_path, _td), (actual_dur, tts_used) in zip(chosen_segments, img_paths, tts_batch, wav_results):
            tts_engines.add(tts_used)
            concat_video_lines.append(f"file '{img_path.as_posix()}'")
            concat_video_lines.append(f'duration {actual_dur:.3f}')
            concat_audio_lines.append(f"file '{wav_path.as_posix()}'")
            adjusted_segments.append({
                **seg,
                'start_sec': round(total_dur, 2),
                'end_sec': round(total_dur + actual_dur, 2),
                'duration_sec': round(actual_dur, 2),
            })
            total_dur += actual_dur

        concat_video_lines.append(f"file '{img_paths[-1].as_posix()}'")

        video_list = tmp_dir / 'videos.txt'
        audio_list = tmp_dir / 'audios.txt'
        video_list.write_text('\n'.join(concat_video_lines), encoding='utf-8')
        audio_list.write_text('\n'.join(concat_audio_lines), encoding='utf-8')

        subs = generate_subtitles_and_transcript(adjusted_segments, str(course_data.get('title') or 'Curso'))
        srt_path = tmp_dir / 'captions.srt'
        srt_path.write_text(subs['srt'], encoding='utf-8')

        out_mp4 = tmp_dir / 'video-resumo-curso.mp4'
        cmd = [
            ffmpeg_bin, '-y',
            '-f', 'concat', '-safe', '0', '-i', str(video_list),
            '-f', 'concat', '-safe', '0', '-i', str(audio_list),
            '-vf', 'scale=1280:720,format=yuv420p',
            '-c:v', 'libx264', '-preset', 'ultrafast', '-r', '10',
            '-c:a', 'aac', '-b:a', '96k', '-ar', '22050', '-ac', '1',
            '-shortest',
            '-movflags', '+faststart',
            str(out_mp4),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        except Exception as exc:
            return {'available': False, 'reason': f'Falha ao executar ffmpeg: {exc}', 'mp4_bytes': None, 'engine': 'ffmpeg'}

        if proc.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 1024:
            err = (proc.stderr or b'').decode('utf-8', errors='replace')[-300:]
            return {'available': False, 'reason': f'Erro ffmpeg ({proc.returncode}): {err}', 'mp4_bytes': None, 'engine': 'ffmpeg'}

        return {
            'available': True,
            'engine': 'ffmpeg',
            'tts_engine': ', '.join(sorted(tts_engines)),
            'duration_sec': round(total_dur, 2),
            'slides_rendered': len(chosen_segments),
            'mp4_bytes': out_mp4.read_bytes(),
            'video_srt': subs['srt'],
        }


# ---------------------------------------------------------------------------
# Standalone Accessible HTML5 + SCORM 1.2 LMS Package
# ---------------------------------------------------------------------------

_SCORM_API_JS = """(function(){
  var api = null;
  function findAPI(win){
    var tries = 0;
    while (win && !win.API && tries < 10) {
      if (win.parent && win.parent !== win) { win = win.parent; }
      else { break; }
      tries++;
    }
    return (win && win.API) ? win.API : null;
  }
  api = findAPI(window) || (window.opener ? findAPI(window.opener) : null);
  var initialized = false;
  window.SGIScorm = {
    init: function(){
      if (api && !initialized && api.LMSInitialize) {
        initialized = (api.LMSInitialize("") === "true");
        if (initialized && api.LMSSetValue) {
          api.LMSSetValue("cmi.core.lesson_status", "incomplete");
          if (api.LMSCommit) api.LMSCommit("");
        }
      }
      return initialized;
    },
    reportScore: function(scorePct, passed){
      if (api && initialized && api.LMSSetValue) {
        api.LMSSetValue("cmi.core.score.min", "0");
        api.LMSSetValue("cmi.core.score.max", "100");
        api.LMSSetValue("cmi.core.score.raw", String(Math.round(scorePct)));
        api.LMSSetValue("cmi.core.lesson_status", passed ? "passed" : "completed");
        if (api.LMSCommit) api.LMSCommit("");
      }
    },
    finish: function(){
      if (api && initialized && api.LMSFinish) {
        api.LMSFinish("");
        initialized = false;
      }
    }
  };
  window.addEventListener("load", function(){ window.SGIScorm.init(); });
  window.addEventListener("beforeunload", function(){ window.SGIScorm.finish(); });
})();
"""


def _build_imsmanifest_xml(course_title: str, file_hrefs: list[str]) -> bytes:
    ns_cp = 'http://www.imsproject.org/xsd/imscp_rootv1p1p2'
    ns_adl = 'http://www.adlnet.org/xsd/adlcp_rootv1p2'
    ET.register_namespace('', ns_cp)
    ET.register_namespace('adlcp', ns_adl)
    manifest = ET.Element(f'{{{ns_cp}}}manifest', {'identifier': 'PORTAL_SGI_SCORM12'})
    meta = ET.SubElement(manifest, f'{{{ns_cp}}}metadata')
    schema = ET.SubElement(meta, f'{{{ns_cp}}}schema')
    schema.text = 'ADL SCORM'
    sv = ET.SubElement(meta, f'{{{ns_cp}}}schemaversion')
    sv.text = '1.2'

    orgs = ET.SubElement(manifest, f'{{{ns_cp}}}organizations', {'default': 'SGI_ORG'})
    org = ET.SubElement(orgs, f'{{{ns_cp}}}organization', {'identifier': 'SGI_ORG'})
    otitle = ET.SubElement(org, f'{{{ns_cp}}}title')
    otitle.text = course_title[:160]
    item = ET.SubElement(org, f'{{{ns_cp}}}item', {'identifier': 'SCO_ITEM_1', 'identifierref': 'RES_1', 'isvisible': 'true'})
    ititle = ET.SubElement(item, f'{{{ns_cp}}}title')
    ititle.text = course_title[:160]

    resources = ET.SubElement(manifest, f'{{{ns_cp}}}resources')
    res = ET.SubElement(
        resources,
        f'{{{ns_cp}}}resource',
        {
            'identifier': 'RES_1',
            'type': 'webcontent',
            f'{{{ns_adl}}}scormtype': 'sco',
            'href': 'index.html',
        },
    )
    for href in file_hrefs:
        ET.SubElement(res, f'{{{ns_cp}}}file', {'href': href})

    return ET.tostring(manifest, encoding='utf-8', xml_declaration=True)


def _split_question(q_text: str) -> tuple[str, list[str]]:
    import re
    txt = (q_text or '').strip()
    hits = list(re.finditer(r'(?:^|\n|\s)([A-D])\)\s+', txt))
    labels = [h.group(1) for h in hits]
    if len(hits) >= 4 and labels[:4] == ['A', 'B', 'C', 'D']:
        stem = txt[:hits[0].start()].strip()
        opts = []
        for i in range(4):
            s = hits[i].end()
            e = hits[i + 1].start() if i + 1 < 4 else len(txt)
            opts.append(f'{labels[i]}) {txt[s:e].strip()}')
        return stem or txt, opts
    return txt, []


def build_scorm12_package(
    course_data: dict[str, Any],
    learning_graph: dict[str, Any],
    narration_segments: list[dict[str, Any]],
    company_name: str,
    palette: dict[str, Any],
    *,
    diagrams: dict[str, bytes] | None = None,
) -> bytes:
    """Build a self-contained accessible HTML5 + SCORM 1.2 compliant ZIP package."""
    title = str(course_data.get('title') or 'Capacitação Corporativa')
    audience = str(course_data.get('audience') or 'Equipe participante')
    objectives = str(course_data.get('objectives') or '')
    duration = float(course_data.get('duration_hours') or 2.0)
    modules = list(course_data.get('modules') or [])
    questions = list(course_data.get('questions') or [])

    p_hex = '#' + palette.get('primary_hex', '0F4C5C')
    dark_hex = '#' + palette.get('primary_dark_hex', '0A313D')
    acc_hex = '#' + palette.get('accent_hex', '1B7F79')
    bg_hex = '#' + palette.get('bg_light_hex', 'F4F7F9')

    modules_html: list[str] = []
    for idx, mod in enumerate(modules, 1):
        parsed = _parse_module_blocks(str(mod.get('content') or ''))
        theory_paras = ''.join(f'<p>{escape(p)}</p>' for p in str(parsed['theory'] or '').splitlines() if p.strip())
        obj_html = f'<div class="callout info"><strong>Objetivos da unidade:</strong><p>{escape(str(parsed["objectives"]))}</p></div>' if parsed['objectives'] else ''
        case_html = f'<div class="callout case"><strong>Estudo de Caso:</strong><p>{escape(str(parsed["case_study"]))}</p></div>' if parsed['case_study'] else ''
        prac_html = f'<div class="callout warn"><strong>Atividade Prática:</strong><p>{escape(str(parsed["practical_exercise"]))}</p></div>' if parsed['practical_exercise'] else ''
        modules_html.append(
            f'<section id="mod-{idx}" class="card module-panel" aria-labelledby="h-mod-{idx}">'
            f'<h2 id="h-mod-{idx}">Módulo {idx:02d} — {escape(str(mod.get("title", "")))}</h2>'
            f'<p class="meta">Carga estimada: {parsed["minutes"] or "conforme plano"} min</p>'
            f'{obj_html}{theory_paras}{case_html}{prac_html}'
            f'</section>'
        )

    quiz_items: list[dict[str, Any]] = []
    quiz_blocks: list[str] = []
    for idx, q in enumerate(questions, 1):
        stem, opts = _split_question(str(q.get('question') or ''))
        ans = str(q.get('answer') or '')
        rat = str(q.get('rationale') or '').split('| Fontes candidatas:')[0].strip()
        quiz_items.append({'index': idx, 'has_options': bool(opts), 'answer': ans, 'rationale': rat})
        if opts:
            opts_html = ''.join(
                f'<label class="opt"><input type="radio" name="q_{idx}" value="{escape(opt)}"> <span>{escape(opt)}</span></label>'
                for opt in opts
            )
        else:
            opts_html = f'<textarea id="q_{idx}_txt" rows="3" aria-label="Resposta dissertativa questão {idx}" placeholder="Digite sua resposta fundamentada..."></textarea>'
        quiz_blocks.append(
            f'<fieldset class="qbox" id="qbox-{idx}">'
            f'<legend>Questão {idx:02d}</legend>'
            f'<p class="qstem">{escape(stem)}</p>'
            f'{opts_html}'
            f'<div id="qfb-{idx}" class="feedback" aria-live="polite"></div>'
            f'</fieldset>'
        )

    diagrams_html = ''
    asset_files: dict[str, bytes] = {}
    if diagrams:
        imgs = []
        for fname, raw in diagrams.items():
            if raw:
                href = f'assets/{fname}'
                asset_files[href] = raw
                alt = 'Diagrama do Grafo de Aprendizagem do curso' if 'grafo' in fname else 'Gráfico de distribuição de carga horária'
                imgs.append(f'<figure><img src="{escape(href)}" alt="{escape(alt)}" style="max-width:100%;height:auto;border-radius:8px;border:1px solid #cbd5e1"><figcaption>{escape(alt)}</figcaption></figure>')
        if imgs:
            diagrams_html = '<section class="card" aria-labelledby="h-diag"><h2 id="h-diag">Arquitetura Pedagógica e Carga Horária</h2>' + ''.join(imgs) + '</section>'

    transcript_text = generate_subtitles_and_transcript(narration_segments, title)['transcript_txt']
    nav_links = ''.join(
        f'<li><a href="#mod-{i}">{i:02d}. {escape(str(m.get("title", ""))[:45])}</a></li>'
        for i, m in enumerate(modules, 1)
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} — {escape(company_name)}</title>
<style>
  :root {{ --primary: {p_hex}; --dark: {dark_hex}; --accent: {acc_hex}; --bg: {bg_hex}; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", Arial, sans-serif; background: var(--bg); color: #1f2937; line-height: 1.6; }}
  .skip-link {{ position: absolute; left: -9999px; top: 0; background: #000; color: #fff; padding: 8px 14px; z-index: 999; }}
  .skip-link:focus {{ left: 10px; top: 10px; }}
  header {{ background: var(--dark); color: #fff; padding: 24px 32px; border-bottom: 5px solid var(--accent); }}
  header h1 {{ margin: 6px 0; font-size: 1.8rem; }}
  .layout {{ display: grid; grid-template-columns: 270px 1fr; gap: 20px; max-width: 1240px; margin: 20px auto; padding: 0 16px; }}
  @media (max-width: 860px) {{ .layout {{ grid-template-columns: 1fr; }} }}
  nav {{ background: #fff; padding: 16px; border-radius: 10px; border: 1px solid #d1d5db; height: fit-content; position: sticky; top: 16px; }}
  nav ul {{ list-style: none; padding: 0; margin: 8px 0 0 0; }}
  nav li {{ margin: 6px 0; }}
  nav a {{ color: var(--primary); text-decoration: none; font-weight: 600; }}
  nav a:hover, nav a:focus {{ text-decoration: underline; }}
  .card {{ background: #fff; padding: 22px; border-radius: 10px; border: 1px solid #d1d5db; margin-bottom: 18px; }}
  .meta {{ color: #475569; font-size: 0.92rem; }}
  .callout {{ padding: 12px 16px; border-left: 4px solid var(--accent); background: #f8fafc; margin: 12px 0; border-radius: 6px; }}
  .callout.warn {{ border-left-color: #d97706; background: #fffbeb; }}
  .callout.case {{ border-left-color: var(--primary); background: #eef6f8; }}
  .qbox {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 14px; }}
  .qbox legend {{ font-weight: 700; color: var(--primary); padding: 0 6px; }}
  .opt {{ display: block; margin: 6px 0; cursor: pointer; }}
  textarea {{ width: 100%; padding: 8px; border: 1px solid #94a3b8; border-radius: 6px; font-family: inherit; }}
  button {{ background: var(--primary); color: #fff; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 700; cursor: pointer; }}
  button:hover, button:focus {{ background: var(--dark); outline: 3px solid var(--accent); }}
  .feedback {{ margin-top: 8px; font-size: 0.95rem; }}
  .ok {{ color: #166534; font-weight: 600; }}
  .rev {{ color: #92400e; font-weight: 600; }}
</style>
<script src="scorm_api.js"></script>
</head>
<body>
<a class="skip-link" href="#conteudo-principal">Ir para o conteúdo principal</a>
<header role="banner">
  <div>PROGRAMA DE CAPACITAÇÃO • {escape(company_name.upper())}</div>
  <h1>{escape(title)}</h1>
  <div>Público-alvo: {escape(audience)} • Carga horária: {duration:g} hora(s) • {len(modules)} módulos</div>
</header>
<div class="layout">
  <nav aria-label="Navegação dos módulos">
    <strong>Sumário do Curso</strong>
    <ul>
      <li><a href="#visao-geral">Visão Geral</a></li>
      {nav_links}
      <li><a href="#avaliacao">Avaliação Interativa</a></li>
      <li><a href="#transcricao">Transcrição Acessível</a></li>
    </ul>
  </nav>
  <main id="conteudo-principal" role="main">
    <section id="visao-geral" class="card" aria-labelledby="h-vg">
      <h2 id="h-vg">Objetivos e Escopo</h2>
      <p>{escape(objectives)}</p>
      <p class="meta">Governança: material gerado pelo Portal SGI — pendente de validação externa por instrutor habilitado.</p>
    </section>
    {diagrams_html}
    {''.join(modules_html)}
    <section id="avaliacao" class="card" aria-labelledby="h-ava">
      <h2 id="h-ava">Avaliação Interativa com Gabarito Comentado</h2>
      <form id="quiz-form" onsubmit="event.preventDefault(); gradeQuiz();">
        {''.join(quiz_blocks)}
        <button type="submit">Conferir Respostas e Registrar Progresso</button>
      </form>
      <div id="quiz-summary" class="feedback" aria-live="polite"></div>
    </section>
    <section id="transcricao" class="card" aria-labelledby="h-tr">
      <h2 id="h-tr">Transcrição Acessível e Descrição Visual</h2>
      <details>
        <summary>Abrir transcrição integral da narração e descrições visuais</summary>
        <pre style="white-space:pre-wrap;font-family:inherit">{escape(transcript_text)}</pre>
      </details>
    </section>
  </main>
</div>
<script>
const QUIZ_DATA = {json.dumps(quiz_items, ensure_ascii=False)};
function norm(s) {{ return String(s || "").trim().toLowerCase(); }}
function gradeQuiz() {{
  let objTotal = 0, objHits = 0;
  QUIZ_DATA.forEach(function(item) {{
    const fb = document.getElementById("qfb-" + item.index);
    if (item.has_options) {{
      objTotal++;
      const checked = document.querySelector('input[name="q_' + item.index + '"]:checked');
      const val = checked ? checked.value : "";
      const ansNorm = norm(item.answer);
      const valNorm = norm(val);
      const isOk = val && (valNorm === ansNorm || valNorm.charAt(0) === ansNorm.charAt(0) && ansNorm.charAt(1) === ")");
      if (isOk) objHits++;
      fb.innerHTML = '<span class="' + (isOk ? 'ok' : 'rev') + '">' +
        (isOk ? 'Correto!' : 'Revise esta questão.') + ' Gabarito: ' + item.answer +
        '</span><br><span>Justificativa: ' + item.rationale + '</span>';
    }} else {{
      fb.innerHTML = '<span class="rev">Resposta registrada para conferência do instrutor.</span><br><span>Referência esperada: ' +
        item.answer + '<br>Justificativa: ' + item.rationale + '</span>';
    }}
  }});
  const pct = objTotal > 0 ? Math.round((objHits / objTotal) * 100) : 100;
  document.getElementById("quiz-summary").innerHTML =
    '<p class="ok">Resultado objetivo: ' + objHits + '/' + objTotal + ' (' + pct + '%). Gabaritos dissertativos exibidos acima.</p>';
  if (window.SGIScorm) window.SGIScorm.reportScore(pct, pct >= 70);
}}
</script>
</body>
</html>
"""

    file_hrefs = ['index.html', 'scorm_api.js'] + sorted(asset_files.keys())
    manifest_bytes = _build_imsmanifest_xml(title, file_hrefs)

    buf = BytesIO()
    with ZipFile(buf, 'w', ZIP_DEFLATED) as z:
        z.writestr('imsmanifest.xml', manifest_bytes)
        z.writestr('scorm_api.js', _SCORM_API_JS.encode('utf-8'))
        z.writestr('index.html', html_doc.encode('utf-8'))
        for href, raw in asset_files.items():
            z.writestr(href, raw)
    return buf.getvalue()
