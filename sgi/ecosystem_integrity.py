"""Local document revision integrity check, without file disclosure."""
import hashlib
import re
from pathlib import Path

_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def verify_manifest(payload):
    records = payload.get("documents")
    if not isinstance(records, list) or not 1 <= len(records) <= 30:
        raise ValueError("Selecione entre 1 e 30 documentos.")
    rows = []
    seen = set()
    for record in records:
        if not isinstance(record, dict) or type(record.get("id")) is not int or record["id"] in seen:
            raise ValueError("Identificador de documento invalido ou duplicado.")
        seen.add(record["id"])
        expected = record.get("expected_sha256")
        observed = record.get("actual_sha256")
        if not isinstance(expected, str) or not _DIGEST.fullmatch(expected):
            raise ValueError("Hash esperado invalido.")
        if observed is not None and (not isinstance(observed, str) or not _DIGEST.fullmatch(observed)):
            raise ValueError("Hash observado invalido.")
        state = "missing" if observed is None else ("match" if expected == observed else "mismatch")
        rows.append({"document_id": record["id"], "expected_sha256": expected,
                     "actual_sha256": observed, "state": state})
    return {"rows": rows, "all_match": all(r["state"] == "match" for r in rows),
            "review_required": True}


def manifest_from_job(native):
    from .consultation import validate_job_goal
    from .goals import InputRequired

    db, company, job, folder, callbacks = native
    _, docs = validate_job_goal(db, company, job, folder, current=True)
    if not docs:
        raise InputRequired("Selecione documentos do acervo para verificar a integridade.")
    root = (Path(folder) / "uploads").resolve()
    records = []
    cancel = callbacks.get("is_cancelled") or (lambda: False)
    for doc in docs:
        if cancel():
            raise InputRequired("Verificacao interrompida.")
        path = (root / doc.storage_name).resolve()
        if path.parent != root:
            raise InputRequired("Caminho fora do acervo autorizado.")
        observed = None
        try:
            with path.open("rb") as stream:
                h = hashlib.sha256()
                total = 0
                while chunk := stream.read(65536):
                    total += len(chunk)
                    if total > 100_000_000 or cancel():
                        raise InputRequired("Limite de leitura ou cancelamento.")
                    h.update(chunk)
                observed = h.hexdigest()
        except FileNotFoundError:
            pass
        records.append({"id": doc.id, "expected_sha256": doc.sha256, "actual_sha256": observed})
    return {"documents": records}
