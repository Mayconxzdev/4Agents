"""Homologação real ponta a ponta do Portal SGI v1.0 (zero mocks).

Executa sobre bases SQLite temporárias isoladas para Vesper (https://vesper.ind.br)
e Vent Rio (https://www.ventrio.ind.br), utilizando:
- Ollama local real (http://127.0.0.1:11434)
- Portal MTE real (gov.br)
- Pesquisa de sites empresariais reais
- Planilhas .xlsx e documentos .docx reais
- Exportação ZIP + export_job_to_folder + abertura estrutural real de todos os DOCX/XLSX/PPTX/PDF.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx
from docx import Document as DocxDocument
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pypdf import PdfReader

from sgi.consultation import build_job_context
from sgi.models import ConsultationJob
from sgi.native_service import Service

COURSE_REQUIRED_FILES = [
    'plano-de-aula.docx',
    'apostila.docx',
    'apostila.pdf',
    'slides.pptx',
    'caderno-exercicios.docx',
    'avaliacao.docx',
    'gabarito.docx',
    'divulgacao.pdf',
]

MULTIAGENT_REQUIRED_XLSX = [
    'matriz-nrs.xlsx',
    'checklist-auditoria.xlsx',
    'plano-5w2h.xlsx',
    'painel-bi.xlsx',
]

COMPANIES = [
    {
        'slug': 'vesper',
        'name': 'Vesper Indústria e Comércio Ltda',
        'website': 'https://vesper.ind.br',
        'sector': 'Fabricação de máquinas e equipamentos industriais',
        'cnae_principal': {'codigo': '2829199', 'descricao': 'Fabricação de outras máquinas e equipamentos de uso geral'},
        'cnaes_secundarios': [
            {'codigo': '3314710', 'descricao': 'Manutenção e reparação de máquinas e equipamentos para uso geral'},
            {'codigo': '2539001', 'descricao': 'Serviços de usinagem, tornearia e solda'},
        ],
        'uf': 'SP',
        'headcount': 85,
        'description': (
            'Indústria de máquinas, automação e equipamentos industriais com operações de usinagem, '
            'montagem mecânica, painéis elétricos, testes em bancada e manutenção técnica.'
        ),
        'facts': {
            'maquinas': 'sim',
            'eletricidade': 'sim',
            'altura': 'sim',
            'ergonomia': 'sim',
            'ruido': 'sim',
        },
    },
    {
        'slug': 'vent-rio',
        'name': 'Vent Rio Ventilação Industrial Ltda',
        'website': 'https://www.ventrio.ind.br',
        'sector': 'Fabricação de sistemas de ventilação e exaustão industrial',
        'cnae_principal': {'codigo': '2823200', 'descricao': 'Fabricação de máquinas e aparelhos de refrigeração e ventilação para uso industrial e comercial'},
        'cnaes_secundarios': [
            {'codigo': '2511000', 'descricao': 'Fabricação de estruturas metálicas'},
            {'codigo': '3321000', 'descricao': 'Instalação de máquinas e equipamentos industriais'},
        ],
        'uf': 'RJ',
        'headcount': 60,
        'description': (
            'Indústria de ventiladores, exaustores, dutos e sistemas de climatização e ventilação industrial, '
            'com caldeiraria leve, corte e dobra, pintura, balanceamento e instalação em campo.'
        ),
        'facts': {
            'maquinas': 'sim',
            'altura': 'sim',
            'eletricidade': 'sim',
            'ergonomia': 'sim',
            'ruido': 'sim',
        },
    },
]


def _create_real_spreadsheet(target: Path, company_name: str) -> Path:
    """Cria uma planilha .xlsx real de indicadores operacionais, qualidade e SST."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Indicadores_Mensais'
    ws.append(['Periodo', 'Producao_Unidades', 'Nao_Conformidades', 'Inspecoes_SST', 'Conformidade_Pct'])
    rows = [
        ['2026-01', 120, 4, 18, 96.7],
        ['2026-02', 135, 3, 20, 97.8],
        ['2026-03', 142, 5, 22, 96.5],
        ['2026-04', 150, 2, 24, 98.7],
        ['2026-05', 158, 3, 25, 98.1],
        ['2026-06', 164, 1, 26, 99.4],
    ]
    for r in rows:
        ws.append(r)

    ws2 = wb.create_sheet('Manutencao_Maquinas')
    ws2.append(['Periodo', 'Horas_Parada', 'Ordens_Preventivas', 'Ordens_Corretivas'])
    for r in [
        ['2026-01', 14.5, 12, 3],
        ['2026-02', 11.0, 14, 2],
        ['2026-03', 16.0, 13, 4],
        ['2026-04', 8.5, 15, 1],
        ['2026-05', 9.0, 16, 2],
        ['2026-06', 6.5, 18, 1],
    ]:
        ws2.append(r)

    wb.save(target)
    return target


def _create_real_context_docx(target: Path, cfg: dict) -> Path:
    """Cria documento .docx real de contexto operacional e registros internos."""
    doc = DocxDocument()
    doc.add_heading(f'Manual Operacional e Registros Internos — {cfg["name"]}', 0)
    doc.add_paragraph(
        f'Escopo operacional declarado para homologação técnica: {cfg["description"]}'
    )
    doc.add_heading('1. Controle Documental e Rastreabilidade (Qualidade)', 1)
    doc.add_paragraph(
        'Os procedimentos operacionais padrão (POP) e registros de inspeção devem conter código, revisão, '
        'data de emissão, responsável técnico e aprovação formal. Não conformidades identificadas em produção '
        'ou recebimento exigem abertura de registro, análise de causa raiz e plano de ação 5W2H com verificação de eficácia.'
    )
    doc.add_heading('2. Segurança em Máquinas, Eletricidade e Trabalho em Altura (SST)', 1)
    doc.add_paragraph(
        'Antes de operar máquinas e equipamentos industriais, o operador deve verificar proteções fixas e móveis, '
        'botão de parada de emergência, bloqueio e etiquetagem (LOTO) em intervenções de manutenção e uso dos EPIs '
        'aplicáveis. Serviços em painéis elétricos e atividades acima de 2 metros exigem capacitação específica, '
        'análise preliminar de risco (APR) e permissão de trabalho (PT).'
    )
    doc.add_heading('3. Indicadores e Auditoria Interna', 1)
    doc.add_paragraph(
        'A coordenação acompanha mensalmente o volume de produção, taxa de não conformidades, inspeções de SST '
        'e cumprimento de manutenção preventiva. Auditorias internas verificam evidências documentais e conformidade em chão de fábrica.'
    )
    doc.save(target)
    return target


def _validate_extracted_file(path: Path) -> dict:
    ext = path.suffix.lower()
    size = path.stat().st_size
    info = {'file': path.name, 'ext': ext, 'size_bytes': size, 'ok': False, 'detail': ''}
    if size <= 0:
        info['detail'] = 'Arquivo vazio (0 bytes)'
        return info
    try:
        if ext == '.docx':
            doc = DocxDocument(str(path))
            p_count = len([p for p in doc.paragraphs if p.text.strip()])
            t_count = len(doc.tables)
            info['ok'] = (p_count > 0 or t_count > 0)
            info['detail'] = f'paragrafos={p_count}, tabelas={t_count}'
        elif ext == '.xlsx':
            wb = load_workbook(str(path), data_only=False)
            sheets = wb.sheetnames
            non_empty = sum(
                1
                for name in sheets
                for row in wb[name].iter_rows(values_only=True)
                if any(v is not None and str(v).strip() != '' for v in row)
            )
            wb.close()
            info['ok'] = len(sheets) > 0 and non_empty > 0
            info['detail'] = f'abas={len(sheets)} ({", ".join(sheets[:4])}), linhas_nao_vazias={non_empty}'
        elif ext == '.pptx':
            prs = Presentation(str(path))
            slides = len(prs.slides)
            info['ok'] = slides > 0
            info['detail'] = f'slides={slides}'
        elif ext == '.pdf':
            reader = PdfReader(str(path))
            pages = len(reader.pages)
            chars = sum(len((p.extract_text() or '').strip()) for p in reader.pages)
            info['ok'] = pages > 0 and chars > 0
            info['detail'] = f'paginas={pages}, chars={chars}'
        else:
            info['ok'] = True
            info['detail'] = 'formato auxiliar'
    except Exception as exc:
        info['ok'] = False
        info['detail'] = f'{type(exc).__name__}: {exc}'
    return info


def _wait_job(service: Service, cid: int, jid: int, timeout_s: int, label: str) -> tuple[dict, list[dict], float]:
    t0 = time.monotonic()
    deadline = t0 + timeout_s
    progress_trace: list[dict] = []
    last_sig = None
    while time.monotonic() < deadline:
        job = next(j for j in service.jobs(cid) if j['id'] == jid)
        prog = job.get('progress') or {}
        sig = (job['status'], job['cursor'], prog.get('tool'), prog.get('stage'), prog.get('percent'))
        if sig != last_sig:
            elapsed = round(time.monotonic() - t0, 1)
            entry = {
                't_s': elapsed,
                'status': job['status'],
                'cursor': job['cursor'],
                'total_steps': len(job['steps']),
                'tool': prog.get('tool', ''),
                'stage': prog.get('stage', ''),
                'percent': prog.get('percent', 0),
                'provider': prog.get('provider', ''),
            }
            progress_trace.append(entry)
            print(
                f'[{label}] +{elapsed:5.1f}s status={job["status"]} '
                f'step={job["cursor"]}/{len(job["steps"])} tool={entry["tool"]} '
                f'stage={entry["stage"]} ({entry["percent"]}%)',
                flush=True,
            )
            last_sig = sig
        if job['status'] not in ('na fila', 'executando'):
            if job.get('error'):
                print(f'[{label}] ERRO_JOB: {job["error"]}', flush=True)
            return job, progress_trace, round(time.monotonic() - t0, 2)
        time.sleep(1.0)
    raise TimeoutError(f'Timeout ({timeout_s}s) aguardando job #{jid} ({label})')


def _check_ollama() -> dict:
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            r = client.get('http://127.0.0.1:11434/api/tags')
            r.raise_for_status()
            models = [m.get('name', '') for m in r.json().get('models', [])]
            return {'reachable': True, 'models': models}
    except Exception as exc:
        return {'reachable': False, 'error': f'{type(exc).__name__}: {exc}', 'models': []}


def run_company_homologation(cfg: dict, timeout_job: int, *, only_course: bool = False) -> dict:
    slug = cfg['slug']
    print(f'\n=== HOMOLOGAÇÃO REAL: {cfg["name"]} ({cfg["website"]}) ===', flush=True)
    report: dict = {
        'slug': slug,
        'name': cfg['name'],
        'website': cfg['website'],
        'started_at': datetime.now(timezone.utc).isoformat(),
        'steps': {},
        'errors': [],
    }

    with tempfile.TemporaryDirectory(prefix=f'sgi-homolog-{slug}-', ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        service = Service(root / 'data')
        try:
            detected_models = service.discover_ai()
            ai_summary = service.configured_ai_summary()
            report['ai_detected'] = detected_models
            report['ai_summary'] = {
                'local': ai_summary['local'],
                'cloud': ai_summary['cloud'],
                'has_local': ai_summary['has_local'],
                'has_cloud': ai_summary['has_cloud'],
            }
            print(f'[{slug}] IA local detectada: {detected_models}', flush=True)
            if not detected_models:
                raise RuntimeError('Nenhum modelo Ollama local disponível para homologação real.')

            # (a) Cadastro estruturado + importação de arquivos reais
            t_cad = time.monotonic()
            cid = service.add_company(
                name=cfg['name'],
                cnpj='',
                sector=cfg['sector'],
                description=cfg['description'],
                headcount=cfg['headcount'],
                website=cfg['website'],
                cnae_principal=cfg['cnae_principal'],
                cnaes_secundarios=cfg['cnaes_secundarios'],
                uf=cfg['uf'],
            )
            xlsx_path = _create_real_spreadsheet(root / f'{slug}_indicadores.xlsx', cfg['name'])
            docx_path = _create_real_context_docx(root / f'{slug}_manual_operacional.docx', cfg)
            doc_xlsx_id = service.import_file(cid, xlsx_path)
            doc_docx_id = service.import_file(cid, docx_path)
            company_rec = next(c for c in service.companies() if c['id'] == cid)
            report['steps']['cadastro'] = {
                'ok': True,
                'elapsed_s': round(time.monotonic() - t_cad, 2),
                'company_id': cid,
                'website': company_rec['website'],
                'cnae_principal': company_rec['cnae_principal'],
                'cnaes_secundarios_count': len(company_rec['cnaes_secundarios']),
                'uf': company_rec['uf'],
                'headcount': company_rec['headcount'],
                'imported_docs': [
                    {'id': doc_xlsx_id, 'file': xlsx_path.name},
                    {'id': doc_docx_id, 'file': docx_path.name},
                ],
            }
            print(f'[{slug}] Cadastro OK (id={cid}, docs=[{doc_xlsx_id}, {doc_docx_id}])', flush=True)

            # (b) Trabalho multiagente cooperativo
            if not only_course:
                multi_prompt = (
                    f'Realizar diagnóstico completo de qualidade, processos, auditoria interna e plano de ação 5W2H, '
                    f'triagem de segurança ocupacional e NRs aplicáveis, análise de indicadores na planilha e '
                    f'síntese executiva consolidada para a empresa {cfg["name"]}.'
                )
                multi_jid = service.create_job(
                    cid,
                    'qualidade',
                    multi_prompt,
                    [doc_docx_id, doc_xlsx_id],
                    ai=True,
                    research=True,
                    website=cfg['website'],
                    auto=True,
                    facts=cfg['facts'],
                )
                multi_job, multi_trace, multi_elapsed = _wait_job(service, cid, multi_jid, timeout_job, f'{slug}:multi')

                # Inspecionar JobContext real a partir do ConsultationJob persistido
                with service.factory() as db:
                    db_job = db.get(ConsultationJob, multi_jid)
                    ctx_sintese = build_job_context(db_job, 'sintese_executiva')
                    ctx_5w2h = build_job_context(db_job, 'nc_5w2h')
                    ctx_nrs = build_job_context(db_job, 'nrs')

                # Exportar ZIP e extrair via export_job_to_folder
                multi_zip = root / f'{slug}_multiagente.zip'
                service.export(cid, multi_jid, multi_zip)
                with zipfile.ZipFile(multi_zip, 'r') as zf:
                    multi_zip_crc_ok = zf.testzip() is None
                    multi_zip_names = zf.namelist()
                multi_extract = service.export_job_to_folder(cid, multi_jid, root / f'extract_{slug}_multi')
                multi_folder = Path(multi_extract['folder'])

                # Validação estrutural de todos os arquivos extraídos (DOCX/XLSX/PPTX/PDF)
                multi_file_checks = []
                for rel in multi_extract['editable_files']:
                    multi_file_checks.append(_validate_extracted_file(multi_folder / rel))

                found_xlsx_basenames = {Path(p).name for p in multi_extract['files']}
                missing_req_xlsx = [x for x in MULTIAGENT_REQUIRED_XLSX if x not in found_xlsx_basenames]

                # Resumo de resultados, quality_warnings, pesquisa de site e MTE
                results_summary = []
                site_captures = 0
                mte_captures = 0
                total_warnings = 0
                for r in multi_job['results']:
                    qw = list(r.get('quality_warnings') or [])
                    total_warnings += len(qw)
                    data = r.get('data') or {}
                    extra = {}
                    if r['tool'] == 'pesquisa_empresa':
                        caps = data.get('captures') or []
                        site_captures = len(caps)
                        extra['captures'] = site_captures
                        extra['urls'] = [c.get('url', '') for c in caps[:5]]
                    elif r['tool'] in ('normas_fontes', 'pesquisa'):
                        caps = data.get('captures') or []
                        mte_captures = len(caps)
                        extra['captures'] = mte_captures
                        extra['urls'] = [c.get('url', '') for c in caps[:5]]
                    results_summary.append({
                        'tool': r['tool'],
                        'label': r['label'],
                        'review_state': r.get('review_state', ''),
                        'quality_warnings_count': len(qw),
                        'quality_warnings': qw[:5],
                        **extra,
                    })

                report['steps']['multiagente'] = {
                    'ok': (
                        multi_job['status'] == 'aguardando revisão'
                        and multi_job['cursor'] == len(multi_job['steps'])
                        and multi_zip_crc_ok
                        and not missing_req_xlsx
                        and all(c['ok'] for c in multi_file_checks)
                        and len(ctx_sintese['upstream_tools']) >= 3
                    ),
                    'job_id': multi_jid,
                    'status': multi_job['status'],
                    'error': multi_job.get('error', ''),
                    'elapsed_s': multi_elapsed,
                    'steps_planned': multi_job['steps'],
                    'cursor': multi_job['cursor'],
                    'site_captures': site_captures,
                    'mte_captures': mte_captures,
                    'job_context': {
                        'sintese_upstream_tools': ctx_sintese['upstream_tools'],
                        'nc_5w2h_upstream_tools': ctx_5w2h['upstream_tools'],
                        'nrs_upstream_tools': ctx_nrs['upstream_tools'],
                        'sintese_summary_chars': len(ctx_sintese['summary_text']),
                    },
                    'quality_warnings_total': total_warnings,
                    'results_summary': results_summary,
                    'zip_crc_ok': multi_zip_crc_ok,
                    'zip_files_count': len(multi_zip_names),
                    'required_xlsx_present': [x for x in MULTIAGENT_REQUIRED_XLSX if x in found_xlsx_basenames],
                    'required_xlsx_missing': missing_req_xlsx,
                    'editable_files_checked': len(multi_file_checks),
                    'editable_files_ok': sum(1 for c in multi_file_checks if c['ok']),
                    'file_checks': multi_file_checks,
                    'progress_events': len(multi_trace),
                }

            # (c) Trabalho de capacitação (Agente 04)
            course_prompt = (
                f'Preparar treinamento corporativo de 1 hora para a equipe operacional da {cfg["name"]} '
                f'sobre controle de registros de qualidade, rastreabilidade documental e segurança operacional em máquinas, '
                f'estruturado em 2 módulos objetivos com exemplos práticos e 3 questões de avaliação fundamentadas '
                f'exclusivamente nos documentos internos fornecidos.'
            )
            course_jid = service.create_job(
                cid,
                'treinamento',
                course_prompt,
                [doc_docx_id, doc_xlsx_id],
                ai=True,
                research=False,
                website=cfg['website'],
                auto=False,
            )
            course_job, course_trace, course_elapsed = _wait_job(service, cid, course_jid, timeout_job, f'{slug}:curso')

            read_timeout_seen = 'ReadTimeout' in (course_job.get('error') or '')
            course_zip = root / f'{slug}_curso.zip'
            course_zip_crc_ok = False
            course_zip_names: list[str] = []
            course_file_checks: list[dict] = []
            missing_course_files = list(COURSE_REQUIRED_FILES)
            course_meta: dict = {}
            course_warnings: list[str] = []

            if course_job['results']:
                service.export(cid, course_jid, course_zip)
                with zipfile.ZipFile(course_zip, 'r') as zf:
                    course_zip_crc_ok = zf.testzip() is None
                    course_zip_names = zf.namelist()
                course_extract = service.export_job_to_folder(cid, course_jid, root / f'extract_{slug}_curso')
                course_folder = Path(course_extract['folder'])
                for rel in course_extract['editable_files']:
                    course_file_checks.append(_validate_extracted_file(course_folder / rel))
                found_course_basenames = {Path(p).name for p in course_extract['files']}
                missing_course_files = [x for x in COURSE_REQUIRED_FILES if x not in found_course_basenames]

                with service.factory() as db:
                    db_cjob = db.get(ConsultationJob, course_jid)
                    for r in (db_cjob.results or []):
                        if r.get('tool') == 'curso':
                            course_meta = dict(r.get('model') or {})
                            course_warnings = list(r.get('quality_warnings') or [])
                            break

            report['steps']['capacitacao'] = {
                'ok': (
                    course_job['status'] == 'aguardando revisão'
                    and course_job['cursor'] == len(course_job['steps'])
                    and not read_timeout_seen
                    and course_zip_crc_ok
                    and not missing_course_files
                    and all(c['ok'] for c in course_file_checks)
                ),
                'job_id': course_jid,
                'status': course_job['status'],
                'error': course_job.get('error', ''),
                'read_timeout_seen': read_timeout_seen,
                'elapsed_s': course_elapsed,
                'steps_planned': course_job['steps'],
                'cursor': course_job['cursor'],
                'course_model_meta': course_meta,
                'quality_warnings': course_warnings,
                'zip_crc_ok': course_zip_crc_ok,
                'zip_files_count': len(course_zip_names),
                'required_8_present': [x for x in COURSE_REQUIRED_FILES if x not in missing_course_files],
                'required_8_missing': missing_course_files,
                'editable_files_checked': len(course_file_checks),
                'editable_files_ok': sum(1 for c in course_file_checks if c['ok']),
                'file_checks': course_file_checks,
                'progress_events': len(course_trace),
            }
        except Exception as exc:
            report['errors'].append(f'{type(exc).__name__}: {exc}')
            print(f'[{slug}] ERRO: {type(exc).__name__}: {exc}', flush=True)
        finally:
            service.close()

    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    report['overall_ok'] = (
        not report['errors']
        and report['steps'].get('cadastro', {}).get('ok', False)
        and (only_course or report['steps'].get('multiagente', {}).get('ok', False))
        and report['steps'].get('capacitacao', {}).get('ok', False)
    )
    return report


def render_markdown_report(summary: dict) -> str:
    lines = [
        '# Relatório de Homologação Real — Portal SGI v1.0',
        '',
        f'- **Data/Hora (UTC):** {summary["executed_at"]}',
        f'- **Ambiente:** Python {summary["environment"]["python"]} em {summary["environment"]["platform"]}',
        f'- **Ollama local (`127.0.0.1:11434`):** {"Online" if summary["ollama"]["reachable"] else "Offline"} — modelos: `{", ".join(summary["ollama"].get("models", [])) or "nenhum"}`',
        f'- **Tempo total da homologação:** {summary["total_elapsed_s"]} s',
        f'- **Resultado geral (homologação real sem mocks):** {"APROVADO" if summary["all_ok"] else "COM PENDÊNCIAS / FALHAS"}',
        '',
        '## Escopo e Regras Aplicadas',
        '',
        '- Bases SQLite temporárias isoladas por empresa (`tempfile.TemporaryDirectory`), sem reutilizar dados locais de desenvolvimento.',
        '- Zero mocks: todas as chamadas ao Ollama local (`127.0.0.1:11434`), sites empresariais (`vesper.ind.br` e `ventrio.ind.br`) e portal oficial MTE (`gov.br`) foram executadas em rede real.',
        '- Todos os arquivos exportados via `export_job_to_folder` (`.docx`, `.xlsx`, `.pptx`, `.pdf`) foram abertos e validados estruturalmente com `python-docx`, `openpyxl`, `python-pptx` e `pypdf`.',
        '',
    ]

    for comp in summary['companies']:
        lines.append(f'## Empresa: {comp["name"]}')
        lines.append('')
        lines.append(f'- **Site oficial consultado:** {comp["website"]}')
        lines.append(f'- **IA local utilizada:** `{", ".join(comp.get("ai_detected") or []) or "nenhuma"}`')
        lines.append(f'- **Status consolidado:** {"APROVADO" if comp["overall_ok"] else "COM FALHA"}')
        if comp.get('errors'):
            lines.append(f'- **Erros registrados:** {"; ".join(comp["errors"])}')
        lines.append('')

        cad = comp['steps'].get('cadastro', {})
        if cad:
            lines.append('### 1. Cadastro Estruturado e Importação Real')
            lines.append(
                f'- Empresa cadastrada (`id={cad.get("company_id")}`), CNAE principal `{cad.get("cnae_principal")}`, '
                f'{cad.get("cnaes_secundarios_count")} CNAEs secundários, UF `{cad.get("uf")}`, '
                f'quadro `{cad.get("headcount")}`, tempo `{cad.get("elapsed_s")} s`.'
            )
            docs_str = ', '.join(f'`{d["file"]}` (id={d["id"]})' for d in cad.get('imported_docs', []))
            lines.append(f'- Documentos reais importados e indexados: {docs_str}.')
            lines.append('')

        multi = comp['steps'].get('multiagente', {})
        if multi:
            lines.append('### 2. Trabalho Multiagente Cooperativo (Qualidade + SST/NRs + Dados/BI + Síntese Executiva)')
            lines.append(f'- **Status:** `{multi.get("status")}` ({multi.get("cursor")}/{len(multi.get("steps_planned", []))} etapas) em **{multi.get("elapsed_s")} s**')
            lines.append(f'- **Etapas planejadas e executadas:** `{", ".join(multi.get("steps_planned", []))}`')
            if multi.get('error'):
                lines.append(f'- **Erro:** `{multi["error"]}`')
            lines.append(f'- **Pesquisa real de site:** {multi.get("site_captures", 0)} captura(s) pública(s)')
            lines.append(f'- **Pesquisa real MTE (`gov.br`):** {multi.get("mte_captures", 0)} captura(s) oficial(is)')
            jc = multi.get('job_context', {})
            lines.append(
                f'- **JobContext cooperativo:** `sintese_executiva` consumiu `{", ".join(jc.get("sintese_upstream_tools", []))}` '
                f'({jc.get("sintese_summary_chars", 0)} chars); `nc_5w2h` consumiu `{", ".join(jc.get("nc_5w2h_upstream_tools", []))}`; '
                f'`nrs` consumiu `{", ".join(jc.get("nrs_upstream_tools", []))}`.'
            )
            lines.append(f'- **Quality warnings registrados:** {multi.get("quality_warnings_total", 0)}')
            lines.append(
                f'- **Planilhas obrigatórias no ZIP:** `{", ".join(multi.get("required_xlsx_present", []))}` '
                f'(ausentes: `{", ".join(multi.get("required_xlsx_missing", [])) or "nenhuma"}`)'
            )
            lines.append(
                f'- **Validação estrutural (`export_job_to_folder`):** {multi.get("editable_files_ok", 0)}/{multi.get("editable_files_checked", 0)} '
                f'arquivos DOCX/XLSX/PPTX/PDF abertos com sucesso (ZIP CRC OK: `{multi.get("zip_crc_ok")}`).'
            )
            lines.append('')
            lines.append('| Arquivo extraído | Tamanho (bytes) | Validação | Detalhe |')
            lines.append('| --- | ---: | :---: | --- |')
            for fc in multi.get('file_checks', []):
                lines.append(f'| `{fc["file"]}` | {fc["size_bytes"]} | {"OK" if fc["ok"] else "FALHA"} | {fc["detail"]} |')
            lines.append('')

        curso = comp['steps'].get('capacitacao', {})
        if curso:
            lines.append('### 3. Trabalho de Capacitação (Agente 04)')
            lines.append(f'- **Status:** `{curso.get("status")}` ({curso.get("cursor")}/{len(curso.get("steps_planned", []))} etapas) em **{curso.get("elapsed_s")} s**')
            lines.append(f'- **Etapas:** `{", ".join(curso.get("steps_planned", []))}`')
            lines.append(f'- **Streaming sem `ReadTimeout`:** {"OK" if not curso.get("read_timeout_seen") else "FALHA (ReadTimeout)"}')
            meta = curso.get('course_model_meta') or {}
            if meta:
                lines.append(
                    f'- **Metadados do gerador de curso:** estágios=`{meta.get("stages")}`, '
                    f'modelo=`{meta.get("model")}`, `num_ctx={meta.get("num_ctx")}`, '
                    f'unidades retomadas de checkpoint=`{meta.get("resumed_units", 0)}`'
                )
            lines.append(
                f'- **8 artefatos obrigatórios do curso:** {len(curso.get("required_8_present", []))}/8 presentes '
                f'(ausentes: `{", ".join(curso.get("required_8_missing", [])) or "nenhum"}`)'
            )
            lines.append(
                f'- **Validação estrutural (`export_job_to_folder`):** {curso.get("editable_files_ok", 0)}/{curso.get("editable_files_checked", 0)} '
                f'arquivos abertos com sucesso (ZIP CRC OK: `{curso.get("zip_crc_ok")}`).'
            )
            if curso.get('error'):
                lines.append(f'- **Erro:** `{curso["error"]}`')
            lines.append('')
            lines.append('| Arquivo extraído | Tamanho (bytes) | Validação | Detalhe |')
            lines.append('| --- | ---: | :---: | --- |')
            for fc in curso.get('file_checks', []):
                lines.append(f'| `{fc["file"]}` | {fc["size_bytes"]} | {"OK" if fc["ok"] else "FALHA"} | {fc["detail"]} |')
            lines.append('')

    lines.extend([
        '## Limitações e Ressalvas Conhecidas Nesta Máquina',
        '',
        '- **Provedores em nuvem (Gemini, Groq, OpenAI, OpenRouter):** não possuem credenciais externas configuradas nesta máquina de homologação; toda a inferência desta bateria rodou em Ollama local (`127.0.0.1:11434`).',
        '- **Aceite comercial / revisão técnica humana:** todos os documentos, planilhas, apresentações e cursos gerados são rascunhos técnicos com aviso de revisão profissional obrigatória; não substituem laudo, parecer jurídico ou certificação.',
        '- **Conteúdo dinâmico (JS/SPA) nos sites públicos:** a captura pública registra HTML visível e metadados (e renderização opcional quando disponível), podendo requerer confirmação manual de escopo real com o cliente.',
        '',
    ])
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description='Homologação real ponta a ponta do Portal SGI v1.0 (sem mocks).')
    parser.add_argument('--report', type=Path, default=ROOT / 'docs' / 'RELATORIO_V10_HOMOLOGACAO.md')
    parser.add_argument('--json-out', type=Path, default=None)
    parser.add_argument('--timeout-job', type=int, default=1800)
    parser.add_argument('--only-course', action='store_true')
    args = parser.parse_args()

    t_start = time.monotonic()
    ollama = _check_ollama()
    companies_reports = []
    for cfg in COMPANIES:
        companies_reports.append(run_company_homologation(cfg, timeout_job=args.timeout_job, only_course=args.only_course))

    summary = {
        'executed_at': datetime.now(timezone.utc).isoformat(),
        'environment': {
            'python': platform.python_version(),
            'platform': platform.platform(),
        },
        'ollama': ollama,
        'total_elapsed_s': round(time.monotonic() - t_start, 2),
        'companies': companies_reports,
        'all_ok': all(c['overall_ok'] for c in companies_reports),
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown_report(summary), encoding='utf-8')
    print(f'\nRelatório salvo em: {args.report}', flush=True)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f'Resultado geral: {"APROVADO" if summary["all_ok"] else "COM FALHAS"} ({summary["total_elapsed_s"]} s)', flush=True)
    return 0 if summary['all_ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
