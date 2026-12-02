"""Bounded collection from public search and explicitly selected web origins."""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import os
from pathlib import PurePosixPath
import re
from time import monotonic
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

import httpx

from .autonomy import public_url
from .documents import validate_office_container
from .evidence import extract_passages, normalize
from .site_render import same_domain, score_relevant_link

AGENT = 'PortalSGI'
MAX_BODY = 2_000_000
FILES = {'.pdf', '.docx', '.xlsx', '.csv', '.txt', '.md'}
_BLOCKS = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'div', 'section', 'article', 'dd', 'dt', 'blockquote', 'br'}
_HIDDEN = {'script', 'style', 'noscript', 'svg', 'nav', 'footer', 'template'}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def capture_record(url, title, excerpts, digest, kind, *, effective_at=None):
    return {'url': url, 'title': title[:250], 'kind': kind, 'sha256_html': digest,
            'retrieved_at': timestamp(), 'effective_at': effective_at,
            'excerpts': excerpts, 'text': '\n'.join(item['text'] for item in excerpts)[:20000]}


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.excerpts, self.links = [], []
        self.buffer, self.anchor, self.cell, self.row = [], [], [], []
        self.tag, self.href, self.section, self.title = '', '', '', ''
        self.hidden = []
        self.table = self.row_number = 0
        self.in_cell = False
        self.footer = []
        self.effective_at = None

    @staticmethod
    def clean(parts):
        return ' '.join(''.join(parts).split())[:1100]

    def append(self, text, locator):
        if text and len(self.excerpts) < 100:
            self.excerpts.append({'locator': locator, 'section': self.section, 'text': text})

    def flush(self):
        value = self.clean(self.buffer)
        self.buffer.clear()
        if not value:
            return
        if self.tag == 'title':
            self.title = value
        elif self.tag in {'h1','h2','h3','h4'}:
            self.section = value
        if self.tag == 'title' or self.tag in {'h1','h2','h3','h4'} or len(value) >= 27:
            self.append(value, f'{self.section or "Página"}, trecho {len(self.excerpts)+1}')

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == 'a' and props.get('href'):
            self.href = props['href']
            self.anchor.clear()
        if tag in _HIDDEN:
            self.flush()
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag in _BLOCKS or tag in ('title', 'table'):
            self.flush()
            self.tag = tag
        if tag == 'meta' and (props.get('name') or props.get('property')) in ('description', 'og:description'):
            self.append(str(props.get('content') or '')[:900], f"Descrição HTML ({props.get('name') or props.get('property')})")
        if tag == 'meta' and (props.get('name') or props.get('property')) in ('article:published_time','date','datePublished'):
            if re.match(r'^\d{4}-\d\d-\d\d',props.get('content') or ''):
                self.effective_at = props['content'][:35]
        if tag == 'table':
            self.table += 1
            self.row_number = 0
        if tag == 'tr':
            self.row.clear()
        if tag in ('td', 'th'):
            self.in_cell = True
            self.cell.clear()

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            if len(self.links) < 400:
                self.links.append((self.href, self.clean(self.anchor)))
            self.href = ''
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
                if tag == 'footer':
                    for code in re.findall(r'[A-Z\d]{2}\.[A-Z\d]{3}\.[A-Z\d]{3}/[A-Z\d]{4}-\d{2}',
                                           ''.join(self.footer),re.I)[:8]:
                        self.append(f'CNPJ {code}', 'Rodapé institucional')
                    self.footer.clear()
            return
        if tag in _BLOCKS or tag == 'title':
            self.flush()
            self.tag = ''
        if tag in ('td','th'):
            self.in_cell = False
            self.row.append(self.clean(self.cell))
        if tag == 'tr':
            self.row_number += 1
            self.append(' | '.join(self.row).strip(' |'), f'tabela {self.table}, linha {self.row_number}')

    def handle_data(self, value):
        if self.href and (not self.hidden or self.hidden[-1] == 'nav'):
            self.anchor.append(value)
        if self.hidden:
            if self.hidden[-1] == 'footer' and len(self.footer) < 250:
                self.footer.append(value)
            return
        if self.in_cell:
            self.cell.append(value)
        else:
            self.buffer.append(value)


def _safe_candidate(value):
    try:
        address = urlsplit(value)
        if address.username or address.password or address.port not in (None,443):
            return ''
    except ValueError:
        return ''
    if address.scheme != 'https' or not address.hostname:
        return ''
    return urlunsplit(('https', address.hostname, address.path or '/', '', ''))


def _fetch(client, url, *, allow, deadline):
    current = url
    origin = urlsplit(url).hostname
    for _ in range(4):
        if monotonic() >= deadline or not allow(current):
            raise ValueError('Página fora do orçamento ou das permissões de coleta.')
        current = public_url(current)
        with client.stream('GET', current, headers={'User-Agent': f'{AGENT}/1.3', 'Accept': '*/*'}) as response:
            if response.is_redirect:
                next_url = _safe_candidate(urljoin(current, response.headers.get('location', '')))
                if not next_url or not same_domain(origin, urlsplit(next_url).hostname):
                    raise ValueError('Redirecionamento mudou o domínio da fonte.')
                current = next_url
                continue
            response.raise_for_status()
            raw = bytearray()
            for part in response.iter_bytes():
                if len(raw) + len(part) > MAX_BODY or monotonic() >= deadline:
                    raise ValueError('Fonte acima dos limites de coleta.')
                raw.extend(part)
            return current, bytes(raw), response.headers.get('content-type', '').partition(';')[0].lower(), response.encoding or 'utf-8'
    raise ValueError('Limite de redirecionamentos atingido.')


def _sitemap(raw):
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        return [], []
    try:
        tree = ElementTree.fromstring(raw)
    except ElementTree.ParseError:
        return [], []
    urls = [item.text.strip() for item in tree.iter() if item.tag.endswith('}loc') or item.tag == 'loc'
            if item.text and item.text.strip()][:180]
    return ([], urls) if tree.tag.endswith('sitemapindex') else (urls, [])


def crawl(url, *, client_factory=httpx.Client, render=True, max_pages=6, kind='institucional', seed=''):
    start = public_url(url)
    origin = urlsplit(start).hostname
    deadline = monotonic() + 28
    results, issues = [], []
    seen, fingerprints = set(), set()
    queue = {start: 100}
    secondary = _safe_candidate(seed)
    if secondary and secondary != start and same_domain(origin,urlsplit(secondary).hostname):
        queue[secondary]=90
    robot = RobotFileParser()

    def allowed(candidate):
        return same_domain(origin, urlsplit(candidate).hostname) and robot.can_fetch(AGENT, candidate)

    def add_links(current, links):
        for href, label in links:
            try:
                joined = urljoin(current, href)
                if urlsplit(joined).query:
                    continue
            except ValueError:
                continue
            candidate = _safe_candidate(joined)
            if not candidate or candidate in seen or not allowed(candidate):
                continue
            score = score_relevant_link(candidate, label, origin)
            if PurePosixPath(urlsplit(candidate).path).suffix.lower() in FILES:
                score += 6
            if score > 0:
                queue[candidate] = max(score, queue.get(candidate, 0))

    with client_factory(timeout=httpx.Timeout(5,connect=3), follow_redirects=False, trust_env=False) as client:
        robots_url = urljoin(start, '/robots.txt')
        try:
            _, raw, _, enc = _fetch(client, robots_url, allow=lambda _: True, deadline=deadline)
            robot.parse(raw.decode(enc, errors='replace').splitlines())
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (404,410):
                return [], [f'{origin}: regras de coleta indisponíveis ({exc.response.status_code}).']
            robot.parse([])
        except (httpx.HTTPError, ValueError, OSError):
            return [], [f'{origin}: não foi possível verificar as regras de coleta.']
        for site_map in ((robot.site_maps() or []) + [urljoin(start, '/sitemap.xml')])[:2]:
            try:
                _, raw, _, _ = _fetch(client, site_map, allow=allowed, deadline=deadline)
                urls, maps = _sitemap(raw)
                for submap in maps[:2]:
                    _, child, _, _ = _fetch(client, submap, allow=allowed, deadline=deadline)
                    discovered, _ = _sitemap(child)
                    urls.extend(discovered)
                add_links(start, [(candidate, '') for candidate in urls])
            except (httpx.HTTPError, ValueError, OSError):
                continue

        for _ in range(max(1,min(max_pages,10))):
            if not queue or monotonic() >= deadline:
                break
            address = max(queue, key=queue.get)
            queue.pop(address)
            seen.add(address)
            try:
                url, raw, mime, encoding = _fetch(client, address, allow=allowed, deadline=deadline)
                seen.add(url)
                fingerprint = sha256(raw).hexdigest()
                if fingerprint in fingerprints:
                    continue
                path = PurePosixPath(urlsplit(url).path)
                effective_at = None
                if mime in ('text/html','application/xhtml+xml'):
                    requested_suffix = PurePosixPath(urlsplit(address).path).suffix.lower()
                    if requested_suffix in FILES or path.suffix.lower() in FILES:
                        issues.append(f'{address}: o servidor devolveu HTML no endereço do documento público.')
                        continue
                    parser = Page()
                    parser.feed(raw.decode(encoding, errors='replace'))
                    parser.close()
                    parser.flush()
                    add_links(url, parser.links)
                    title, excerpts = parser.title or path.name or origin, parser.excerpts
                    effective_at = parser.effective_at
                else:
                    name = path.name or 'documento'
                    if mime == 'application/pdf' and path.suffix.lower() != '.pdf':
                        name += '.pdf'
                    if PurePosixPath(name).suffix.lower() not in FILES:
                        continue
                    validate_office_container(name, raw)
                    passages, report = extract_passages(name, raw)
                    if not passages or 'parcial' in report:
                        issues.append(f'{url}: {report}')
                    title = name
                    excerpts = [{'locator': p['location'], 'section': name, 'text': p['body']} for p in passages[:35]]
                if excerpts:
                    fingerprints.add(fingerprint)
                    results.append(capture_record(url, title, excerpts, fingerprint, kind,effective_at=effective_at))
            except (httpx.HTTPError, ValueError, OSError) as exc:
                reason = str(exc.response.status_code) if isinstance(exc,httpx.HTTPStatusError) else type(exc).__name__
                issues.append(f'{address}: {reason}')

    if (render and PurePosixPath(urlsplit(start).path).suffix.lower() not in FILES and allowed(start)
            and sum(len(s['text']) for s in results) < 1400):
        try:
            if render is True:
                from .site_render import render_site
                render = render_site
            for page in render(start, max_pages=2, allow_path=allowed):
                if not allowed(page['url']) or page['sha256_html'] in fingerprints:
                    continue
                snippets = [{'locator':f'linha da captura renderizada {n}', 'section':page['title'], 'text':line[:1100]}
                            for n,line in enumerate(page['text'].splitlines(),1) if len(line.strip()) >= 25][:65]
                if snippets:
                    results.append(capture_record(page['url'], page['title'], snippets, page['sha256_html'], kind))
        except Exception as exc:
            issues.append(f'{origin}: renderização indisponível ({type(exc).__name__}).')
    return results, issues


def search_web(query, *, client_factory=httpx.Client):
    """Search hits propose sources and never enter the evidence graph as facts."""
    query = re.sub(r'\s+', ' ', query).strip()[:180]
    if not query:
        return []
    with client_factory(timeout=httpx.Timeout(6,connect=3),follow_redirects=False,trust_env=False) as client:
        key = os.environ.get('PORTAL_SGI_BRAVE_SEARCH_KEY')
        searx = os.environ.get('PORTAL_SGI_SEARXNG_URL')
        for endpoint, params, headers, provider in (
            ('https://api.search.brave.com/res/v1/web/search' if key else None,
             {'q':query,'count':10,'country':'br'}, {'X-Subscription-Token':key} if key else {}, 'Brave'),
            (searx, {'q':query,'format':'json','language':'pt-BR'}, {}, 'SearXNG'),
        ):
            if not endpoint:
                continue
            try:
                response = client.get(public_url(endpoint), params=params, headers=headers)
                response.raise_for_status()
                body = response.json()
                rows = body.get('web',{}).get('results',[]) if provider == 'Brave' else body.get('results',[])
                hits = [{'url':_safe_candidate(row.get('url','')), 'title':str(row.get('title',''))[:220],
                         'preview':str(row.get('description') or row.get('content') or '')[:500], 'provider':provider}
                        for row in rows[:12] if isinstance(row,dict)]
                if any(row['url'] for row in hits):
                    return [row for row in hits if row['url']]
            except (httpx.HTTPError, ValueError, OSError, AttributeError, TypeError):
                continue
        try:
            response = client.get('https://www.bing.com/search',params={'q':query,'format':'rss','mkt':'pt-BR'},
                                  headers={'User-Agent':f'{AGENT}/1.3'})
            response.raise_for_status()
            raw = response.content[:MAX_BODY]
            if b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper():
                tree = ElementTree.fromstring(raw)
                hits = [{'url':_safe_candidate(item.findtext('link','')), 'title':item.findtext('title','')[:220],
                         'preview':item.findtext('description','')[:500], 'provider':'Bing RSS'}
                        for item in tree.findall('./channel/item')[:12]]
                if any(row['url'] for row in hits):
                    return [row for row in hits if row['url']]
        except (httpx.HTTPError, ValueError, ElementTree.ParseError):
            pass
        try:
            response = client.get('https://html.duckduckgo.com/html/',params={'q':query,'kl':'br-pt'},
                                  headers={'User-Agent':f'{AGENT}/1.3'})
            response.raise_for_status()
            parser = Page()
            parser.feed(response.text[:MAX_BODY])
        except (httpx.HTTPError, ValueError):
            parser = Page()
        rows = []
        for raw, title in parser.links:
            url = urlsplit(urljoin('https://html.duckduckgo.com/', raw))
            targets = parse_qs(url.query).get('uddg',[]) if url.hostname in ('duckduckgo.com','html.duckduckgo.com') else []
            target = _safe_candidate(targets[0]) if targets else ''
            if title and target and all(row['url'] != target for row in rows):
                rows.append({'url':target, 'title':title[:220], 'preview':'', 'provider':'DuckDuckGo HTML'})
        if rows:
            return rows[:12]
        try:
            response = client.get('https://api.mwmbl.org/api/v2/search/',params={'q':query})
            response.raise_for_status()
            results = response.json().get('results',[])
            return [{'url':url,'title':str(item.get('title',''))[:220],'preview':str(item.get('content',''))[:500],
                     'provider':'Mwmbl'} for item in results[:12] if isinstance(item,dict)
                    and (url := _safe_candidate(item.get('url','')))]
        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            return []
