"""Run a combined consulting job with the desktop service and real local inference."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZipFile

from homologar_v10_real import (
    COMPANIES, COURSE_REQUIRED_FILES, MULTIAGENT_REQUIRED_XLSX,
    _create_real_context_docx, _create_real_spreadsheet, _validate_extracted_file, _wait_job,
)
from sgi.models import ConsultationJob
from sgi.native_review import add_criterion
from sgi.native_service import Service


def inputs(args, folder):
    if args.manifest:
        manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
        documents = [args.manifest.parent / path for path in manifest['documents']]
        return manifest['company'], documents, manifest.get('criteria', []), 'arquivos fornecidos para o ensaio'

    example = next(company for company in COMPANIES if company['slug'] == args.example)
    company = {
        'name': 'Vesper' if args.example == 'vesper' else 'Vent Rio',
        'website': example['website'], 'sector': example['sector'],
        'description': 'Exercício de homologação com dados operacionais simulados. ' + example['description'],
    }
    docs = [
        _create_real_spreadsheet(folder / 'indicadores-de-teste.xlsx', company['name']),
        _create_real_context_docx(folder / 'procedimentos-de-teste.docx', company),
    ]
    criteria = [{'reference': 'Controle de registros interno (exercício)', 'edition': '1', 'code': 'EX-01',
                 'summary': 'Conferir código, revisão, data e responsável nos registros de inspeção.',
                 'provenance': 'Critério original criado para este ensaio',
                 'reviewer': 'Ensaio técnico', 'ai_allowed': True}]
    return company, docs, criteria, 'dados operacionais, manuais e critérios simulados; site público real'


def inspect_results(results, hours, synthetic):
    by_tool = {r['tool']: r for r in results}
    reported = {tool: {
        'model': (r.get('model') or {}).get('model'),
        'model_stages': (r.get('model') or {}).get('models'),
        'context_used': r.get('context_used', []),
        'review_state': r.get('review_state', ''),
        'warnings': r.get('quality_warnings', []),
        'source_count': len(r.get('sources', [])),
    } for tool, r in by_tool.items()}
    def data(tool):
        return by_tool.get(tool, {}).get('data', {})

    checks = {
        'captura_site_empresa': bool(data('pesquisa_empresa').get('captures')),
        'captura_oficial_mte': bool(data('normas_fontes').get('captures')),
        'criterios_na_matriz': bool(data('matriz').get('rows')),
        'analise_de_criterios': bool(data('analise').get('items')),
        'nrs_para_5w2h': 'nrs' in reported.get('nc_5w2h', {}).get('context_used', []),
        'procedimento_para_formulario': 'procedimento' in reported.get('formulario', {}).get('context_used', []),
        'formulario_dados_e_acoes_para_curso': {'formulario', 'bi_auto', 'nc_5w2h'} <= set(
            reported.get('curso', {}).get('context_used', [])),
        'sintese_inclui_curso': 'curso' in reported.get('sintese_executiva', {}).get('context_used', []),
        'sem_bloqueios_de_qualidade': not any(r['review_state'] == 'requer_correcao' for r in reported.values()),
    }
    if synthetic:
        series = [x for x in data('bi_auto').get('series', [])
                  if x.get('operation') == 'soma' and x.get('column') == 'Producao_Unidades']
        checks['somas_da_planilha_sintetica'] = any(
            [m['value'] for m in x['measurements']] == [120, 135, 142, 150, 158, 164] for x in series)

    course = data('curso')
    modules = course.get('modules', [])
    minutes = [int(match[1]) for unit in modules
               if (match := re.match(r'Plano de tempo: (\d+) min\b', unit['content']))]
    questions = course.get('questions', [])
    checks['carga_horaria_e_exercicios'] = bool(modules and len(minutes) == len(modules)
        and course.get('duration_hours') == hours and sum(minutes) == round(hours * 60)
        and all('Exercício prático:' in unit['content'] for unit in modules))
    checks['avaliacao_com_gabarito'] = bool(questions and all(q['question'] and q['answer'] and q['rationale'] for q in questions))
    return reported, checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--example', choices=[company['slug'] for company in COMPANIES])
    selection.add_argument('--manifest', type=Path, help='JSON com company, documents e criteria autorizados')
    parser.add_argument('--hours', type=float, default=8)
    parser.add_argument('--timeout', type=int, default=7200)
    storage = parser.add_mutually_exclusive_group()
    storage.add_argument('--output', type=Path, help='Nova pasta para evidências, arquivos e banco isolado')
    storage.add_argument('--resume-from', type=Path, help='Retomar um ensaio pausado, preservando as etapas concluídas')
    args = parser.parse_args()
    folder = args.resume_from or args.output or Path(tempfile.mkdtemp(prefix='portal-sgi-homologacao-'))
    if args.output:
        folder.mkdir(parents=True, exist_ok=False)
    print(f'Evidências: {folder}', flush=True)
    if args.resume_from:
        prior = json.loads((folder / 'resultado.json').read_text(encoding='utf-8'))
        company, provenance = {'name': prior['company']}, prior['inputs']
    else:
        company, docs, criteria, provenance = inputs(args, folder)
    service = Service(folder / 'data')
    report = {'company': company['name'], 'inputs': provenance}
    succeeded = False
    try:
        models = service.discover_ai()
        if not models:
            raise ValueError('Ollama não tem modelos de texto locais disponíveis.')
        report['detected_models'] = models
        prompt = (
            'Prepare um atendimento integrado. Entregue diagnóstico de qualidade e mapa de processos; '
            'analise os critérios autorizados, prepare checklist de auditoria e plano de ação 5W2H. '
            'Investigue as NRs e documentos a verificar usando fontes do MTE e indique lacunas. '
            'Calcule os indicadores da planilha, escreva um procedimento de registro de inspeção e '
            'gere um formulário preenchível baseado nesse procedimento. '
            f'Desenvolva também um curso de {args.hours:g} horas sobre registro de inspeções, '
            'rastreabilidade e avaliação de evidências, com plano de aula, exercícios e avaliação com gabarito. '
            'Feche com uma síntese consolidada dos quatro trabalhos e das pendências para revisão.'
        )
        if args.resume_from:
            jobs = service.jobs()
            if len(jobs) != 1 or jobs[0]['status'] != 'pausado':
                raise ValueError('A pasta deve conter um único ensaio pausado.')
            company_id, job_id = jobs[0]['company_id'], jobs[0]['id']
            report['resumed_at'] = jobs[0]['cursor']
            service.resume(company_id, job_id)
        else:
            company_id = service.add_company(**company)
            document_ids = [service.import_file(company_id, path) for path in docs]
            for criterion in criteria:
                add_criterion(service, company_id, **criterion)
            job_id = service.create_job(company_id, 'qualidade', prompt, document_ids, ai=True, research=True, auto=True)
        job, progress, elapsed = _wait_job(service, company_id, job_id, args.timeout, args.example or 'manifesto')
        with service.factory() as db:
            results = list(db.get(ConsultationJob, job_id).results)
        steps, checks = inspect_results(results, args.hours, not args.manifest)
        report.update(status=job['status'], error=job['error'], elapsed_seconds=elapsed, planned=job['steps'],
                      completed=list(steps), steps=steps, progress=progress, checks=checks)
        if results:
            archive = folder / 'entrega.zip'
            service.export(company_id, job_id, archive)
            with ZipFile(archive) as zip_file:
                checks['integridade_zip'] = zip_file.testzip() is None
            exported = service.export_job_to_folder(company_id, job_id, folder / 'entregaveis')
            filenames = {Path(path).name for path in exported['files']}
            expected = set(COURSE_REQUIRED_FILES + MULTIAGENT_REQUIRED_XLSX)
            report['faltam_arquivos'] = sorted(expected - filenames)
            checks['arquivos_esperados'] = not report['faltam_arquivos']
            report['file_validation'] = [_validate_extracted_file(Path(exported['folder']) / path)
                                         for path in exported['editable_files']]
            checks['exportacoes_abrem'] = bool(report['file_validation']) and all(
                item['ok'] for item in report['file_validation'])
        succeeded = job['status'] == 'aguardando revisão' and all(checks.values())
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        service.close()
        report['verificacoes_tecnicas_ok'] = succeeded
        (folder / 'resultado.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: report.get(key) for key in ('status', 'error', 'checks', 'verificacoes_tecnicas_ok')},
                     ensure_ascii=False, indent=2), flush=True)
    return 0 if succeeded else 1


if __name__ == '__main__':
    raise SystemExit(main())
