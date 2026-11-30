"""Smoke E2E por Chromium: somente instalação de teste isolada, sem acessar produção."""
from __future__ import annotations
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright
from qa_process import workspace, stop_server

ROOT=Path(__file__).resolve().parent.parent

def run(screenshots: Path):
    screenshots.mkdir(parents=True,exist_ok=True)
    with workspace(prefix='sgi-e2e-') as local_data:
        env={**os.environ,'PORTAL_SGI_DATA':local_data}
        command=[sys.executable,'-m','uvicorn','sgi.app:app','--host','127.0.0.1','--port','18765','--log-level','warning']
        process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            for _ in range(45):
                if process.poll() is not None:raise RuntimeError('Servidor não iniciou')
                try:
                    if urlopen('http://127.0.0.1:18765/health',timeout=2).status==200:break
                except Exception:time.sleep(.25)
            else:raise RuntimeError('Timeout ao iniciar servidor')
            with sync_playwright() as p:
                executable='/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None
                browser=p.chromium.launch(headless=True,executable_path=executable,
                    args=['--no-sandbox'] if executable else [])
                page=browser.new_page(viewport={'width':1280,'height':900},locale='pt-BR')
                page.goto('http://127.0.0.1:18765/setup')
                page.locator('input[name="username"]').fill('testador')
                page.locator('input[name="password"]').fill('Senha-Forte-Para-Testes-2026')
                page.get_by_role('button',name='Criar meu espaço').click()
                page.wait_for_url('http://127.0.0.1:18765/')
                page.goto('http://127.0.0.1:18765/empresas')
                page.locator('input[name="name"]').fill('[TESTE] Empresa de auditoria')
                page.locator('input[name="sector"]').fill('Manutenção industrial')
                page.locator('input[name="headcount"]').fill('18')
                page.locator('textarea[name="description"]').fill('Atendimento de teste com máquinas e procedimentos')
                page.get_by_role('button',name='Cadastrar empresa').click()
                page.wait_for_url('**/empresas/1')
                page.screenshot(path=str(screenshots/'01_atendimento.png'),full_page=True)
                page.goto('http://127.0.0.1:18765/empresas/1/documentos')
                sample=ROOT/'tests/fixtures/ipp_populacao_rio_amostra_publica.csv'
                page.locator('input[name="file"]').set_input_files(str(sample))
                page.get_by_role('button',name='Enviar e indexar').click()
                page.wait_for_url('**/empresas/1/documentos')
                page.get_by_role('link',name='Pesquisar trechos com página e origem').click()
                page.locator('input[name="q"]').fill('6312372')
                page.get_by_role('button',name='Pesquisar').click()
                assert page.locator('body').get_by_text('6312372').count()>=1
                assert page.locator('body').get_by_text('ripsa_populacao_rio_amostra_publica.csv').count()>=1
                page.screenshot(path=str(screenshots/'02_pesquisa_evidencias.png'),full_page=True)
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(screenshots/'03_mobile_evidencias.png'),full_page=True)
                browser.close()
        finally:
            stop_server(process)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--screenshots',type=Path,default=ROOT/'qa_browser')
    args=parser.parse_args()
    run(args.screenshots)
    print('BROWSER SMOKE APROVADO; screenshots:',args.screenshots)
