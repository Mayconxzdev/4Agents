"""Configuração opcional das capacidades de voz/ASR do Portal SGI.

Armazena apenas caminhos para modelos públicos, nunca credenciais ou textos.
A ausência ou corrupção do arquivo não interfere no funcionamento do Portal.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def default_config_path() -> Path:
    explicit = os.environ.get("SGI_VOICE_CONFIG_PATH", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "PortalSGI" / "voice-engine" / "config.json"


def load_voice_config() -> dict[str, str]:
    path = default_config_path()
    try:
        if not path.is_file() or path.stat().st_size > 16384:
            return {}
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError):
        return {}
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return {}
    result = {}
    for field in ("model_root", "python", "espeak", "asr_model"):
        value = data.get(field)
        if isinstance(value, str) and value.strip() and len(value) < 2048:
            result[field] = value.strip()
    return result


def voice_path(name: str, env_var: str) -> str:
    """Prefira configuração explícita de sessão; arquivo local é fallback."""
    configured = os.environ.get(env_var, "").strip()
    if configured:
        return configured
    return load_voice_config().get(name, "")
