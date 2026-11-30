"""Hardware-aware selection of installed models and explicit external credentials."""
from pathlib import Path
import ctypes, os, re, shutil, subprocess, sys, time
from urllib.parse import urlparse
import httpx
from .provider_settings import save,store_secret,environment_override,valid_name
from .consultation import configured_providers

KNOWN_CLOUD_PROVIDERS={
    'https://generativelanguage.googleapis.com/v1beta/openai':'gemini',
    'https://api.groq.com/openai/v1':'groq',
    'https://api.openai.com/v1':'openai',
    'https://openrouter.ai/api/v1':'openrouter',
}

def ram_gib():
    if sys.platform=='win32':
        class Mem(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ('total','avail','page','availpage','virt','availvirt','extended')]
        m=Mem();m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return m.total/2**30
    try:return os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')/2**30
    except (ValueError,AttributeError,OSError):return 0

def recommendation(ram=None):
    ram=ram_gib() if ram is None else ram
    return 'qwen3:1.7b' if ram<12 else ('qwen3:4b' if ram<24 else 'qwen3:8b')

def installed():
    with httpx.Client(timeout=4,trust_env=False) as c:
        r=c.get('http://127.0.0.1:11434/api/tags');r.raise_for_status()
        return r.json()['models']

def choose(models,ram=None):
    ram=ram_gib() if ram is None else ram
    # Do not confuse translation-only, embedding or cloud-backed models with local reasoning.
    candidates=[x for x in models if x.get('name','').startswith(('qwen3:','qwen2.5:','gemma3:','llama3.2:')) and 'cloud' not in x['name'] and x.get('size',0)>0 and x['size']/2**30<max(1.4,ram*.35)]
    rank=['qwen3:4b','qwen3:8b','qwen2.5:7b','qwen3:1.7b','qwen2.5:3b','llama3.2:3b']
    if ram>=24:rank[0],rank[1]=rank[1],rank[0]
    return next((n for n in rank if n in [x['name'] for x in candidates]),min(candidates,key=lambda x:x['size'])['name'] if candidates else None)

def detect(folder):
    existing=configured_providers(folder)
    try:models=installed()
    except (httpx.HTTPError,ValueError,KeyError,TypeError):return []
    names={x['name'] for x in models}
    if 'nomic-embed-text:latest' in names:os.environ.setdefault('SGI_SEMANTIC_MODEL','nomic-embed-text:latest')
    else:os.environ.pop('SGI_SEMANTIC_MODEL',None)
    local=[x for x in existing if x['local'] and (x.get('api_style')!='ollama' or x['model'] in names and 'cloud' not in x['model'])]
    if not local and not environment_override():
        chosen=choose(models)
        if chosen:
            candidate={'name':'ollama-local','base_url':'http://127.0.0.1:11434/v1','model':chosen,'key_env':'SGI_LOCAL_API_KEY','local':True,'api_style':'ollama'}
            new=[x for x in existing if x['name']!='ollama-local']+[candidate]
            configured_providers(explicit=new);save(folder,new);local=[candidate]
    return [x['model'] for x in local]

def configure_cloud(folder,base,model,key,name=None):
    if environment_override():raise ValueError('Configuração por variáveis de ambiente está ativa.')
    # Known HTTPS endpoints only: explicit request authorization, never automatic credential search.
    base=base.rstrip('/')
    if base not in KNOWN_CLOUD_PROVIDERS or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}',model):raise ValueError('Escolha provedor e modelo válidos.')
    provider_name=(name or '').strip() or KNOWN_CLOUD_PROVIDERS[base]
    if not valid_name(provider_name):raise ValueError('Nome de provedor inválido. Use letras, números, hífen ou sublinhado.')
    p={'name':provider_name,'base_url':base,'model':model,'key_env':f'vault:{provider_name}','local':False,'api_style':'compatible'}
    new=[x for x in configured_providers(folder) if x['name']!=p['name']]+[p]
    configured_providers(explicit=new);store_secret(folder,p['name'],key);save(folder,new)
    return p

def test_provider_connection(base_url,model,api_key,*,api_style='compatible',client_factory=httpx.Client):
    """Perform a lightweight real request to verify endpoint, credential and model availability."""
    base=(base_url or '').strip().rstrip('/')
    model=(model or '').strip()
    u=urlparse(base)
    loop=u.hostname in ('127.0.0.1','localhost','::1')
    if not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError('URL de provedor inválida.')
    if api_style not in ('compatible','ollama'):
        raise ValueError('Protocolo de IA inválido.')
    if api_style=='ollama':
        if not loop or u.scheme not in ('http','https') or u.path.rstrip('/') not in ('','/v1'):
            raise ValueError('Ollama nativo exige endereço local raiz ou /v1.')
    elif not loop and u.scheme!='https':
        raise ValueError('Provedor externo exige HTTPS.')
    if not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}',model):
        raise ValueError('Identificador de modelo inválido.')
    if not loop and not (api_key or '').strip():
        raise ValueError('Informe a chave de API do provedor.')

    headers={'Authorization':'Bearer '+((api_key or '').strip() or 'local')}
    timeout=httpx.Timeout(connect=10.0,read=20.0,write=10.0,pool=10.0)
    t0=time.monotonic()
    try:
        with client_factory(timeout=timeout,follow_redirects=False,trust_env=False) as client:
            if api_style=='ollama':
                endpoint=base.removesuffix('/v1')+'/api/chat'
                r=client.post(endpoint,headers=headers,json={'model':model,'messages':[{'role':'user','content':'Responda apenas OK.'}],'stream':False,'think':False,'options':{'num_predict':8,'temperature':0}})
                r.raise_for_status()
                body=r.json()
                reply=str(body.get('message',{}).get('content','')).strip()
            else:
                endpoint=base+'/chat/completions'
                r=client.post(endpoint,headers=headers,json={'model':model,'messages':[{'role':'user','content':'Responda apenas OK.'}],'max_tokens':8,'temperature':0,'stream':False})
                r.raise_for_status()
                body=r.json()
                choices=body.get('choices') or []
                if not choices:raise ValueError('Resposta sem choices do provedor.')
                reply=str(choices[0].get('message',{}).get('content','')).strip()
    except httpx.HTTPStatusError as exc:
        code=exc.response.status_code if exc.response is not None else 0
        detail=''
        if exc.response is not None:
            try:detail=exc.response.text.strip().replace('\n',' ')[:180]
            except Exception:detail=''
        if code in (401,403):raise ValueError(f'Credencial recusada pelo provedor (HTTP {code}). {detail}'.strip()) from exc
        if code==404:raise ValueError(f'Modelo ou endpoint não encontrado (HTTP 404). {detail}'.strip()) from exc
        if code==429:raise ValueError(f'Limite de cota/requisições atingido (HTTP 429). {detail}'.strip()) from exc
        raise ValueError(f'Provedor retornou erro HTTP {code}. {detail}'.strip()) from exc
    except httpx.TimeoutException as exc:
        raise ValueError('Tempo limite excedido ao conectar ao provedor de IA.') from exc
    except httpx.HTTPError as exc:
        raise ValueError(f'Falha de conexão com o provedor: {exc}') from exc
    except (ValueError,KeyError,TypeError) as exc:
        raise ValueError(f'Resposta inválida do provedor: {exc}') from exc
    return {'ok':True,'model':model,'latency_ms':int((time.monotonic()-t0)*1000),'reply':reply[:100]}
test_provider_connection.__test__=False

def install_model(model):
    if model not in ('qwen3:1.7b','qwen3:4b','qwen3:8b'):raise ValueError('Modelo não permitido')
    exe=shutil.which('ollama') or str(Path(os.environ.get('LOCALAPPDATA',''))/'Programs/Ollama/ollama.exe')
    if not Path(exe).is_file():raise ValueError('Instale Ollama a partir do site oficial antes de baixar um modelo.')
    subprocess.run([exe,'pull',model],check=True,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if model not in {x['name'] for x in installed()}:raise ValueError('Modelo não encontrado após instalação.')
