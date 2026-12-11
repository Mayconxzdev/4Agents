"""A selected training plan can be composed and exported locally."""
import hashlib
from io import BytesIO
import json
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document

from sgi import course_builder
from sgi.course_exports import instructor_guide_docx
from sgi.job_export import export_bundle


def _write_plan(folder, *, changes=None, with_marker=True):
    uploads = folder / 'uploads'
    uploads.mkdir(exist_ok=True)
    subject = 'Recebimento de amostras em laboratório'
    data = {
        'kind': 'portal-sgi-course-v1' if with_marker else 'manual-interno',
        'title': subject,
        'audience': 'Recepcionistas do laboratório',
        'objectives': 'Identificar a amostra recebida e registrar uma divergência de acondicionamento.',
        'prerequisites': 'Familiaridade com o registro de recepção.',
        'promotional_text': 'Prática orientada para recepcionar amostras e documentar divergências no balcão.',
        'modules': [
            {
                'title': 'Identificação no balcão',
                'minutes': 35,
                'learning_objectives': ['Conferir a identificação na etiqueta e na solicitação.'],
                'content': 'A equipe lê o código da etiqueta, confere a solicitação e registra o horário informado pelo sistema.',
                'practical_exercise': 'Compare duas etiquetas com as respectivas solicitações.',
                'exercise_rubric': 'A identificação deve ser conferida pelos dois registros.',
                'case_study': 'No exercício didático um frasco íntegro chega com etiqueta ilegível.',
                'questions': [
                    {
                        'question': 'Quais registros precisam ser comparados?',
                        'answer': 'Etiqueta e solicitação.',
                        'rationale': 'A comparação verifica a correspondência antes de registrar o recebimento.',
                    },
                    {
                        'question': 'Qual horário se registra na recepção?',
                        'answer': 'O indicado pelo sistema local.',
                        'rationale': 'O roteiro instrui registrar o horário informado pelo sistema.',
                    },
                ],
            },
            {
                'title': 'Registro de divergência',
                'minutes': 85,
                'learning_objectives': ['Registrar a condição observada e encaminhar o caso.'],
                'content': 'Quando houver divergência, a equipe descreve a condição observada no registro e encaminha o caso à supervisão.',
                'practical_exercise': 'Registre a presença de uma fissura na caixa de transporte.',
                'exercise_rubric': 'A descrição deve identificar onde foi observada a fissura.',
                'questions': [
                    {
                        'question': 'A quem se encaminha o registro da divergência?',
                        'answer': 'À supervisão.',
                        'rationale': 'O fluxo fornecido atribui a revisão da divergência à supervisão.',
                    },
                ],
            },
        ],
    }
    if changes:
        changes(data)
    raw = json.dumps(data, ensure_ascii=False).encode('utf-8')
    (uploads / 'estrutura.txt').write_bytes(raw)
    return SimpleNamespace(
        id=9, filename='estrutura.txt', storage_name='estrutura.txt', title=subject,
        sha256=hashlib.sha256(raw).hexdigest(), edition='Rev 3', confidentiality='local',
    )


def test_selected_course_composition_keeps_durations_provenance_and_export(tmp_path):
    doc = _write_plan(tmp_path)
    company = SimpleNamespace(id=1, name='Laboratório didático')
    draft, sources = course_builder.compose_course_from_documents(
        'Preparar curso de 2 horas para o laboratório.', [doc], tmp_path, company=company,
    )

    assert draft['duration_hours'] == 2
    assert [m['title'] for m in draft['modules']] == ['Identificação no balcão', 'Registro de divergência']
    assert '35 min' in draft['modules'][0]['content']
    assert '85 min' in draft['modules'][1]['content']
    assert draft['questions'][2]['answer'] == 'À supervisão.'
    assert draft['questions'][2]['source_ids'] == [sources[1]['id']]
    assert [(s['location'], s['document_id'], s['sha256'], s['edition']) for s in sources] == [
        ('/modules/0', 9, doc.sha256, 'Rev 3'), ('/modules/1', 9, doc.sha256, 'Rev 3'),
    ]
    result = {
        'tool': 'curso', 'label': 'Composição de curso', 'data': draft, 'sources': sources,
        'disclaimer': 'Rascunho para revisão.',
    }
    job = SimpleNamespace(
        id=1, status='aguardando revisão', request_text='Preparar curso de 2 horas para o laboratório.',
        steps=['curso'], cursor=1, results=[result], options={},
    )
    with ZipFile(BytesIO(export_bundle(job, company))) as bundle:
        assert bundle.testzip() is None
        docx = Document(BytesIO(bundle.read('01-curso/apostila.docx')))
        schedule = Document(BytesIO(bundle.read('01-curso/plano-de-aula.docx')))
        exercises = Document(BytesIO(bundle.read('01-curso/caderno-exercicios.docx')))
    instructor = Document(BytesIO(instructor_guide_docx(draft, company)))
    lines = '\n'.join(p.text for p in docx.paragraphs)
    assert 'A equipe lê o código da etiqueta' in lines
    cells = [cell.text for table in docx.tables for row in table.rows for cell in row.cells]
    assert any('Rev 3' in cell for cell in cells)
    assert 'Estudo de Caso Hipotético' not in '\n'.join(cells)
    schedule_rows = [[cell.text for cell in row.cells] for table in schedule.tables for row in table.rows]
    assert any(row[:3] == ['00:00', '00:35', '35 min'] for row in schedule_rows)
    assert any(row[:3] == ['00:35', '02:00', '85 min'] for row in schedule_rows)
    exercise_text = '\n'.join(cell.text for table in exercises.tables for row in table.rows for cell in row.cells)
    assert 'um frasco íntegro' in exercise_text
    assert 'a equipe identificou registros incompletos' not in exercise_text
    teacher_only_answer = 'A descrição deve identificar onde foi observada a fissura.'
    assert teacher_only_answer not in exercise_text
    instructor_text = '\n'.join(p.text for p in instructor.paragraphs) + '\n' + '\n'.join(
        cell.text for table in instructor.tables for row in table.rows for cell in row.cells
    )
    assert teacher_only_answer in instructor_text


def test_generic_attachment_is_not_promoted_to_teaching_content(tmp_path):
    doc = _write_plan(tmp_path, with_marker=False)
    with pytest.raises(course_builder.CourseMaterialError, match='material didático estruturado'):
        course_builder.compose_course_from_documents('Criar curso sobre recepção.', [doc], tmp_path)


def test_duration_disagreement_does_not_stretch_approved_material(tmp_path):
    doc = _write_plan(tmp_path)
    with pytest.raises(course_builder.CourseMaterialError, match='120 minutos.*480 minutos'):
        course_builder.compose_course_from_documents('Criar curso de 8 horas.', [doc], tmp_path)


def test_manifest_rejects_missing_practical_assessment_criteria(tmp_path):
    doc = _write_plan(tmp_path, changes=lambda data: data['modules'][0].pop('exercise_rubric'))
    with pytest.raises(course_builder.CourseMaterialError, match='modules.0.exercise_rubric'):
        course_builder.compose_course_from_documents('Criar curso de 2 horas.', [doc], tmp_path)
