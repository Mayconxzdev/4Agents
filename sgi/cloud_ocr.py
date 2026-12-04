"""Document OCR through a free-only endpoint, with an interchangeable local adapter."""

from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import httpx
from pypdf import PdfReader

from .cloud_gate import CloudMeter, OCR_LIMITS, OCR_SPACE, credential_scope
from .goals import InputRequired
from .provider_settings import OCR_FREE_VAULT_NAME, get_secret


_FORMATS = {'.pdf': 'application/pdf', '.png': 'image/png',
            '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def credential(folder):
    return (get_secret(folder, f'vault:{OCR_FREE_VAULT_NAME}', False)
            or os.environ.get('OCR_SPACE_API_KEY', '').strip())


def _accept_key(key):
    return bool(key and len(key) <= 256 and key.lower() != 'helloworld'
                and key.isascii() and all(33 <= ord(character) <= 126 for character in key))


def configured(folder):
    return _accept_key(credential(folder))


def supported(filename):
    return Path(filename).suffix.lower() in _FORMATS


def cache_identity(cache, *, company_id, scope_id, document_id, document_sha256, key):
    """Cache key bound to provider, credential and the exact source hash.

    The credential scope keeps results produced under a different OCR.space
    key/plan out of the cache, mirroring the chat cache rule; company, scope
    and source hash keep tenants and documents apart.
    """
    return cache.build_key(
        company_id=company_id, scope_id=scope_id,
        schema_name=f'ocr.space/free:por:v1:{credential_scope("ocr.space", key)}',
        prompt='', sources=[{'id': document_id, 'sha256': document_sha256}],
        privacy_mode='external_public', task_kind='ocr')


def recognize_public(path, classification, key, folder, *, expected_hash=None, authorize=None,
                     client_factory=httpx.Client):
    if classification != 'público':
        raise ValueError('Apenas documento público pode passar por OCR externo.')
    if not _accept_key(key):
        raise ValueError('Configure uma chave própria do plano gratuito de OCR.')
    suffix = path.suffix.lower()
    if suffix not in _FORMATS:
        raise ValueError('Formato indisponível para OCR em nuvem.')
    with path.open('rb') as stream:
        raw = stream.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError('O plano gratuito aceita arquivos de até 1 MB.')
    if expected_hash and sha256(raw).hexdigest() != expected_hash:
        raise ValueError('O arquivo foi alterado antes de OCR.')
    if suffix == '.pdf':
        pages = len(PdfReader(BytesIO(raw)).pages)
        if not 1 <= pages <= 3:
            raise ValueError('O plano gratuito aceita até três páginas por PDF.')
    else:
        pages = 1
    try:
        with CloudMeter(folder) as meter, client_factory(
            timeout=httpx.Timeout(20, connect=6), follow_redirects=False, trust_env=False,
        ) as client:
            if authorize is not None and not authorize():
                raise ValueError('A autorização de OCR externo mudou.')
            meter.reserve('ocr_space', 0, OCR_LIMITS)
            response = client.post(
                OCR_SPACE, headers={'apikey': key},
                data={'language': 'por', 'isCreateSearchablePdf': 'false', 'isOverlayRequired': 'false'},
                files={'file': (f'documento{suffix}', raw, _FORMATS[suffix])},
            )
            meter.note_response('ocr_space', response.status_code, response.headers)
            if response.status_code in (401, 403, 413, 429) or response.status_code >= 500:
                raise ValueError(f'Serviço de OCR respondeu HTTP {response.status_code}.')
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, OSError, sqlite3.Error) as exc:
        raise ValueError('OCR em nuvem indisponível.') from exc
    rows = payload.get('ParsedResults')
    if payload.get('IsErroredOnProcessing') or not isinstance(rows, list) or len(rows) != pages:
        raise ValueError('OCR remoto retornou páginas incompletas.')
    if any(not isinstance(row, dict) or row.get('FileParseExitCode') != 1
           or not isinstance(row.get('ParsedText'), str) or not row['ParsedText'].strip() for row in rows):
        raise ValueError('OCR remoto retornou extração incompleta.')
    return [row['ParsedText'].strip()[:30000] for row in rows]


def _recognize_local(path, cancelled):
    from .indexing import MAX_OCR_PAGES, _ocr, ocr_available, pdf_renderer_available, render_pdf_page

    if not ocr_available():
        raise ValueError('Tesseract local indisponível.')
    if path.suffix.lower() != '.pdf':
        return [_ocr(path).strip()[:30000]]
    count = len(PdfReader(path).pages)
    if count > MAX_OCR_PAGES or not pdf_renderer_available():
        raise ValueError('PDF acima do limite de OCR local ou renderizador indisponível.')
    with TemporaryDirectory(prefix='portal-ocr-') as work:
        target = Path(work) / 'pagina.png'
        result = []
        for number in range(1, count + 1):
            if cancelled():
                raise InputRequired('OCR interrompido.')
            render_pdf_page(path, number, target)
            result.append(_ocr(target).strip()[:30000])
        return result


def run_ocr(invocation, *, remote=False):
    from pypdf.errors import PdfReadError
    from .consultation import public_job_authorization, validate_job_goal

    db, company, job, folder, callbacks = invocation.native
    goal, docs = validate_job_goal(db, company, job, folder)
    if not docs or not all(supported(doc.filename) for doc in docs):
        raise InputRequired('Selecione PDFs ou imagens PNG/JPEG para OCR.')
    if remote and (not goal.execution_profile.allows_external_ai or not job.options.get('allow_external')
                   or not company.external_ai_allowed or any(d.confidentiality != 'público' for d in docs)):
        raise InputRequired('Envio de documentos para OCR não autorizado.')
    cancel = callbacks.get('is_cancelled') or (lambda: False)
    current_permission = public_job_authorization(db, company, job, docs) if remote else None
    pages = []
    for doc in docs:
        if cancel():
            raise InputRequired('OCR interrompido.')
        original = folder / 'uploads' / doc.storage_name
        try:
            if remote:
                from .cloud_hybrid import CloudResultCache

                key = credential(folder)
                if not _accept_key(key) or not current_permission():
                    raise ValueError('O OCR externo exige chave própria e autorização vigente da empresa e do documento.')
                cache = CloudResultCache(folder)
                identity = cache_identity(cache, company_id=company.id, scope_id=job.scope_id,
                    document_id=doc.id, document_sha256=doc.sha256, key=key)
                try:
                    entry = cache.get(identity)
                except (OSError, ValueError):
                    entry = None
                texts = (entry or {}).get('pages')
                if not isinstance(texts, list) or not texts or any(not isinstance(text, str) or not text for text in texts):
                    texts = recognize_public(original, doc.confidentiality, key, folder,
                                             expected_hash=doc.sha256, authorize=current_permission)
                    if any(texts):
                        try:
                            cache.put(identity, {'pages':texts})
                        except (OSError, ValueError):
                            pass
            else:
                texts = _recognize_local(original, cancel)
        except (ValueError, OSError, TypeError, KeyError, PdfReadError) as exc:
            raise InputRequired(str(exc)) from exc
        pages.extend({'document_id': doc.id, 'sha256': doc.sha256, 'page': number,
                      'text': text, 'review_required': True}
                     for number, text in enumerate(texts, 1))
    if not any(page['text'] for page in pages):
        raise InputRequired('O OCR não encontrou texto para revisão.')
    missing = [page for page in pages if not page['text']]
    return {'data': {'pages': pages, 'engine': 'OCR.space Free' if remote else 'Tesseract local'},
            'review_state': 'extração parcial' if missing else 'aguardando revisão',
            'quality_warnings': [f'OCR sem texto em {len(missing)} página(s).'] if missing else []}
