"""Separate PDF-rendering worker for Portal SGI (Mission 14).

Consumes worker sub-tasks from the same SQLite database as the app. The app
opens and works without this process; the worker never receives the acervo or
the database path, only an authorized staged copy plus a signed envelope.

Examples:
    .venv\\Scripts\\python.exe scripts\\worker_sgi.py --data-dir C:\\Portal --once
    .venv\\Scripts\\python.exe scripts\\worker_sgi.py --data-dir C:\\Portal --watch
"""
from __future__ import annotations

import argparse
from pathlib import Path
from time import sleep
import json
import os
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sgi.storage import initialize_storage
from sgi.worker_queue import claim_next, health, process_claimed, purge_expired


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--worker-id', default=f'{socket.gethostname()}-{os.getpid()}')
    parser.add_argument('--once', action='store_true', help='Processa no maximo uma tarefa e sai.')
    parser.add_argument('--watch', action='store_true', help='Fica ouvindo a fila.')
    parser.add_argument('--interval', type=float, default=1.0)
    parser.add_argument('--lease-seconds', type=int, default=90)
    parser.add_argument('--purge-days', type=int, default=None)
    args = parser.parse_args()
    if not args.once and not args.watch:
        parser.error('Informe --once ou --watch.')

    folder = args.data_dir.resolve()
    engine, factory, _ = initialize_storage(folder)
    if args.purge_days is not None:
        print(json.dumps(purge_expired(factory, folder, keep_days=args.purge_days), ensure_ascii=False))
    print(json.dumps({'worker_id': args.worker_id, 'health': health(folder, factory)},
                     ensure_ascii=False))
    processed = 0
    try:
        while True:
            task = claim_next(factory, args.worker_id, lease_seconds=args.lease_seconds)
            if task is None:
                if args.once:
                    break
                sleep(max(0.1, args.interval))
                continue
            result = process_claimed(factory, folder, task, worker_id=args.worker_id)
            print(json.dumps({'task_id': task['id'], 'company_id': task['company_id'],
                              'status': result['status'], 'attempt': result['attempt'],
                              'last_error': result['last_error'],
                              'progress': result['progress']}, ensure_ascii=False))
            processed += 1
            if args.once:
                break
    except KeyboardInterrupt:
        return 130
    finally:
        engine.dispose()
    return 0 if processed or args.watch else 0


if __name__ == '__main__':
    raise SystemExit(main())
