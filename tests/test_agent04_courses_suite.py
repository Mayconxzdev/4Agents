"""Comprehensive verification suite for Agent 04 (Capacitação, Cursos e Treinamentos)."""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import os
import shutil
import subprocess
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import httpx
from openpyxl import load_workbook
from PIL import Image, ImageStat
from docx import Document as Docx
from pptx import Presentation
from pypdf import PdfReader
import pypdfium2 as pdfium
import pytest

from sgi import course_builder, quality_gate
from sgi.course_exports import build_full_course_artifacts, course_schedule_xlsx
from sgi.course_pedagogy import (
    audit_cross_material_consistency,
    build_learning_graph,
    evaluate_pedagogical_coverage,
    resolve_course_branding,
)
from sgi.native_exports import export_desktop
from sgi.native_service import Service
from sgi import native_review as review


def _make_doc(folder, doc_id: int, filename: str, title: str, text: str, edition: str = 'Rev 02'):
    uploads = folder / 'uploads'
    uploads.mkdir(parents=True, exist_ok=True)
    raw = text.encode('utf-8')
    (uploads / filename).write_bytes(raw)
    return SimpleNamespace(
        id=doc_id,
        filename=filename,
        storage_name=filename,
        title=title,
        sha256=hashlib.sha256(raw).hexdigest(),
        edition=edition,
        confidentiality='local',
    )


def _unseen_2h_food_allergen_corpus(folder):
    pop_md = """# Identificação e Segregação de Alergênicos
O controle de alergênicos exige identificação clara de matérias-primas com risco de traços de amendoim, leite, soja e glúten desde o recebimento. Cada recipiente deve portar etiqueta colorida de alergênico específico e ficha de lote assinada antes da entrada na área de pesagem.
- Segregar paletes por família alergênica na doca de recebimento
- Conferir ficha técnica do fornecedor e laudo de lote
- Utilizar utensílios exclusivos codificados por cor na sala de pesagem

# Higienização Validada na Troca de Linha
Antes de iniciar lote sem alergênico após produção alergênica, a equipe deve executar desmontagem das partes móveis, pré-enxágue, aplicação de detergente alcalino clorado, enxágue completo, inspeção visual com lanterna e teste rápido de swab proteico registrado na planilha de liberação sanitária.
- Registrar temperatura da água e concentração do detergente no formulário FQ-HIG-04
- Aplicar teste de swab proteico antes de liberar a linha para operação
- Bloquear a linha em caso de resultado positivo no swab e repetir a lavagem

# Conferência de Rotulagem e Liberação de Envase
Durante a partida do envase, o operador e o líder de qualidade devem realizar dupla checagem da bobina de embalagem contra a ordem de produção, garantindo a declaração correta de alergênicos e registrando duas amostras retidas com assinatura e horário.
- Validar declaração de alergênicos no rótulo frente à fórmula padrão
- Anexar recorte da bobina na ordem de produção assinada

Pergunta: Qual teste rápido deve ser aplicado antes da liberação da linha após produção alergênica?
Resposta: Teste de swab proteico registrado na planilha de liberação sanitária FQ-HIG-04.
Justificativa: O teste de swab comprova ausência de resíduo proteico alergênico antes da partida sem alergênico.
"""
    doc = _make_doc(folder, 201, 'pop_alergenicos.md', 'POP-BPF-14 Controle de Alergênicos e Higienização', pop_md)
    src = {
        'id': 201,
        'document_id': 201,
        'title': doc.title,
        'location': 'texto completo',
        'edition': 'Rev 02',
        'sha256': doc.sha256,
        'confidentiality': 'local',
        'text': pop_md,
    }
    return [doc], [src]


def _unseen_8h_crane_safety_corpus(folder):
    sections = [
        (
            'Princípios de Movimentação e Sinalização de Cargas',
            'A operação de pontes rolantes requer isolamento prévio da área de içamento, comunicação padronizada por sinais manuais e verificação de rotas livres de obstáculos ou pessoas sob carga suspensa. O operador deve confirmar o centro de gravidade aproximado e utilizar sirene sonora durante todo o deslocamento horizontal em corredores industriais. Registros de habilitação e autorização visível no crachá são obrigatórios antes do turno.',
            ['Isolar o corredor de movimentação com cones e correntes antes de erguer a carga', 'Acionar sirene e alerta luminoso durante translação de ponte rolante', 'Proibir permanência ou passagem de trabalhadores sob carga suspensa'],
        ),
        (
            'Inspeção Pré-Uso de Ponte Rolante e Botoeira',
            'Antes do primeiro içamento do turno, o operador realiza checklist diário avaliando freio eletromagnético, fim de curso superior e inferior, cabo de aço quanto a pernas partidas, gancho com trava de segurança íntegra e botões da botoeira pendente ou controle remoto sem travamentos. Qualquer anomalia crítica impõe bloqueio imediato do equipamento com etiqueta vermelha e abertura de ordem para manutenção.',
            ['Testar limitadores de fim de curso superior e inferior em vazio', 'Inspecionar trava de segurança do gancho e estado do cabo de aço', 'Bloquear ponte rolante com etiqueta vermelha ao detectar falha no freio'],
        ),
        (
            'Critérios de Descarte e Escolha de Cintas e Lingas',
            'Cintas têxteis de poliéster, cabos de aço e correntes grau 8 devem possuir etiqueta de carga máxima de trabalho legível e inspeção visual periódica documentada. Cortes transversais em cintas, abrasão severa, elos deformados ou ausência de identificação de capacidade determinam retirada imediata de serviço e inutilização física para evitar reuso acidental na oficina.',
            ['Conferir etiqueta intacta com Carga Máxima de Trabalho antes de usar a cinta', 'Avaliar ângulo de fechamento das pernas da linga na tabela de fator angular', 'Retirar de uso e cortar cintas com cortes, queimaduras ou etiqueta ilegível'],
        ),
        (
            'Amarração Segura, Centro de Gravidade e Proteção de Cantos',
            'Peças usinadas e chapas metálicas com cantos vivos exigem protetores de borracha ou poliuretano entre a aresta e a cinta para impedir rompimento por cisalhamento. A amarração em forca ou cesto deve respeitar o ponto de equilíbrio de modo que a carga permaneça nivelada após leve tensionamento a cinco centímetros do piso, etapa chamada de teste de estabilidade antes da elevação definitiva.',
            ['Instalar protetores de canto vivo em chapas e perfis metálicos', 'Executar elevação de teste a 5 cm para verificar nivelamento e equilíbrio', 'Utilizar corda guia não condutora para estabilizar peças longas sem contato manual'],
        ),
        (
            'Operação Coordenada em Espaços Compartilhados e Manutenção',
            'Quando duas pontes rolantes operam na mesma viga ou quando há equipe de manutenção em andaimes próximos ao barramento, deve-se aplicar procedimento de bloqueio elétrico e trava de fim de curso temporária com permissão de trabalho emitida pela supervisão. A troca de turno exige passagem formal do checklist e registro de pendências observadas.',
            ['Emitir permissão de trabalho antes de serviços próximos aos barramentos elétricos', 'Aplicar bloqueio e etiquetagem da chave seccionadora durante manutenções', 'Registrar passagem de turno no livro de inspeção da ponte rolante'],
        ),
        (
            'Resposta a Emergências, Queda de Energia e Desvios',
            'Em queda repentina de energia elétrica com carga suspensa, o operador deve levar todos os comandos à posição neutra, acionar o isolamento amplo da zona abaixo da carga, comunicar imediatamente a supervisão e manter vigilância até a restauração segura ou descenso controlado por equipe habilitada. Quase-acidentes devem ser investigados e convertidos em lições aprendidas.',
            ['Retornar comandos à posição zero e isolar perímetro em falta de energia', 'Comunicar imediatamente falhas operacionais e quase-acidentes à liderança', 'Participar da análise de causa de incidentes com movimentação de cargas'],
        ),
        (
            'Ergonomia, Limites Físicos e Comunicação de Equipe',
            'A movimentação mecanizada existe para eliminar esforço manual excessivo, devendo o amarrador evitar tracionar cargas suspensas diretamente com as mãos. Uso de rádio comunicador em canal exclusivo ou sinaleiro designado único previne comandos conflitantes entre dois colaboradores no pátio de expedição.',
            ['Designar um único sinaleiro responsável pelos comandos ao operador', 'Evitar empurrar ou puxar cargas suspensas diretamente com as mãos'],
        ),
        (
            'Auditoria de Registros e Manutenção Preventiva de Içamento',
            'Todos os acessórios de içamento passam por inventário trimestral codificado por cor e inspeção estrutural anual registrada em prontuário técnico. Divergências entre o número de série da linga e a planilha de controle geram segregação imediata para reinspeção pelo setor de manutenção industrial.',
            ['Manter inventário atualizado com código de cor trimestral em lingas e manilhas', 'Arquivar laudos de ensaio não destrutivo de ganchos e vigas no prontuário'],
        ),
    ]
    md_parts = []
    for title_s, body_s, bullets_s in sections:
        md_parts.append(f'# {title_s}\n{body_s}\n' + '\n'.join(f'- {b}' for b in bullets_s))
    full_text = '\n\n'.join(md_parts)
    doc = _make_doc(folder, 301, 'manual_ponte_rolante.md', 'IT-LOG-08 Segurança em Movimentação de Cargas e Pontes Rolantes', full_text)
    src = {
        'id': 301,
        'document_id': 301,
        'title': doc.title,
        'location': 'manual completo',
        'edition': 'Rev 05',
        'sha256': doc.sha256,
        'confidentiality': 'local',
        'text': full_text,
    }
    return [doc], [src]


def _mock_unit_8h(src_id: int, topic: str) -> dict:
    long_theory = (
        f'Esta unidade técnica aprofunda os critérios operacionais, responsabilidades e controles aplicáveis a {topic}. '
        'No ambiente industrial, a execução padronizada exige conferência prévia dos requisitos de segurança, '
        'inspeção visual de integridade dos dispositivos envolvidos, validação de limites operacionais e registro imediato '
        'em formulário de verificação rastreável com identificação do operador, data, turno e eventuais desvios. '
        'Sempre que houver discrepância nos parâmetros esperados, a operação deve ser interrompida até análise técnica '
        'e autorização formal de retomada pela liderança responsável. A rastreabilidade de campo garante evidência objetiva '
        'para auditorias internas e prevenção de recorrência de falhas operacionais em todo o estabelecimento. ' * 2
    )
    return {
        'learning_objectives': [
            f'Analisar e aplicar os controles operacionais de {topic}.',
            f'Registrar corretamente as evidências e bloqueios associados a {topic}.',
        ],
        'content': long_theory.strip(),
        'case_study': f'Cenário hipotético: Durante o turno B, um operador percebeu desgaste em um componente relacionado a {topic} sem registro no checklist de início de jornada.',
        'practical_exercise': f'1. Execute a lista de verificação de {topic}.\n2. Registre o desvio simulado e defina o bloqueio adequado.',
        'exercise_rubric': 'O participante deve apontar critério objetivo, registro obrigatório e condição de bloqueio/liberação.',
        'key_takeaways': [f'Nunca iniciar tarefa de {topic} sem verificação registrada.', 'Anomalias exigem bloqueio imediato.'],
        'source_ids': [src_id],
        'questions': [
            {
                'question': f'Sobre {topic}, qual conduta é obrigatória diante de uma não conformidade crítica?\nA) Ignorar até o fim do turno\nB) Interromper, sinalizar/bloquear e registrar formalmente\nC) Prosseguir com carga reduzida sem aviso\nD) Apagar o registro anterior',
                'answer': 'B) Interromper, sinalizar/bloquear e registrar formalmente',
                'rationale': f'Os procedimentos de {topic} determinam bloqueio imediato e rastreabilidade documental diante de falha crítica.',
                'source_ids': [src_id],
            },
            {
                'question': f'[Dissertativa] Descreva os registros mínimos que comprovam a execução segura de {topic}.',
                'answer': 'Checklist assinado com data, turno, operador, resultado dos pontos verificados e eventuais desvios tratados.',
                'rationale': 'A evidência formal sustenta o controle operacional e permite auditoria posterior.',
                'source_ids': [src_id],
            },
        ],
    }


def test_2h_course_composed_without_generative_ai(tmp_path, monkeypatch):
    # Strictly prove zero LLM / HTTP calls in deterministic mode
    monkeypatch.setattr(httpx.Client, 'send', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('Chamada HTTP/IA proibida no modo sem IA')))

    docs, sources = _unseen_2h_food_allergen_corpus(tmp_path)
    company = SimpleNamespace(id=11, name='Aurora Alimentos Naturais', sector='Indústria de Alimentos', description='Fábrica de barras proteicas e snacks')

    draft, lineage, missing_q = course_builder.compose_course_from_corpus(
        'Elaborar curso completo de 2 horas sobre higienização e controle de alergênicos para operadores',
        docs,
        tmp_path,
        sources=sources,
        company=company,
        guided_answers={'course_audience': 'Operadores e Líderes de Produção'},
        requested_hours=2.0,
    )

    assert draft['duration_hours'] == pytest.approx(2.0)
    assert len(draft['modules']) == 3
    assert len(draft['questions']) >= 4
    assert any('A)' in q['question'] and 'B)' in q['question'] for q in draft['questions'])
    assert draft['visual_theme']['id'] == 'saude_laboratorio'
    lg = draft['learning_graph']
    assert len(lg['modules']) == 3
    assert len(lg['traceability_matrix']) >= 3
    assert all(r['covered'] for r in lg['traceability_matrix'])
    audit = draft['pedagogical_audit']
    assert audit['external_validation_performed'] is False
    assert 'pendente' in audit['pedagogical_review_status']
    assert lineage and missing_q == []


def test_8h_course_both_modes_and_depth_guard_rejects_shallow_8h(tmp_path):
    docs, sources = _unseen_8h_crane_safety_corpus(tmp_path)
    company = SimpleNamespace(id=12, name='Siderúrgica Ventrio Logística', sector='Logística e Movimentação de Cargas', description='Pátio industrial e pontes rolantes')

    # A) 8h WITHOUT AI (corpus composition)
    draft_no_ai, _lin, _mq = course_builder.compose_course_from_corpus(
        'Construir treinamento completo de 8 horas em movimentação de cargas e pontes rolantes',
        docs,
        tmp_path,
        sources=sources,
        company=company,
        guided_answers={'course_audience': 'Operadores de Ponte Rolante e Amarradores'},
        requested_hours=8.0,
    )
    assert draft_no_ai['duration_hours'] == pytest.approx(8.0)
    assert len(draft_no_ai['modules']) == 8
    assert len(draft_no_ai['questions']) >= 12
    assert draft_no_ai['pedagogical_audit']['depth_status'].startswith('adequada')
    assert draft_no_ai['visual_theme']['id'] == 'logistica_operacional'
    assert quality_gate.review_generated(draft_no_ai, sources) == []

    # B) 8h WITH controlled AI (staged Outline -> 8 Units)
    def mock_ai(schema, prompt, unit_srcs, opts, co):
        if schema is course_builder.Outline:
            return {
                'title': 'Movimentação Segura de Cargas e Pontes Rolantes',
                'audience': 'Operadores e Amarradores de Carga',
                'objectives': 'Capacitar operadores e sinaleiros para inspeção, amarração, sinalização e resposta a emergências.',
                'prerequisites': 'Integração de segurança do trabalho',
                'topics': [f'Unidade Técnica {i}: Operação e Controle {i}' for i in range(1, 9)],
                'promotional_text': 'Programa completo de 8 horas com teoria aplicada, estudos de caso e prática em movimentação de cargas.',
                'uncertainties': ['Confirmar modelo específico de ponte rolante da planta.'],
            }, {'model': 'mock-8h-local', 'local': True}
        idx_m = len([c for c in unit_srcs])
        assert 1 <= idx_m <= 8
        return _mock_unit_8h(unit_srcs[0]['id'], prompt.split('"')[1] if '"' in prompt else 'Ponte Rolante'), {'model': 'mock-8h-local', 'local': True}

    draft_ai, meta_ai = course_builder.build_course(
        'Curso completo de 8 horas sobre segurança em ponte rolante e movimentação de cargas',
        sources,
        {},
        company,
        mock_ai,
    )
    assert draft_ai['duration_hours'] == pytest.approx(8.0)
    assert len(draft_ai['modules']) == 8
    assert len(draft_ai['questions']) == 16
    assert draft_ai['pedagogical_audit']['depth_status'].startswith('adequada')
    assert meta_ai['stages'] == 9  # 1 outline + 8 units

    # C) Depth guard MUST reject an 8-hour course made of 8 thin modules summing 480 min
    fake_8h = {
        'title': 'Curso Superficial de 8 Horas',
        'audience': 'Operadores',
        'objectives': 'Apresentar visão rápida sobre movimentação.',
        'prerequisites': 'Nenhum',
        'duration_hours': 8.0,
        'promotional_text': 'Treinamento rápido apresentado como sendo de 8 horas.',
        'modules': [
            {
                'title': f'Módulo Ralo {i}',
                'content': f'Plano de tempo: 60 min.\n\nEste módulo {i} resume rapidamente um tópico geral de movimentação de cargas em poucas palavras apenas para ocupar sessenta minutos na grade horária sem detalhar controles, etapas ou critérios práticos suficientes.',
                'source_ids': [301],
            }
            for i in range(1, 9)
        ],
        'questions': [
            {
                'question': f'Pergunta genérica {i} sobre o tema?',
                'answer': 'Seguir regra geral.',
                'rationale': 'Justificativa curta vinculada ao módulo correspondente.',
                'source_ids': [301],
            }
            for i in range(1, 4)
        ],
        'uncertainties': [],
    }
    shallow_audit = evaluate_pedagogical_coverage(fake_8h, sources)
    assert shallow_audit['depth_status'] == 'insuficiente'
    assert any('Profundidade instrucional insuficiente' in msg for msg in shallow_audit['issues'])
    qg_warns = quality_gate.review_generated(fake_8h, sources)
    assert any('Profundidade instrucional insuficiente' in w for w in qg_warns)
    assert any('Banco de questões insuficiente' in w for w in qg_warns)


def test_8h_checkpoint_recovery_preserves_valid_units_on_failure(tmp_path):
    _docs, sources = _unseen_8h_crane_safety_corpus(tmp_path)
    company = SimpleNamespace(id=13, name='Metalúrgica Delta', sector='Metalurgia Industrial', description='Operações industriais')
    calls: list[str] = []
    checkpoints: list[dict] = []

    def fail_at_unit_4(schema, prompt, unit_srcs, opts, co):
        if schema is course_builder.Outline:
            calls.append('Outline')
            return {
                'title': 'Capacitação Completa em Ponte Rolante (8h)',
                'audience': 'Equipe Industrial',
                'objectives': 'Executar inspeção, amarração, sinalização e controle de riscos em ponte rolante.',
                'prerequisites': 'Integração básica',
                'topics': [f'Tema {i} de Movimentação' for i in range(1, 9)],
                'promotional_text': 'Capacitação completa em 8 módulos para operadores industriais.',
                'uncertainties': [],
            }, {'model': 'mock-ckpt'}
        topic = prompt.split('"')[1]
        calls.append(topic)
        if 'Tema 4 ' in topic:
            raise RuntimeError('Interrupção simulada na unidade 4')
        return _mock_unit_8h(unit_srcs[0]['id'], topic), {'model': 'mock-ckpt'}

    with pytest.raises(RuntimeError, match='unidade 4'):
        course_builder.build_course(
            'Curso de 8 horas em movimentação de cargas',
            sources,
            {},
            company,
            fail_at_unit_4,
            on_checkpoint=checkpoints.append,
        )

    assert len(checkpoints) == 4  # Outline + Units 0, 1, 2
    assert set(checkpoints[-1]['completed_units'].keys()) == {'0', '1', '2'}

    resume_calls: list[str] = []

    def resume_from_unit_4(schema, prompt, unit_srcs, opts, co):
        assert schema is course_builder.Unit, 'Outline não deve ser regerado após checkpoint'
        topic = prompt.split('"')[1]
        assert not any(f'Tema {k} ' in topic for k in (1, 2, 3)), f'Unidade já salva não deve ser regerada: {topic}'
        resume_calls.append(topic)
        return _mock_unit_8h(unit_srcs[0]['id'], topic), {'model': 'mock-ckpt'}

    draft, meta = course_builder.build_course(
        'Curso de 8 horas em movimentação de cargas',
        sources,
        {},
        company,
        resume_from_unit_4,
        checkpoint=checkpoints[-1],
    )
    assert meta['resumed_units'] == 3
    assert len(resume_calls) == 5  # Only Units 3..7 (4..8 in 1-based)
    assert len(draft['modules']) == 8
    assert len(draft['questions']) == 16


def test_course_schedule_xlsx_labels_automatic_time_split_as_estimate():
    course = {
        'title': 'Capacitação sintética',
        'audience': 'Equipe operacional',
        'duration_hours': 2,
        'objectives': ['Identificar o procedimento aplicável'],
        'modules': [{'title': 'Conceitos e prática', 'content': 'Aplicação acompanhada do procedimento.'}],
        'questions': [],
    }
    company = SimpleNamespace(name='Organização de teste')

    workbook = load_workbook(BytesIO(course_schedule_xlsx(course, company)))
    audit_sheet = workbook['Auditoria Pedagógica']

    label = str(audit_sheet['A6'].value).casefold()
    assert 'estimad' in label
    assert 'automaticamente' in label
    assert 'revise' in label


def test_full_deliverables_readers_scorm_subtitles_and_mp4_video(tmp_path):
    docs, sources = _unseen_2h_food_allergen_corpus(tmp_path)
    company = SimpleNamespace(id=14, name='Aurora Alimentos Naturais', sector='Indústria de Alimentos', description='Produção controlada')
    draft, lineage, _ = course_builder.compose_course_from_corpus(
        'Curso de 2 horas sobre alergênicos e higienização',
        docs,
        tmp_path,
        sources=sources,
        company=company,
        guided_answers={'course_audience': 'Operadores'},
        requested_hours=2.0,
    )
    course_res = {
        'tool': 'curso',
        'label': 'Curso 2h Sem IA',
        'data': draft,
        'sources': lineage,
        'disclaimer': 'Rascunho para revisão.',
        'review_state': 'aguardando revisão',
    }
    job = SimpleNamespace(
        id=99,
        status='aguardando revisão',
        request_text='Curso 2h alergênicos',
        steps=['curso'],
        cursor=1,
        results=[course_res],
        options={},
    )

    from sgi.consultation import course_from_result

    course_obj = course_from_result(company, course_res)
    artifacts, report = build_full_course_artifacts(course_obj, company, include_video=True)

    # Consistency & audit
    assert report['consistency_audit']['consistent'] is True
    assert report['pedagogical_audit']['external_validation_performed'] is False

    # 1) DOCX apostila with embedded diagrams (inline_shapes >= 2)
    apo_doc = Docx(BytesIO(artifacts['apostila.docx']))
    assert len(apo_doc.inline_shapes) >= 2
    assert len(apo_doc.paragraphs) >= 15

    # 2) PPTX slides with branding, visual slides AND speaker notes on EVERY slide
    prs = Presentation(BytesIO(artifacts['slides.pptx']))
    assert len(prs.slides) >= 10
    for s in prs.slides:
        assert s.has_notes_slide
        assert s.notes_slide.notes_text_frame.text.strip(), 'Todo slide deve conter notas do instrutor'

    # 3) PDF apostila rendered cleanly via pypdf + pypdfium2
    pdf_bytes = artifacts['apostila.pdf']
    assert len(PdfReader(BytesIO(pdf_bytes)).pages) >= 2
    pdf_doc = pdfium.PdfDocument(pdf_bytes)
    try:
        page = pdf_doc[0]
        try:
            bmp = page.render(scale=1.2)
            try:
                img = bmp.to_pil()
                assert img.width > 500 and img.height > 700
                assert max(ImageStat.Stat(img).stddev) > 10
            finally:
                bmp.close()
        finally:
            page.close()
    finally:
        pdf_doc.close()

    # 4) XLSX 3 sheets
    wb = load_workbook(BytesIO(artifacts['cronograma-plano-de-aula.xlsx']))
    assert wb.sheetnames == ['Cronograma Minuto a Minuto', 'Grafo de Aprendizagem', 'Auditoria Pedagógica']

    # 5) Instructor guide, support guide, promo kit DOCX
    assert len(Docx(BytesIO(artifacts['roteiro-do-instrutor.docx'])).inline_shapes) >= 1
    assert len(Docx(BytesIO(artifacts['material-de-apoio-guia-rapido.docx'])).tables) >= 1
    assert len(Docx(BytesIO(artifacts['kit-divulgacao-multicanal.docx'])).inline_shapes) >= 1

    # 6) PNG diagrams & flyer valid non-blank images
    for png_key in ('grafo-aprendizagem.png', 'distribuicao-carga-horaria.png', 'divulgacao-curso.png'):
        im = Image.open(BytesIO(artifacts[png_key]))
        assert im.width >= 1000 and im.height >= 650
        assert max(ImageStat.Stat(im.convert('RGB')).stddev) > 15

    # 7) Accessible subtitles & transcript
    assert '-->' in artifacts['legendas-acessiveis.srt'].decode('utf-8')
    assert artifacts['legendas-acessiveis.vtt'].decode('utf-8').startswith('WEBVTT')
    assert '[Descrição visual]:' in artifacts['transcricao-acessivel.txt'].decode('utf-8')

    # 8) Valid SCORM 1.2 ZIP with XML manifest & accessible interactive quiz
    with ZipFile(BytesIO(artifacts['pacote-interativo-scorm12.zip'])) as sz:
        assert sz.testzip() is None
        s_names = set(sz.namelist())
        assert {'imsmanifest.xml', 'scorm_api.js', 'index.html'} <= s_names
        root = ET.fromstring(sz.read('imsmanifest.xml'))
        xml_txt = ET.tostring(root, encoding='unicode')
        assert 'ADL SCORM' in xml_txt and '1.2' in xml_txt
        html_txt = sz.read('index.html').decode('utf-8')
        assert 'lang="pt-BR"' in html_txt and 'skip-link' in html_txt and 'gradeQuiz()' in html_txt

    # 9) Real MP4 video assembled when ffmpeg is installed
    if shutil.which('ffmpeg'):
        assert 'video-resumo-curso.mp4' in artifacts
        mp4 = artifacts['video-resumo-curso.mp4']
        assert len(mp4) > 30000
        assert b'ftyp' in mp4[:64]

    # 10) Export via native bundle includes core + new Agent 04 deliverables
    class FakeDB:
        def scalars(self, *a, **kw):
            return []

    zbytes = export_desktop(FakeDB(), job, company)
    with ZipFile(BytesIO(zbytes)) as bz:
        assert bz.testzip() is None
        bnames = set(bz.namelist())
        assert {'01-curso/apostila.docx', '01-curso/slides.pptx', '01-curso/pacote-interativo-scorm12.zip', '01-curso/cronograma-plano-de-aula.xlsx'} <= bnames


def test_desktop_ui_course_review_and_kit_export(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    import time
    from PySide6.QtWidgets import QApplication, QLabel
    import native_main

    app = QApplication.instance() or QApplication([])
    svc = Service(tmp_path / 'sgi_data')
    monkeypatch.setattr(svc, 'discover_ai', lambda: [])

    _docs, _srcs = _unseen_2h_food_allergen_corpus(tmp_path)
    src_file = tmp_path / 'uploads' / 'pop_alergenicos.md'

    cid = svc.add_company('Aurora Alimentos Naturais', sector='Indústria de Alimentos', description='Alimentos e controle sanitário')
    doc_id = svc.import_file(cid, src_file)
    jid = svc.create_job(
        cid,
        'treinamento',
        'Elaborar curso completo de 2 horas sobre higienização e controle de alergênicos',
        [doc_id],
        ai=False,
    )
    deadline = time.monotonic() + 12
    job = None
    while time.monotonic() < deadline:
        job = next(j for j in svc.jobs(cid) if j['id'] == jid)
        if job['status'] in ('aguardando revisão', 'pausado'):
            break
        time.sleep(0.05)
    assert job and job['status'] == 'aguardando revisão', job

    course_id = review.incorporate(svc, cid, jid, 0, 'Consultora Clara')
    assert course_id is not None

    crs_list = review.courses(svc, cid)
    assert len(crs_list) == 1
    assert 'pendente' in crs_list[0]['pedagogical_status']

    win = native_main.Window(svc)
    try:
        win.cid = cid
        win.review_page()
        app.processEvents()
        labels_text = ' | '.join(lbl.text() for lbl in win.findChildren(QLabel))
        assert 'Cursos e capacitações incorporados' in labels_text
        assert 'pendente' in labels_text

        review.record_course_review(
            svc, cid, course_id, 'aprovado pelo instrutor',
            'Carga horária, questões e estudo de caso validados presencialmente.',
            'Instrutor Paulo Mendes',
        )
        updated = review.courses(svc, cid)
        assert updated[0]['pedagogical_status'] == 'aprovado pelo instrutor'
        assert updated[0]['reviewer'] == 'Instrutor Paulo Mendes'

        kit_path = tmp_path / 'kit-completo.zip'
        kit_bytes = review.export_course_kit(svc, cid, course_id, str(kit_path), include_video=False)
        assert kit_path.is_file() and len(kit_bytes) > 5000
        with ZipFile(BytesIO(kit_bytes)) as kz:
            assert {'apostila.docx', 'slides.pptx', 'pacote-interativo-scorm12.zip', 'cronograma-plano-de-aula.xlsx'} <= set(kz.namelist())
    finally:
        win.timer.stop()
        win.pool.waitForDone(2000)
        win.close()
        svc.close()
        app.processEvents()
