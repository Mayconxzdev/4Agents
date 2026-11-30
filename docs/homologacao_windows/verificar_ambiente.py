from importlib.metadata import version
import httpx, tempfile, pathlib, json
from playwright.sync_api import sync_playwright
print("DEPENDENCIAS", {x:version(x) for x in ["fastapi","sqlalchemy","pydantic","playwright","pytest"]},flush=True)
try:
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True)
        page=b.new_page();page.set_content("<h1>Portal SGI - teste isolado</h1>")
        assert page.locator("h1").inner_text()=="Portal SGI - teste isolado"
        b.close();print("BROWSER_RUNTIME_OK",flush=True)
except Exception as e:print("BROWSER_RUNTIME_FAIL",str(e)[:300],flush=True)
for url in ["https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/ctpp-nrs/normas-regulamentadoras-nrs"]:
    try:
        r=httpx.get(url,timeout=12,follow_redirects=False,trust_env=False);print("MTE_HTTP",r.status_code,len(r.content),flush=True)
    except Exception as e:print("MTE_FAIL",type(e).__name__,flush=True)
