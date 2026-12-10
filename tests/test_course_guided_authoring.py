"""Guia de autoria manual de curso: sem geração de conteúdo fictício."""
import pytest

from sgi.course_builder import (
    CourseMaterialError, guided_course_material, compose_course_from_documents,
)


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

