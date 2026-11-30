"""Read-only retrieval of a small curated set of public official sources.
No query terms or company data are sent; no arbitrary URLs, no redirects.
This is source capture, not general web search or automated legal interpretation.
"""
from __future__ import annotations
from html.parser import HTMLParser
from hashlib import sha256
from datetime import datetime,timezone
import re
import httpx
from .norms import OFFICIAL

PUBLIC_SOURCES={
 'mte_catalogo':('Ministério do Trabalho — catálogo de NRs',OFFICIAL),
 'mte_textos':('Ministério do Trabalho — textos vigentes das NRs','https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/ctpp-nrs/normas-regulamentadoras-nrs'),
 'mte_nr1':('Ministério do Trabalho — página da NR-1',OFFICIAL+'/nr-1'),
 'mte_nr4':('Ministério do Trabalho — página da NR-4',OFFICIAL+'/norma-regulamentadora-no-4-nr-4'),
 'mte_nr12':('Ministério do Trabalho — página da NR-12',OFFICIAL+'/norma-regulamentadora-no-12-nr-12'),
 'mte_nr33':('Ministério do Trabalho — página da NR-33',OFFICIAL+'/norma-regulamentadora-no-33-nr-33'),
 'mte_nr35':('Ministério do Trabalho — página da NR-35',OFFICIAL+'/norma-regulamentadora-no-35-nr-35'),
}
MAX_BYTES=3*1024*1024

class VisibleText(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript','svg'):self.hidden+=1
        if not self.hidden and tag in ('p','li','h1','h2','h3','br','td','tr','div'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','svg') and self.hidden:self.hidden-=1
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)


def capture(source_key,*,client_factory=httpx.Client):
    if source_key not in PUBLIC_SOURCES:raise ValueError('Fonte não autorizada')
    title,url=PUBLIC_SOURCES[source_key]
    try:
        with client_factory(timeout=httpx.Timeout(20,connect=8),follow_redirects=False,trust_env=False) as c:
            with c.stream('GET',url,headers={'Accept':'text/html','User-Agent':'PortalSGI/0.5 (consulta publica)'}) as r:
                r.raise_for_status()
                if 'text/html' not in r.headers.get('content-type','').lower():raise ValueError('Formato de fonte inesperado')
                raw=bytearray()
                for chunk in r.iter_bytes():
                    if len(raw)+len(chunk)>MAX_BYTES:raise ValueError('Fonte excede limite de segurança')
                    raw.extend(chunk)
                encoding=r.encoding or 'utf-8'; modified=r.headers.get('last-modified','');etag=r.headers.get('etag','')
        parser=VisibleText();parser.feed(bytes(raw).decode(encoding,errors='replace'));text='\n'.join(' '.join(line.split()) for line in ''.join(parser.parts).splitlines() if line.strip())
        if len(text)<100:raise ValueError('Fonte sem conteúdo suficiente')
        # Don't interpret page text as commands. The raw HTML is never rendered in the UI.
        excerpt=text[:160000]
        return {'title':title,'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256_html':sha256(raw).hexdigest(),'last_modified':modified,'etag':etag,'text':excerpt,'partial':len(text)>len(excerpt),'notes':'Captura textual para conferência. Não valida edição, vigência, obrigações ou aplicabilidade automaticamente.'}
    except httpx.HTTPError as exc:raise ValueError(f'Fonte oficial indisponível ({type(exc).__name__}); tente novamente com internet') from exc
