"""User-facing browser acceptance in a fresh, synthetic workspace.
Run with `--live-ai` only when qwen3:4b (or --model) is installed on local Ollama.
No account, company or confidential data from production is used.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from zipfile import ZipFile
from playwright.sync_api import sync_playwright
from qa_process import workspace, stop_server
ROOT=Path(__file__).resolve().parent.parent
OPENER=build_opener(ProxyHandler({}))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--live-ai',action='store_true');parser.add_argument('--model',default='qwen3:4b');parser.add_argument('--screenshots',type=Path,default=ROOT/'qa_guided');parser.add_argument('--executable',type=Path);args=parser.parse_args()
    args.screenshots.mkdir(parents=True,exist_ok=True)
    with workspace(prefix='sgi-guided-') as td:
        folder=Path(td);env=dict(os.environ);env['PORTAL_SGI_DATA']=str(folder/'data')
        for key in ('SGI_PROVIDERS_JSON','SGI_AI_BASE_URL','SGI_AI_MODEL','SGI_AI_API_KEY','SGI_AI_STYLE','SGI_AI_EXTERNAL'):env.pop(key,None)
        if args.live_ai:
            env['SGI_PROVIDERS_JSON']=json.dumps([{'name':'ollama-local','base_url':'http://127.0.0.1:11434/v1','model':args.model,'key_env':'SGI_LOCAL_API_KEY','local':True,'api_style':'ollama'}])
        source=folder/'registros.txt';source.write_text('Material próprio fictício. Registros identificam origem, data, escopo, responsável e revisão. Quando faltar dado, registre a lacuna e solicite confirmação. Ausência de evidência não prova descumprimento. Máquina de corte: confirmar inventário e inspeções.',encoding='utf-8')
        csv=folder/'dados.csv';csv.write_text('Data;Volume\n01/11/2026;8\n02/11/2026;12\n',encoding='utf-8')
        port=18766;base=f'http://127.0.0.1:{port}'
        log=(args.screenshots/'servidor.log').open('wb')
        command=[str(args.executable.resolve()),'--no-browser','--port',str(port)] if args.executable else [sys.executable,'-m','uvicorn','sgi.app:app','--host','127.0.0.1','--port',str(port)]
        proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                if proc.poll() is not None:raise RuntimeError('Servidor não iniciou')
                try:
                    if OPENER.open(base+'/health',timeout=1).status==200:break
                except OSError:time.sleep(.3)
            else:raise RuntimeError('Servidor não respondeu')
            with sync_playwright() as p:
                exe='/usr/bin/chromium' if Path('/usr/bin/chromium').is_file() else None
                browser=p.chromium.launch(headless=True,executable_path=exe,args=['--no-sandbox'] if exe else [])
                page=browser.new_page(viewport={'width':1280,'height':900},locale='pt-BR',accept_downloads=True)
                page.goto(base+'/setup');page.locator('[name=username]').fill('testador');page.locator('[name=password]').fill('Senha-Forte-SGI-2026!');page.get_by_role('button',name='Criar meu espaço').click();page.wait_for_url(base+'/')
                page.goto(base+'/empresas');page.locator('[name=name]').fill('[TESTE] Empresa fictícia');page.locator('[name=sector]').fill('Manutenção industrial');page.locator('[name=headcount]').fill('18');page.get_by_role('button',name='Cadastrar empresa').click();page.wait_for_url('**/empresas/1')
                for file in (source,csv):
                    page.goto(base+'/empresas/1/documentos');page.locator('[name=file]').set_input_files(str(file));page.get_by_role('button',name='Enviar e indexar').click();page.wait_for_load_state('networkidle')
                jobs=base+'/empresas/1/trabalhos';page.goto(jobs);page.screenshot(path=str(args.screenshots/'01_objetivos.png'),full_page=True)
                def prepare(objective,request):
                    page.goto(jobs+'?objetivo='+objective);page.locator('[name=request_text]').fill(request)
                def execute(name,wait=60000):
                    page.get_by_role('button',name='Preparar meu trabalho').click();page.wait_for_url('**/trabalhos/*');joburl=page.url
                    page.get_by_role('button',name='Aprovar plano e executar trabalho').click()
                    deadline=time.monotonic()+wait/1000
                    while time.monotonic()<deadline:
                        page.wait_for_timeout(1200);page.goto(joburl)
                        text=page.locator('.eyebrow').first.inner_text().lower()
                        if 'aguardando revisão' in text:break
                        if 'pausado' in text:raise RuntimeError('Trabalho pausado: '+page.locator('main').inner_text()[:1000])
                    else:raise RuntimeError('Timeout do trabalho '+name)
                    with page.expect_download() as dl:page.get_by_role('link',name='Baixar todos os materiais (ZIP)').click()
                    path=args.screenshots/(name+'.zip');dl.value.save_as(path)
                    with ZipFile(path) as z:assert 'relatorio-geral.docx' in z.namelist() and z.testzip() is None
                    page.screenshot(path=str(args.screenshots/(name+'.png')),full_page=True)
                    print('BROWSER OK',name,flush=True)
                prepare('qualidade','Preparar diagnóstico e plano de auditoria com registros.');page.locator('[name=document_ids][value="1"]').check();execute('02_qualidade')
                prepare('seguranca','Investigar máquinas e condições de segurança.');page.locator('[name=document_ids][value="1"]').check();execute('03_nrs')
                prepare('dados','Calcular volume mensal informado na planilha.');page.get_by_text('Calcular indicador usando planilha',exact=True).click();page.locator('[name=metric_document_id]').select_option('2');page.wait_for_function("document.querySelector('[data-profile-status]').textContent.includes('2 registros')");page.locator('[name=metric_name]').fill('Volume mensal');page.locator('[name=metric_period_col]').fill('Data');page.locator('[name=metric_value_col]').fill('Volume');execute('04_dados')
                if args.live_ai:
                    prepare('treinamento','Treinamento introdutório de 1 hora sobre rastreabilidade de registros. Dois módulos, três questões, exemplos e exercícios.');page.locator('[name=document_ids][value="1"]').check();page.locator('[name=guided_ai]').check();page.locator('[name=source_ai_authorized]').check();execute('05_curso',300000)
                    with ZipFile(args.screenshots/'05_curso.zip') as z:assert any(n.endswith('slides.pptx') for n in z.namelist())
                else:print('PENDENTE: curso com inferência real (use --live-ai)',flush=True)
                page.set_viewport_size({'width':390,'height':844});page.goto(jobs);page.screenshot(path=str(args.screenshots/'06_mobile.png'),full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                browser.close()
        finally:
            stop_server(proc)
            log.close()
    print('CENÁRIOS LOCAIS APROVADOS; qualidade técnica/normativa ainda exige revisão.',flush=True)
if __name__=='__main__':main()
