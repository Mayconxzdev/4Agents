"""Local provider configuration. Secrets are never written to JSON/SQLite/backups.
On Windows the optional keyring backend uses the user's Credential Manager.
Other environments use environment variables or local models.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,json,os,re,sys,tempfile

OCR_FREE_VAULT_NAME = 'portal:ocr-space:free'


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
        if folder is None:
            return ''
        try:
            return windows_vault().get_password(vault_service(folder), key_ref[6:]) or ''
        except Exception:
            return ''
    return os.environ.get(key_ref, 'local' if local else '')


def delete_secret(folder,name):
    if folder is None or not name or sys.platform!='win32':return
    try:windows_vault().delete_password(vault_service(folder),name)
    except Exception:pass


def get_local_mode(folder):
    """Return the persisted local model selection mode ('auto' or 'pinned')."""
    default={'mode':'auto','preferred_model':''}
    if folder is None:return default
    path=Path(folder)/'ai_preferences.json'
    if not path.is_file():return default
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError,TypeError):
        return default
    if not isinstance(data,dict):return default
    mode=str(data.get('mode') or 'auto').strip().lower()
    preferred=str(data.get('preferred_model') or '').strip()
    if mode not in ('auto','pinned') or (mode=='pinned' and not preferred):
        return default
    return {'mode':mode,'preferred_model':preferred if mode=='pinned' else ''}


def set_local_mode(folder,mode='auto',preferred_model=''):
    """Persist local model selection mode ('auto' or 'pinned') atomically."""
    mode=(mode or 'auto').strip().lower()
    preferred=(preferred_model or '').strip()
    if mode not in ('auto','pinned'):
        raise ValueError("Modo local inválido. Use 'auto' ou 'pinned'.")
    if mode=='pinned' and not preferred:
        raise ValueError('Informe o modelo preferido para fixar a execução local.')
    if mode=='auto':
        preferred=''
    payload={'mode':mode,'preferred_model':preferred}
    target_dir=Path(folder)
    target_dir.mkdir(parents=True,exist_ok=True)
    path=target_dir/'ai_preferences.json'
    fd,tmp=tempfile.mkstemp(prefix='ai-prefs-',suffix='.tmp',dir=target_dir)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,indent=2)
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
    return payload


def environment_override():return bool(os.environ.get('SGI_PROVIDERS_JSON') or (os.environ.get('SGI_AI_BASE_URL') and os.environ.get('SGI_AI_MODEL')))


def valid_name(name):return bool(re.fullmatch(r'[a-zA-Z0-9_-]{1,40}',name))
