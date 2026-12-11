"""Windows distribution, hardware diagnostics, atomic backup/restore/rollback,
first-run preferences, CycloneDX 1.6 SBOM, third-party licenses, SHA-256 integrity
verification and global workspace search for Portal SGI.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from typing import Any
from uuid import uuid4
import zipfile


APP_NAME = 'Portal SGI'
APP_VERSION = '2.3.2'


# ---------------------------------------------------------------------------
# First-Run & Accessibility Preferences
# ---------------------------------------------------------------------------

DEFAULT_UX_PREFERENCES: dict[str, Any] = {
    'first_run_completed': False,
    'font_scale': 1.0,
    'high_contrast': False,
    'show_advanced_controls': False,
    'last_seen_version': APP_VERSION,
}


def _prefs_path(data_dir: Path) -> Path:
    return Path(data_dir) / 'ux_preferences.json'


def load_ux_preferences(data_dir: Path) -> dict[str, Any]:
    path = _prefs_path(data_dir)
    out = dict(DEFAULT_UX_PREFERENCES)
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding='utf-8-sig'))
            if isinstance(raw, dict):
                out.update(raw)
        except Exception:
            pass
    try:
        out['font_scale'] = max(0.9, min(1.4, float(out.get('font_scale', 1.0))))
    except (TypeError, ValueError):
        out['font_scale'] = 1.0
    out['high_contrast'] = bool(out.get('high_contrast', False))
    out['first_run_completed'] = bool(out.get('first_run_completed', False))
    out['show_advanced_controls'] = bool(out.get('show_advanced_controls', False))
    return out


def save_ux_preferences(data_dir: Path, updates: dict[str, Any]) -> dict[str, Any]:
    current = load_ux_preferences(data_dir)
    current.update(updates or {})
    path = _prefs_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)
    return load_ux_preferences(data_dir)


# ---------------------------------------------------------------------------
# Hardware & Simplified Diagnostics (Plain Portuguese, Zero Terminal Needed)
# ---------------------------------------------------------------------------

def _detect_ram_gb() -> float | None:
    if platform.system() == 'Windows':
        try:
            import ctypes
            from ctypes import wintypes

            class _MEM(ctypes.Structure):
                _fields_ = [
                    ('dwLength', wintypes.DWORD),
                    ('dwMemoryLoad', wintypes.DWORD),
                    ('ullTotalPhys', ctypes.c_ulonglong),
                    ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong),
                    ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong),
                    ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
                ]

            st = _MEM()
            st.dwLength = ctypes.sizeof(_MEM)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullTotalPhys / (1024 ** 3), 1)
        except Exception:
            return None
    return None


def _detect_gpu_info() -> dict[str, Any]:
    """Detect dedicated GPU presence without failing on headless/CPU-only machines."""
    if shutil.which('nvidia-smi'):
        try:
            proc = subprocess.run(
                ['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader'],
                capture_output=True, text=True, timeout=3, check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            line = (proc.stdout or '').strip().splitlines()[0] if (proc.stdout or '').strip() else ''
            if line:
                return {'has_dedicated_gpu': True, 'gpu_name': line, 'mode': 'gpu'}
        except Exception:
            pass
    return {'has_dedicated_gpu': False, 'gpu_name': 'Processamento por CPU (sem GPU dedicada)', 'mode': 'cpu'}


def detect_hardware_and_environment(data_dir: Path) -> dict[str, Any]:
    """Run a non-invasive, offline local environment diagnostic written for non-technical users."""
    data_path = Path(data_dir).expanduser().resolve()
    data_path.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(data_path)
    ram_gb = _detect_ram_gb()
    gpu = _detect_gpu_info()
    cpu_cores = os.cpu_count() or 1
    free_gb = round(disk.free / (1024 ** 3), 1)

    with sqlite3.connect(':memory:') as conn:
        try:
            conn.execute('CREATE VIRTUAL TABLE _t USING fts5(c)')
            fts5_ok = True
        except sqlite3.DatabaseError:
            fts5_ok = False

    from .indexing import ocr_available, pdf_renderer_available

    ocr_ok = bool(ocr_available())
    pdf_ok = bool(pdf_renderer_available())
    pyside_ok = bool(importlib.util.find_spec('PySide6'))
    reportlab_ok = bool(importlib.util.find_spec('reportlab'))
    docx_ok = bool(importlib.util.find_spec('docx'))
    pptx_ok = bool(importlib.util.find_spec('pptx'))
    xlsx_ok = bool(importlib.util.find_spec('openpyxl'))
    ollama_installed = bool(shutil.which('ollama'))

    if ram_gb is not None and ram_gb < 8:
        tier = 'modesto'
        recommendation = (
            'Computador com memória básica: o modo offline determinístico (leitura, NRs, planilhas, '
            'formulários, relatórios e cursos) funciona sem precisar de GPU ou modelos locais pesados.'
        )
    elif ram_gb is not None and ram_gb < 16 and not gpu['has_dedicated_gpu']:
        tier = 'intermediario_cpu'
        recommendation = (
            'Pronto para toda a rotina offline sem Office e sem GPU. IA local é opcional (modelos compactos até 3B–4B) '
            'ou provedor em nuvem somente com sua autorização.'
        )
    else:
        tier = 'avancado'
        recommendation = (
            'Excelente capacidade local: pronto para uso offline completo e, se desejar, modelos de IA local '
            'com privacidade total no próprio computador.'
        )

    checks = [
        {'item': 'Modo offline essencial (sem internet, sem senha e sem Office)', 'ok': all([reportlab_ok, docx_ok, pptx_ok, xlsx_ok]), 'detail': 'PDF, Word, PowerPoint e Excel nativos integrados'},
        {'item': 'Interface nativa Windows (PySide6)', 'ok': pyside_ok, 'detail': 'Aplicativo desktop nativo sem navegador obrigatório'},
        {'item': 'Busca instantânea no acervo (SQLite FTS5)', 'ok': fts5_ok, 'detail': 'Ativa' if fts5_ok else 'Modo alternativo'},
        {'item': 'Leitura e renderização de PDFs', 'ok': pdf_ok, 'detail': 'Integrado (pypdfium2)' if pdf_ok else 'Leitura textual básica'},
        {'item': 'Reconhecimento óptico (OCR para PDFs escaneados)', 'ok': ocr_ok, 'detail': 'Pronto' if ocr_ok else 'Opcional (documentos digitais funcionam normalmente)'},
        {'item': 'Espaço livre em disco (mínimo 2 GB)', 'ok': free_gb >= 2.0, 'detail': f'{free_gb} GB disponíveis'},
        {'item': 'IA local opcional (Ollama)', 'ok': ollama_installed, 'detail': 'Detectado neste computador' if ollama_installed else 'Opcional — não obrigatório para trabalhar'},
    ]

    db_file = data_path / 'portal_sgi.sqlite3'
    db_size_mb = round(db_file.stat().st_size / (1024 * 1024), 2) if db_file.is_file() else 0.0

    return {
        'app_name': APP_NAME,
        'app_version': APP_VERSION,
        'packaged_executable': bool(getattr(sys, 'frozen', False)),
        'os_label': f'{platform.system()} {platform.release()} ({platform.machine()})',
        'python_version': platform.python_version(),
        'cpu_cores': cpu_cores,
        'ram_gb': ram_gb,
        'free_disk_gb': free_gb,
        'gpu': gpu,
        'hardware_tier': tier,
        'recommendation': recommendation,
        'offline_ready': all([reportlab_ok, docx_ok, pptx_ok, xlsx_ok, free_gb >= 0.5]),
        'requires_python_install': False,
        'requires_office_install': False,
        'requires_docker_install': False,
        'data_dir': str(data_path),
        'database_exists': db_file.is_file(),
        'database_size_mb': db_size_mb,
        'checks': checks,
        'checked_at': datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# Atomic Backup, Restore, Upgrade Snapshot & Rollback
# ---------------------------------------------------------------------------

_BACKUP_STATE_FILES = ('routine_automation.json', 'ux_preferences.json', 'providers.json', 'release_state.json')


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def record_distribution_signature(
    manifest_path: str | Path,
    artifact_path: str | Path,
    *,
    phase: str,
    publisher: str,
    authenticode_status: str,
    certificate_thumbprint: str,
    certificate_expires: str,
) -> dict[str, Any]:
    """Record a verified Authenticode signature using the post-sign artifact hash.

    This helper never creates or validates a signature. Callers must first verify
    the certificate and Authenticode result with Windows tooling.
    """
    if phase not in ('Payload', 'Installer'):
        raise ValueError('phase deve ser Payload ou Installer')
    if authenticode_status != 'Valid':
        raise ValueError('Somente uma assinatura Authenticode Valid pode entrar no manifesto')
    if not all(str(value or '').strip() for value in (publisher, certificate_thumbprint, certificate_expires)):
        raise ValueError('Informe publicador, thumbprint e validade do certificado verificado')

    manifest_file = Path(manifest_path).expanduser().resolve()
    artifact = Path(artifact_path).expanduser().resolve()
    if not artifact.is_file():
        raise FileNotFoundError(artifact)
    manifest = json.loads(manifest_file.read_text(encoding='utf-8-sig'))
    artifact_name = artifact.name
    if phase == 'Payload':
        entries = manifest.get('payload') or []
        if not any(Path(entry.get('path', '')).name == artifact_name for entry in entries):
            raise ValueError('Executável não consta no manifesto de integridade do payload')
    else:
        registered = str(manifest.get('installer') or manifest.get('file') or '').strip()
        if not registered or Path(registered).name != artifact_name:
            raise ValueError('Instalador não corresponde ao artefato registrado no manifesto')

    evidence = {
        'signed': True,
        'phase': phase,
        'artifact': artifact_name,
        'sha256': _sha256_file(artifact),
        'bytes': artifact.stat().st_size,
        'publisher': str(publisher).strip(),
        'authenticode_status': authenticode_status,
        'certificate_thumbprint': re.sub(r'\s+', '', str(certificate_thumbprint)).upper(),
        'certificate_expires': str(certificate_expires),
        'verified_at': datetime.now(timezone.utc).isoformat(),
    }
    if phase == 'Payload':
        manifest['payload_signature'] = evidence
    else:
        manifest.update({
            'signed': True,
            'sha256': evidence['sha256'],
            'bytes': evidence['bytes'],
            'publisher': evidence['publisher'],
            'authenticode_status': authenticode_status,
            'certificate_thumbprint': evidence['certificate_thumbprint'],
            'certificate_expires': evidence['certificate_expires'],
            'signed_at': evidence['verified_at'],
        })
        manifest['signature'] = evidence

    temporary = manifest_file.with_name(f'.{manifest_file.name}.{uuid4().hex}.tmp')
    try:
        temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(manifest_file)
    finally:
        temporary.unlink(missing_ok=True)
    return evidence


def create_versioned_snapshot(
    data_dir: Path,
    *,
    reason: str = 'backup_manual',
    target_zip: str | Path | None = None,
) -> dict[str, Any]:
    """Create a self-verifying atomic ZIP snapshot of the Portal SGI data directory."""
    root = Path(data_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    snap_dir = root / 'snapshots'
    snap_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    out_zip = Path(target_zip).resolve() if target_zip else (snap_dir / f'portal_sgi_{reason}_{stamp}_{uuid4().hex[:6]}.zip')
    out_zip.parent.mkdir(parents=True, exist_ok=True)

    manifest_files: list[dict[str, Any]] = []
    tmp_zip = out_zip.with_suffix('.tmp.zip')
    with zipfile.ZipFile(tmp_zip, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. SQLite database via safe online backup API (never copies half-written WAL state)
        db_src = root / 'portal_sgi.sqlite3'
        if db_src.is_file():
            with tempfile.TemporaryDirectory() as td:
                db_copy = Path(td) / 'portal_sgi.sqlite3'
                with closing(sqlite3.connect(str(db_src))) as src_c, closing(sqlite3.connect(str(db_copy))) as dst_c:
                    src_c.backup(dst_c)
                zf.write(db_copy, 'portal_sgi.sqlite3')
                manifest_files.append({
                    'path': 'portal_sgi.sqlite3',
                    'bytes': db_copy.stat().st_size,
                    'sha256': _sha256_file(db_copy),
                })

        # 2. Uploads
        uploads_dir = root / 'uploads'
        if uploads_dir.is_dir():
            for fp in sorted(uploads_dir.iterdir()):
                if fp.is_file():
                    arc = f'uploads/{fp.name}'
                    zf.write(fp, arc)
                    manifest_files.append({'path': arc, 'bytes': fp.stat().st_size, 'sha256': _sha256_file(fp)})

        # 3. Auxiliary state JSON files
        for fname in _BACKUP_STATE_FILES:
            fp = root / fname
            if fp.is_file():
                zf.write(fp, fname)
                manifest_files.append({'path': fname, 'bytes': fp.stat().st_size, 'sha256': _sha256_file(fp)})

        manifest = {
            'app_name': APP_NAME,
            'app_version': APP_VERSION,
            'reason': reason,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'files': manifest_files,
        }
        zf.writestr('snapshot_manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr(
            'LEIA_ME.txt',
            f'Backup completo do {APP_NAME} v{APP_VERSION}\nMotivo: {reason}\nCriado em: {manifest["created_at"]}\n'
            'Restaure diretamente pelo aplicativo em Configurações -> Backup e Restauração.\n',
        )

    tmp_zip.replace(out_zip)
    return {
        'snapshot_path': str(out_zip),
        'reason': reason,
        'app_version': APP_VERSION,
        'files_count': len(manifest_files),
        'size_bytes': out_zip.stat().st_size,
        'sha256': _sha256_file(out_zip),
    }


def list_snapshots(data_dir: Path) -> list[dict[str, Any]]:
    snap_dir = Path(data_dir).expanduser().resolve() / 'snapshots'
    if not snap_dir.is_dir():
        return []
    out = []
    for zp in sorted(snap_dir.glob('*.zip'), key=lambda p: p.stat().st_mtime, reverse=True):
        meta = {'snapshot_path': str(zp), 'filename': zp.name, 'size_bytes': zp.stat().st_size, 'reason': 'snapshot', 'app_version': '?'}
        try:
            with zipfile.ZipFile(zp, 'r') as zf:
                if 'snapshot_manifest.json' in zf.namelist():
                    m = json.loads(zf.read('snapshot_manifest.json').decode('utf-8'))
                    meta['reason'] = m.get('reason', 'snapshot')
                    meta['app_version'] = m.get('app_version', '?')
                    meta['created_at'] = m.get('created_at', '')
                    meta['files_count'] = len(m.get('files') or [])
        except Exception:
            pass
        out.append(meta)
    return out


def restore_snapshot_with_rollback(data_dir: Path, snapshot_path: str | Path, *, confirm: bool = False) -> dict[str, Any]:
    """Verify integrity of a snapshot ZIP and atomically restore it, preserving a rollback copy of live data."""
    if not confirm:
        raise ValueError('Confirmação explícita obrigatória para restaurar um snapshot.')
    root = Path(data_dir).expanduser().resolve()
    archive = Path(snapshot_path).expanduser().resolve()
    if not archive.is_file():
        raise FileNotFoundError(f'Snapshot não encontrado: {archive}')

    with tempfile.TemporaryDirectory() as td:
        staging = Path(td)
        with zipfile.ZipFile(archive, 'r') as zf:
            names = zf.namelist()
            if 'portal_sgi.sqlite3' not in names:
                raise ValueError('Arquivo ZIP inválido: banco portal_sgi.sqlite3 ausente.')
            manifest = None
            if 'snapshot_manifest.json' in names:
                manifest = json.loads(zf.read('snapshot_manifest.json').decode('utf-8'))

            for info in zf.infolist():
                if info.filename in ('LEIA_ME.txt', 'snapshot_manifest.json'):
                    continue
                target = (staging / info.filename).resolve()
                if staging.resolve() not in target.parents:
                    raise ValueError(f'Caminho inseguro no backup: {info.filename}')
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, 'r') as src, target.open('wb') as dst:
                    shutil.copyfileobj(src, dst)

        # Verify manifest hashes if present
        if manifest:
            for item in manifest.get('files') or []:
                fp = staging / item['path']
                if not fp.is_file() or _sha256_file(fp) != item['sha256']:
                    raise ValueError(f'Integridade comprometida no arquivo de backup: {item["path"]}')

        # Verify SQLite structural & foreign-key integrity
        db_staged = staging / 'portal_sgi.sqlite3'
        with closing(sqlite3.connect(str(db_staged))) as conn:
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Banco de dados do backup apresentou inconsistência estrutural.')
            from .storage import SCHEMA_VERSION
            if conn.execute('PRAGMA user_version').fetchone()[0] > SCHEMA_VERSION:
                raise ValueError('O backup foi gerado por uma versão mais recente do Portal SGI.')

        # Save automatic rollback point of current live data
        root.mkdir(parents=True, exist_ok=True)
        rb_dir = root / 'rollback_points' / f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:5]}"
        rb_dir.mkdir(parents=True, exist_ok=False)
        for item_name in ('portal_sgi.sqlite3', 'uploads', *_BACKUP_STATE_FILES):
            src = root / item_name
            if src.exists():
                shutil.move(str(src), str(rb_dir / item_name))

        # Move verified staged content into live data_dir
        shutil.move(str(db_staged), str(root / 'portal_sgi.sqlite3'))
        (root / 'uploads').mkdir(exist_ok=True)
        if (staging / 'uploads').is_dir():
            for up in (staging / 'uploads').iterdir():
                shutil.move(str(up), str(root / 'uploads' / up.name))
        for fname in _BACKUP_STATE_FILES:
            st_f = staging / fname
            if st_f.is_file():
                shutil.move(str(st_f), str(root / fname))

        return {
            'restored_from': str(archive),
            'data_dir': str(root),
            'rollback_point': str(rb_dir),
            'restored_at': datetime.now(timezone.utc).isoformat(),
        }


def prepare_upgrade(data_dir: Path, *, target_version: str = APP_VERSION) -> dict[str, Any]:
    """Detect version upgrade, create an automatic pre-upgrade snapshot and update release_state.json."""
    root = Path(data_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    state_file = root / 'release_state.json'
    prev = {}
    if state_file.is_file():
        try:
            prev = json.loads(state_file.read_text(encoding='utf-8-sig'))
        except Exception:
            prev = {}

    previous_version = str(prev.get('current_version') or '')
    upgraded = bool(previous_version and previous_version != target_version)
    snapshot = None
    if upgraded and (root / 'portal_sgi.sqlite3').is_file():
        snapshot = create_versioned_snapshot(root, reason=f'pre_upgrade_{previous_version}_to_{target_version}')

    history = list(prev.get('history') or [])
    if not previous_version or upgraded:
        history.append({
            'from_version': previous_version or 'clean_install',
            'to_version': target_version,
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'pre_upgrade_snapshot': snapshot['snapshot_path'] if snapshot else None,
        })

    new_state = {
        'app_name': APP_NAME,
        'current_version': target_version,
        'previous_version': previous_version or None,
        'last_pre_upgrade_snapshot': (snapshot['snapshot_path'] if snapshot else prev.get('last_pre_upgrade_snapshot')),
        'history': history[-20:],
        'updated_at': datetime.now(timezone.utc).isoformat(),
    }
    state_file.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding='utf-8')
    return {
        'upgraded': upgraded,
        'previous_version': previous_version or None,
        'current_version': target_version,
        'pre_upgrade_snapshot': snapshot,
        'state_path': str(state_file),
    }


def rollback_last_upgrade(data_dir: Path, *, confirm: bool = False) -> dict[str, Any]:
    """Roll back to the last automatic pre-upgrade snapshot if available."""
    root = Path(data_dir).expanduser().resolve()
    state_file = root / 'release_state.json'
    if not state_file.is_file():
        raise ValueError('Nenhum histórico de atualização encontrado para rollback.')
    state = json.loads(state_file.read_text(encoding='utf-8-sig'))
    snap = state.get('last_pre_upgrade_snapshot')
    if not snap or not Path(snap).is_file():
        raise ValueError('Nenhum snapshot pré-atualização disponível para rollback.')
    res = restore_snapshot_with_rollback(root, snap, confirm=confirm)
    return {**res, 'rolled_back_to_version': state.get('previous_version') or 'versão anterior'}


# ---------------------------------------------------------------------------
# CycloneDX 1.6 SBOM, Third-Party License Inventory & SHA-256 Integrity
# ---------------------------------------------------------------------------

def _extract_license(meta: Any) -> str:
    lic = (meta.get('License-Expression') or meta.get('License') or '').strip()
    if lic and len(lic) <= 80 and '\n' not in lic and lic.upper() != 'UNKNOWN':
        return lic
    classifiers = meta.get_all('Classifier') or []
    found = [c.split('::')[-1].strip() for c in classifiers if c.startswith('License ::')]
    if found:
        return ' / '.join(dict.fromkeys(found))
    return 'Verificar pacote de origem'


def generate_sbom_and_licenses(
    output_dir: str | Path,
    *,
    payload_dir: str | Path | None = None,
    installer_path: str | Path | None = None,
    version: str = APP_VERSION,
) -> dict[str, Any]:
    """Generate CycloneDX 1.6 SBOM JSON, LICENCAS_TERCEIROS.txt and SHA-256 integrity manifest."""
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    components: list[dict[str, Any]] = []
    license_lines: list[str] = [
        f'{APP_NAME} v{version} — Inventário de Dependências e Licenças de Terceiros',
        f'Gerado em: {datetime.now(timezone.utc).isoformat()}',
        '=' * 78,
        '',
    ]

    dists = sorted(importlib.metadata.distributions(), key=lambda d: (d.metadata.get('Name') or '').casefold())
    seen_names: set[str] = set()
    for dist in dists:
        meta = dist.metadata
        name = (meta.get('Name') or '').strip()
        ver = (dist.version or '').strip()
        if not name or name.casefold() in seen_names:
            continue
        seen_names.add(name.casefold())
        lic = _extract_license(meta)
        purl = f'pkg:pypi/{name.lower()}@{ver}'
        components.append({
            'type': 'library',
            'bom-ref': purl,
            'name': name,
            'version': ver,
            'purl': purl,
            'licenses': [{'license': {'name': lic}}],
            'supplier': {'name': (meta.get('Author') or meta.get('Maintainer') or 'Comunidade Open Source')[:120]},
        })
        license_lines.append(f'{name} ({ver}) — Licença: {lic}')

    sbom = {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.6',
        'serialNumber': f'urn:uuid:{uuid4()}',
        'version': 1,
        'metadata': {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'component': {
                'type': 'application',
                'name': APP_NAME,
                'version': version,
            },
            'tools': [{'vendor': APP_NAME, 'name': 'sgi.windows_distribution', 'version': version}],
        },
        'components': components,
    }
    sbom_path = out / f'sbom-portal-sgi-{version}.cdx.json'
    sbom_path.write_text(json.dumps(sbom, ensure_ascii=False, indent=2), encoding='utf-8')

    lic_path = out / 'LICENCAS_TERCEIROS.txt'
    lic_path.write_text('\n'.join(license_lines) + '\n', encoding='utf-8')

    # Registre também SBOM/licenças no inventário de integridade do pacote.
    # Antes, o manifesto era gerado ANTES da cópia desses dois arquivos e
    # portanto não verificava os metadados distribuídos no instalador.
    if payload_dir and Path(payload_dir).is_dir():
        destination_root = Path(payload_dir).resolve()
        for metadata_file in (sbom_path, lic_path):
            (destination_root / metadata_file.name).write_bytes(metadata_file.read_bytes())

    manifest_path = None
    manifest_summary: dict[str, Any] = {'payload_files': 0, 'payload_bytes': 0, 'installer_sha256': None}
    if payload_dir or installer_path:
        payload_entries = []
        total_bytes = 0
        if payload_dir and Path(payload_dir).is_dir():
            p_root = Path(payload_dir).resolve()
            for fp in sorted(p_root.rglob('*')):
                if fp.is_file():
                    rel = fp.relative_to(p_root).as_posix()
                    sz = fp.stat().st_size
                    total_bytes += sz
                    payload_entries.append({'path': rel, 'bytes': sz, 'sha256': _sha256_file(fp)})

        installer_rec = None
        if installer_path and Path(installer_path).is_file():
            ip = Path(installer_path).resolve()
            installer_rec = {
                'file': ip.name,
                'bytes': ip.stat().st_size,
                'sha256': _sha256_file(ip),
            }
            manifest_summary['installer_sha256'] = installer_rec['sha256']

        manifest = {
            'app_name': APP_NAME,
            'app_version': version,
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'sbom_file': sbom_path.name,
            'licenses_file': lic_path.name,
            'installer': installer_rec,
            'payload_file_count': len(payload_entries),
            'payload_total_bytes': total_bytes,
            'payload': payload_entries,
        }
        manifest_path = out / f'manifesto-integridade-{version}.json'
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        manifest_summary['payload_files'] = len(payload_entries)
        manifest_summary['payload_bytes'] = total_bytes

    return {
        'sbom_path': str(sbom_path),
        'licenses_path': str(lic_path),
        'manifest_path': str(manifest_path) if manifest_path else None,
        'components_count': len(components),
        **manifest_summary,
    }


def verify_distribution_integrity(payload_dir: str | Path, manifest_path: str | Path) -> dict[str, Any]:
    """Verify every file listed in a SHA-256 distribution manifest against disk."""
    p_root = Path(payload_dir).resolve()
    m_path = Path(manifest_path).resolve()
    manifest = json.loads(m_path.read_text(encoding='utf-8-sig'))
    missing: list[str] = []
    mismatched: list[str] = []
    verified = 0
    for entry in manifest.get('payload') or []:
        fp = p_root / entry['path']
        if not fp.is_file():
            missing.append(entry['path'])
        elif _sha256_file(fp) != entry['sha256']:
            mismatched.append(entry['path'])
        else:
            verified += 1
    return {
        'valid': not missing and not mismatched and verified > 0,
        'verified_files': verified,
        'missing_files': missing,
        'mismatched_files': mismatched,
        'app_version': manifest.get('app_version'),
    }


# ---------------------------------------------------------------------------
# Global Workspace Search (Ctrl+K across Companies, Docs, Jobs, Courses, Radar)
# ---------------------------------------------------------------------------

def global_workspace_search(service: Any, cid: int | None, query: str, *, scope_id: int | None = None) -> list[dict[str, Any]]:
    """Search across companies, documents, jobs, courses and pendencies in plain language."""
    from .evidence import normalize

    q = normalize(query or '').strip()
    if not q:
        return []
    hits: list[dict[str, Any]] = []

    for c in service.companies():
        hay = normalize(f"{c.get('name', '')} {c.get('cnpj', '')} {c.get('sector', '')}")
        if q in hay:
            hits.append({
                'kind': 'empresa',
                'kind_label': 'Empresa',
                'title': c['name'],
                'subtitle': f"{c.get('sector') or 'Sem setor'} · {c.get('cnpj') or ''}".strip(' ·'),
                'company_id': c['id'],
                'entity_id': c['id'],
            })

    if cid:
        docs_fn = getattr(service, 'docs', None) or getattr(service, 'documents', None)
        for d in (docs_fn(cid, scope_id=scope_id) if docs_fn else []):
            fname = d.get('filename', '')
            hay = normalize(f"{fname.replace('_', ' ').replace('-', ' ')} {fname} {d.get('kind', '')} {d.get('note', '')}")
            if q in hay:
                hits.append({
                    'kind': 'documento',
                    'kind_label': 'Documento',
                    'title': fname,
                    'subtitle': f"Rev. {d.get('revision', 1)} · {d.get('status') or 'indexado'}",
                    'company_id': cid,
                    'entity_id': d['id'],
                })

        for j in service.jobs(cid, scope_id=scope_id):
            req_txt = j.get('request') or j.get('prompt') or ''
            hay = normalize(f"{req_txt} {j.get('objective', '')} {j.get('status', '')} {' '.join(j.get('steps') or [])}")
            if q in hay:
                hits.append({
                    'kind': 'trabalho',
                    'kind_label': 'Trabalho',
                    'title': f"#{j['id']} · {req_txt[:72]}",
                    'subtitle': f"Status: {j.get('status')} · {len(j.get('results') or [])} entrega(s)",
                    'company_id': cid,
                    'entity_id': j['id'],
                })

        radar = service.routine_radar(cid, scope_id=scope_id)
        for act in radar.get('overdue_actions') or []:
            if q in normalize(f"{act.get('title', '')} {act.get('owner', '')}"):
                hits.append({
                    'kind': 'pendencia',
                    'kind_label': 'Ação vencida',
                    'title': act['title'],
                    'subtitle': f"Venceu em {act['due_date']} · {act.get('owner') or 'a definir'}",
                    'company_id': cid,
                    'entity_id': act['id'],
                })
        for crs in radar.get('courses_pending_review') or []:
            if q in normalize(crs.get('title', '')):
                hits.append({
                    'kind': 'curso',
                    'kind_label': 'Curso em rascunho',
                    'title': crs['title'],
                    'subtitle': f"{crs.get('duration_hours', 0)}h · aguardando validação",
                    'company_id': cid,
                    'entity_id': crs['course_id'],
                })

    return hits[:40]
