"""Pré-checagem local e não invasiva do notebook. Não envia telemetria."""
from pathlib import Path
import importlib.util
import os
import platform
import shutil
import sqlite3
import sys


def memory_gb():
    system=platform.system()
    if system=='Windows':
        try:
            import ctypes
            from ctypes import wintypes
            class STATUS(ctypes.Structure):
                _fields_=[('dwLength',wintypes.DWORD),('dwMemoryLoad',wintypes.DWORD),
                          ('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),
                          ('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),
                          ('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),
                          ('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
            status=STATUS();status.dwLength=ctypes.sizeof(STATUS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.ullTotalPhys/(1024**3),1)
        except Exception:return None
    if system=='Linux':
        try:
            line=next(x for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemTotal:'))
            return round(int(line.split()[1])/(1024**2),1)
        except Exception:return None
    return None


def run():
    root=Path(__file__).resolve().parents[1]
    data=Path(os.environ.get('PORTAL_SGI_DATA',str(Path.home()/'.portal_sgi'))).expanduser()
    disk=shutil.disk_usage(root)
    ram=memory_gb()
    with sqlite3.connect(':memory:') as conn:
        try:
            conn.execute('CREATE VIRTUAL TABLE test_fts USING fts5(content)')
            fts='disponível'
        except sqlite3.DatabaseError:fts='indisponível (a busca usa alternativa simples)'
    packages=['fastapi','uvicorn','sqlalchemy','jinja2','docx','pptx','pypdf','reportlab','openpyxl','httpx','pydantic','PIL']
    missing=[x for x in packages if importlib.util.find_spec(x) is None]
    print('PORTAL SGI 0.5 — DIAGNÓSTICO LOCAL')
    print('Sistema:',platform.system(),platform.release(), '| Python:',platform.python_version())
    print('Arquitetura:',platform.machine(),'| RAM:',f'{ram} GB' if ram else 'não detectada')
    print('Espaço livre na instalação:',round(disk.free/(1024**3),1),'GB')
    print('SQLite FTS5:',fts)
    # project root is added by the module invocation or standalone script
    if str(root) not in sys.path: sys.path.insert(0,str(root))
    from sgi.indexing import ocr_available, pdf_renderer_available
    print("OCR Tesseract:", "detectado" if ocr_available() else "opcional, não instalado")
    print("Renderizador PDF:", "detectado" if pdf_renderer_available() else "opcional, não instalado")
    print('Bibliotecas principais:', 'ok' if not missing else 'ausentes: '+', '.join(missing))
    print('Pasta de dados configurada:', 'sim' if os.environ.get('PORTAL_SGI_DATA') else 'padrão do usuário')
    print('Banco existente:', 'sim' if (data/'portal_sgi.sqlite3').exists() else 'não')
    if ram is not None and ram<8:
        print('PERFIL: notebook modesto. Não exija modelo local. IA externa somente com autorização.')
    elif ram is not None and ram<16:
        print('PERFIL: processamento documental local; modelos pequenos opcionais após testes.')
    elif ram:
        print('PERFIL: adequado a testes de IA local; desempenho precisa ser medido no equipamento.')
    if disk.free<2*1024**3:print('ALERTA: menos de 2 GB livres. Libere espaço antes de instalar e enviar documentos.')
    if sys.version_info<(3,12):print('ERRO: esta versão requer Python 3.12 ou superior.')
    print('Nenhuma informação foi enviada pela rede. Este diagnóstico não é teste de homologação.')
    return 1 if sys.version_info<(3,12) else 0

if __name__=='__main__':raise SystemExit(run())
