"""Verifica integralmente ZIP Windows portátil contra manifesto de SHA-256.

Não extrai, não executa binários, não ignora arquivos desconhecidos.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def verify(zip_path: Path, manifest_path: Path) -> dict:
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    records=manifest['payload']
    expected={
        'PortalSGI-Portable/'+str(r['path']).replace('\\','/'):r
        for r in records
    }
    with ZipFile(zip_path, 'r') as archive:
        available={entry.filename for entry in archive.infolist() if not entry.is_dir()}
        allowed=set(expected)|{'PortalSGI-Portable/LEIA-ME.txt'}
        if available != allowed:
            raise RuntimeError(f'Divergência no ZIP: ausentes={sorted(allowed-available)[:7]}, extras={sorted(available-allowed)[:7]}')
        for path in available:
            segments=PurePosixPath(path).parts
            if ('..' in segments or path.startswith('/') or ':' in path):
                raise RuntimeError(f'Caminho inseguro no ZIP: {path}')
        count=0
        for name, record in expected.items():
            h=hashlib.sha256()
            with archive.open(name) as stream:
                while chunk:=stream.read(1024*1024):
                    h.update(chunk)
            if h.hexdigest().lower()!=record['sha256'].lower():
                raise RuntimeError(f'SHA-256 divergente para {name}')
            if archive.getinfo(name).file_size != record['bytes']:
                raise RuntimeError(f'Tamanho divergente para {name}')
            count += 1
    return {
        'zip':str(zip_path),'manifest':str(manifest_path),
        'valid':True,'files_verified':count,
        'zip_sha256':hashlib.sha256(zip_path.read_bytes()).hexdigest(),
        'size_bytes':zip_path.stat().st_size,
        'execution_tested':False,
    }


if __name__ == '__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('zip',type=Path)
    ap.add_argument('manifest',type=Path)
    args=ap.parse_args()
    print(json.dumps(verify(args.zip,args.manifest),ensure_ascii=False,indent=2))
