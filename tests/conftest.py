"""Proteção de coleta: importar sgi.app nunca deve abrir o banco pessoal.

O módulo HTTP cria um aplicativo global no momento do import. Pytest coleta
alguns módulos que importam esse aplicativo antes de executar fixtures, por
isso a separação de dados precisa acontecer no próprio conftest.
"""
from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

if not os.environ.get("PORTAL_SGI_DATA"):
    root = Path(__file__).resolve().parents[1] / ".qa_tmp"
    root.mkdir(parents=True, exist_ok=True)
    isolated = root / ("pytest-import-" + uuid4().hex[:12])
    isolated.mkdir(parents=True, exist_ok=False)
    os.environ["PORTAL_SGI_DATA"] = str(isolated)
else:
    configured = Path(os.environ["PORTAL_SGI_DATA"]).expanduser().resolve()
    personal = (Path.home() / ".portal_sgi").resolve()
    if configured == personal:
        raise RuntimeError("Pytest não pode iniciar no banco pessoal do Portal SGI.")
