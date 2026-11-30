"""Bounded planning, source discovery and transparent analytics for desktop jobs."""
from __future__ import annotations
import re, socket, ipaddress, os
from urllib.parse import urlsplit,urlunsplit,urljoin
from html.parser import HTMLParser
from hashlib import sha256
from datetime import datetime,timezone
from collections import Counter
from pathlib import Path
import httpx
from .evidence import normalize
from .analytics import profile, table, decimal, period
from .research import VisibleText

def public_url(url):
    u=urlsplit(url.strip())
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443) or u.query or u.fragment:
        raise ValueError('Use endereço HTTPS público, sem credenciais ou parâmetros.')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+',u.hostname) or '.' not in u.hostname:raise ValueError('Domínio inválido')
    if any(not ipaddress.ip_address(r[4][0]).is_global for r in socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)):
        raise ValueError('Endereço de rede privada bloqueado')
    return urlunsplit(('https',u.hostname,u.path or '/','',''))

class Page(VisibleText):
    def __init__(self):
        super().__init__();self.meta=[];self.links=[];self.in_title=False
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs);a=dict(attrs)
        if tag=='meta' and a.get('name','').lower() in ('description','keywords','author'):
            self.meta.append(a['name']+': '+a.get('content',''))
        if tag=='a' and a.get('href'):self.links.append(a['href'])

def fetch_public(url,*,client_factory=httpx.Client):
    url=public_url(url)
    with client_factory(timeout=httpx.Timeout(18,connect=5),follow_redirects=False,trust_env=False) as c:
        with c.stream('GET',url,headers={'Accept':'text/html','User-Agent':'PortalSGI/0.7'}) as r:
            r.raise_for_status()
            if 'text/html' not in r.headers.get('content-type','').lower():raise ValueError('Fonte não é HTML')
            raw=bytearray()
            for chunk in r.iter_bytes():
                if len(raw)+len(chunk)>2_000_000:raise ValueError('Fonte excede limite')
                raw.extend(chunk)
            p=Page();p.feed(raw.decode(r.encoding or 'utf-8',errors='replace'))
    text='\n'.join(dict.fromkeys(' '.join(x.split()) for x in p.meta+''.join(p.parts).splitlines() if len(x.strip())>25))
    if len(text)<100:raise ValueError('Página sem informação útil')
    return {'title':'Site público: '+urlsplit(url).hostname,'url':url,'retrieved_at':datetime.now(timezone.utc).isoformat(),'sha256_html':sha256(raw).hexdigest(),'text':text[:25000],'partial':len(text)>25000 or b'id="root"' in raw,'notes':'Autodeclaração pública, metadados e HTML visível; conteúdo dinâmico pode estar ausente. Não comprova conformidade.'},p.links

def company_research(url):
    u=public_url(url);root,links=fetch_public(u);captures=[root];errors=[]
    for link in links:
        candidate=urljoin(u,link);p=urlsplit(candidate)
        if len(captures)>=4:break
        if p.hostname!=urlsplit(u).hostname or p.query or p.fragment or not re.search(r'(sobre|empresa|produto|soluco|servic|qualidade|about)',p.path,re.I):continue
        if candidate==u or any(x['url']==candidate for x in captures):continue
        try:
            item,_=fetch_public(candidate)
            if item['text'] not in [x['text'] for x in captures]:captures.append(item)
        except (httpx.HTTPError,ValueError,OSError) as exc:errors.append(type(exc).__name__)
    try:
        from .site_render import render_site
        rendered=render_site(u)
        if rendered:captures.extend(rendered)
        elif urlsplit(u).hostname in ('vesper.ind.br','www.vesper.ind.br','ventrio.ind.br','www.ventrio.ind.br'):errors.append('Conteúdo dinâmico não capturado; somente HTML/metadados.')
    except Exception as exc:errors.append('Renderização opcional: '+type(exc).__name__)
    return {'captures':captures,'limitations':errors+['Informações institucionais públicas; confirmar estabelecimento, operações, registros e escopo real.']}

def plan(objective,prompt,docs,criteria,ai,metric,form,procedure,research,site,auto=True,intent=None):
    """No execution from free-form model output. Explicit capabilities and prerequisites."""
    q=normalize(prompt);has_docs=bool(docs);sources=has_docs or bool(site) or research
    def match(*terms):return any(re.search(r'(?<!\w)'+re.escape(t)+r'\w*',q) for t in terms)
    groups={objective}
    if auto and intent is not None:
        groups.update(g for g in intent.get('objectives',[]) if g in ('qualidade','seguranca','dados','treinamento'))
        form=form or bool(intent.get('form'))
        procedure=procedure or bool(intent.get('procedure'))
    elif auto:
        if objective!='treinamento' and match('auditoria','iso','qualidade','processos'):groups.add('qualidade')
        if objective!='treinamento' and match('nr','seguranca','sst','ocupacional'):groups.add('seguranca')
        if match('indicador','planilha','formulario','dashboard','estatistica'):groups.add('dados')
        if match('curso','treinamento','apostila','slides'):groups.add('treinamento')
    steps=[];missing=[]
    if site:steps.append('pesquisa_empresa')
    if research:steps.append('normas_fontes' if auto and 'seguranca' in groups else 'pesquisa')
    if 'qualidade' in groups:
        steps+=['diagnostico']
        if criteria:steps+=['matriz']
        else:missing.append('Critérios ISO autorizados não cadastrados; não será emitida avaliação normativa.')
        if ai and sources:
            steps+=['processos']
            if criteria:steps+=['analise']
        elif auto:missing.append('Mapeamento inteligente requer IA e fontes autorizadas.')
        steps+=['auditoria']
    if 'seguranca' in groups:steps+=['nrs']
    if 'dados' in groups:
        if has_docs:steps+=['diagnostico','perfil_dados']
        if metric.get('document_id'):steps+=['indicadores']
        elif any(Path(d.filename).suffix.lower() in ('.csv','.xlsx') for d in docs):steps+=['bi_auto']
        else:missing.append('Sem planilha selecionada: valores de indicadores não serão inventados.')
    if form or (auto and 'dados' in groups and match('formulario','checklist','registro','ficha')):
        if ai:steps+=['formulario']
        else:missing.append('Formulário solicitado requer IA autorizada.')
    if procedure or (auto and match('procedimento','instrucao','pop')):
        if ai and sources:steps+=['procedimento']
        else:missing.append('Procedimento solicitado requer fontes e IA autorizadas.')
    if 'treinamento' in groups:
        if ai and sources:steps+=['curso']
        else:missing.append('Curso requer IA e material de referência autorizado.')
    steps=list(dict.fromkeys(steps))
    if not steps:raise ValueError('Não há etapas executáveis: '+'; '.join(missing))
    return steps,missing

def profile_data(docs,folder):
    rows=[]
    for d in docs:
        if Path(d.filename).suffix.lower() not in ('.csv','.xlsx'):continue
        raw=(folder/'uploads'/d.storage_name).read_bytes()
        try:rows.append({'document_id':d.id,'filename':d.filename,'sha256':d.sha256,**profile(raw,d.filename)})
        except (ValueError,TypeError,KeyError) as exc:rows.append({'document_id':d.id,'filename':d.filename,'error':str(exc)})
    return {'rows':rows,'scope':'Perfil descritivo de planilhas. Nenhum significado empresarial presumido.'}

def auto_bi(docs,folder):
    """Describe all numeric columns by period; no invented ratios or joins."""
    from .analytics import calculate
    out=[];errors=[]
    for d in docs:
        if Path(d.filename).suffix.lower() not in ('.csv','.xlsx'):continue
        raw=(folder/'uploads'/d.storage_name).read_bytes()
        try:
            p=profile(raw,d.filename);tabs=p['sheets'] or ['']
            for tab in tabs[:12]:
                p=profile(raw,d.filename,tab);dates=[x['name'] for x in p['columns'] if x['period']]
                nums=[x['name'] for x in p['columns'] if x['numeric'] and not x['period'] and not re.search(r'(^id$|codigo|cnpj|cpf|matricula|cep|telefone)',normalize(x['name']))]
                if len(dates)!=1:errors.append({'file':d.filename,'sheet':tab,'reason':'Período ausente ou ambíguo; configurar manualmente.'});continue
                for col in nums[:8]:
                    for op in ('soma','média'):
                        try:out.append({'document_id':d.id,'filename':d.filename,'sheet':tab,'sha256':d.sha256,'column':col,'period_column':dates[0],**calculate(raw,d.filename,tab,dates[0],col,op)})
                        except ValueError as exc:errors.append({'file':d.filename,'column':col,'reason':str(exc)})
        except (ValueError,TypeError,KeyError) as exc:errors.append({'file':d.filename,'reason':str(exc)})
    return {'series':out[:32],'issues':errors,'scope':'Estatísticas candidatas, não KPIs aprovados. Não agrega empresas nem infere denominadores. Limite 32 séries; valide unidades e significado.'}
