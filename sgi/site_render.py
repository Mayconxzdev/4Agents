"""Optional read-only browser capture of explicitly approved public company sites.
No user browser profile, login, POST, downloads or external origins.
"""
from urllib.parse import urlsplit
from datetime import datetime,timezone
from hashlib import sha256
import os,re
from pathlib import Path

APPROVED={'vesper.ind.br','www.vesper.ind.br','ventrio.ind.br','www.ventrio.ind.br'}
def render_site(url):
    from .autonomy import public_url
    url=public_url(url);host=urlsplit(url).hostname
    if host not in APPROVED:return []
    from playwright.sync_api import sync_playwright
    out=[]
    with sync_playwright() as p:
        try:browser=p.chromium.launch(channel='msedge',headless=True,timeout=12000)
        except Exception:
            root=Path(__file__).resolve().parent.parent
            if (root/'.pw-browsers').exists():os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(root/'.pw-browsers'))
            browser=p.chromium.launch(headless=True,timeout=12000)
        try:
            context=browser.new_context(accept_downloads=False,service_workers='block',java_script_enabled=True)
            def route(r):
                u=urlsplit(r.request.url)
                if u.scheme=='https' and u.hostname==host and r.request.method=='GET' and r.request.resource_type not in ('image','media','font'):
                    r.continue_()
                else:r.abort()
            context.route('**/*',route)
            if hasattr(context,'route_web_socket'):context.route_web_socket('**/*',lambda ws:ws.close())
            page=context.new_page()
            targets=[url]
            if host in ('vesper.ind.br','www.vesper.ind.br'):
                targets += ['https://'+host+'/produtos/exaustores/axiais/super-portatil','https://'+host+'/produtos/exaustores/axiais/a-prova-de-explosao']
            if host in ('ventrio.ind.br','www.ventrio.ind.br'):
                targets += ['https://'+host+'/produtos/exaustores/de-banheiro/redondo-liso','https://'+host+'/produtos/exaustores/de-banheiro/cozinha-com-grade-extra']
            for i in range(3):
                if i>=len(targets):break
                target=targets[i]
                try:
                    page.goto(target,wait_until='domcontentloaded',timeout=15000)
                    page.wait_for_timeout(1200)
                    text=page.locator('body').inner_text(timeout=5000)
                    text='\n'.join(dict.fromkeys(' '.join(x.split()) for x in text.splitlines() if len(x.strip())>25))
                    if len(text)>250:
                        out.append({'title':'Site institucional renderizado: '+host,'url':target,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256_html':sha256(text.encode()).hexdigest(),'text':text[:25000],'partial':len(text)>25000,'notes':'SHA256 do texto renderizado; declaração pública, não certificação ou evidência de campo.'})
                    if i==0:
                        links=page.locator('a[href]').evaluate_all("(els)=>els.map(x=>x.href)")
                        for link in links:
                            u=urlsplit(link)
                            if u.hostname==host and u.scheme=='https' and not u.query and not u.fragment and re.search(r'/(sobre|empresa|solucoes|produtos|servicos|qualidade)',u.path,re.I) and link not in targets:
                                targets.append(link)
                                if len(targets)>=3:break
                except Exception:continue
            context.close()
        finally:browser.close()
    return out
