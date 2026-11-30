"""Desktop entry point, source or frozen. All client data stays outside the binary."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser
from urllib.request import build_opener, ProxyHandler

OPENER=build_opener(ProxyHandler({}))

def health(port):
    try:
        with OPENER.open(f"http://127.0.0.1:{port}/health",timeout=1) as response:
            info=json.load(response)
        return info.get("status")=="ok" and info.get("service")=="portal-sgi"
    except (OSError,ValueError): return False

@contextmanager
def instance_lock(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'instance.lock').open('a+b') as f:
        if f.tell()==0:
            f.write(b'0'); f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try: yield True
        finally:
            f.seek(0)
            if os.name=='nt': msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def local_models():
    # List model names only. Never download or transmit client data.
    try:
        with OPENER.open("http://127.0.0.1:11434/api/tags",timeout=2) as response:
            return {x.get('name') for x in json.load(response).get('models',[])}
    except (OSError,ValueError,TypeError):return set()

def main(argv=None):
    parser=argparse.ArgumentParser(description="Portal SGI local")
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('--restore',type=Path)
    parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args(argv)
    if not 1024<=args.port<=65535:parser.error("Porta inválida")
    folder=Path(os.environ.get('PORTAL_SGI_DATA',str(Path.home()/'.portal_sgi'))).resolve()
    with instance_lock(folder) as locked:
        if not locked:
            if not args.restore and health(args.port):
                if not args.no_browser:webbrowser.open(f'http://127.0.0.1:{args.port}')
                print('O Portal já está aberto.')
                return 0
            print('O Portal está ocupado. Feche a outra janela antes de prosseguir.')
            return 1
        if args.restore:
            from scripts.restore_backup import restore
            result=restore(args.restore,folder,confirm=args.confirm,check_server=True)
            print('Backup restaurado. Cópia anterior:',result);return 0
        # Only an installed local model is offered; no data is sent to the cloud.
        names=local_models()
        if 'nomic-embed-text:latest' in names:
            os.environ.setdefault('SGI_SEMANTIC_MODEL','nomic-embed-text:latest')
        if args.check_only:
            from sgi.app import app
            from sgi.indexing import ocr_available,pdf_renderer_available
            print('PORTAL SGI OK',app.version,'OCR',ocr_available(),'PDF',pdf_renderer_available(),flush=True)
            return 0
        with socket.socket() as probe:
            try:probe.bind(('127.0.0.1',args.port))
            except OSError:
                print('Porta local ocupada. Encerre a outra instalação ou escolha uma porta livre.')
                return 1
        from sgi.app import app
        import uvicorn
        url=f'http://127.0.0.1:{args.port}'
        print('Portal SGI:',url,'\nFeche esta janela para encerrar. Seus dados permanecem salvos.',flush=True)
        if not args.no_browser:
            def open_when_ready():
                for _ in range(80):
                    if health(args.port):
                        webbrowser.open(url);return
                    time.sleep(.25)
            threading.Thread(target=open_when_ready,daemon=True).start()
        uvicorn.run(app,host='127.0.0.1',port=args.port,log_level='warning',access_log=False)
        return 0

if __name__=='__main__':raise SystemExit(main())
