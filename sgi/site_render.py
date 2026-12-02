"""Read-only browser capture of any validated public company site.
No user browser profile, login, POST, downloads, binary files, or external origins.
"""
from __future__ import annotations
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
import os
import re

MAX_PAGES = 10
MIN_TEXT_LENGTH = 120

BINARY_EXTENSIONS = frozenset({
    '.pdf', '.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz',
    '.exe', '.msi', '.dmg', '.pkg', '.deb', '.rpm', '.apk', '.bin', '.iso',
    '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.odt', '.ods', '.csv',
    '.mp3', '.wav', '.ogg', '.mp4', '.avi', '.mov', '.mkv', '.webm',
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.bmp', '.tiff',
    '.woff', '.woff2', '.ttf', '.otf', '.eot',
})

RELEVANT_PATH_RE = re.compile(
    r'(?:^|/)(?:sobre|empresa|institucional|quem-somos|historia|missao|visao|valores|'
    r'produto|produtos|servico|servicos|solucao|solucoes|catalogo|linha|linhas|'
    r'industria|fabricacao|processo|processos|atuacao|segmento|segmentos|unidades?|filia[li]s?|instalac|contato|locations?|facilities|'
    r'qualidade|certificacao|certificacoes|iso|politica|sgi|gestao|compliance|'
    r'seguranca|sst|saude|meio-ambiente|sustentabilidade|esg|nr|hse|safety|'
    r'about|company|products|services|solutions|quality|certifications|environment)',
    re.I,
)

RELEVANT_TEXT_RE = re.compile(
    r'\b(?:sobre|empresa|institucional|quem\s+somos|produtos?|servi[cç]os?|solu[cç][oõ]es?|'
    r'cat[aá]logo|qualidade|certifica[cç][aã]o|certifica[cç][oõ]es|iso\s*9001|iso\s*14001|iso\s*45001|'
    r'pol[ií]tica|seguran[cç]a|sst|sa[uú]de|meio\s+ambiente|sustentabilidade|esg|'
    r'about|company|products?|services?|solutions?|quality|safety|environment)\b',
    re.I,
)

SKIP_PATH_RE = re.compile(
    r'(?:^|/)(?:login|signin|sign-in|entrar|cadastro|register|carrinho|cart|checkout|'
    r'minha-conta|account|wp-admin|wp-login|admin|feed|rss|tag|author|privacidade|cookies)(?:/|$)',
    re.I,
)


def _canonical_host(host: str | None) -> str:
    h = (host or '').lower().strip('.')
    return h[4:] if h.startswith('www.') else h


def same_domain(host_a: str | None, host_b: str | None) -> bool:
    if not host_a or not host_b:
        return False
    return _canonical_host(host_a) == _canonical_host(host_b)


def has_binary_extension(path: str) -> bool:
    clean = (path or '').lower().split(';')[0]
    for ext in BINARY_EXTENSIONS:
        if clean.endswith(ext):
            return True
    return False


def is_allowed_request_url(request_url: str, base_host: str, method: str = 'GET', resource_type: str = 'document') -> bool:
    if method.upper() != 'GET':
        return False
    if resource_type in ('image', 'media', 'font'):
        return False
    u = urlsplit(request_url)
    if u.scheme != 'https' or not u.hostname:
        return False
    if u.username or u.password or u.port not in (None, 443):
        return False
    if not same_domain(u.hostname, base_host):
        return False
    if has_binary_extension(u.path):
        return False
    return True


def canonical_page_url(url: str) -> str:
    u = urlsplit(url)
    path = re.sub(r'/+', '/', u.path or '/')
    if len(path) > 1 and path.endswith('/'):
        path = path[:-1]
    return urlunsplit(('https', (u.hostname or '').lower(), path, '', ''))


def score_relevant_link(url: str, anchor_text: str, base_host: str) -> int:
    u = urlsplit(url)
    if u.scheme != 'https' or not same_domain(u.hostname, base_host):
        return 0
    if u.username or u.password or u.port not in (None, 443) or u.query or u.fragment:
        return 0
    if has_binary_extension(u.path) or SKIP_PATH_RE.search(u.path or ''):
        return 0
    score = 0
    if RELEVANT_PATH_RE.search(u.path or ''):
        score += 3
    if anchor_text and RELEVANT_TEXT_RE.search(anchor_text):
        score += 2
    depth = len([seg for seg in (u.path or '').split('/') if seg])
    if score > 0 and depth <= 3:
        score += 1
    return score


def extract_relevant_links(raw_links: list[dict | tuple | str], current_url: str, base_host: str, seen: set[str], limit: int) -> list[str]:
    scored: list[tuple[int, str]] = []
    local_seen = set(seen)
    for item in raw_links:
        if isinstance(item, dict):
            href = str(item.get('href') or '').strip()
            label = str(item.get('text') or '').strip()
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            href = str(item[0] or '').strip()
            label = str(item[1] or '').strip()
        else:
            href = str(item or '').strip()
            label = ''
        if not href or href.startswith(('#', 'mailto:', 'tel:', 'javascript:', 'data:')):
            continue
        joined = urljoin(current_url, href)
        u = urlsplit(joined)
        if u.fragment:
            joined = urlunsplit((u.scheme, u.netloc, u.path, u.query, ''))
        score = score_relevant_link(joined, label, base_host)
        if score <= 0:
            continue
        canon = canonical_page_url(joined)
        if canon in local_seen:
            continue
        local_seen.add(canon)
        scored.append((score, canon))
    scored.sort(key=lambda pair: (-pair[0], len(pair[1]), pair[1]))
    return [url for _, url in scored[:limit]]


def normalize_rendered_text(raw_text: str) -> str:
    lines = []
    for line in (raw_text or '').splitlines():
        cleaned = ' '.join(line.split())
        if len(cleaned) > 20:
            lines.append(cleaned)
    return '\n'.join(dict.fromkeys(lines))


def _launch_browser(playwright):
    try:
        return playwright.chromium.launch(channel='msedge', headless=True, timeout=15000)
    except Exception:
        root = Path(__file__).resolve().parent.parent
        if (root / '.pw-browsers').exists():
            os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(root / '.pw-browsers'))
        return playwright.chromium.launch(headless=True, timeout=15000)


def render_site(url: str, *, max_pages: int = MAX_PAGES, allow_path=None) -> list[dict]:
    from .autonomy import public_url
    from playwright.sync_api import sync_playwright

    start_url = public_url(url)
    base_host = (urlsplit(start_url).hostname or '').lower()
    page_limit = max(1, min(int(max_pages), MAX_PAGES))
    validated_hosts: dict[str, bool] = {base_host: True}

    def host_is_public(candidate_host: str) -> bool:
        h = (candidate_host or '').lower()
        if h in validated_hosts:
            return validated_hosts[h]
        if not same_domain(h, base_host):
            validated_hosts[h] = False
            return False
        try:
            public_url(f'https://{h}/')
            validated_hosts[h] = True
            return True
        except Exception:
            validated_hosts[h] = False
            return False

    out: list[dict] = []
    seen_urls: set[str] = {canonical_page_url(start_url)}
    seen_hashes: set[str] = set()
    queue: list[str] = [start_url]

    with sync_playwright() as p:
        browser = _launch_browser(p)
        try:
            context = browser.new_context(
                accept_downloads=False,
                service_workers='block',
                java_script_enabled=True,
            )

            def route(r):
                req_url = r.request.url
                u = urlsplit(req_url)
                if (
                    is_allowed_request_url(req_url, base_host, r.request.method, r.request.resource_type)
                    and host_is_public(u.hostname or '')
                    and (allow_path is None or allow_path(req_url))
                ):
                    r.continue_()
                else:
                    r.abort()

            context.route('**/*', route)
            if hasattr(context, 'route_web_socket'):
                context.route_web_socket('**/*', lambda ws: ws.close())

            page = context.new_page()
            visited = 0
            while queue and visited < page_limit:
                target = queue.pop(0)
                visited += 1
                try:
                    response = page.goto(target, wait_until='domcontentloaded', timeout=15000)
                    final_url = page.url or target
                    fu = urlsplit(final_url)
                    if fu.scheme != 'https' or not host_is_public(fu.hostname or '') or has_binary_extension(fu.path):
                        continue
                    if response is not None:
                        ct = (response.headers.get('content-type') or '').lower()
                        if ct and 'text/html' not in ct and 'application/xhtml' not in ct:
                            continue
                    page.wait_for_timeout(1200)
                    raw_text = page.locator('body').inner_text(timeout=5000)
                    text = normalize_rendered_text(raw_text)
                    digest = sha256(text.encode('utf-8')).hexdigest()
                    if len(text) >= MIN_TEXT_LENGTH and digest not in seen_hashes:
                        seen_hashes.add(digest)
                        try:
                            page_title = ' '.join((page.title() or '').split())[:100]
                        except Exception:
                            page_title = ''
                        title = f'Site institucional renderizado: {fu.hostname}'
                        if page_title:
                            title = f'{title} — {page_title}'
                        out.append({
                            'title': title,
                            'url': canonical_page_url(final_url),
                            'retrieved_at': datetime.now(timezone.utc).isoformat(),
                            'sha256_html': digest,
                            'text': text[:25000],
                            'partial': len(text) > 25000,
                            'notes': 'SHA256 do texto renderizado; declaração pública, não certificação ou evidência de campo.',
                        })

                    remaining = page_limit - visited - len(queue)
                    if remaining > 0:
                        raw_links = page.locator('a[href]').evaluate_all(
                            "(els) => els.map(x => ({href: x.href || '', text: (x.innerText || x.textContent || '').trim()}))"
                        )
                        new_links = extract_relevant_links(raw_links, final_url, base_host, seen_urls, remaining)
                        for link in new_links:
                            if allow_path is not None and not allow_path(link):
                                continue
                            seen_urls.add(link)
                            queue.append(link)
                except Exception:
                    continue
            context.close()
        finally:
            browser.close()
    return out
