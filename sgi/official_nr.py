"""Resolve official NR links from current MTE/gov.br catalog with safe redirects and sha256 disk cache."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import io
import json
import os
import re
import tempfile
import threading
import time
import httpx
from .norms import OFFICIAL, format_official_version
from .research import VisibleText

_MONTHS_PT = {
    'janeiro': 1, 'fevereiro': 2, 'marco': 3, 'março': 3, 'abril': 4,
    'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8, 'setembro': 9,
    'outubro': 10, 'novembro': 11, 'dezembro': 12,
}

_PORTARIA_RE = re.compile(
    r'\bPortaria\s+(?:(?:Conjunta|Interministerial)\s+)?'
    r'(?:(?:GM/)?(?:MTE|MTP|SEPRT|SIT|MTb|DSST|STRAB|MTE/MS|MS/MTE)\s+)?'
    r'(?:n[º°o.]\s*)?\d[\d.]*'
    r'(?:\s*/\s*(?:19|20)\d{2}'
    r'|\s*,?\s*de\s+\d{1,2}(?:º|°)?\s+de\s+[a-zçãéíóú]+\s+de\s+(?:19|20)\d{2}'
    r'|\s*,?\s*de\s+\d{1,2}/\d{1,2}/(?:19|20)\d{2})',
    re.I,
)
_META_MODIFIED_RE = re.compile(
    r'<meta\b[^>]*?(?:name|property)=["\'](?:DC\.date\.modified|dcterms\.modified|article:modified_time|last-modified)["\'][^>]*?content=["\']([^"\']+)["\']',
    re.I,
)
_META_MODIFIED_REV_RE = re.compile(
    r'<meta\b[^>]*?content=["\']([^"\']+)["\'][^>]*?(?:name|property)=["\'](?:DC\.date\.modified|dcterms\.modified|article:modified_time|last-modified)["\']',
    re.I,
)
_TIME_DATETIME_RE = re.compile(r'<time\b[^>]*?datetime=["\'](\d{4}-\d{2}-\d{2})[^"\']*["\']', re.I)
_UPDATED_BR_RE = re.compile(
    r'(?:atualizad[oa]\s+em|última\s+(?:atualização|modificação)\s*(?:em|:)?|ultima\s+(?:atualizacao|modificacao)\s*(?:em|:)?)\s*(\d{2}/\d{2}/(?:19|20)\d{2})',
    re.I,
)
_PUBLISHED_BR_RE = re.compile(r'publicad[oa]\s+em\s*(\d{2}/\d{2}/(?:19|20)\d{2})', re.I)


def _normalize_iso_date(raw_date: str) -> str:
    s = (raw_date or '').strip()
    m_iso = re.match(r'^((?:19|20)\d{2}-\d{2}-\d{2})', s)
    if m_iso:
        return m_iso.group(1)
    m_br = re.match(r'^(\d{2})/(\d{2})/((?:19|20)\d{2})$', s)
    if m_br:
        return f'{m_br.group(3)}-{m_br.group(2)}-{m_br.group(1)}'
    return ''


def _portaria_sort_key(portaria_text: str) -> tuple[int, int, int, str]:
    s = ' '.join((portaria_text or '').split())
    m_ext = re.search(r'de\s+(\d{1,2})(?:º|°)?\s+de\s+([a-zçãéíóú]+)\s+de\s+((?:19|20)\d{2})', s, re.I)
    if m_ext:
        day = int(m_ext.group(1))
        month = _MONTHS_PT.get(m_ext.group(2).lower(), 0)
        year = int(m_ext.group(3))
        return (year, month, day, s)
    m_br = re.search(r'(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})', s)
    if m_br:
        return (int(m_br.group(3)), int(m_br.group(2)), int(m_br.group(1)), s)
    m_yr = re.search(r'/\s*((?:19|20)\d{2})\b', s)
    if m_yr:
        return (int(m_yr.group(1)), 0, 0, s)
    return (0, 0, 0, s)


def extract_official_metadata(
    html: str,
    visible_text: str = '',
    links: list[tuple[str, str]] | None = None,
) -> dict:
    """Extract latest published update date and portarias from an official gov.br NR page."""
    iso_dates: list[str] = []
    for regex in (_META_MODIFIED_RE, _META_MODIFIED_REV_RE, _TIME_DATETIME_RE):
        for m in regex.finditer(html or ''):
            iso = _normalize_iso_date(m.group(1))
            if iso:
                iso_dates.append(iso)

    corpus = '\n'.join(
        part for part in [
            visible_text or '',
            ' '.join(title for _, title in (links or []) if title),
        ] if part
    )
    for m in _UPDATED_BR_RE.finditer(corpus):
        iso = _normalize_iso_date(m.group(1))
        if iso:
            iso_dates.append(iso)
    if not iso_dates:
        for m in _PUBLISHED_BR_RE.finditer(corpus):
            iso = _normalize_iso_date(m.group(1))
            if iso:
                iso_dates.append(iso)
    updated_at = max(iso_dates) if iso_dates else ''

    found_portarias: list[tuple[str, bool]] = []
    seen_norm: set[str] = set()
    for m in _PORTARIA_RE.finditer(corpus):
        label = ' '.join(m.group(0).split()).strip(' ,;.')
        norm_key = label.casefold()
        if norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        ctx_after = corpus[m.end():m.end() + 45].casefold()
        is_revoked = 'revogad' in ctx_after
        found_portarias.append((label, is_revoked))

    active = [p for p, rev in found_portarias if not rev]
    revoked_portarias = [p for p, rev in found_portarias if rev]
    ordered = sorted(active or [p for p, _ in found_portarias], key=_portaria_sort_key, reverse=True)
    latest_portaria = ordered[0] if ordered else ''

    # Detect explicit revocation or future effective date in official text
    corpus_low = corpus.casefold()
    vigencia_status = 'vigente'
    if re.search(r'\bnorma\s+(?:regulamentadora\s+)?revogada\b|\bnr\s*-?\s*\d+[^()\n]{0,100}\(revogada\)', corpus_low):
        vigencia_status = 'revogada'
    elif re.search(r'\bentra(?:rá)?\s+em\s+vigor\s+em\b|\bvigência\s+a\s+partir\s+de\b', corpus_low):
        vigencia_status = 'vigencia_futura_ou_transicao'

    effective_dates = sorted({
        _normalize_iso_date(m.group(1))
        for m in re.finditer(r'(?:vigor\s+em|vigência\s+a\s+partir\s+de)\s+(\d{2}/\d{2}/(?:19|20)\d{2})', corpus_low)
        if _normalize_iso_date(m.group(1))
    })

    return {
        'updated_at': updated_at,
        'latest_portaria': latest_portaria,
        'portarias': ordered[:20],
        'revoked_portarias': revoked_portarias[:20],
        'vigencia_status': vigencia_status,
        'effective_dates': effective_dates,
        'version_label': format_official_version(latest_portaria, updated_at),
    }

MAX_REDIRECTS = 5
MAX_HTML_BYTES = 3_000_000
MAX_PDF_BYTES = 15 * 1024 * 1024
DEFAULT_CACHE_TTL_SECONDS = 24 * 3600
_CACHE_LOCK = threading.Lock()


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.href = None
        self.text = []
        self.links = []
        self.annotations = {}
        self.annotation_href = None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.annotation_href = None
            self.href = dict(attrs).get('href')
            self.text = []

    def handle_data(self, d):
        if self.href:
            self.text.append(d)
        elif self.annotation_href:
            self.annotations[self.annotation_href].append(d)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((self.href, ' '.join(''.join(self.text).split())))
            self.annotation_href = self.href
            self.annotations[self.annotation_href] = []
            self.href = None
        elif tag in {'p', 'li', 'div', 'td'}:
            self.annotation_href = None


def _edition_dates(annotation: str, as_of: date) -> dict:
    since = re.search(r'vigência\s+(?:em|a partir de)\s+(\d{2}/\d{2}/\d{4})', annotation, re.I)
    until = re.search(r'vigente\s+até\s+(\d{2}/\d{2}/\d{4})', annotation, re.I)
    if not (since or until):
        return {}
    start = _normalize_iso_date(since[1]) if since else ''
    end = _normalize_iso_date(until[1]) if until else ''
    ref = as_of.isoformat()
    status = ('vigencia_futura' if start and ref < start
              else 'redacao_anterior' if end and ref > end else 'vigente')
    portaria = _PORTARIA_RE.search(annotation)
    return {
        'vigencia_status': status,
        'effective_from': start,
        'effective_until': end,
        'latest_portaria': portaria[0] if portaria else '',
    }


def is_gov_br_url(url: str, *, require_mte_path: bool = False) -> bool:
    u = urlsplit(str(url or '').strip())
    host = (u.hostname or '').lower()
    if u.scheme != 'https' or not host:
        return False
    if u.username or u.password or u.port not in (None, 443):
        return False
    if not (host == 'gov.br' or host.endswith('.gov.br')):
        return False
    if require_mte_path:
        if host != 'www.gov.br' or not u.path.startswith('/trabalho-e-emprego/'):
            return False
    return True


def resolve_cache_dir(cache_dir: str | Path | None = None) -> Path:
    if cache_dir is not None:
        base = Path(cache_dir)
    else:
        env_dir = os.environ.get('SGI_NR_CACHE_DIR', '').strip()
        base = Path(env_dir) if env_dir else Path(tempfile.gettempdir()) / 'portal_sgi_nr_cache'
    (base / 'blobs').mkdir(parents=True, exist_ok=True)
    (base / 'urls').mkdir(parents=True, exist_ok=True)
    return base


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + f'.{os.getpid()}.{time.time_ns()}.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _atomic_write_json(path: Path, payload: dict) -> None:
    _atomic_write_bytes(path, json.dumps(payload, ensure_ascii=False).encode('utf-8'))


def _url_index_path(base: Path, url: str) -> Path:
    return base / 'urls' / f'{sha256(url.encode("utf-8")).hexdigest()}.json'


def _blob_path(base: Path, digest: str) -> Path:
    return base / 'blobs' / f'{digest}.bin'


def _blob_meta_path(base: Path, digest: str) -> Path:
    return base / 'blobs' / f'{digest}.meta.json'


def cache_get(url: str, *, cache_dir: str | Path | None = None, ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS) -> dict | None:
    with _CACHE_LOCK:
        base = resolve_cache_dir(cache_dir)
        idx_path = _url_index_path(base, url)
        if not idx_path.exists():
            return None
        try:
            idx = json.loads(idx_path.read_text(encoding='utf-8'))
            digest = str(idx.get('sha256') or '')
            cached_at = float(idx.get('cached_at') or 0)
            if not digest or (ttl_seconds > 0 and (time.time() - cached_at) > ttl_seconds):
                return None
            bpath = _blob_path(base, digest)
            if not bpath.exists():
                return None
            raw = bpath.read_bytes()
            if sha256(raw).hexdigest() != digest:
                return None
            meta = {}
            mpath = _blob_meta_path(base, digest)
            if mpath.exists():
                meta = json.loads(mpath.read_text(encoding='utf-8'))
            return {
                'raw': raw,
                'sha256': digest,
                'encoding': idx.get('encoding') or meta.get('encoding') or 'utf-8',
                'content_type': idx.get('content_type') or meta.get('content_type') or '',
                'final_url': idx.get('final_url') or url,
                'retrieved_at': idx.get('retrieved_at') or datetime.now(timezone.utc).isoformat(),
                'extracted_text': meta.get('extracted_text'),
                'extracted_partial': meta.get('extracted_partial'),
                'from_cache': True,
            }
        except (OSError, ValueError, TypeError, KeyError):
            return None


def cache_put(
    url: str,
    raw: bytes,
    *,
    final_url: str,
    encoding: str = 'utf-8',
    content_type: str = '',
    extracted_text: str | None = None,
    extracted_partial: bool | None = None,
    cache_dir: str | Path | None = None,
) -> str:
    with _CACHE_LOCK:
        base = resolve_cache_dir(cache_dir)
        digest = sha256(raw).hexdigest()
        bpath = _blob_path(base, digest)
        if not bpath.exists():
            _atomic_write_bytes(bpath, raw)
        mpath = _blob_meta_path(base, digest)
        meta = {}
        if mpath.exists():
            try:
                meta = json.loads(mpath.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                meta = {}
        meta.update({
            'sha256': digest,
            'encoding': encoding,
            'content_type': content_type,
            'size': len(raw),
        })
        if extracted_text is not None:
            meta['extracted_text'] = extracted_text
            meta['extracted_partial'] = bool(extracted_partial)
        _atomic_write_json(mpath, meta)

        now_iso = datetime.now(timezone.utc).isoformat()
        idx_payload = {
            'url': url,
            'final_url': final_url,
            'sha256': digest,
            'encoding': encoding,
            'content_type': content_type,
            'retrieved_at': now_iso,
            'cached_at': time.time(),
        }
        _atomic_write_json(_url_index_path(base, url), idx_payload)
        if final_url != url:
            _atomic_write_json(_url_index_path(base, final_url), idx_payload)
        return digest


def _fetch_gov_br(
    url: str,
    *,
    max_bytes: int,
    expect_html: bool = False,
    timeout: httpx.Timeout | None = None,
    client_factory=httpx.Client,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
    ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
) -> dict:
    if not is_gov_br_url(url):
        raise ValueError('Fonte não autorizada')
    if use_cache:
        hit = cache_get(url, cache_dir=cache_dir, ttl_seconds=ttl_seconds)
        if hit is not None:
            if expect_html and hit['content_type'] and 'text/html' not in hit['content_type'].lower():
                raise ValueError('Tipo não HTML')
            return hit

    current_url = url
    visited: set[str] = set()
    req_timeout = timeout or httpx.Timeout(20, connect=6)
    headers = {'User-Agent': 'PortalSGI/0.8 (consulta publica MTE)'}

    with client_factory(timeout=req_timeout, follow_redirects=False, trust_env=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            if current_url in visited:
                raise ValueError('Loop de redirecionamento em gov.br')
            visited.add(current_url)
            if not is_gov_br_url(current_url):
                raise ValueError('Redirecionamento fora de gov.br bloqueado')

            with client.stream('GET', current_url, headers=headers) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    location = r.headers.get('location')
                    if not location:
                        raise ValueError('Redirecionamento sem destino')
                    next_url = urljoin(current_url, location.strip())
                    if not is_gov_br_url(next_url):
                        raise ValueError('Redirecionamento fora de gov.br bloqueado')
                    current_url = next_url
                    continue

                r.raise_for_status()
                content_type = r.headers.get('content-type', '')
                if expect_html and 'text/html' not in content_type.lower():
                    raise ValueError('Tipo não HTML')

                raw = bytearray()
                for chunk in r.iter_bytes():
                    if len(raw) + len(chunk) > max_bytes:
                        raise ValueError('Limite de fonte')
                    raw.extend(chunk)
                raw_bytes = bytes(raw)
                encoding = r.encoding or 'utf-8'
                digest = sha256(raw_bytes).hexdigest()
                if use_cache:
                    cache_put(
                        url,
                        raw_bytes,
                        final_url=current_url,
                        encoding=encoding,
                        content_type=content_type,
                        cache_dir=cache_dir,
                    )
                return {
                    'raw': raw_bytes,
                    'sha256': digest,
                    'encoding': encoding,
                    'content_type': content_type,
                    'final_url': current_url,
                    'retrieved_at': datetime.now(timezone.utc).isoformat(),
                    'extracted_text': None,
                    'extracted_partial': None,
                    'from_cache': False,
                }
    raise ValueError('Excesso de redirecionamentos em gov.br')


def get_html(url, *, client_factory=httpx.Client, cache_dir: str | Path | None = None, use_cache: bool = True):
    res = _fetch_gov_br(
        url,
        max_bytes=MAX_HTML_BYTES,
        expect_html=True,
        timeout=httpx.Timeout(15, connect=5),
        client_factory=client_factory,
        cache_dir=cache_dir,
        use_cache=use_cache,
    )
    return res['raw'], res['encoding']


def catalog(*, client_factory=httpx.Client, cache_dir: str | Path | None = None, use_cache: bool = True):
    res = _fetch_gov_br(
        OFFICIAL,
        max_bytes=MAX_HTML_BYTES,
        expect_html=True,
        timeout=httpx.Timeout(15, connect=5),
        client_factory=client_factory,
        cache_dir=cache_dir,
        use_cache=use_cache,
    )
    base_url = res['final_url']
    p = Links()
    p.feed(res['raw'].decode(res['encoding'], errors='replace'))
    out = {}
    for href, text in p.links:
        m = re.match(r'NR\s*[-–]?\s*(\d{1,2})\s*[-–]', text, re.I)
        if not m:
            continue
        n = int(m[1])
        url = urljoin(base_url + '/', href)
        if n in (2, 27) or 'REVOGADA' in text.upper() or not is_gov_br_url(url):
            continue
        code = f'NR-{n:02d}'
        if code not in out:
            out[code] = {'code': code, 'title': text, 'url': url}
    if len(out) < 30:
        raise ValueError('Catálogo oficial incompleto; verificar manualmente.')
    return out


def detail(
    item, *, client_factory=httpx.Client, cache_dir: str | Path | None = None,
    use_cache: bool = True, as_of: date | None = None,
):
    res = _fetch_gov_br(
        item['url'],
        max_bytes=MAX_HTML_BYTES,
        expect_html=True,
        timeout=httpx.Timeout(15, connect=5),
        client_factory=client_factory,
        cache_dir=cache_dir,
        use_cache=use_cache,
    )
    html = res['raw'].decode(res['encoding'], errors='replace')
    final_url = res['final_url']
    p = VisibleText()
    p.feed(html)
    text = '\n'.join(' '.join(x.split()) for x in ''.join(p.parts).splitlines() if x.strip())
    l = Links()
    l.feed(html)
    nr_num = str(int(item['code'].split('-')[1]))
    pdfs = []
    seen_pdf_urls: set[str] = set()
    for href, title in l.links:
        url = urljoin(final_url + '/', href)
        u = urlsplit(url)
        lower_path = u.path.lower()
        is_pdf_link = '.pdf' in lower_path or lower_path.endswith('/@@download/file')
        if (
            is_gov_br_url(url)
            and is_pdf_link
            and 'revogad' not in url.lower()
            and 'revogad' not in title.lower()
            and (
                re.search(r'(texto vigente|texto atualizado|anexo|portaria)', title, re.I)
                or re.match(r'^NR\s*-?\s*0?' + nr_num + r'(?:\s*[-–]|\b)', title, re.I)
            )
            and url not in seen_pdf_urls
        ):
            seen_pdf_urls.add(url)
            annotation = ' '.join(''.join(l.annotations.get(href, [])).split())
            edition = _edition_dates(annotation, as_of or date.today())
            pdfs.append({'title': title or f"{item['code']} (PDF)", 'url': url, **edition})
    meta = extract_official_metadata(html, text, l.links)
    dated_current = next((link for link in pdfs if link.get('vigencia_status') == 'vigente'), None)
    dated_only_future = any(link.get('vigencia_status') == 'vigencia_futura' for link in pdfs)
    if dated_current and dated_current['latest_portaria']:
        meta['latest_portaria'] = dated_current['latest_portaria']
        meta['version_label'] = format_official_version(meta['latest_portaria'], meta['updated_at'])
    status = 'vigente' if dated_current else meta['vigencia_status']
    if dated_only_future and not dated_current and status != 'revogada':
        status = 'vigencia_futura_ou_transicao'
    pdfs.sort(key=lambda link: {
        'vigente': 0, 'vigencia_futura': 1, 'redacao_anterior': 3,
    }.get(link.get('vigencia_status'), 2))
    base_notes = 'Página oficial, links candidatos; vigência e exceções precisam de revisão.'
    notes = (
        f"Página oficial ({meta['version_label']}); links candidatos; vigência e exceções precisam de revisão."
        if meta['version_label'] else base_notes
    )
    return {
        'title': item['title'],
        'url': final_url,
        'retrieved_at': res['retrieved_at'],
        'sha256_html': res['sha256'],
        'text': text[:45000],
        'partial': len(text) > 45000,
        'nr_code': item['code'],
        'candidate_text_links': pdfs,
        'from_cache': res['from_cache'],
        'updated_at': meta['updated_at'],
        'latest_portaria': meta['latest_portaria'],
        'portarias': meta['portarias'],
        'official_version': meta['version_label'],
        'vigencia_status': status,
        'notes': notes,
    }


def pdf_text(
    item,
    link,
    *,
    client_factory=httpx.Client,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
    official_meta: dict | None = None,
):
    from pypdf import PdfReader

    url = link['url']
    if not is_gov_br_url(url) or 'revogad' in urlsplit(url).path.lower():
        raise ValueError('PDF não autorizado')
    res = _fetch_gov_br(
        url,
        max_bytes=MAX_PDF_BYTES,
        expect_html=False,
        timeout=httpx.Timeout(25, connect=6),
        client_factory=client_factory,
        cache_dir=cache_dir,
        use_cache=use_cache,
    )
    raw = res['raw']
    if not raw.startswith(b'%PDF'):
        raise ValueError('Resposta não é PDF')

    if res.get('extracted_text'):
        text = res['extracted_text']
        partial = bool(res.get('extracted_partial'))
    else:
        reader = PdfReader(io.BytesIO(raw))
        pages = []
        for i, page in enumerate(reader.pages):
            if i >= 150:
                break
            body = ' '.join((page.extract_text() or '').split())
            if body:
                pages.append(f'Página {i + 1}: ' + body)
        text = '\n'.join(pages)
        if not text:
            raise ValueError('PDF sem texto')
        partial = len(text) > 120000 or len(pages) < len(reader.pages)
        text = text[:120000]
        if use_cache:
            cache_put(
                url,
                raw,
                final_url=res['final_url'],
                encoding=res['encoding'],
                content_type=res['content_type'],
                extracted_text=text,
                extracted_partial=partial,
                cache_dir=cache_dir,
            )

    pdf_meta = extract_official_metadata('', text[:8000], [('', link.get('title', ''))])
    base_meta = official_meta or {}
    updated_at = base_meta.get('updated_at') or pdf_meta.get('updated_at') or ''
    latest_portaria = link.get('latest_portaria') or base_meta.get('latest_portaria') or pdf_meta.get('latest_portaria') or ''
    portarias = list(dict.fromkeys(list(base_meta.get('portarias') or []) + list(pdf_meta.get('portarias') or [])))
    version_label = format_official_version(latest_portaria, updated_at)

    return {
        'title': link['title'],
        'url': res['final_url'],
        'retrieved_at': res['retrieved_at'],
        'sha256_html': res['sha256'],
        'text': text,
        'partial': partial,
        'nr_code': item['code'],
        'candidate_text_links': [link],
        'from_cache': res['from_cache'],
        'updated_at': updated_at,
        'latest_portaria': latest_portaria,
        'portarias': portarias[:20],
        'official_version': version_label,
        'vigencia_status': link.get('vigencia_status') or pdf_meta['vigencia_status'],
        'effective_from': link.get('effective_from', ''),
        'effective_until': link.get('effective_until', ''),
        'notes': 'PDF indicado na página oficial; SHA256 dos bytes. Conferir portarias, vigência e exceções.',
    }


def investigate(
    codes,
    *,
    max_nrs: int | None = None,
    max_pdfs_per_nr: int | None = None,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
    client_factory=httpx.Client,
):
    refs = catalog(client_factory=client_factory, cache_dir=cache_dir, use_cache=use_cache)
    selected = [refs[c] for c in dict.fromkeys(codes) if c in refs]
    if max_nrs is not None:
        selected = selected[:max(0, int(max_nrs))]

    captures = []
    errors = []

    def one(item):
        try:
            page = detail(item, client_factory=client_factory, cache_dir=cache_dir, use_cache=use_cache)
            results = [page]
            pdf_links = page['candidate_text_links']
            if max_pdfs_per_nr is not None:
                pdf_links = pdf_links[:max(0, int(max_pdfs_per_nr))]
            for link in pdf_links:
                try:
                    results.append(
                        pdf_text(
                            item,
                            link,
                            client_factory=client_factory,
                            cache_dir=cache_dir,
                            use_cache=use_cache,
                            official_meta=page,
                        )
                    )
                except (httpx.HTTPError, ValueError, OSError, RuntimeError):
                    page['notes'] += f" PDF não capturado ({link.get('title', '')[:60]}); consultar link."
            return results, None
        except (httpx.HTTPError, ValueError, OSError) as exc:
            return None, {'source': item['code'], 'reason': type(exc).__name__}

    with ThreadPoolExecutor(max_workers=4) as pool:
        for result, error in pool.map(one, selected):
            if result:
                captures.extend(result)
            if error:
                errors.append(error)

    official_metadata = {}
    for cap in captures:
        code = cap.get('nr_code')
        if not code:
            continue
        existing = official_metadata.get(code)
        if existing is None or (not existing.get('official_version') and cap.get('official_version')):
            official_metadata[code] = {
                'updated_at': cap.get('updated_at', ''),
                'latest_portaria': cap.get('latest_portaria', ''),
                'official_version': cap.get('official_version', ''),
                'vigencia_status': cap.get('vigencia_status', ''),
                'url': cap.get('url', ''),
                'retrieved_at': cap.get('retrieved_at', ''),
            }

    return {
        'catalog': refs,
        'captures': captures,
        'official_metadata': official_metadata,
        'issues': errors,
        'cache_dir': str(resolve_cache_dir(cache_dir)) if use_cache else None,
        'scope': 'Catálogo de fontes oficiais e páginas selecionadas. Sem parecer automático.',
    }
