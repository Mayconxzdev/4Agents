"""Isolated acceptance-test process and workspace management."""
from contextlib import contextmanager
import os
import shutil
import subprocess
import tempfile
import time

@contextmanager
def workspace(prefix):
    directory=tempfile.mkdtemp(prefix=prefix)
    try:
        yield directory
    finally:
        for attempt in range(20):
            try:
                shutil.rmtree(directory)
                break
            except FileNotFoundError:
                if not os.path.exists(directory): break
                raise
            except PermissionError:
                if attempt==19: raise
                time.sleep(.5)

def stop_server(process):
    if process.poll() is None:
        if os.name=='nt':
            # The venv redirector can spawn a second Python process. Stop only
            # this isolated QA process tree, not other Python or browser tasks.
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           timeout=15,check=False)
        else:
            process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
