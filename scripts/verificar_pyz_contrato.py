"""Confere o contrato real dentro do módulo compilado do PyInstaller.

Evita distribuir uma versão de código obsoleta quando um arquivo-fonte muda
durante a análise do build. Use o Python do ambiente de build (PyInstaller).
Não abre o executável, não utiliza rede, não modifica arquivos.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import CodeType

try:
    from PyInstaller.archive.readers import ZlibArchiveReader
except ImportError as exc:
    raise SystemExit(
        "PyInstaller não instalado neste Python. Use o Python do ambiente de compilação."
    ) from exc


REQUIRED_MODULE_CONTRACTS = {
    "sgi.delivery_acceptance": (
        "step_missing", "step_state_unclassified", "course_depth_insufficient",
        "source_document_missing", "human_approval",
    ),
    "sgi.operation_intake": (
        "client_declared_operations", "machines", "cold_chain",
    ),
    "sgi.native_service": (
        "verify_intake_answer", "record_intake_answer",
        "intake_answers", "delivery_acceptance", "intake_answer_summary",
    ),
    "sgi.enterprise_readiness": (
        "operation_signals", "ISO 9001",
    ),
}


def strings_in_code(code: CodeType) -> set[str]:
    result: set[str] = set()
    pending = [code]
    while pending:
        current = pending.pop()
        if isinstance(current, CodeType):
            result.update(current.co_names)
            pending.extend(current.co_consts)
        elif isinstance(current, str):
            result.add(current)
        elif isinstance(current, (tuple, list, frozenset, set)):
            pending.extend(current)
        elif isinstance(current, dict):
            pending.extend(current.keys())
            pending.extend(current.values())
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    data = archive.read_bytes()
    pyz = ZlibArchiveReader(str(archive))
    evidence = {
        "source": str(archive),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "pyz_sha256": sha256(data).hexdigest(),
        "bytes": len(data),
        "checks": [],
        "valid": True,
        "notes": (
            "Confere strings e nomes de contratos dentro do bytecode real. "
            "Não substitui QA da GUI congelada nem assinatura de código."
        ),
    }
    for module, required in REQUIRED_MODULE_CONTRACTS.items():
        compiled = pyz.extract(module) if module in pyz.toc else None
        terms = strings_in_code(compiled) if isinstance(compiled, CodeType) else set()
        missing = [term for term in required if term not in terms]
        evidence["checks"].append({
            "module": module, "present": compiled is not None,
            "missing_contracts": missing,
        })
        if compiled is None or missing:
            evidence["valid"] = False
    result = json.dumps(evidence, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(result, encoding="utf-8")
    print(result)
    return 0 if evidence["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
