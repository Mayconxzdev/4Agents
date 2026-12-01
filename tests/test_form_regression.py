from io import BytesIO
from types import SimpleNamespace

import pytest
from docx import Document
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from sgi import consultation
from sgi.form_engine import order_generated_fields, validate_response, validate_schema
from sgi.models import Base, Company, FormTemplate
from sgi.native_exports import form_doc


def test_generated_forward_condition_becomes_executable(tmp_path, monkeypatch):
    def model_answer(schema, prompt, sources, options, company):
        output = schema.model_validate({
            'title': 'Registro de temperatura',
            'fields': [
                {'label': 'Temperatura em °C', 'type': 'number', 'required': True,
                 'condition': {'field': 'f_3', 'equals': 'Medição concluída'}},
                {'label': 'Local de coleta', 'type': 'text', 'required': True},
                {'label': 'Estado da medição', 'type': 'choice', 'required': True,
                 'options': ['Medição concluída', 'Aguardando']},
                {'label': 'Houve desvio', 'type': 'yesno', 'required': True},
                {'label': 'Justificativa', 'type': 'textarea', 'required': True,
                 'condition': {'field': 'f_4', 'equals': 'sim'}},
            ],
            'uncertainties': [],
        })
        return output.model_dump(), {'provider': 'simulated', 'local': True}

    monkeypatch.setattr(consultation, 'call_model', model_answer)
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        company = Company(name='Serviço de calibração')
        db.add(company)
        db.flush()
        job = SimpleNamespace(
            request_text='Crie o registro da coleta e dos desvios de temperatura.',
            options={'native_context': True},
        )
        result = consultation.run_tool(db, company, job, 'formulario', tmp_path)
        assert result['review_state'] == 'aguardando revisão'
        assert result['quality_gate']['attempts'] == 1

        form_id = consultation.materialize_draft(db, company, job, result)
        form = db.get(FormTemplate, form_id)
        fields = form.schema['fields']
        assert [f['label'] for f in fields] == [
            'Estado da medição', 'Temperatura em °C', 'Local de coleta', 'Houve desvio', 'Justificativa',
        ]
        hidden = validate_response(
            form.schema, {'f_1': 'Aguardando', 'f_2': '20', 'f_3': 'Câmara A', 'f_4': 'não'}, None,
        )
        assert hidden['f_2'] == ''
        assert hidden['f_5'] == ''
        completed = validate_response(form.schema, {
            'f_1': 'Medição concluída', 'f_2': '21,5', 'f_3': 'Câmara A',
            'f_4': 'sim', 'f_5': 'Termômetro substituído',
        }, None)
        assert completed['f_2'] == 21.5
        assert completed['f_5'] == 'Termômetro substituído'
        with pytest.raises(ValueError, match='Campo obrigatório: Temperatura'):
            validate_response(form.schema, {'f_1': 'Medição concluída'}, None)


@pytest.mark.parametrize(
    ('condition', 'controller_type', 'expected_error'),
    [
        ({'field': 'f_1', 'equals': 'sim'}, 'yesno', 'autorreferente'),
        ({'field': 'f_3', 'equals': 'sim'}, 'yesno', 'inexistente'),
        ({'field': 'f_2', 'equals': 'sim'}, 'text', 'campo anterior de escolha'),
        ({'field': 'f_2', 'equals': 'talvez'}, 'yesno', 'valor de condição inválido'),
    ],
)
def test_generated_invalid_conditions_remain_blocked(condition, controller_type, expected_error):
    fields = [
        {'label': 'Houve avaria', 'type': 'yesno', 'required': True, 'condition': condition},
        {'label': 'Peça recolhida', 'type': controller_type, 'required': True},
    ]
    with pytest.raises(ValueError, match=expected_error):
        order_generated_fields(fields)


def test_manual_schema_still_rejects_forward_reference():
    fields = [
        {'label': 'Houve avaria', 'type': 'yesno', 'required': True,
         'condition': {'field': 'f_2', 'equals': 'sim'}},
        {'label': 'Peça recolhida', 'type': 'yesno', 'required': True},
    ]
    with pytest.raises(ValueError, match='campo anterior de escolha'):
        validate_schema(fields)


def test_generated_yesno_redundancy_preserves_visibility():
    fields = [
        {'label': 'Houve desvio', 'type': 'yesno', 'required': True, 'options': ['Não', 'Sim']},
        {'label': 'Causa observada', 'type': 'textarea', 'required': True,
         'condition': {'field': 'f_1', 'equals': 'Sim'}},
    ]
    schema = validate_schema(order_generated_fields(fields))
    assert validate_response(schema, {'f_1': 'não', 'f_2': 'oculto'}, None)['f_2'] == ''
    assert validate_response(schema, {'f_1': 'sim', 'f_2': 'diferença de lote'}, None)['f_2'] == 'diferença de lote'
    fields[0]['options'] = ['Sim', 'Parcial']
    with pytest.raises(ValueError, match='opções só são aceitas'):
        order_generated_fields(fields)


def test_single_field_draft_can_be_materialized(tmp_path):
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        company = Company(name='Serviço de calibração')
        db.add(company)
        db.flush()
        result = {
            'tool': 'formulario',
            'review_state': 'aguardando revisão',
            'data': {
                'title': 'Registro de data',
                'fields': [{'label': 'Data do registro', 'type': 'date', 'required': True}],
                'uncertainties': [],
            },
        }
        form_id = consultation.materialize_draft(db, company, None, result)
        form = db.get(FormTemplate, form_id)
        assert validate_response(form.schema, {'f_1': '2026-12-01'}, None) == {'f_1': '2026-12-01'}


def test_export_explains_condition_with_the_question_label():
    draft = {'fields': [
        {'label': 'Houve desvio na medição?', 'type': 'yesno', 'required': True, 'section': 'Medição'},
        {'label': 'Informe a causa', 'type': 'textarea', 'required': True, 'section': 'Ajuste',
         'condition': {'field': 'f_1', 'equals': 'sim'}},
    ]}
    doc = Document(BytesIO(form_doc(draft)))
    cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
    assert 'Informe a causa *\nPreencha se a resposta para “Houve desvio na medição?” for “sim”.' in cells
    assert all('f_1' not in cell for cell in cells)
