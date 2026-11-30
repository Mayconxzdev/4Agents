from pathlib import Path
import os,subprocess,time
from urllib.request import build_opener,ProxyHandler
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright
from qa_process import workspace,stop_server
ROOT=Path(__file__).resolve().parents[1]
opener=build_opener(ProxyHandler({}))
with workspace('sgi-ocr-accept-') as td:
    root=Path(td);env=dict(os.environ);env['PORTAL_SGI_DATA']=str(root/'data')
    base='http://127.0.0.1:18767'
    img=Image.new('RGB',(1400,450),'white');draw=ImageDraw.Draw(img);font=ImageFont.truetype('arial.ttf',54)
    draw.text((60,100),'Registro de inspeção industrial',font=font,fill='black')
    draw.text((60,190),'Equipamento identificado: ALFA 582',font=font,fill='black')
    file=root/'registro.pdf';img.save(file,format='PDF',resolution=150)
    with (ROOT/'qa_ocr_exe_server.log').open('wb') as log:
        proc=subprocess.Popen([str(ROOT/'.release/PortalSGI/PortalSGI.exe'),'--no-browser','--port','18767'],env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if proc.poll() is not None:raise RuntimeError('Executável encerrou')
                try:
                    with opener.open(base+'/health',timeout=1) as r:
                        if r.status==200:break
                except OSError:time.sleep(.25)
            else:raise RuntimeError('Servidor não respondeu')
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(locale='pt-BR',viewport={'width':1280,'height':900})
                page.goto(base+'/setup')
                page.locator('[name=username]').fill('testador')
                page.locator('[name=password]').fill('Senha-Forte-SGI-2026!')
                page.get_by_role('button',name='Criar meu espaço').click()
                page.wait_for_url(base+'/')
                page.goto(base+'/empresas')
                page.locator('[name=name]').fill('[TESTE] OCR')
                page.locator('[name=sector]').fill('Indústria')
                page.get_by_role('button',name='Cadastrar empresa').click()
                page.wait_for_url('**/empresas/1')
                page.goto(base+'/empresas/1/documentos')
                page.locator('[name=file]').set_input_files(str(file))
                page.get_by_role('button',name='Enviar e indexar').click()
                page.get_by_role('link',name='Indexação ampliada / OCR').click()
                page.locator('[name=ocr]').check()
                page.get_by_role('button',name='Processar arquivo novamente').click()
                page.wait_for_load_state('networkidle')
                assert '1 páginas/imagens processadas com OCR' in page.locator('body').inner_text()
                page.goto(base+'/empresas/1/evidencias?q=ALFA+582')
                assert 'ALFA 582' in page.locator('body').inner_text()
                page.screenshot(path=str(ROOT/'qa_ocr_exe.png'),full_page=True)
                browser.close()
                print('OCR NO EXECUTAVEL: OK',flush=True)
        finally:stop_server(proc)
