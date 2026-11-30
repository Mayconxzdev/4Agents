"""Hardware-aware selection of installed models and explicit external credentials."""
from pathlib import Path
import ctypes, os, re, shutil, subprocess, sys
import httpx
from .provider_settings import save,store_secret,environment_override
from .consultation import configured_providers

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

def configure_cloud(folder,base,model,key):
    if environment_override():raise ValueError('Configuração por variáveis de ambiente está ativa.')
    # Known HTTPS endpoints only: explicit request authorization, never automatic credential search.
    known={'https://generativelanguage.googleapis.com/v1beta/openai','https://api.groq.com/openai/v1','https://api.openai.com/v1','https://openrouter.ai/api/v1'}
    base=base.rstrip('/')
    if base not in known or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}',model):raise ValueError('Escolha provedor e modelo válidos.')
    p={'name':'nuvem-autorizada','base_url':base,'model':model,'key_env':'vault:nuvem-autorizada','local':False,'api_style':'compatible'}
    new=[x for x in configured_providers(folder) if x['name']!=p['name']]+[p]
    configured_providers(explicit=new);store_secret(folder,p['name'],key);save(folder,new)

def install_model(model):
    if model not in ('qwen3:1.7b','qwen3:4b','qwen3:8b'):raise ValueError('Modelo não permitido')
    exe=shutil.which('ollama') or str(Path(os.environ.get('LOCALAPPDATA',''))/'Programs/Ollama/ollama.exe')
    if not Path(exe).is_file():raise ValueError('Instale Ollama a partir do site oficial antes de baixar um modelo.')
    subprocess.run([exe,'pull',model],check=True,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if model not in {x['name'] for x in installed()}:raise ValueError('Modelo não encontrado após instalação.')
