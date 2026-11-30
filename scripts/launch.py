"""One-click launcher, local-only. Install/update dependencies by manifest hash.
No admin privileges, no global packages, no automatic model download.
"""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
import argparse, json, os, socket, subprocess, sys, time, webbrowser
from urllib.request import build_opener, ProxyHandler
ROOT=Path(__file__).resolve().parent.parent
OPENER=build_opener(ProxyHandler({}))

def install():
    requirements=ROOT/'requirements.txt'
    marker=Path(sys.prefix)/'.portal_sgi_requirements.sha256'
    digest=sha256(requirements.read_bytes()).hexdigest()
    if marker.is_file() and marker.read_text(encoding='ascii').strip()==digest:return
    subprocess.check_call([sys.executable,'-m','pip','install','-r',str(requirements)],cwd=ROOT)
    marker.write_text(digest,encoding='ascii')

def health(port):
    try:
        with OPENER.open(f'http://127.0.0.1:{port}/health',timeout=1) as r:
            data=json.load(r)
            return data.get('service')=='portal-sgi' and data.get('status')=='ok'
    except (OSError,ValueError):return False

def available_port(preferred=8765):
    for port in range(preferred,preferred+20):
        with socket.socket() as s:
            try:s.bind(('127.0.0.1',port));return port
            except OSError:continue
    raise RuntimeError('Nenhuma porta local disponível')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--no-browser',action='store_true');parser.add_argument('--check-only',action='store_true');parser.add_argument('--skip-install',action='store_true');args=parser.parse_args()
    if sys.version_info<(3,12):raise RuntimeError('Python 3.12+ necessário')
    if not args.skip_install:install()
    if args.check_only:
        import fastapi,uvicorn,sqlalchemy,pydantic
        print('Dependências disponíveis.');return 0
    if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
    from desktop_main import main as desktop
    return desktop(['--no-browser'] if args.no_browser else [])

if __name__=='__main__':raise SystemExit(main())
