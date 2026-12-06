"""TTS local opcional pt-BR: executor isolado para Tiny Voca ONNX (Apache-2.0).

Nenhum modelo ou pacote pesado é importado pelo processo principal do Portal.
O administrador configura SGI_TINY_VOCA_HOME e SGI_TINY_VOCA_PYTHON após
qualificar a licença, verificar o SHA-256 e instalar dependências opcionais.
Não utiliza rede nem incorpora texto privado em argumentos do processo.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

from .voice_config import voice_path


ENGINE = "tiny_voca_ptbr_local"


def _model_root() -> Path | None:
    configured = voice_path("model_root", "SGI_TINY_VOCA_HOME")
    if not configured:
        return None
    path = Path(configured).expanduser().resolve()
    return path if path.is_dir() else None


def _espeak_executable() -> Path | None:
    configured = voice_path("espeak", "SGI_ESPEAK_NG_BIN")
    candidates = [Path(configured)] if configured else []
    found = shutil.which("espeak-ng")
    if found:
        candidates.append(Path(found))
    if sys.platform == "win32":
        candidates.append(Path(r"C:\Program Files\eSpeak NG\espeak-ng.exe"))
    return next((p for p in candidates if p.is_file()), None)


def configured() -> bool:
    root = _model_root()
    if not root:
        return False
    # Não executar o EXE congelado do Portal como se fosse Python do modelo.
    executable = voice_path("python", "SGI_TINY_VOCA_PYTHON")
    if not executable:
        return False
    return (
        (root / "speak.py").is_file()
        and (root / "model" / "tiny-voca-ptbr.onnx").is_file()
        and Path(executable).is_file()
        and _espeak_executable() is not None
    )


def _verify_model_hash(root: Path) -> None:
    manifest = root / "model" / "SHA256SUMS"
    model = root / "model" / "tiny-voca-ptbr.onnx"
    if not manifest.is_file():
        raise RuntimeError("Modelo TTS sem manifesto SHA-256")
    expected = next(
        (line.split()[0].lower() for line in manifest.read_text(
            encoding="utf-8").splitlines() if line.strip().endswith("tiny-voca-ptbr.onnx")),
        None,
    )
    if not expected or len(expected) != 64:
        raise RuntimeError("Manifesto SHA-256 inválido para TTS local")
    if hashlib.sha256(model.read_bytes()).hexdigest().lower() != expected:
        raise RuntimeError("Integridade do modelo TTS inválida")


def synthesize_ptbr_local(text: str, out_path: Path, *, timeout: int = 120) -> tuple[float, str]:
    """Gera WAV em pt-BR via worker CPU separado, sem enviar texto à nuvem."""
    root = _model_root()
    if not configured() or root is None:
        raise RuntimeError("Modelo TTS local não configurado")
    clean = " ".join((text or "").split())
    if not clean:
        raise ValueError("Texto vazio para narração")
    if len(clean) > 10000:
        raise ValueError("Segmento de narração excede o limite seguro")
    _verify_model_hash(root)
    executable = voice_path("python", "SGI_TINY_VOCA_PYTHON")
    espeak = _espeak_executable()
    assert espeak is not None
    env = os.environ.copy()
    env["PATH"] = str(espeak.parent) + os.pathsep + env.get("PATH", "")
    # eSpeak NG emite fonemas IPA em UTF-8; CP1252 do Windows corrompe a leitura.
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    with TemporaryDirectory(prefix="sgi-tts-local-") as directory:
        work = Path(directory)
        script = work / "roteiro.txt"
        rendered = work / "audio.wav"
        script.write_text(clean, encoding="utf-8")
        proc = subprocess.run(
            [executable, str(root / "speak.py"), "--text-file", str(script),
             "--voice", "F", "--output", str(rendered), "--threads", "1"],
            cwd=str(root), env=env, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, check=False,
        )
        if proc.returncode != 0 or not rendered.is_file():
            raise RuntimeError("Motor local TTS indisponível ou falhou; consulte o diagnóstico")
        try:
            with wave.open(str(rendered), "rb") as wav:
                if wav.getnframes() < 5000 or wav.getframerate() < 8000:
                    raise RuntimeError("TTS local produziu áudio insuficiente")
                duration = wav.getnframes() / float(wav.getframerate())
        except (wave.Error, EOFError) as exc:
            raise RuntimeError("TTS local produziu áudio WAV inválido") from exc
        if rendered.stat().st_size < 12000:
            raise RuntimeError("TTS local produziu áudio insuficiente")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(rendered, out_path)
    return duration, ENGINE


def synthesize_espeak_ptbr(text: str, out_path: Path, *, timeout: int = 60) -> tuple[float, str]:
    """Fallback gratuito com fala pt-BR real, sem rede e sem texto em argv.

    eSpeak NG é um executável GPL opcional, instalado separadamente do Portal;
    não é incorporado ao instalador comercial por esta função.
    """
    executable = _espeak_executable()
    if executable is None:
        raise RuntimeError("eSpeak NG não instalado")
    clean = " ".join((text or "").split()).strip()
    if not clean:
        raise ValueError("Texto vazio para narração")
    if len(clean) > 10000:
        raise ValueError("Texto longo demais para um segmento")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="sgi-espeak-") as directory:
        temp_wav = Path(directory) / "voz.wav"
        proc = subprocess.run(
            [str(executable), "-v", "pt-br", "-s", "155",
             "-w", str(temp_wav), "--stdin"],
            input=clean + "\n", text=True, encoding="utf-8",
            capture_output=True, timeout=timeout, check=False,
        )
        if proc.returncode != 0 or not temp_wav.is_file():
            raise RuntimeError("Síntese de fala eSpeak NG falhou")
        try:
            with wave.open(str(temp_wav), "rb") as wav:
                if wav.getnframes() < 4000 or wav.getframerate() < 8000:
                    raise RuntimeError("A fala sintetizada é muito curta")
                duration = wav.getnframes() / float(wav.getframerate())
        except (wave.Error, EOFError) as exc:
            raise RuntimeError("eSpeak NG não gerou WAV válido") from exc
        shutil.copy2(temp_wav, out_path)
    return duration, "espeak_ng_ptbr"
