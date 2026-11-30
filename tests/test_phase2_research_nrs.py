"""Phase 2A tests: generalized company lookup, site render security/discovery,
official MTE NR collector (safe gov.br redirects, no 12-NR/1-PDF cap, sha256 cache),
and two-stage deterministic NR discovery + document gap audit.
"""
from __future__ import annotations
import io
import httpx
import pytest
from pypdf import PdfWriter


def _make_pdf_bytes(text: str = 'Texto oficial de norma regulamentadora teste.') -> bytes:
    """Create a real valid single-page PDF in memory with extractable text."""
    # Minimal valid PDF with Helvetica font and extractable text stream.
    stream = f'BT /F1 12 Tf 72 720 Td ({text}) Tj ET'.encode('latin-1')
    objects = [
        b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
        b'2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
        b'3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n',
        b'4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
        b'5 0 obj\n<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream\nendobj\n',
    ]
    buf = io.BytesIO()
    buf.write(b'%PDF-1.4\n')
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode())
    for off in offsets[1:]:
        buf.write(f'{off:010d} 00000 n \n'.encode())
    buf.write(f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. company_lookup.py
# ---------------------------------------------------------------------------

def test_company_lookup_structured_fields_and_fallback():
    from sgi.company_lookup import lookup, normalize_cnpj, valid_cnpj

    cnpj = '11222333000181'
    assert valid_cnpj('11.222.333/0001-81')
    assert normalize_cnpj('11.222.333/0001-81') == cnpj

    # Simulate BrasilAPI returning structured fields + website + private qsa (must not leak)
    def handler_brasil(req: httpx.Request) -> httpx.Response:
        if 'brasilapi.com.br' in str(req.url):
            return httpx.Response(200, json={
                'cnpj': cnpj,
                'razao_social': 'INDUSTRIA EXEMPLO LTDA',
                'nome_fantasia': 'EXEMPLO IND',
                'cnae_fiscal': 2823200,
                'cnae_fiscal_descricao': 'Fabricação de máquinas e aparelhos de refrigeração e ventilação',
                'cnaes_secundarios': [
                    {'codigo': 3314707, 'descricao': 'Manutenção e reparação de máquinas e aparelhos de refrigeração'},
                ],
                'municipio': 'SAO PAULO',
                'uf': 'SP',
                'descricao_situacao_cadastral': 'ATIVA',
                'porte': 'EMPRESA DE PEQUENO PORTE',
                'website': 'exemplo.ind.br',
                'qsa': [{'nome_socio': 'PRIVADO'}],
            })
        return httpx.Response(404)

    fac_brasil = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler_brasil), **kw)
    res = lookup(cnpj, client_factory=fac_brasil)
    assert res['cnpj'] == cnpj
    assert res['cnae'] == '2823200'
    assert res['cnae_principal'] == {
        'codigo': '2823200',
        'descricao': 'Fabricação de máquinas e aparelhos de refrigeração e ventilação',
    }
    assert res['cnaes_secundarios'] == [
        {'codigo': '3314707', 'descricao': 'Manutenção e reparação de máquinas e aparelhos de refrigeração'},
    ]
    assert res['uf'] == 'SP'
    assert res['sector'] == 'Fabricação de máquinas e aparelhos de refrigeração e ventilação'
    assert res['website'] == 'https://exemplo.ind.br/'
    assert 'qsa' not in res

    # Fallback to ReceitaWS when BrasilAPI and Publica CNPJ fail
    def handler_receitaws(req: httpx.Request) -> httpx.Response:
        if 'receitaws.com.br' in str(req.url):
            return httpx.Response(200, json={
                'status': 'OK',
                'cnpj': '11.222.333/0001-81',
                'nome': 'CLINICA SAUDE EXEMPLO LTDA',
                'fantasia': 'SAUDE EXEMPLO',
                'atividade_principal': [{'code': '86.10-1-01', 'text': 'Atividades de atendimento hospitalar'}],
                'atividades_secundarias': [{'code': '86.40-2-02', 'text': 'Laboratórios clínicos'}],
                'municipio': 'CURITIBA',
                'uf': 'PR',
                'situacao': 'ATIVA',
                'porte': 'DEMAIS',
            })
        return httpx.Response(503)

    fac_rws = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler_receitaws), **kw)
    res2 = lookup(cnpj, client_factory=fac_rws)
    assert res2['cnae_principal'] == {'codigo': '8610101', 'descricao': 'Atividades de atendimento hospitalar'}
    assert res2['cnaes_secundarios'] == [{'codigo': '8640202', 'descricao': 'Laboratórios clínicos'}]
    assert res2['uf'] == 'PR'
    assert res2['website'] == ''


# ---------------------------------------------------------------------------
# 2. site_render.py
# ---------------------------------------------------------------------------

def test_site_render_generalized_security_and_dynamic_discovery():
    import sgi.site_render as sr

    # Hardcoded company allowlist must not exist anymore
    assert not hasattr(sr, 'APPROVED')

    # Private network / non-https rejected by render_site via public_url
    with pytest.raises(ValueError):
        sr.render_site('https://127.0.0.1/')
    with pytest.raises(ValueError):
        sr.render_site('http://example.com/')

    # Request security policy
    assert sr.is_allowed_request_url('https://empresa.com.br/produtos', 'empresa.com.br', 'GET', 'document')
    assert sr.is_allowed_request_url('https://www.empresa.com.br/sobre', 'empresa.com.br', 'GET', 'document')
    assert not sr.is_allowed_request_url('https://empresa.com.br/contato', 'empresa.com.br', 'POST', 'xhr')
    assert not sr.is_allowed_request_url('https://outrodominio.com.br/sobre', 'empresa.com.br', 'GET', 'document')
    assert not sr.is_allowed_request_url('https://empresa.com.br/catalogo.pdf', 'empresa.com.br', 'GET', 'document')
    assert not sr.is_allowed_request_url('https://empresa.com.br/arquivo.zip', 'empresa.com.br', 'GET', 'document')
    assert not sr.is_allowed_request_url('https://empresa.com.br/foto.png', 'empresa.com.br', 'GET', 'image')

    # Dynamic relevant link discovery up to MAX_PAGES (10), skipping binaries/login/external
    raw_links = [
        {'href': '/sobre', 'text': 'Sobre a empresa'},
        {'href': '/produtos', 'text': 'Nossos produtos'},
        {'href': '/servicos', 'text': 'Serviços industriais'},
        {'href': '/qualidade', 'text': 'Política de Qualidade ISO 9001'},
        {'href': '/seguranca', 'text': 'Segurança e SST'},
        {'href': '/solucoes', 'text': 'Soluções técnicas'},
        {'href': '/certificacoes', 'text': 'Certificações'},
        {'href': '/meio-ambiente', 'text': 'Meio Ambiente e ESG'},
        {'href': '/historia', 'text': 'Nossa História'},
        {'href': '/processos', 'text': 'Processos de Fabricação'},
        {'href': '/catalogo.pdf', 'text': 'Baixar catálogo'},
        {'href': '/login', 'text': 'Entrar'},
        {'href': 'https://externo.com/sobre', 'text': 'Externo'},
    ]
    discovered = sr.extract_relevant_links(
        raw_links,
        'https://empresa.com.br/',
        'empresa.com.br',
        {'https://empresa.com.br/'},
        limit=sr.MAX_PAGES - 1,
    )
    assert len(discovered) == 9
    assert all(u.startswith('https://empresa.com.br/') for u in discovered)
    assert not any(u.endswith('.pdf') or '/login' in u for u in discovered)


# ---------------------------------------------------------------------------
# 3. official_nr.py
# ---------------------------------------------------------------------------

def test_official_nr_safe_redirects_unlimited_nrs_pdfs_and_sha256_cache(tmp_path):
    from sgi.norms import OFFICIAL
    from sgi.official_nr import investigate, _fetch_gov_br

    nr_numbers = [n for n in range(1, 39) if n not in (2, 27)]  # 36 NRs
    catalog_links = ''.join(
        f'<a href="/trabalho-e-emprego/pt-br/nrs/nr-{n:02d}">NR-{n:02d} - Norma {n:02d}</a>\n'
        for n in nr_numbers
    )
    catalog_html = f'<html><body>{catalog_links}</body></html>'.encode('utf-8')
    pdf1 = _make_pdf_bytes('Texto vigente da NR parte 1.')
    pdf2 = _make_pdf_bytes('Anexo I vigente da NR parte 2.')

    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        calls.append(url)
        if url == OFFICIAL:
            # Simulate a 301 redirect within gov.br!
            return httpx.Response(301, headers={'location': OFFICIAL + '/index'})
        if url == OFFICIAL + '/index':
            return httpx.Response(200, content=catalog_html, headers={'content-type': 'text/html; charset=utf-8'})
        if '/trabalho-e-emprego/pt-br/nrs/nr-' in url and not url.endswith('.pdf'):
            code_num = url.rsplit('nr-', 1)[1]
            page_html = (
                f'<html><body><h1>NR-{code_num}</h1><p>Conteudo oficial da norma {code_num}.</p>'
                f'<a href="/trabalho-e-emprego/pt-br/nrs/nr-{code_num}-texto.pdf">NR-{int(code_num)} - Texto vigente</a>'
                f'<a href="/trabalho-e-emprego/pt-br/nrs/nr-{code_num}-anexo.pdf">Anexo I - Texto atualizado</a>'
                f'</body></html>'
            ).encode('utf-8')
            return httpx.Response(200, content=page_html, headers={'content-type': 'text/html; charset=utf-8'})
        if url.endswith('-texto.pdf'):
            return httpx.Response(200, content=pdf1, headers={'content-type': 'application/pdf'})
        if url.endswith('-anexo.pdf'):
            return httpx.Response(200, content=pdf2, headers={'content-type': 'application/pdf'})
        if url == 'https://www.gov.br/trabalho-e-emprego/redirect-externo':
            return httpx.Response(302, headers={'location': 'https://evil.example.com/phishing'})
        return httpx.Response(404)

    fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw)

    # 1) External redirect out of gov.br must be strictly blocked
    with pytest.raises(ValueError, match='fora de gov.br'):
        _fetch_gov_br(
            'https://www.gov.br/trabalho-e-emprego/redirect-externo',
            max_bytes=100_000,
            client_factory=fac,
            cache_dir=tmp_path,
        )

    # 2) Request 15 NRs (> old 12 limit) and confirm 2 PDFs per NR (> old 1 PDF limit)
    requested = [f'NR-{n:02d}' for n in nr_numbers[:15]]
    res1 = investigate(requested, cache_dir=tmp_path, client_factory=fac)
    assert len(res1['issues']) == 0
    captured_nrs = {c['nr_code'] for c in res1['captures']}
    assert len(captured_nrs) == 15
    # Each NR has 1 HTML page + 2 PDFs = 3 captures -> 45 total
    assert len(res1['captures']) == 45
    assert all(not c['from_cache'] for c in res1['captures'])

    # Verify sha256 blobs exist on disk
    blobs = list((tmp_path / 'blobs').glob('*.bin'))
    assert len(blobs) >= 3

    # 3) Second run must hit sha256 disk cache with ZERO additional HTTP requests
    calls_before = len(calls)
    res2 = investigate(requested, cache_dir=tmp_path, client_factory=fac)
    assert len(calls) == calls_before
    assert len(res2['captures']) == 45
    assert all(c['from_cache'] for c in res2['captures'])


# ---------------------------------------------------------------------------
# 4. nr_investigation.py + norms.py (Stage 1 discovery + Document gap audit)
# ---------------------------------------------------------------------------

def test_discover_candidate_nrs_cnae_headcount_and_passages():
    from sgi.norms import cnae_risk_grade, evaluate_cipa_rule, evaluate_sesmt_rule
    from sgi.nr_investigation import discover_candidate_nrs

    # Risk grade & headcount rules (NR-04 / NR-05)
    assert cnae_risk_grade('2451-2/00') == 4  # Metalurgia / fundição
    assert cnae_risk_grade('2823200') == 3    # Fabricação de máquinas/ventilação
    assert cnae_risk_grade('6201501') == 1    # TI / software
    assert evaluate_sesmt_rule(3, 120)['required'] is True
    assert evaluate_sesmt_rule(3, 40)['required'] is False
    assert evaluate_cipa_rule(3, 25)['required'] is True
    assert evaluate_cipa_rule(2, 30)['representative_required'] is True
    assert evaluate_cipa_rule(3, 1, porte='MEI')['required'] is False

    # Industrial metallurgy company with 120 employees (no consultant NR list!)
    profile = {
        'name': 'Metalurgica Horizonte Ltda',
        'cnae_principal': {'codigo': '2451200', 'descricao': 'Fundição de ferro e aço'},
        'cnaes_secundarios': [{'codigo': '3314710', 'descricao': 'Manutenção de máquinas industriais'}],
        'sector': 'Metalurgia e fundição',
        'description': 'Operação de forno industrial, prensas e manutenção em altura.',
        'headcount': 120,
        'uf': 'MG',
    }
    passages = [
        'Relatório de inspeção de compressor de ar e vaso de pressão na oficina.',
        'Atividade periódica de entrada em espaço confinado para limpeza de tanque.',
    ]
    rows = discover_candidate_nrs(profile, passages_text=passages, facts={})
    assert len(rows) == 36
    by_code = {r['code']: r for r in rows}

    assert by_code['NR-01']['candidate'] and by_code['NR-01']['priority'] == 'alta'
    assert by_code['NR-04']['candidate'] and by_code['NR-04']['priority'] == 'alta'
    assert 'Anexo II da NR-04' in by_code['NR-04']['headcount_rule']
    assert by_code['NR-05']['candidate'] and by_code['NR-05']['priority'] == 'alta'
    assert by_code['NR-12']['candidate'] and by_code['NR-12']['priority'] == 'alta'
    assert by_code['NR-14']['candidate']  # Fornos / metalurgia
    assert by_code['NR-13']['candidate']  # Vaso de pressão / compressor no texto
    assert by_code['NR-33']['candidate']  # Espaço confinado no texto
    assert not by_code['NR-32']['candidate']  # Saúde não aplicável
    assert not by_code['NR-37']['candidate']  # Plataforma offshore não aplicável


def test_audit_nr_document_gaps_finds_evidenced_and_missing():
    from sgi.nr_investigation import audit_nr_document_gaps, discover_candidate_nrs

    profile = {
        'cnae_principal': {'codigo': '2823200', 'descricao': 'Fabricação de máquinas e ventiladores industriais'},
        'headcount': 45,
        'sector': 'Indústria de equipamentos',
        'description': 'Fabricação de exaustores e painéis elétricos.',
    }
    nr_rows = discover_candidate_nrs(profile, passages_text=['Operação de máquina de corte e quadro elétrico.'])

    docs = [
        ('PGR_2026.pdf', 'Programa de Gerenciamento de Riscos com Inventário de Riscos e Plano de Ação de SST.'),
        ('PCMSO_2026.pdf', 'Programa de Controle Médico de Saúde Ocupacional e controle de ASO periódico.'),
        ('Fichas_EPI.pdf', 'Ficha de entrega de EPI com Certificado de Aprovação (CA) vigente.'),
        ('AVCB_Bombeiros.pdf', 'AVCB válido, inspeção de extintores, plano de emergência e brigada de incêndio.'),
    ]

    audit = audit_nr_document_gaps(nr_rows, docs)
    by_code = {r['code']: r for r in audit['rows']}

    # NR-06 and NR-23 fully covered by the repository
    assert by_code['NR-06']['status'] == 'coberto'
    assert by_code['NR-06']['coverage_ratio'] == 1.0
    assert by_code['NR-23']['status'] == 'coberto'

    # NR-01 partially covered (PGR, Inventário, Plano de Ação found; Ordens de Serviço missing)
    assert by_code['NR-01']['status'] == 'parcial'
    assert len(by_code['NR-01']['found_documents']) >= 3
    assert len(by_code['NR-01']['missing_documents']) >= 1

    # NR-12 and NR-10 pending (no machine inventory / risk analysis / PIE in repository)
    assert by_code['NR-12']['status'] == 'pendente'
    assert len(by_code['NR-12']['missing_documents']) == 3
    assert by_code['NR-10']['status'] == 'pendente'

    # Actionable gaps populated with concrete actions
    assert audit['summary']['total_missing_documents'] == len(audit['actionable_gaps'])
    assert any(g['nr_code'] == 'NR-12' for g in audit['actionable_gaps'])
    assert audit['review_required'] is True
