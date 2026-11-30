"""Public business lookup; no private records or partner/contact data retained."""
from datetime import datetime, timezone
import re
import httpx

def normalize_cnpj(value):
    return re.sub(r'[.\-/\s]', '', str(value)).upper()

def valid_cnpj(value):
    s=normalize_cnpj(value)
    if not re.fullmatch(r'[A-Z0-9]{12}[0-9]{2}',s) or len(set(s))==1:return False
    def digit(x,weights):
        n=sum((ord(c)-48)*w for c,w in zip(x,weights))%11
        return str(0 if n<2 else 11-n)
    a=digit(s[:12],[5,4,3,2,9,8,7,6,5,4,3,2])
    b=digit(s[:12]+a,[6,5,4,3,2,9,8,7,6,5,4,3,2])
    return s[-2:]==a+b

DATA='https://www.datastone.com.br/consulta/api/v1'
BRASIL='https://brasilapi.com.br/api/cnpj/v1/'
def get(url,params=None):
    with httpx.Client(timeout=httpx.Timeout(12,connect=4),follow_redirects=False) as client:
        r=client.get(url,params=params,headers={'User-Agent':'PortalSGI/0.6'})
        r.raise_for_status()
        if len(r.content)>2_000_000:raise ValueError('Resposta muito grande')
        return r.json()

def search(query):
    query=query.strip()
    if not 3<=len(query)<=120:raise ValueError('Digite ao menos três caracteres do nome ou um CNPJ.')
    if valid_cnpj(query):return [lookup(query)]
    if re.fullmatch(r'[0-9. /-]+',query):raise ValueError('Confira o CNPJ informado.')
    try:
        try:
            data=get('https://fichario.app/api/v1/busca',{'q':query})
        except (httpx.HTTPError,ValueError):
            data=get(DATA+'/busca',{'q':query})
        return [{'cnpj':normalize_cnpj(x['cnpj']),'name':str(x.get('razao_social') or x.get('nome_fantasia') or '')[:180],'fantasy':str(x.get('nome_fantasia') or ''),'city':str(x.get('cidade') or x.get('municipio') or ''),'uf':str(x.get('uf') or ''),'status':str(x.get('situacao') or '')} for x in data.get('resultados',[])[:10] if valid_cnpj(x.get('cnpj',''))]
    except (httpx.HTTPError,ValueError,KeyError,TypeError) as e:
        raise ValueError('Busca por nome indisponível. Tente pelo CNPJ ou faça cadastro manual.') from e

def lookup(value):
    cnpj=normalize_cnpj(value)
    if not valid_cnpj(cnpj):raise ValueError('CNPJ inválido.')
    try:
        d=get(BRASIL+cnpj)
        if normalize_cnpj(d.get('cnpj',''))!=cnpj or not d.get('razao_social'):raise ValueError('Cadastro divergente')
        sec=d.get('cnaes_secundarios') or []
        result={'cnpj':cnpj,'name':d['razao_social'],'fantasy':d.get('nome_fantasia') or '', 'sector':d.get('cnae_fiscal_descricao') or '', 'cnae':str(d.get('cnae_fiscal') or '').zfill(7) if d.get('cnae_fiscal') else '', 'secondary':[str(x.get('descricao','')) for x in sec[:30]],'city':d.get('municipio') or '', 'uf':d.get('uf') or '', 'status':d.get('descricao_situacao_cadastral') or '', 'source':BRASIL+cnpj}
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        try:
            d=get(DATA+'/empresa/'+cnpj)
            if normalize_cnpj(d.get('cnpj',''))!=cnpj or not d.get('razao_social'):raise ValueError('Cadastro divergente')
            a=d.get('atividade') or {}; p=a.get('cnae_principal') or {}; loc=d.get('endereco') or {}
            result={'cnpj':cnpj,'name':d['razao_social'],'fantasy':d.get('nome_fantasia') or '', 'sector':p.get('descricao') or '', 'cnae':str(p.get('codigo') or ''), 'secondary':[str(x.get('descricao','')) for x in (a.get('cnaes_secundarios') or [])[:30]],'city':loc.get('cidade') or '', 'uf':loc.get('uf') or '', 'status':(d.get('situacao') or {}).get('descricao') or '', 'source':'https://www.datastone.com.br/consulta'}
        except (httpx.HTTPError,ValueError,KeyError,TypeError) as e:raise ValueError('Consulta indisponível. Cadastre manualmente; nenhum dado foi inventado.') from e
    result['name']=str(result['name'])[:180];result['sector']=str(result['sector'])[:180]
    result['retrieved_at']=datetime.now(timezone.utc).isoformat()
    return result
