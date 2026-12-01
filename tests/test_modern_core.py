from __future__ import annotations

from io import BytesIO
import json
from types import SimpleNamespace

from docx import Document as Docx
import httpx
from openpyxl import Workbook
from PIL import Image
import pytest
from reportlab.pdfgen import canvas

from sgi import autonomy, consultation, indexing
from sgi.documents import extract_content
from sgi.nr_investigation import audit_nr_document_gaps, discover_candidate_nrs, guidance
from sgi.norms import OFFICIAL
from sgi.official_nr import detail, investigate
from sgi.quality_gate import check_reference_versions, check_unversioned_references, review_generated


def _make_docx_with_table() -> bytes:
    doc = Docx()
    doc.add_paragraph('Relatório técnico de indicadores operacionais.')
    tbl = doc.add_table(rows=3, cols=3)
    headers = ['Indicador', 'Meta', 'Realizado']
    rows = [
        ['Taxa de Inspeção', '95%', '98%'],
        ['Treinamentos SST', '100%', '92%'],
    ]
    for col_idx, h in enumerate(headers):
        tbl.cell(0, col_idx).text = h
    for r_idx, r in enumerate(rows, 1):
        for col_idx, val in enumerate(r):
            tbl.cell(r_idx, col_idx).text = val
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_xlsx_with_trailing_empty_cols() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Matriz'
    ws.append(['Processo', 'Responsável', 'Status', None, None])
    ws.append(['Calibração', 'Qualidade', 'Conforme', None, None])
    ws.append(['Bloqueio LOTO', 'Manutenção', 'Pendente', None, None])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_pdf_with_table() -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(50, 760, 'Resumo de auditoria')
    c.drawString(50, 710, 'Codigo')
    c.drawString(200, 710, 'Equipamento')
    c.drawString(420, 710, 'Situacao')
    c.drawString(50, 690, 'EQ-01')
    c.drawString(200, 690, 'Prensa Hidraulica')
    c.drawString(420, 690, 'Conforme')
    c.drawString(50, 670, 'EQ-02')
    c.drawString(200, 670, 'Compressor')
    c.drawString(420, 670, 'Pendente')
    c.save()
    return buf.getvalue()


def _make_blank_pdf() -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(50, 760, '')
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_png_bytes() -> bytes:
    img = Image.new('RGB', (320, 180), color='white')
    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


# ---------------------------------------------------------------------------
# (a) AI Coordinator Planning without connective locks + Anthropic provider support
# ---------------------------------------------------------------------------

def test_ai_coordinator_runs_on_free_prompt_without_connectives(monkeypatch):
    monkeypatch.setenv(
        'SGI_PROVIDERS_JSON',
        json.dumps([
            {
                'name': 'ollama-local',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'qwen3.5:4b',
                'key_env': 'LOCAL',
                'local': True,
                'api_style': 'ollama',
            },
            {
                'name': 'claude',
                'base_url': 'https://api.anthropic.com',
                'model': 'claude-sonnet-4-5',
                'key_env': 'ANTHROPIC_API_KEY',
                'local': False,
                'api_style': 'anthropic',
            },
        ]),
    )
    assert len(consultation.configured_providers()) == 2

    seen_schemas = []
    seen_prompts = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': 'qwen3.5:4b'}]})
        payload = json.loads(req.content)
        seen_schemas.append(payload.get('format'))
        seen_prompts.append(payload['messages'][-1]['content'])
        return httpx.Response(
            200,
            json={
                'done_reason': 'stop',
                'message': {
                    'content': json.dumps(
                        {
                            'objectives': ['seguranca', 'treinamento'],
                            'form': True,
                            'procedure': False,
                            'tools': ['nrs', 'formulario', 'curso', 'sintese_executiva'],
                            'course_hours': 8.0,
                            'nc_5w2h': False,
                            'synthesis': True,
                            'rationale': 'Capacitação prática de 8h com checklist de verificação em SST.',
                        }
                    )
                },
            },
        )

    fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw)
    # Single natural-language sentence with NO comma, semicolon, "e" or "ou".
    free_prompt = 'Capacitar operadores durante oito horas sobre riscos em prensas com ficha prática.'
    plan_res = consultation.plan_with_ai(
        'qualidade',
        free_prompt,
        docs=[SimpleNamespace(filename='manual.pdf')],
        criteria=[],
        client_factory=fac,
    )
    assert plan_res is not None
    assert plan_res['course_hours'] == 8.0
    assert 'curso' in plan_res['tools']
    assert 'formulario' in plan_res['tools']
    assert len(seen_prompts) == 1

    # autonomy.plan integrates AI planner cleanly and falls back deterministically when ai=False.
    steps_ai, missing_ai = autonomy.plan(
        'qualidade',
        free_prompt,
        [SimpleNamespace(filename='manual.pdf')],
        [],
        True,
        {},
        False,
        False,
        False,
        '',
        True,
        planner_fn=lambda obj, p, d, c: plan_res,
    )
    assert not missing_ai
    assert {'nrs', 'formulario', 'curso', 'sintese_executiva'} <= set(steps_ai)

    steps_det, _ = autonomy.plan(
        'qualidade',
        'Preparar diagnostico e auditoria interna.',
        [SimpleNamespace(filename='manual.pdf')],
        [],
        False,
        {},
        False,
        False,
        False,
        '',
        True,
    )
    assert steps_det == ['diagnostico', 'auditoria']


# ---------------------------------------------------------------------------
# (b) Tabular Markdown formatting for .docx, .xlsx, .csv and .pdf
# ---------------------------------------------------------------------------

def test_markdown_table_extraction_for_docx_xlsx_csv_and_pdf():
    docx_raw = _make_docx_with_table()
    docx_text, docx_status = extract_content('relatorio.docx', docx_raw)
    assert docx_status == 'extraído'
    assert '| Indicador | Meta | Realizado |' in docx_text
    assert '| --- | --- | --- |' in docx_text
    assert '| Taxa de Inspeção | 95% | 98% |' in docx_text

    docx_passages, _ = indexing.extended_index('relatorio.docx', docx_raw)
    docx_joined = '\n'.join(p['body'] for p in docx_passages)
    assert '| Indicador | Meta | Realizado |' in docx_joined
    assert '| --- | --- | --- |' in docx_joined

    xlsx_raw = _make_xlsx_with_trailing_empty_cols()
    xlsx_text, xlsx_status = extract_content('matriz.xlsx', xlsx_raw)
    assert xlsx_status == 'extraído'
    assert '| Processo | Responsável | Status |' in xlsx_text
    assert '| --- | --- | --- |' in xlsx_text
    assert '| Calibração | Qualidade | Conforme |' in xlsx_text
    assert '|  |  |' not in xlsx_text

    xlsx_passages, _ = indexing.extended_index('matriz.xlsx', xlsx_raw)
    assert '| Processo | Responsável | Status |' in xlsx_passages[0]['body']
    assert '| --- | --- | --- |' in xlsx_passages[0]['body']

    csv_raw = 'Mes;Conformidade;Desvios\n2026-01;98%;1\n2026-02;99%;0\n'.encode('utf-8')
    csv_text, _ = extract_content('dados.csv', csv_raw)
    assert '| Mes | Conformidade | Desvios |' in csv_text
    assert '| --- | --- | --- |' in csv_text
    csv_passages, _ = indexing.extended_index('dados.csv', csv_raw)
    assert '| 2026-01 | 98% | 1 |' in csv_passages[0]['body']

    pdf_raw = _make_pdf_with_table()
    pdf_text, pdf_status = extract_content('auditoria.pdf', pdf_raw)
    assert pdf_status == 'extraído'
    assert '| Codigo | Equipamento | Situacao |' in pdf_text
    assert '| --- | --- | --- |' in pdf_text
    assert '| EQ-01 | Prensa Hidraulica | Conforme |' in pdf_text


# ---------------------------------------------------------------------------
# (c) Local Ollama multimodal vision fallback + strict cloud blocking
# ---------------------------------------------------------------------------

def test_local_vision_fallback_and_cloud_blocking(tmp_path, monkeypatch):
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.setattr(indexing, 'ocr_available', lambda: False)

    # 1) Cloud-only provider with 'vision' MUST be blocked (zero external HTTP calls).
    cloud_dir = tmp_path / 'cloud_only'
    cloud_dir.mkdir()
    (cloud_dir / 'providers.json').write_text(
        json.dumps([
            {
                'name': 'openai',
                'base_url': 'https://api.openai.com/v1',
                'model': 'gpt-4o',
                'key_env': 'OPENAI_API_KEY',
                'local': False,
                'api_style': 'openai-responses',
                'capabilities': ['completion', 'vision'],
            },
            {
                'name': 'ollama-remote-tag',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'qwen3-vl:cloud',
                'key_env': 'LOCAL',
                'local': True,
                'api_style': 'ollama',
                'capabilities': ['completion', 'vision'],
            },
        ]),
        encoding='utf-8',
    )

    external_calls = []

    def fail_if_called(req: httpx.Request) -> httpx.Response:
        external_calls.append(str(req.url))
        raise AssertionError(f'Chamada indevida para {req.url}')

    cloud_fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(fail_if_called), **kw)
    assert indexing.resolve_local_vision_model(data_dir=cloud_dir, client_factory=cloud_fac) is None
    assert external_calls == []

    # 2) Local Ollama vision model recovers image & scanned PDF page when Tesseract is absent.
    local_dir = tmp_path / 'local_vision'
    local_dir.mkdir()
    (local_dir / 'providers.json').write_text(
        json.dumps([
            {
                'name': 'ollama-vision',
                'base_url': 'http://127.0.0.1:11434/v1',
                'model': 'qwen3.5:4b',
                'key_env': 'SGI_LOCAL_API_KEY',
                'local': True,
                'api_style': 'ollama',
                'capabilities': ['completion', 'vision', 'tools'],
            }
        ]),
        encoding='utf-8',
    )

    vision_requests = []

    def ollama_vision_handler(req: httpx.Request) -> httpx.Response:
        assert req.url.host == '127.0.0.1'
        assert req.url.path == '/api/chat'
        body = json.loads(req.content)
        vision_requests.append(body)
        assert body['model'] == 'qwen3.5:4b'
        assert body['messages'][0]['images']
        return httpx.Response(
            200,
            json={'message': {'content': 'Placa NR-12: Prensa Hidráulica TAG PR-04 com intertravamento.'}},
        )

    local_fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(ollama_vision_handler), **kw)
    passages, report = indexing.extended_index(
        'placa.png',
        _make_png_bytes(),
        use_ocr=True,
        data_dir=local_dir,
        client_factory=local_fac,
    )
    assert len(vision_requests) == 1
    assert report['vision_pages'] == 1
    assert report['status'] == 'indexado'
    assert passages[0]['location'] == 'imagem (visão local, conferir)'
    assert 'PR-04' in passages[0]['body']

    # Also verify scanned PDF page triggers vision fallback when text < 40 chars.
    if indexing.pdf_renderer_available():
        pdf_passages, pdf_report = indexing.extended_index(
            'scan.pdf',
            _make_blank_pdf(),
            use_ocr=True,
            data_dir=local_dir,
            client_factory=local_fac,
        )
        assert pdf_report['vision_pages'] == 1
        assert pdf_passages[0]['location'] == 'página 1 (visão local, conferir)'
        assert 'PR-04' in pdf_passages[0]['body']

    # 3) Silent fallback when Ollama is offline (ConnectError).
    def offline_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError('Ollama offline', request=req)

    offline_fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(offline_handler), **kw)
    off_passages, off_report = indexing.extended_index(
        'placa.png',
        _make_png_bytes(),
        use_ocr=True,
        data_dir=local_dir,
        client_factory=offline_fac,
    )
    assert off_passages == []
    assert off_report['vision_pages'] == 0
    assert off_report['status'] == 'parcial'


# ---------------------------------------------------------------------------
# (d) Dynamic MTE portaria/date extraction + NR revision + Quality Gate
# ---------------------------------------------------------------------------

def test_official_nr_dynamic_portaria_and_quality_gate(tmp_path):
    nr_numbers = [n for n in range(1, 39) if n not in (2, 27)]
    catalog_links = ''.join(
        f'<a href="/trabalho-e-emprego/pt-br/nrs/nr-{n:02d}">NR-{n:02d} - Norma {n:02d}</a>\n'
        for n in nr_numbers
    )
    catalog_html = f'<html><body>{catalog_links}</body></html>'.encode('utf-8')

    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == OFFICIAL:
            return httpx.Response(200, content=catalog_html, headers={'content-type': 'text/html; charset=utf-8'})
        if '/nr-01' in url:
            html = (
                '<html><head>'
                '<meta name="DC.date.modified" content="2025-05-14T16:30:00-03:00">'
                '</head><body>'
                '<h1>NR-01 - Disposições Gerais e Gerenciamento de Riscos Ocupacionais</h1>'
                '<p>Publicado em 12/03/2020 10h00. Atualizado em 14/05/2025 16h30.</p>'
                '<p>Redação dada pela Portaria SEPRT nº 6.730, de 09 de março de 2020, '
                'alterada pela Portaria MTE nº 1.419, de 27 de agosto de 2024 e '
                'pela Portaria MTE nº 344, de 18 de março de 2025.</p>'
                '<a href="/trabalho-e-emprego/pt-br/nrs/nr-01-vigente.pdf">NR-01 - Texto vigente (Portaria MTE nº 344/2025)</a>'
                '</body></html>'
            ).encode('utf-8')
            return httpx.Response(200, content=html, headers={'content-type': 'text/html; charset=utf-8'})
        return httpx.Response(404)

    fac = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw)
    res = investigate(['NR-01'], max_pdfs_per_nr=0, cache_dir=tmp_path, client_factory=fac)
    assert len(res['captures']) == 1
    cap = res['captures'][0]
    assert cap['updated_at'] == '2025-05-14'
    assert '344' in cap['latest_portaria'] and '2025' in cap['latest_portaria']
    assert '2025-05-14' in cap['official_version']

    # nr_investigation integrates dynamic MTE metadata into rule_revision instead of relying on static string only.
    rows = discover_candidate_nrs(
        {'name': 'Indústria Teste', 'cnae_principal': '2823200', 'headcount': 30},
        official_metadata=res,
    )
    nr01 = next(r for r in rows if r['code'] == 'NR-01')
    assert '2025-05-14' in nr01['rule_revision']
    assert '344' in nr01['rule_revision']
    assert nr01['updated_at'] == '2025-05-14'
    assert guidance('NR-01', official_meta=cap)['review_revision'] == nr01['rule_revision']

    gaps = audit_nr_document_gaps([nr01], [])
    assert '2025-05-14' in gaps['review_revision']

    # Quality Gate accepts modern backed norms & 2024-2026 MTE portarias (including extended vs slash formats).
    sources = [
        cap,
        {
            'id': 1,
            'title': 'Critérios Modernos',
            'text': (
                'Requisitos aplicáveis: ISO/IEC 42001:2023, ABNT NBR ISO 45001:2018, '
                'ABNT NBR 14725:2023 e Portaria MTE nº 1.419, de 27 de agosto de 2024.'
            ),
        },
    ]
    supported = {
        'findings': [
            {
                'title': 'Atualização de inventário de riscos psicossociais e químicos',
                'description': (
                    'Adequar PGR conforme Portaria MTE nº 1.419/2024, Portaria MTE nº 344/2025, '
                    'ISO 45001:2018, ISO/IEC 42001:2023 e ABNT NBR 14725:2023.'
                ),
                'source_ids': [1],
            }
        ]
    }
    assert check_reference_versions(supported, sources) == []
    assert check_unversioned_references(supported, sources) == []
    assert review_generated(supported, sources) == []

    # Invented modern/future citations without source backing must still be blocked.
    invented = {'text': 'Conforme Portaria MTE nº 9.876/2026, ISO 99999:2025 e NR-18:2026.'}
    blocked_versions = check_reference_versions(invented, sources)
    assert len(blocked_versions) == 3
    warnings = review_generated(invented, sources)
    assert any('9.876/2026' in w for w in warnings)
