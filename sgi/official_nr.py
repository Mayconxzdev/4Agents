"""Resolve official NR links from current catalog; no unsupported legal conclusions."""
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from concurrent.futures import ThreadPoolExecutor
import re,httpx
from .norms import OFFICIAL
from .research import VisibleText,capture
from hashlib import sha256
from datetime import datetime,timezone

class Links(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.href=None;self.text=[];self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.href=dict(attrs).get('href');self.text=[]
    def handle_data(self,d):
        if self.href:self.text.append(d)
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            self.links.append((self.href,' '.join(''.join(self.text).split())));self.href=None

def get_html(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname!='www.gov.br' or not u.path.startswith('/trabalho-e-emprego/'):raise ValueError('Fonte não autorizada')
    with httpx.Client(timeout=httpx.Timeout(15,connect=5),follow_redirects=False,trust_env=False) as c:
        with c.stream('GET',url) as r:
            r.raise_for_status()
            if 'text/html' not in r.headers.get('content-type',''):raise ValueError('Tipo não HTML')
            raw=bytearray()
            for chunk in r.iter_bytes():
                if len(raw)+len(chunk)>3_000_000:raise ValueError('Limite de fonte')
                raw.extend(chunk)
            return bytes(raw),r.encoding or 'utf-8'

def catalog():
    raw,encoding=get_html(OFFICIAL);p=Links();p.feed(raw.decode(encoding,errors='replace'));out={}
    for href,text in p.links:
        m=re.match(r'NR\s*[-–]?\s*(\d{1,2})\s*[-–]',text,re.I)
        if not m:continue
        n=int(m[1]);url=urljoin(OFFICIAL+'/',href);u=urlsplit(url)
        if n in (2,27) or 'REVOGADA' in text.upper() or u.hostname!='www.gov.br' or not u.path.startswith('/trabalho-e-emprego/'):continue
        out[f'NR-{n:02d}']={'code':f'NR-{n:02d}','title':text,'url':url}
    if len(out)<30:raise ValueError('Catálogo oficial incompleto; verificar manualmente.')
    return out

def detail(item):
    raw,encoding=get_html(item['url']);html=raw.decode(encoding,errors='replace')
    p=VisibleText();p.feed(html);text='\n'.join(' '.join(x.split()) for x in ''.join(p.parts).splitlines() if x.strip())
    l=Links();l.feed(html)
    pdfs=[]
    for href,title in l.links:
        url=urljoin(item['url']+'/',href);u=urlsplit(url)
        if u.hostname=='www.gov.br' and u.path.startswith('/trabalho-e-emprego/') and '.pdf' in u.path.lower() and ('revogad' not in url.lower()) and (re.search(r'(texto vigente|texto atualizado)',title,re.I) or re.match(r'^NR\s*-?\s*0?'+str(int(item['code'].split('-')[1]))+r'\s*[-–]',title,re.I)):
            pdfs.append({'title':title,'url':url})
    # Keep links for human edition confirmation; do not guess which amendment controls.
    return {'title':item['title'],'url':item['url'],'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256_html':sha256(raw).hexdigest(),'text':text[:45000],'partial':len(text)>45000,'nr_code':item['code'],'candidate_text_links':pdfs[:12],'notes':'Página oficial, links candidatos; vigência e exceções precisam de revisão.'}

def pdf_text(item,link):
    import io
    from pypdf import PdfReader
    url=link['url'];u=urlsplit(url)
    if u.scheme!='https' or u.hostname!='www.gov.br' or not u.path.startswith('/trabalho-e-emprego/') or 'revogad' in u.path.lower():raise ValueError('PDF não autorizado')
    with httpx.Client(timeout=httpx.Timeout(20,connect=6),follow_redirects=False,trust_env=False) as c:
        with c.stream('GET',url) as r:
            r.raise_for_status();raw=bytearray()
            for chunk in r.iter_bytes():
                if len(raw)+len(chunk)>15*1024*1024:raise ValueError('PDF excede limite')
                raw.extend(chunk)
    if not raw.startswith(b'%PDF'):raise ValueError('Resposta não é PDF')
    reader=PdfReader(io.BytesIO(raw));pages=[]
    for i,page in enumerate(reader.pages):
        if i>=150:break
        body=' '.join((page.extract_text() or '').split())
        if body:pages.append(f'Página {i+1}: '+body)
    text='\n'.join(pages)
    if not text:raise ValueError('PDF sem texto')
    return {'title':link['title'],'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256_html':sha256(raw).hexdigest(),'text':text[:120000],'partial':len(text)>120000 or len(pages)<len(reader.pages),'nr_code':item['code'],'candidate_text_links':[link],'notes':'PDF indicado na página oficial; SHA256 dos bytes. Conferir portarias, vigência e exceções.'}

def investigate(codes):
    refs=catalog();selected=[refs[c] for c in dict.fromkeys(codes) if c in refs][:12]
    captures=[];errors=[]
    def one(item):
        try:
            page=detail(item);results=[page]
            for link in page['candidate_text_links'][:1]:
                try:results.append(pdf_text(item,link))
                except (httpx.HTTPError,ValueError,OSError,RuntimeError):page['notes']+=' PDF não capturado; consultar link.'
            return results,None
        except (httpx.HTTPError,ValueError,OSError) as exc:return None,{'source':item['code'],'reason':type(exc).__name__}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result,error in pool.map(one,selected):
            if result:captures.extend(result)
            if error:errors.append(error)
    return {'catalog':refs,'captures':captures,'issues':errors,'scope':'Catálogo de fontes oficiais e páginas selecionadas. Sem parecer automático.'}
