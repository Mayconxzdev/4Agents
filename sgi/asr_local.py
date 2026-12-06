"""Verificação independente de narração por ASR offline e isolado.

Opcional: SGI_ASR_PYTHON aponta para um Python com faster-whisper e PyAV
compatível; SGI_ASR_MODEL_DIR aponta para pesos locais aprovados. Nunca faz
download automático, não envia documentos do cliente nem registra transcrição.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from difflib import SequenceMatcher
from typing import Any

from .voice_config import voice_path


_ASR_SCRIPT = r"""
import json, sys
from faster_whisper import WhisperModel
video, model_dir = sys.argv[1:3]
model = WhisperModel(model_dir, device='cpu', compute_type='int8', local_files_only=True)
segments, info = model.transcribe(video, beam_size=3, vad_filter=True, language=None)
text = ' '.join(part.text for part in segments)
print(json.dumps({
    'language': info.language,
    'language_probability': float(info.language_probability),
    'text': text,
}, ensure_ascii=False))
"""


def configured() -> bool:
    python = voice_path("python", "SGI_ASR_PYTHON")
    model = voice_path("asr_model", "SGI_ASR_MODEL_DIR")
    if not python or not model:
        return False
    root = Path(model).expanduser()
    return (
        Path(python).is_file()
        and root.is_dir()
        and (root / "model.bin").is_file()
        and (root / "config.json").is_file()
        and (root / "tokenizer.json").is_file()
    )


def _words(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(c for c in normalized if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", normalized)


def compare_transcript(transcript: str, expected: str) -> dict[str, float | bool]:
    """Compara palavras e sequência, sem depender apenas do volume do áudio."""
    spoken = _words(transcript)
    script = _words(expected)
    if len(script) < 3 or len(spoken) < 3:
        return {"matched": False, "similarity": 0.0, "word_recall": 0.0}
    script_set = set(script)
    spoken_set = set(spoken)
    recall = len(script_set & spoken_set) / len(script_set)
    similarity = SequenceMatcher(None, " ".join(script), " ".join(spoken)).ratio()
    return {
        "matched": bool(recall >= 0.60 and similarity >= 0.65),
        "similarity": round(similarity, 4),
        "word_recall": round(recall, 4),
    }


def verify_narration(video: Path, expected_text: str, *, timeout: int = 180) -> dict[str, Any]:
    """Homologa PT-BR e correspondência ao roteiro só com ASR independente.

    Falha fechada: um MP4 com AAC, um tom ou WAV não equivale a fala.
    O texto reconhecido fica em memória e não é gravado nos relatórios.
    """
    if not configured():
        return {"verified": False, "reason": "ASR offline não configurado"}
    if not video.is_file() or video.stat().st_size < 1024:
        return {"verified": False, "reason": "Vídeo ausente ou inválido"}
    if not expected_text.strip():
        return {"verified": False, "reason": "Roteiro esperado ausente"}
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_HUB_OFFLINE"] = "1"
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    args = [
        voice_path("python", "SGI_ASR_PYTHON"),
        "-c", _ASR_SCRIPT,
        str(video.resolve()),
        str(Path(voice_path("asr_model", "SGI_ASR_MODEL_DIR")).resolve()),
    ]
    try:
        proc = subprocess.run(
            args,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=min(600, max(15, int(timeout))),
            check=False,
        )
        if proc.returncode != 0:
            return {"verified": False, "reason": "ASR externo falhou", "exit_code": proc.returncode}
        lines = proc.stdout.decode("utf-8", errors="replace").splitlines()
        if not lines:
            return {"verified": False, "reason": "ASR sem resultado"}
        raw = json.loads(lines[-1])
        lang = raw.get("language")
        prob = float(raw.get("language_probability") or 0)
        match = compare_transcript(str(raw.get("text") or ""), expected_text)
        verified = lang == "pt" and prob >= 0.70 and match["matched"]
        return {
            "verified": bool(verified),
            "language": lang,
            "language_probability": round(prob, 4),
            "similarity": match["similarity"],
            "word_recall": match["word_recall"],
            "reason": "ok" if verified else "Idioma ou roteiro não comprovado pelo ASR",
        }
    except (OSError, ValueError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return {"verified": False, "reason": "Erro na verificação ASR"}
