"""End-to-end offline (no internet, no generative LLM) verification using common unseen documents."""
from __future__ import annotations

import csv
import io
import time
import zipfile
from pathlib import Path

import httpx
import pytest
from docx import Document as DocxDocument
from openpyxl import Workbook
from pptx import Presentation
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from sgi.goals import ExecutionProfile
from sgi.native_service import Service


def _wait_job(service: Service, cid: int, jid: int, timeout: float = 25.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = next(j for j in service.jobs(cid) if j['id'] == jid)
        if job['status'] in ('aguardando revisão', 'pausado', 'cancelado'):
            return job
        time.sleep(0.15)
    raise AssertionError('Tempo limite excedido aguardando execução local sem IA.')


def _make_pdf(path: Path, lines: list[str]) -> Path:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in lines:
        c.drawString(45, y, line)
        y -= 18
        if y < 60:
            c.showPage()
            y = 800
    c.save()
    path.write_bytes(buf.getvalue())
    return path


def _make_docx_manual(path: Path) -> Path:
    d = DocxDocument()
    d.add_heading('Manual Operacional de Recepção e Triagem de Amostras', level=1)
    d.add_paragraph('Objetivo: Garantir identificação correta, rastreabilidade e conservação das amostras biológicas recebidas na unidade.')
    d.add_paragraph('Escopo: Aplicável a todas as salas de coleta, recepção e laboratório de apoio.')
    d.add_heading('1. Recebimento e Conferência', level=2)
    d.add_paragraph('Responsável: Coordenação Técnica de Coleta')
    d.add_paragraph('Entrada: Pedido médico assinado; Amostra etiquetada')
    d.add_paragraph('Saída: Registro de entrada no sistema; Amostra liberada para triagem')
    d.add_paragraph('Risco: Troca de etiqueta ou amostra sem conservação térmica')
    d.add_paragraph('Indicador: Taxa de rejeição na recepção')
    d.add_paragraph('- Verificar integridade do frasco e vedação da tampa antes do cadastro.')
    d.add_paragraph('- Conferir nome completo, data de nascimento e código de barras do paciente.')
    d.add_heading('2. Armazenamento e Transporte Interno', level=2)
    d.add_paragraph('Entrada: Amostra liberada para triagem')
    d.add_paragraph('Saída: Amostra entregue na bancada analítica')
    d.add_paragraph('- Registrar temperatura da caixa térmica a cada 2 horas na planilha de controle.')
    d.add_paragraph('- Utilizar luvas nitrílicas e jaleco fechado durante o manuseio de materiais biológicos.')

    # Checklist table inside Word
    tbl = d.add_table(rows=4, cols=4)
    for idx, h in enumerate(['Item de Verificação', 'Tipo', 'Obrigatório', 'Status']):
        tbl.rows[0].cells[idx].text = h
    rows = [
        ['A caixa térmica está entre 2°C e 8°C?', 'sim/nao', 'sim', 'Conforme'],
        ['Todos os frascos possuem etiqueta legível?', 'sim/nao', 'sim', 'Não conforme'],
        ['O termômetro da geladeira está calibrado?', 'sim/nao', 'sim', 'Pendente'],
    ]
    for r_i, vals in enumerate(rows, 1):
        for c_i, val in enumerate(vals):
            tbl.rows[r_i].cells[c_i].text = val
    d.save(str(path))
    return path


def _make_xlsx_shifted_and_logs(path: Path) -> Path:
    wb = Workbook()
    # Sheet 1: shifted header (row 3) with indicators
    ws1 = wb.active
    ws1.title = 'Indicadores'
    ws1.append(['Relatório Mensal de Qualidade Laboratorial'])
    ws1.append(['Unidade Central — Semestre'])
    ws1.append(['Competência', 'Amostras Recebidas', 'Amostras Rejeitadas', 'Tempo Medio Min'])
    ws1.append(['2026-01', 420, 8, 14.5])
    ws1.append(['2026-02', 460, 11, 16.0])
    ws1.append(['2026-03', 510, 6, 12.8])

    # Sheet 2: Event log for symbolic DFG process mining
    ws2 = wb.create_sheet('Log_Atividades')
    ws2.append(['Protocolo', 'Etapa', 'Data Hora', 'Responsável'])
    ws2.append(['L-101', 'Recepção de Amostra', '2026-03-01 08:00:00', 'Recepção'])
    ws2.append(['L-101', 'Triagem Térmica', '2026-03-01 08:15:00', 'Técnico de Triagem'])
    ws2.append(['L-101', 'Análise Laboratorial', '2026-03-01 09:00:00', 'Biomédico'])
    ws2.append(['L-102', 'Recepção de Amostra', '2026-03-01 08:20:00', 'Recepção'])
    ws2.append(['L-102', 'Triagem Térmica', '2026-03-01 08:35:00', 'Técnico de Triagem'])
    ws2.append(['L-102', 'Análise Laboratorial', '2026-03-01 09:10:00', 'Biomédico'])

    # Sheet 3: Non-conformities without owner or due date (to test honest gap detection)
    ws3 = wb.create_sheet('Nao_Conformidades')
    ws3.append(['Achado', 'Evidência', 'Severidade', 'Causa', 'Ação'])
    ws3.append([
        'Falha na vedação de caixas térmicas do turno noturno',
        'Registro de temperatura acima de 8°C em 12/03',
        'Alta',
        'Borracha de vedação desgastada sem inspeção preventiva',
        'Substituir vedações e incluir verificação diária antes da coleta',
    ])
    wb.save(str(path))
    return path


def _make_csv_syllabus(path: Path) -> Path:
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['Módulo', 'Minutos', 'Objetivo', 'Conteúdo', 'Exercício', 'Pergunta', 'Resposta'])
        w.writerow([
            'Biossegurança e EPIs na Coleta',
            '45',
            'Aplicar corretamente barreiras de proteção em amostras biológicas',
            'Uso obrigatório de luvas nitrílicas, jaleco fechado e descarte em coletor perfurocortante conforme rotina do laboratório.',
            'Demonstrar a paramentação e o descarte correto de material biológico.',
            'Quais EPIs são obrigatórios no manuseio de amostras biológicas?',
            'Luvas nitrílicas e jaleco fechado durante todo o manuseio.',
        ])
        w.writerow([
            'Controle Térmico e Rastreabilidade',
            '45',
            'Assegurar a integridade da amostra da recepção à bancada',
            'Conferir etiqueta com nome, data de nascimento e código de barras e monitorar a temperatura entre 2°C e 8°C a cada 2 horas.',
            'Registrar três medições simuladas de temperatura e sinalizar desvio acima de 8°C.',
            'Qual é a faixa térmica e a frequência de registro da caixa térmica?',
            'Entre 2°C e 8°C, com registro a cada 2 horas na planilha de controle.',
        ])
    return path


def test_full_offline_no_llm_multi_domain_and_guided_gaps(tmp_path, monkeypatch):
    # Strictly block any network / LLM HTTP call during this entire test
    def _no_network(*args, **kwargs):
        raise AssertionError('Rede ou chamada a modelo externo/local foi acionada no modo estritamente sem IA!')

    monkeypatch.setattr(httpx.Client, 'send', _no_network)
    monkeypatch.delenv('SGI_PROVIDERS_JSON', raising=False)
    monkeypatch.delenv('SGI_AI_BASE_URL', raising=False)

    svc = Service(tmp_path / 'data')
    try:
        # Unseen company outside Vesper/Vent Rio: a clinical laboratory
        cid = svc.add_company(
            'Laboratório Horizonte Diagnósticos Ltda',
            sector='Serviços de saúde e análises clínicas',
            description='Unidade de coleta, triagem térmica e análises laboratoriais com manuseio de material biológico.',
            headcount=38,
        )

        # Common unseen documents across all 5 formats (DOCX, XLSX, PDF, CSV, TXT)
        docx_path = _make_docx_manual(tmp_path / 'manual_recepcao.docx')
        xlsx_path = _make_xlsx_shifted_and_logs(tmp_path / 'operacao_lab.xlsx')
        csv_path = _make_csv_syllabus(tmp_path / 'ementa_biosseguranca.csv')
        pdf_path = _make_pdf(tmp_path / 'rotina_calibracao.pdf', [
            '1. Controle de Calibração de Termômetros',
            'Todos os termômetros de geladeira e caixas térmicas devem possuir certificado de calibração vigente.',
            '- Verificar etiqueta de validade da calibração semanalmente.',
            '- Segregar equipamento vencido e abrir registro de não conformidade.',
            'Questão 1: O que fazer ao identificar um termômetro com calibração vencida?',
            'Resposta: Segregar o equipamento imediatamente e abrir registro de não conformidade.',
            'Justificativa: Procedimento de controle de calibração exige segregação imediata para evitar medições inválidas.',
        ])
        txt_path = tmp_path / 'notas_unidade.txt'
        txt_path.write_text(
            'Público-alvo: Técnicos de coleta, recepcionistas e biomédicos.\n'
            '- [ ] Verificar estoque de coletores perfurocortantes no início do plantão.\n',
            encoding='utf-8',
        )

        doc_ids = [
            svc.import_file(cid, p, execution_profile=ExecutionProfile.SYMBOLIC)
            for p in (docx_path, xlsx_path, csv_path, pdf_path, txt_path)
        ]

        # Run a full multi-domain job in STRICT SYMBOLIC mode (no internet, no LLM, no manual JSON!)
        jid = svc.create_job(
            cid,
            'qualidade',
            'Realize diagnóstico, mapa de processos, procedimento editável, auditoria, NRs, '
            'formulário de verificação, indicadores, plano de ação 5W2H, curso de biossegurança e síntese executiva.',
            doc_ids,
            ai=False,
            research=False,
            auto=True,
            form=True,
            procedure=True,
            execution_profile=ExecutionProfile.SYMBOLIC,
        )
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão', job
        by_tool = {r['tool']: r for r in job['results']}

        # All 4 domains produced reviewable results WITHOUT LLM and WITHOUT manual JSON
        for expected in ('diagnostico', 'processos', 'procedimento', 'auditoria', 'nrs', 'formulario', 'nc_5w2h', 'curso'):
            assert expected in by_tool, f'Etapa ausente: {expected}'
            assert by_tool[expected]['review_state'] not in ('pendente de insumo', 'requer_correcao'), f'{expected}: {by_tool[expected]}'
        for derived in ('processos', 'procedimento', 'formulario', 'nc_5w2h', 'curso'):
            assert by_tool[derived]['review_state'] == 'aguardando revisão', f'{derived}: {by_tool[derived]}'

        # Verify DFG + SIPOC processes extracted automatically
        proc_names = {p['name'] for p in by_tool['processos']['data']['processes']}
        assert any('Recepção' in n or 'Recebimento' in n for n in proc_names)
        assert by_tool['processos']['data'].get('relationships'), 'Esperava transições/relações entre processos'

        # Verify editable procedure converted from DOCX/PDF
        assert len(by_tool['procedimento']['data']['sections']) >= 2

        # Verify form built from Word checklist + text checkboxes + upstream NRs
        assert len(by_tool['formulario']['data']['fields']) >= 6

        # Verify 5W2H derived from XLSX NCs + Word failed items, with honest gaps (no invented dates/owners)
        nc_data = by_tool['nc_5w2h']['data']
        assert len(nc_data['findings']) >= 1
        assert any(q['key'] == 'action_owner' for q in job['missing_questions'])
        assert any(q['key'] == 'action_due_date' for q in job['missing_questions'])

        # Verify multi-source course composed and exported with all 8 editable artifacts
        assert len(by_tool['curso']['data']['modules']) >= 2
        assert len(by_tool['curso']['data']['questions']) >= 3
        export_info = svc.export_job_to_folder(cid, jid, tmp_path / 'out_symbolic')
        exported_names = {Path(p).name for p in export_info['files']}
        for artifact in (
            'plano-de-aula.docx', 'apostila.docx', 'apostila.pdf', 'slides.pptx',
            'caderno-exercicios.docx', 'avaliacao.docx', 'gabarito.docx', 'divulgacao.pdf',
            'plano-5w2h.xlsx', 'matriz-nrs.xlsx', 'checklist-auditoria.xlsx', 'formulario-preenchivel.docx',
        ):
            assert artifact in exported_names, f'Artefato ausente no pacote sem IA: {artifact}'

        # Open generated PPTX and PDF to prove real structural validity
        out_root = Path(export_info['folder'])
        pptx_file = next(out_root / p for p in export_info['files'] if Path(p).name == 'slides.pptx')
        pdf_file = next(out_root / p for p in export_info['files'] if Path(p).name == 'apostila.pdf')
        assert len(Presentation(str(pptx_file)).slides) >= 3
        assert len(PdfReader(str(pdf_file)).pages) >= 2

        # Apply simple consultant guided answers (no JSON!) and verify selective re-execution
        res = svc.apply_guided_answers(cid, jid, {
            'action_owner': 'Dra. Ana Paula (Qualidade)',
            'action_due_date': '2026-12-20',
            'procedure_code': 'POP-LAB-004',
        })
        assert 'nc_5w2h' in res['requeued']
        assert 'procedimento' in res['requeued']
        assert 'diagnostico' not in res['requeued']
        updated_job = _wait_job(svc, cid, jid)
        updated_by_tool = {r['tool']: r for r in updated_job['results']}
        assert updated_by_tool['diagnostico']['artifact_id'] == by_tool['diagnostico']['artifact_id']
        assert 'POP-LAB-004' in updated_by_tool['procedimento']['data']['title']
        assert all(f['action_5w2h']['who'] == 'Dra. Ana Paula (Qualidade)' for f in updated_by_tool['nc_5w2h']['data']['findings'])
        assert all(f['action_5w2h']['when'] == '2026-12-20' for f in updated_by_tool['nc_5w2h']['data']['findings'])
    finally:
        svc.close()


def test_guided_actions_refresh_consuming_synthesis_but_keep_diagnostic(tmp_path):
    svc = Service(tmp_path / 'guided-dependencies')
    try:
        cid = svc.add_company('Oficina Sintética', description='Inspeção de peças e controle documental')
        source = tmp_path / 'inspecao.md'
        source.write_text(
            '# Procedimento de inspeção\nO responsável confere o desenho e registra o lote de peças.\n',
            encoding='utf-8',
        )
        did = svc.import_file(cid, source, execution_profile=ExecutionProfile.SYMBOLIC)
        jid = svc.start_cooperative_work(
            cid, 'Planeje auditoria e 5W2H para a inspeção de peças.', [did],
            execution_profile=ExecutionProfile.SYMBOLIC,
        )['job_id']
        before = {r['tool']: r for r in _wait_job(svc, cid, jid)['results']}
        affected = svc.apply_guided_answers(cid, jid, {
            'action_owner': 'Equipe de Qualidade', 'action_due_date': '2027-01-10',
        })['requeued']
        assert set(affected) == {'nc_5w2h', 'sintese_executiva'}
        after = {r['tool']: r for r in _wait_job(svc, cid, jid)['results']}
        assert after['sintese_executiva']['artifact_id'] != before['sintese_executiva']['artifact_id']
        assert after['diagnostico']['artifact_id'] == before['diagnostico']['artifact_id']
    finally:
        svc.close()


def test_independent_steps_continue_when_course_topic_is_unsupported(tmp_path, monkeypatch):
    def _no_network(*args, **kwargs):
        raise AssertionError('Sem rede no modo simbólico')

    monkeypatch.setattr(httpx.Client, 'send', _no_network)
    svc = Service(tmp_path / 'data_partial')
    try:
        cid = svc.add_company('Transportadora Rota Sul Ltda', sector='Transporte rodoviário de cargas', headcount=25)
        txt = tmp_path / 'rotina_frota.txt'
        txt.write_text(
            '1. Inspeção de Frota\n'
            'Responsável: Supervisor de Frota\n'
            'Entrada: Veículo retornado de viagem\n'
            'Saída: Checklist de inspeção preenchido\n'
            '- [ ] Verificar calibragem dos pneus e sistema de freios.\n',
            encoding='utf-8',
        )
        did = svc.import_file(cid, txt, execution_profile=ExecutionProfile.SYMBOLIC)

        # Ask for processes + form + an UNRELATED course topic ('radiologia nuclear')
        jid = svc.create_job(
            cid,
            'qualidade',
            'Mapeie os processos de frota, crie o formulário de inspeção e monte um curso sobre radiologia nuclear hospitalar.',
            [did],
            ai=False,
            research=False,
            auto=True,
            form=True,
            deliverables=['diagnostico', 'processos', 'formulario', 'curso'],
            execution_profile=ExecutionProfile.SYMBOLIC,
        )
        job = _wait_job(svc, cid, jid)
        assert job['status'] == 'aguardando revisão'
        by_tool = {r['tool']: r for r in job['results']}

        # Independent stages succeeded while unsupported course stayed honestly pending
        assert by_tool['diagnostico']['review_state'] not in ('pendente de insumo', 'requer_correcao')
        assert by_tool['processos']['review_state'] == 'aguardando revisão'
        assert by_tool['formulario']['review_state'] == 'aguardando revisão'
        assert by_tool['curso']['review_state'] == 'pendente de insumo'
    finally:
        svc.close()
