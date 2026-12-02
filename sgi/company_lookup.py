"""Public business lookup; no private records or partner/contact data retained."""
from __future__ import annotations
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
import re
import httpx
from .evidence import normalize

DATA = 'https://www.datastone.com.br/consulta/api/v1'
BRASIL = 'https://brasilapi.com.br/api/cnpj/v1/'
PUBLICA_CNPJ = 'https://publica.cnpj.ws/cnpj/'
RECEITAWS = 'https://receitaws.com.br/v1/cnpj/'
OPEN_CNPJ = 'https://api.opencnpj.com.br/cnpj/'


def normalize_cnpj(value):
    return re.sub(r'[.\-/\s]', '', str(value)).upper()


def valid_cnpj(value):
    s = normalize_cnpj(value)
    if not re.fullmatch(r'[A-Z0-9]{12}[0-9]{2}', s) or len(set(s)) == 1:
        return False

    def digit(x, weights):
        n = sum((ord(c) - 48) * w for c, w in zip(x, weights)) % 11
        return str(0 if n < 2 else 11 - n)

    a = digit(s[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    b = digit(s[:12] + a, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return s[-2:] == a + b


def _normalize_cnae_code(value) -> str:
    digits = re.sub(r'\D', '', str(value or ''))
    if not digits:
        return ''
    return digits.zfill(7) if len(digits) <= 7 else digits[:7]


def _normalize_website(value) -> str:
    raw = str(value or '').strip()
    if not raw or '@' in raw or ' ' in raw:
        return ''
    if not re.match(r'^https?://', raw, re.I):
        raw = 'https://' + raw.lstrip('/')
    try:
        u = urlsplit(raw)
        if u.port not in (None, 443) or u.username or u.password or u.scheme not in ('https', 'http'):
            return ''
    except ValueError:
        return ''
    host = (u.hostname or '').lower().strip('.')
    if not host or '.' not in host or not re.fullmatch(r'[a-z0-9.-]+', host):
        return ''
    path = u.path or '/'
    return urlunsplit(('https', host, path, '', ''))


def _extract_website(data: dict) -> str:
    for key in ('website', 'site', 'url', 'homepage', 'pagina_web'):
        val = data.get(key)
        if val:
            cleaned = _normalize_website(val)
            if cleaned:
                return cleaned
    est = data.get('estabelecimento')
    if isinstance(est, dict):
        for key in ('website', 'site', 'url', 'homepage'):
            val = est.get(key)
            if val:
                cleaned = _normalize_website(val)
                if cleaned:
                    return cleaned
    return ''


def _build_result(
    *,
    cnpj: str,
    name: str,
    fantasy: str,
    cnae_code: str,
    cnae_desc: str,
    secondary_items: list[dict],
    city: str,
    uf: str,
    status: str,
    website: str,
    porte: str,
    source: str,
) -> dict:
    clean_code = _normalize_cnae_code(cnae_code)
    clean_desc = str(cnae_desc or '').strip()[:180]
    sec_struct = []
    for item in secondary_items[:30]:
        code = _normalize_cnae_code(item.get('codigo', ''))
        desc = str(item.get('descricao') or '').strip()[:180]
        if code or desc:
            sec_struct.append({'codigo': code, 'descricao': desc})
    return {
        'cnpj': cnpj,
        'root': cnpj[:8], 'establishment': cnpj[8:12],
        'name': str(name or '').strip()[:180],
        'fantasy': str(fantasy or '').strip()[:180],
        'sector': clean_desc,
        'cnae': clean_code,
        'cnae_principal': {'codigo': clean_code, 'descricao': clean_desc},
        'secondary': [x['descricao'] for x in sec_struct if x['descricao']],
        'cnaes_secundarios': sec_struct,
        'city': str(city or '').strip()[:120],
        'uf': str(uf or '').strip().upper()[:2],
        'status': str(status or '').strip()[:80],
        'porte': str(porte or '').strip()[:80],
        'website': _normalize_website(website),
        'source': source,
        'retrieved_at': datetime.now(timezone.utc).isoformat(),
    }


def get(url, params=None, *, client_factory=httpx.Client):
    with client_factory(timeout=httpx.Timeout(12, connect=4), follow_redirects=False) as client:
        r = client.get(url, params=params, headers={'User-Agent': 'PortalSGI/0.8'})
        r.raise_for_status()
        if len(r.content) > 2_000_000:
            raise ValueError('Resposta muito grande')
        data = r.json()
        if not isinstance(data, dict):
            raise ValueError('O cadastro não retornou um objeto JSON.')
        return data


def search(query, *, city='', uf='', web=True, client_factory=httpx.Client):
    query = query.strip()
    if not 3 <= len(query) <= 120:
        raise ValueError('Digite ao menos três caracteres do nome ou um CNPJ.')
    if valid_cnpj(query):
        return [lookup(query, client_factory=client_factory)]
    if re.fullmatch(r'[0-9. /-]+', query):
        raise ValueError('Confira o CNPJ informado.')
    found = {}
    for provider in ('https://fichario.app/api/v1/busca', DATA + '/busca'):
        try:
            entries = get(provider, {'q': query}, client_factory=client_factory).get('resultados') or []
        except (httpx.HTTPError, ValueError, TypeError):
            continue
        for entry in entries[:20] if isinstance(entries, list) else ():
            if not isinstance(entry, dict) or not valid_cnpj(entry.get('cnpj', '')):
                continue
            code = normalize_cnpj(entry['cnpj'])
            found.setdefault(code, {
                'cnpj': code, 'root': code[:8], 'establishment': code[8:12],
                'name': str(entry.get('razao_social') or entry.get('nome_fantasia') or '')[:180],
                'fantasy': str(entry.get('nome_fantasia') or '')[:180],
                'city': str(entry.get('cidade') or entry.get('municipio') or '')[:120],
                'uf': str(entry.get('uf') or '').upper()[:2], 'status': str(entry.get('situacao') or '')[:80],
                'candidate_source': provider,
            })
    words = _identity_words(query)
    if words:
        found = {code:row for code,row in found.items()
                 if len(words & _identity_words(row['name']+' '+row['fantasy'])) >= max(1,len(words)*.5)}
    if web and not found:
        from .enterprise_research import directory_candidates
        found = {row['cnpj']: row for row in directory_candidates(query, city=city, uf=uf, client_factory=client_factory)}
    return sorted(found.values(), key=lambda row: (
        bool(uf) and row['uf'] == uf.strip().upper(), bool(city) and normalize(row['city']) == normalize(city.strip()),
        len(words & _identity_words(row['name'] + ' ' + row.get('fantasy', ''))),
    ), reverse=True)[:16]


def _identity_words(value):
    return set(re.findall(r'[a-z0-9]{2,}', normalize(value))) - {
        'ltda', 'limitada', 'sa', 's/a', 'eireli', 'epp', 'me', 'do', 'de', 'da', 'das', 'dos',
    }


def _parse_brasilapi(cnpj: str, d: dict) -> dict:
    if normalize_cnpj(d.get('cnpj', '')) != cnpj or not d.get('razao_social'):
        raise ValueError('Cadastro divergente')
    sec = [
        {'codigo': x.get('codigo', ''), 'descricao': x.get('descricao', '')}
        for x in (d.get('cnaes_secundarios') or [])
        if isinstance(x, dict)
    ]
    return {**_build_result(
        cnpj=cnpj,
        name=d['razao_social'],
        fantasy=d.get('nome_fantasia') or '',
        cnae_code=d.get('cnae_fiscal') or '',
        cnae_desc=d.get('cnae_fiscal_descricao') or '',
        secondary_items=sec,
        city=d.get('municipio') or '',
        uf=d.get('uf') or '',
        status=d.get('descricao_situacao_cadastral') or '',
        website=_extract_website(d),
        porte=d.get('porte') or '',
        source=BRASIL + cnpj,
    ), 'type': d.get('descricao_identificador_matriz_filial') or '',
        'effective_at': d.get('data_situacao_cadastral'), 'address': _address(d)}


def _parse_publica_cnpj(cnpj: str, d: dict, base=PUBLICA_CNPJ) -> dict:
    est = d.get('estabelecimento') or {}
    if normalize_cnpj(est.get('cnpj', '')) != cnpj or not d.get('razao_social'):
        raise ValueError('Cadastro divergente')
    ap = est.get('atividade_principal') or {}
    sec = [
        {'codigo': x.get('id', '') or x.get('codigo', ''), 'descricao': x.get('descricao', '')}
        for x in (est.get('atividades_secundarias') or [])
        if isinstance(x, dict)
    ]
    cidade = (est.get('cidade') or {}).get('nome', '') if isinstance(est.get('cidade'), dict) else ''
    uf = (est.get('estado') or {}).get('sigla', '') if isinstance(est.get('estado'), dict) else ''
    porte = (d.get('porte') or {}).get('descricao', '') if isinstance(d.get('porte'), dict) else str(d.get('porte') or '')
    return {**_build_result(
        cnpj=cnpj,
        name=d['razao_social'],
        fantasy=est.get('nome_fantasia') or '',
        cnae_code=ap.get('id') or ap.get('codigo') or '',
        cnae_desc=ap.get('descricao') or '',
        secondary_items=sec,
        city=cidade,
        uf=uf,
        status=est.get('situacao_cadastral') or '',
        website=_extract_website(d),
        porte=porte,
        source=base + cnpj,
    ), 'type': est.get('tipo') or '', 'effective_at': est.get('data_situacao_cadastral'), 'address': _address(est)}


def _address(data):
    return ', '.join(str(data[key]) for key in ('logradouro', 'numero', 'bairro', 'cep') if data.get(key))[:200]


def _parse_receitaws(cnpj: str, d: dict) -> dict:
    if d.get('status') == 'ERROR':
        raise ValueError(d.get('message') or 'Erro ReceitaWS')
    if normalize_cnpj(d.get('cnpj', '')) != cnpj or not d.get('nome'):
        raise ValueError('Cadastro divergente')
    ap_list = d.get('atividade_principal') or []
    ap = ap_list[0] if ap_list and isinstance(ap_list[0], dict) else {}
    sec = [
        {'codigo': x.get('code', ''), 'descricao': x.get('text', '')}
        for x in (d.get('atividades_secundarias') or [])
        if isinstance(x, dict) and x.get('code') != '00.00-0-00'
    ]
    return _build_result(
        cnpj=cnpj,
        name=d['nome'],
        fantasy=d.get('fantasia') or '',
        cnae_code=ap.get('code') or '',
        cnae_desc=ap.get('text') or '',
        secondary_items=sec,
        city=d.get('municipio') or '',
        uf=d.get('uf') or '',
        status=d.get('situacao') or '',
        website=_extract_website(d),
        porte=d.get('porte') or '',
        source=RECEITAWS + cnpj,
    )


def _parse_datastone(cnpj: str, d: dict) -> dict:
    if normalize_cnpj(d.get('cnpj', '')) != cnpj or not d.get('razao_social'):
        raise ValueError('Cadastro divergente')
    a = d.get('atividade') or {}
    p = a.get('cnae_principal') or {}
    loc = d.get('endereco') or {}
    sec = [
        {'codigo': x.get('codigo', ''), 'descricao': x.get('descricao', '')}
        for x in (a.get('cnaes_secundarios') or [])
        if isinstance(x, dict)
    ]
    return _build_result(
        cnpj=cnpj,
        name=d['razao_social'],
        fantasy=d.get('nome_fantasia') or '',
        cnae_code=p.get('codigo') or '',
        cnae_desc=p.get('descricao') or '',
        secondary_items=sec,
        city=loc.get('cidade') or '',
        uf=loc.get('uf') or '',
        status=(d.get('situacao') or {}).get('descricao') or '',
        website=_extract_website(d),
        porte=str(d.get('porte') or ''),
        source='https://www.datastone.com.br/consulta',
    )


def lookup_records(value, *, client_factory=httpx.Client, limit=2):
    cnpj = normalize_cnpj(value)
    if not valid_cnpj(cnpj):
        raise ValueError('CNPJ inválido.')
    providers = [
        (BRASIL + cnpj, _parse_brasilapi),
        (PUBLICA_CNPJ + cnpj, _parse_publica_cnpj),
        (OPEN_CNPJ + cnpj, lambda value, payload: _parse_publica_cnpj(value, payload, OPEN_CNPJ)),
        (RECEITAWS + cnpj, _parse_receitaws),
        (DATA + '/empresa/' + cnpj, _parse_datastone),
    ]
    last_error = None
    records = []
    for url, parser in providers:
        try:
            data = get(url, client_factory=client_factory)
            records.append(parser(cnpj, data))
            if len(records) >= limit:
                break
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            last_error = exc
    if not records:
        raise ValueError('Consulta cadastral indisponível. Informe o cadastro que você já possui.') from last_error
    return records


def lookup(value, *, client_factory=httpx.Client):
    return lookup_records(value, client_factory=client_factory, limit=1)[0]
