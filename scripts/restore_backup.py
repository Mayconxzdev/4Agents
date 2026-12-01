"""Restaura um backup completo após parar o servidor Portal SGI.

Não faz upload, não usa rede e não recupera o segredo da sessão anterior.
Uso: python scripts/restore_backup.py ARQUIVO.zip --confirm
"""
from __future__ import annotations
from contextlib import closing
import argparse
from datetime import datetime
from pathlib import Path
import os
import re
import shutil
import socket
import sqlite3
import sys
import tempfile
import zipfile
from hashlib import sha256
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sgi.documents import ALLOWED_EXTENSIONS, MAX_UPLOAD

ALLOWED = re.compile(r'uploads/[0-9a-f]{32}(?:' + '|'.join(map(re.escape, sorted(ALLOWED_EXTENSIONS))) + r')$')
MAX_BACKUP_UNCOMPRESSED = 2 * 1024**3


def check_port(port=8765):
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=0.25): return True
    except OSError:
        return False


def restore(archive:Path,folder:Path, confirm:bool=False, check_server:bool=True):
    if not confirm: raise RuntimeError("Use --confirm após conferir o backup e interromper o Portal SGI")
    if check_server and check_port(): raise RuntimeError("Pare o servidor local antes de restaurar o banco")
    folder=folder.expanduser().resolve()
    if not archive.is_file(): raise FileNotFoundError(str(archive))
    with zipfile.ZipFile(archive) as zipped:
        entries=zipped.infolist()
        names=[e.filename for e in entries]
        if len(names)!=len(set(names)): raise ValueError("Backup contém arquivos duplicados")
        if 'portal_sgi.sqlite3' not in names: raise ValueError("Banco não encontrado no ZIP")
        for entry in entries:
            name=entry.filename
            if name not in ("portal_sgi.sqlite3", "LEIA_ME.txt") and not ALLOWED.fullmatch(name):
                raise ValueError(f"Caminho inesperado no backup: {name}")
            if entry.file_size>(MAX_UPLOAD if name.startswith('uploads/') else MAX_BACKUP_UNCOMPRESSED):
                raise ValueError("Arquivo grande demais")
        if sum(e.file_size for e in entries)>MAX_BACKUP_UNCOMPRESSED:
            raise ValueError("Backup grande demais; restauração interrompida")
        with tempfile.TemporaryDirectory() as temp:
            staging=Path(temp)
            for info in entries:
                if info.filename == 'LEIA_ME.txt': continue
                target=(staging/info.filename).resolve()
                if staging.resolve() not in target.parents: raise ValueError("Caminho inseguro")
                target.parent.mkdir(parents=True,exist_ok=True)
                with zipped.open(info,'r') as source,target.open('wb') as output:
                    shutil.copyfileobj(source,output)
            dbfile=staging/'portal_sgi.sqlite3'
            with closing(sqlite3.connect(str(dbfile))) as db:
                result=db.execute('PRAGMA integrity_check').fetchone()[0]
                if result!='ok': raise ValueError("Banco com inconsistência interna")
                from sgi.storage import SCHEMA_VERSION
                if db.execute('PRAGMA user_version').fetchone()[0] > SCHEMA_VERSION:
                    raise ValueError('O backup veio de uma versão mais recente do Portal.')
                if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
                    raise ValueError('O backup contém referências inconsistentes.')
                expected={'users','companies','documents','requirements','events'}
                tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not expected.issubset(tables): raise ValueError("Não é um banco Portal SGI válido")
                for name, digest in db.execute('SELECT DISTINCT storage_name, sha256 FROM documents'):
                    if not ALLOWED.fullmatch('uploads/' + name):
                        raise ValueError('Nome de anexo inválido no banco de backup')
                    attachment = staging / 'uploads' / name
                    if not attachment.is_file() or sha256(attachment.read_bytes()).hexdigest() != digest:
                        raise ValueError('Backup incompleto ou com anexo alterado')
            folder.mkdir(parents=True,exist_ok=True)
            # Old files are preserved in a recovery snapshot on the same volume.
            recovery=folder/f"before_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            recovery.mkdir(exist_ok=False)
            for source in [folder/'portal_sgi.sqlite3',folder/'uploads']:
                if source.exists(): shutil.move(str(source),str(recovery/source.name))
            (folder/'uploads').mkdir(exist_ok=True)
            shutil.move(str(dbfile),str(folder/'portal_sgi.sqlite3'))
            if (staging/'uploads').exists():
                for item in (staging/'uploads').iterdir():
                    shutil.move(str(item),str(folder/'uploads'/item.name))
            return recovery


if __name__=='__main__':
    parser=argparse.ArgumentParser(description="Restauração offline do Portal SGI")
    parser.add_argument('archive',type=Path,help="Backup .zip gerado pelo aplicativo")
    parser.add_argument('--data-dir',type=Path,default=Path(os.environ.get('PORTAL_SGI_DATA',str(Path.home()/'.portal_sgi'))))
    parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args()
    try:
        recovery=restore(args.archive,args.data_dir,args.confirm)
    except Exception as exc:
        parser.exit(1,f"Falha: {exc}\n")
    print(f"Restauração concluída. Cópia dos dados anteriores: {recovery}")
