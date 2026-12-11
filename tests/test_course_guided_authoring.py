"""Guia de autoria manual de curso: sem geração de conteúdo fictício."""
import re

import pytest

from sgi.course_builder import (
    CourseMaterialError, guided_course_material, compose_course_from_documents, hours_requested,
)
from sgi.course_pedagogy import build_instructor_guide_and_support, evaluate_pedagogical_coverage
from sgi.documents import _build_minute_schedule


def sample_module(title: str, minutes: int) -> dict:
    return {
        'title': title,
        'minutes': minutes,
        'learning_objectives': ['Comparar registros e explicar a decisão tomada'],
        'content': (
            'O instrutor apresenta o procedimento autorizado. '
            'O participante observa código, revisão, responsável e a evidência correspondente. '
            'As conclusões devem ser registradas no formulário controlado. ' * 8
        ),
        'practical_exercise': 'Conferir duas revisões e registrar a referência utilizada.',
        'exercise_rubric': 'A decisão referencia o documento correto e descreve os campos observados.',
        'case_study': '',
        'questions': [
            {'question': 'Como identificar o documento correto? A) Nome do arquivo B) Código e revisão C) Tamanho D) Data de cópia',
             'answer': 'B) Conferindo código e revisão com a fonte controlada.',
             'rationale': 'O nome do arquivo, isoladamente, não determina a revisão válida.'},
            {'question': 'O que registrar quando uma informação estiver ausente?',
             'answer': 'A ausência e a providência de verificação.',
             'rationale': 'A falta de dado não deve ser substituída por uma suposição.'},
        ],
    }


def test_guided_plan_is_valid_authorized_course_material():
    data = guided_course_material(
        title='Conferência de registros internos',
        audience='Equipe de apoio documental',
        objectives='Conferir as revisões de documentos e registrar divergências com rastreabilidade.',
        minutes=120,
        modules=[sample_module('Identificar revisões', 45), sample_module('Comunicar divergências', 75)],
    )
    assert data['kind'] == 'portal-sgi-course-v1'
    assert [unit['minutes'] for unit in data['modules']] == [45, 75]
    assert len(data['modules'][0]['questions']) == 2
    assert 'A confirmar' in data['prerequisites']


def test_guided_plan_rejects_duration_mismatch():
    with pytest.raises(CourseMaterialError, match='durações'):
        guided_course_material(
            title='Conferência de registros internos',
            audience='Equipe de apoio documental',
            objectives='Conferir as revisões de documentos e registrar divergências com rastreabilidade.',
            minutes=120,
            modules=[sample_module('Módulo A', 30), sample_module('Módulo B', 45)],
        )


def test_guided_plan_rejects_shallow_unanswered_questions():
    m1, m2 = sample_module('Módulo A', 60), sample_module('Módulo B', 60)
    m1['questions'] = []
    m2['questions'] = []
    with pytest.raises(CourseMaterialError, match='três questões'):
        guided_course_material(
            title='Conferência de registros internos',
            audience='Equipe de apoio documental',
            objectives='Conferir as revisões de documentos e registrar divergências com rastreabilidade.',
            minutes=120, modules=[m1, m2],
        )

def test_request_in_minutes_keeps_half_hour_workshop_duration():
    assert hours_requested('Prepare um treinamento de 30 minutos sobre conferência documental') == 0.5


@pytest.mark.parametrize('duration, minutes', [(0.5, [15, 15]), (2, [45, 75]), (8, [59, 61] * 4)])
def test_instructor_steps_fit_each_module(duration, minutes):
    data = {
        'duration_hours': duration,
        'modules': [
            {'title': f'Módulo {i}', 'content': f'Plano de tempo: {n} min.\n\nConteúdo de treino.'}
            for i, n in enumerate(minutes, 1)
        ],
    }
    from sgi.course_pedagogy import build_learning_graph
    guides = build_instructor_guide_and_support(data, build_learning_graph(data))
    for n, unit in zip(minutes, guides['instructor_guide']['unit_guides'], strict=True):
        steps = [int(re.search(r'\((\d+) min\)', step)[1]) for step in unit['facilitation_steps']]
        assert sum(steps) == n
        assert all(mins > 0 for mins in steps)


def test_half_hour_unstructured_schedule_does_not_inflate_clock():
    rows = _build_minute_schedule([{'title': 'Exercício A'}, {'title': 'Exercício B'}], 0.5)
    assert sum(int(row[2].split()[0]) for row in rows) == 30
    assert all(int(row[2].split()[0]) > 0 for row in rows)


def test_guided_practical_course_allows_authorized_open_ended_assessment():
    module_a, module_b = sample_module('Conferência de código', 15), sample_module('Registro de erro', 15)
    module_a['questions'][0]['question'] = 'Qual o critério para identificar o procedimento correto?'
    module_b['questions'][0]['question'] = 'Como verificar a revisão atualmente indicada no cadastro?'
    data = guided_course_material(
        title='Conferência de documentos', audience='Equipe de arquivo',
        objectives='Validar o código do procedimento e registrar divergências de revisão.',
        minutes=30, modules=[module_a, module_b],
    )
    questions = [q for module in data['modules'] for q in module['questions']]
    graph = {'modules': [
        {'minutes': 15, 'source_ids': [1], 'has_practice': True, 'word_count': 140},
        {'minutes': 15, 'source_ids': [2], 'has_practice': True, 'word_count': 140},
    ]}
    audit = evaluate_pedagogical_coverage({'duration_hours': 0.5, 'questions': questions}, learning_graph=graph)
    assert audit['essay_questions'] == len(questions)
    assert audit['depth_status'].startswith('adequada')


def test_guided_course_preserves_short_identifier_as_answer():
    first, second = sample_module('Leitura de código', 15), sample_module('Revisão do registro', 15)
    first['questions'][0] = {
        'question': 'Qual o código efetivamente conferido?',
        'answer': 'S99',
        'rationale': 'O registro de bancada identifica este código como conferido.',
    }
    data = guided_course_material(
        title='Conferência de códigos', audience='Equipe de arquivo',
        objectives='Validar código e registrar divergências com rastreabilidade.',
        minutes=30, modules=[first, second],
    )
    assert data['modules'][0]['questions'][0]['answer'] == 'S99'


def test_guided_course_preserves_instructor_prerequisites():
    data = guided_course_material(
        title='Conferência de códigos', audience='Equipe de arquivo',
        objectives='Validar código e registrar divergências com rastreabilidade.',
        minutes=30, modules=[sample_module('Leitura', 15), sample_module('Revisão', 15)],
        prerequisites='Saber localizar o registro autorizado de conferência.',
    )
    assert data['prerequisites'] == 'Saber localizar o registro autorizado de conferência.'


def test_structured_course_has_audit_for_professional_review(tmp_path):
    from hashlib import sha256
    import json
    from types import SimpleNamespace

    data = guided_course_material(
        title='Conferência de registros internos',
        audience='Equipe de apoio documental',
        objectives='Conferir as revisões de documentos e registrar divergências com rastreabilidade.',
        minutes=120,
        modules=[sample_module('Identificar revisões', 45), sample_module('Comunicar divergências', 75)],
    )
    upload = tmp_path / 'uploads'
    upload.mkdir()
    raw = json.dumps(data, ensure_ascii=False).encode('utf-8')
    (upload / 'curso.txt').write_bytes(raw)
    doc = SimpleNamespace(
        id=1, filename='curso.txt', storage_name='curso.txt', title='Plano autorizado',
        sha256=sha256(raw).hexdigest(), edition='2026-12', confidentiality='local',
    )
    company = SimpleNamespace(name='Empresa Fictícia', sector='Escritório', description='Controle documental')
    course, sources = compose_course_from_documents(
        'Treinamento de 2 horas sobre conferência documental', [doc], tmp_path, company=company
    )
    assert course['pedagogical_audit'].get('depth_status')
    assert course['learning_graph']
    assert len(course['modules']) == 2
    assert len(sources) == 2

