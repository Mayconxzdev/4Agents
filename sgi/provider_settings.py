"""Local provider configuration. Secrets are never written to JSON/SQLite/backups.
On Windows the optional keyring backend uses the user's Credential Manager.
Other environments use environment variables or local models.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,json,os,re,sys,tempfile


def load(folder):
    path=Path(folder)/'providers.json'
    if not path.is_file():return []
    return json.loads(path.read_text(encoding='utf-8'))


def save(folder,providers):
    path=Path(folder)/'providers.json'; fd,tmp=tempfile.mkstemp(prefix='providers-',suffix='.tmp',dir=folder)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(providers,f,ensure_ascii=False,indent=2)
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)


def vault_service(folder):return 'PortalSGI-'+hashlib.sha256(str(Path(folder).resolve()).encode()).hexdigest()[:24]


def windows_vault():
    if sys.platform!='win32':raise ValueError('Cofre de credenciais disponível somente no Windows; use variável de ambiente neste sistema')
    try:
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    except (ImportError,RuntimeError) as exc:raise ValueError('Cofre do Windows indisponível; execute a instalação atualizada') from exc


def store_secret(folder,name,key):
    if not key or len(key)>4096:raise ValueError('Chave inválida')
    try:windows_vault().set_password(vault_service(folder),name,key)
    except Exception as exc:raise ValueError('Não foi possível armazenar a chave no cofre do Windows') from exc


def get_secret(folder,key_ref,local):
    if key_ref.startswith('vault:'):
        if folder is None:return ''
        try:return windows_vault().get_password(vault_service(folder),key_ref[6:]) or ''
        except Exception:return ''
    return os.environ.get(key_ref,'local' if local else '')


def environment_override():return bool(os.environ.get('SGI_PROVIDERS_JSON') or (os.environ.get('SGI_AI_BASE_URL') and os.environ.get('SGI_AI_MODEL')))


def valid_name(name):return bool(re.fullmatch(r'[a-zA-Z0-9_-]{1,40}',name))
