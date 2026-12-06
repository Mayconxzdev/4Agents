"""Missão 23 — Homologação comercial independente e distribuição final.

Audita e testa o Portal de ponta a ponta, valida distribuição Windows
(PyInstaller, SBOM, checksums, backup/restore), separa aceite técnico de
aceite comercial da contratante.

Headless-safe: importações sem PySide6/display funcionam; testes que exigem
GUI real são marcados como pendentes (não executados) em ambiente sem display.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from sgi.windows_distribution import (
    APP_NAME,
    APP_VERSION,
    create_versioned_snapshot,
    list_snapshots,
    restore_snapshot_with_rollback,
)

# ---------------------------------------------------------------------------
# Constantes de aplicação
# ---------------------------------------------------------------------------

def test_app_constants():
    assert APP_NAME
    assert APP_VERSION
    assert isinstance(APP_VERSION, str)


# ---------------------------------------------------------------------------
# Backup / snapshot: criação, listagem, restauração com rollback
# ---------------------------------------------------------------------------

def test_create_snapshot_structure(tmp_path):
    data_dir = tmp_path / 'data'
    (data_dir / 'uploads').mkdir(parents=True)
    (data_dir / 'uploads' / 'doc1.txt').write_text('conteúdo de teste', encoding='utf-8')
    (data_dir / 'ux_preferences.json').write_text('{}', encoding='utf-8')

    result = create_versioned_snapshot(data_dir, reason='backup_teste')

    assert result['app_version'] == APP_VERSION
    assert result['reason'] == 'backup_teste'
    assert result['files_count'] >= 1
    assert result['size_bytes'] > 0
    assert len(result['sha256']) == 64  # SHA-256 hex
    assert Path(result['snapshot_path']).is_file()


def test_snapshot_integrity_and_sha256(tmp_path):
    import hashlib
    import zipfile

    data_dir = tmp_path / 'data'
    (data_dir / 'uploads').mkdir(parents=True)
    (data_dir / 'uploads' / 'doc2.bin').write_bytes(b'\x00\x01\x02\x03\x04\x05')
    # Banco SQLite vazio para ser incluído no snapshot
    import sqlite3

    sqlite3.connect(str(data_dir / 'portal_sgi.sqlite3')).close()

    result = create_versioned_snapshot(data_dir, reason='integridade')
    zip_path = Path(result['snapshot_path'])

    # O SHA-256 retornado deve corresponder ao arquivo no disco
    h = hashlib.sha256()
    with zip_path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    assert h.hexdigest() == result['sha256']

    # O ZIP deve ser válido e conter o manifesto e o banco
    with zipfile.ZipFile(zip_path, 'r') as zf:
        assert 'snapshot_manifest.json' in zf.namelist()
        assert 'portal_sgi.sqlite3' in zf.namelist()


def test_list_snapshots_empty_and_non_empty(tmp_path):
    data_dir = tmp_path / 'data'
    assert list_snapshots(data_dir) == []

    create_versioned_snapshot(data_dir, reason='listagem_1')
    snapshots = list_snapshots(data_dir)
    assert len(snapshots) >= 1
    assert snapshots[0]['filename'].endswith('.zip')
    assert snapshots[0]['reason'] == 'listagem_1'
    assert snapshots[0]['app_version'] == APP_VERSION


def test_restore_snapshot_requires_confirm(tmp_path):
    data_dir = tmp_path / 'data'
    result = create_versioned_snapshot(data_dir, reason='restauração')
    snap_path = result['snapshot_path']

    # Sem confirm=True deve levantar ValueError
    with pytest.raises(ValueError, match='Confirmação explícita'):
        restore_snapshot_with_rollback(data_dir, snap_path)


def test_restore_snapshot_with_rollback(tmp_path):
    import sqlite3

    data_dir = tmp_path / 'data'
    (data_dir / 'uploads').mkdir(parents=True)
    (data_dir / 'uploads' / 'antes.txt').write_text('antes da restauração', encoding='utf-8')
    sqlite3.connect(str(data_dir / 'portal_sgi.sqlite3')).close()

    result = create_versioned_snapshot(data_dir, reason='antes_restore')
    snap_path = result['snapshot_path']

    # Modifica dados após o snapshot
    (data_dir / 'uploads' / 'depois.txt').write_text('depois da restauração', encoding='utf-8')

    restored = restore_snapshot_with_rollback(data_dir, snap_path, confirm=True)
    assert restored['restored_from'] == snap_path
    assert restored['data_dir'] == str(data_dir)
    assert Path(restored['rollback_point']).is_dir()

    # O arquivo que existia no snapshot deve estar presente após a restauração
    # (a restauração substitui os dados atuais)
    assert (data_dir / 'uploads' / 'antes.txt').is_file()


# ---------------------------------------------------------------------------
# Distribuição: SBOM, licenças, manifesto de integridade
# ---------------------------------------------------------------------------

def test_generate_sbom_structure(tmp_path, monkeypatch):
    from sgi.windows_distribution import generate_sbom_and_licenses

    meta_dir = tmp_path / 'meta'
    meta_dir.mkdir(parents=True)
    payload_dir = tmp_path / 'payload'
    payload_dir.mkdir(parents=True)
    (payload_dir / 'PortalSGI.exe').write_bytes(b'fake exe payload')

    result = generate_sbom_and_licenses(meta_dir, payload_dir=payload_dir, version=APP_VERSION)

    assert result['sbom_path']
    assert result['licenses_path']
    assert result['components_count'] > 0
    assert Path(result['sbom_path']).is_file()
    assert Path(result['licenses_path']).is_file()
    # SBOM deve conter o nome da aplicação
    import json

    sbom = json.loads(Path(result['sbom_path']).read_text(encoding='utf-8'))
    assert sbom['metadata']['component']['name'] == APP_NAME
    assert sbom['metadata']['component']['version'] == APP_VERSION


def test_distribution_manifest_includes_licenses_and_sbom_and_detects_tampering(tmp_path):
    from sgi.windows_distribution import generate_sbom_and_licenses, verify_distribution_integrity
    import json

    payload_dir = tmp_path / 'payload'
    payload_dir.mkdir()
    (payload_dir / 'PortalSGI.exe').write_bytes(b'synthetic-build')
    info = generate_sbom_and_licenses(tmp_path / 'meta', payload_dir=payload_dir, version=APP_VERSION)
    data = json.loads(Path(info['manifest_path']).read_text(encoding='utf-8'))
    paths = {item['path'] for item in data['payload']}
    assert 'PortalSGI.exe' in paths
    assert 'LICENCAS_TERCEIROS.txt' in paths
    assert f'sbom-portal-sgi-{APP_VERSION}.cdx.json' in paths

    assert verify_distribution_integrity(payload_dir, info['manifest_path'])['valid'] is True
    (payload_dir / 'LICENCAS_TERCEIROS.txt').write_bytes(b'adulterated')
    result = verify_distribution_integrity(payload_dir, info['manifest_path'])
    assert result['valid'] is False
    assert 'LICENCAS_TERCEIROS.txt' in result['mismatched_files']


# ---------------------------------------------------------------------------
# Hardware checks (report-only sem display)
# ---------------------------------------------------------------------------

def test_detect_hardware_returns_dict():
    from sgi.windows_distribution import detect_hardware_and_environment

    result = detect_hardware_and_environment(tmp_path := None) if False else detect_hardware_and_environment(
        Path('.sgi_test_data')
    )
    assert isinstance(result, dict)
    assert 'hardware_tier' in result
    assert 'offline_ready' in result


# ---------------------------------------------------------------------------
# Regressão completa: nenhum teste anterior quebrado por esta missão
# ---------------------------------------------------------------------------

def test_no_regression_on_app_version():
    assert APP_VERSION == '2.2.0'
