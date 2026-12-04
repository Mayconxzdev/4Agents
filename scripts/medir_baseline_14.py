"""Mede o perfil leve da Missão 14: abertura fria, pico de RAM e tamanho em disco.

Executa a janela real do Windows (não offscreen) com base temporária vazia,
sem rede e sem worker remoto, e grava um JSON reproduzível.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ('cb', wt.DWORD), ('PageFaultCount', wt.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t),
    ]


def peak_rss_mb():
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    fn = getattr(ctypes.windll.kernel32, 'K32GetProcessMemoryInfo', None) or \
        getattr(ctypes.windll.psapi, 'GetProcessMemoryInfo', None)
    if fn is None:
        return None
    fn.argtypes = [wt.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), wt.DWORD]
    fn.restype = wt.BOOL
    ok = fn(handle, ctypes.byref(counters), counters.cb)
    return round(counters.PeakWorkingSetSize / (1024 * 1024), 1) if ok else None


def tree_size_mb(*paths):
    total = 0
    for base in paths:
        base = Path(base)
        if base.is_file():
            total += base.stat().st_size
            continue
        for folder, _dirs, files in os.walk(base):
            for name in files:
                try:
                    total += (Path(folder) / name).stat().st_size
                except OSError:
                    pass
    return round(total / (1024 * 1024), 1)


def import_seconds():
    code = ('import time; t=time.perf_counter(); import native_main; '
            'print(round(time.perf_counter()-t, 3))')
    out = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True,
                         text=True, timeout=180)
    return float(out.stdout.strip()) if out.returncode == 0 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication
    from native_main import Window
    from sgi.native_service import Service

    app = QApplication.instance() or QApplication([])
    if sys.platform != 'win32' or app.platformName() != 'windows':
        raise SystemExit('Requer a plataforma Qt real do Windows, não offscreen.')

    start = time.perf_counter()
    service = Service(Path(os.environ.get('TEMP', '.')) / 'sgi-baseline14')
    win = Window(service)
    win.show()
    app.processEvents()
    deadline = time.perf_counter() + 60
    while time.perf_counter() < deadline and not win.isVisible():
        app.processEvents()
        time.sleep(.02)
    cold_start = round(time.perf_counter() - start, 2)
    latency = round(import_seconds(), 3)

    report = {
        'date': time.strftime('%Y-%m-%dT%H:%M:%S'),
        'platform': app.platformName(),
        'window_visible': win.isVisible(),
        'python': sys.version.split()[0],
        'import_native_main_s': latency,
        'cold_start_to_visible_s': cold_start,
        'peak_rss_mb': peak_rss_mb(),
        'disk_mb': {
            'source': tree_size_mb(ROOT / 'sgi', ROOT / 'scripts', ROOT / 'tests',
                                   ROOT / 'native_main.py', ROOT / 'native_service.py'),
            'venv': tree_size_mb(ROOT / '.venv'),
            'installer_artifacts': tree_size_mb(ROOT / 'ENTREGA'),
        },
        'network_required': False,
        'worker_running': False,
    }
    try:
        report['git_head'] = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                            capture_output=True, text=True).stdout.strip()
        report['git_branch'] = subprocess.run(['git', 'branch', '--show-current'], cwd=ROOT,
                                              capture_output=True, text=True).stdout.strip()
    finally:
        win.hide()
        win.pool.waitForDone(10000)
        app.processEvents()
        service.close()

    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
