from types import SimpleNamespace

import pytest

from sgi.form_engine import validate_response, validate_schema


def test_compose_form_retains_conditional_required_fields():
    from sgi.deterministic_work import compose_work

    payload = {
        'title': 'Controle de devoluções',
        'schema_lines': 'Possui devolução? | yesno | obrigatório\n'
                        'Motivo da devolução | textarea | obrigatório | | f_1=sim',
    }
    result = compose_work('formulario', payload, [], SimpleNamespace(id=19))
    assert result['review_state'] == 'aguardando revisão'
    assert result['input_lineage']['kind'] == 'insumo estruturado fornecido'
    assert len(result['input_lineage']['sha256']) == 64
    schema = validate_schema(result['data']['fields'])
    assert validate_response(schema, {'f_1': 'não'}, lambda x: x) == {'f_1': 'não', 'f_2': ''}
    with pytest.raises(ValueError, match='Motivo da devolução'):
        validate_response(schema, {'f_1': 'sim'}, lambda x: x)


def test_invalid_conditional_relationship_is_not_silently_removed():
    from sgi.deterministic_work import MissingStructuredInput, compose_work

    payload = {
        'title': 'Controle de devoluções',
        'schema_lines': 'Detalhe | text | obrigatório | | f_2=sim\n'
                        'Possui devolução? | yesno | obrigatório',
    }
    with pytest.raises(MissingStructuredInput, match='campo anterior'):
        compose_work('formulario', payload, [], SimpleNamespace(id=19))


def test_process_map_links_only_explicit_matching_inputs_and_outputs():
    from sgi.deterministic_work import compose_work

    source = {'id': 14, 'document_id': 31, 'text': 'Os pedidos liberados seguem para a expedição.'}
    payload = {
        'processes': [
            {
                'name': 'Validação logística',
                'purpose': 'Conferir os pedidos antes da liberação para a expedição.',
                'inputs': ['Pedido recebido'],
                'outputs': ['Pedido liberado'],
                'responsible_hypothesis': 'Conferente',
                'risk_hypotheses': ['Endereço de entrega ausente'],
                'indicators_suggested': ['Pedidos com endereço completo'],
                'source_ids': [14],
            },
            {
                'name': 'Expedição',
                'purpose': 'Conferir e entregar a documentação ao transportador.',
                'inputs': ['PEDIDO LIBERADO'],
                'outputs': ['Carregamento registrado'],
                'responsible_hypothesis': 'Transportador',
                'risk_hypotheses': ['Divergência na contagem de volumes'],
                'indicators_suggested': [],
                'source_ids': [],
            },
        ],
    }
    result = compose_work('processos', payload, [source], SimpleNamespace(id=19))
    assert result['review_state'] == 'aguardando revisão'
    assert result['data']['processes'][0]['source_ids'] == [14]
    assert result['data']['relationships'] == [
        {
            'from_process': 'Validação logística',
            'to_process': 'Expedição',
            'item': 'Pedido liberado',
            'state': 'vínculo candidato por entrada e saída informadas',
        },
    ]


def test_action_plan_uses_supplied_owner_due_date_and_evidence():
    from sgi.deterministic_work import compose_work

    payload = {
        'findings': [{
            'title': 'Rastreabilidade de volumes',
            'description': 'O lote inspecionado não tinha identificação no formulário de saída.',
            'kind': 'observação',
            'severity': 'média',
            'criterion': 'Controle interno de remessas',
            'evidence_summary': 'Registro de saída do lote sem código.',
            'source_ids': [14],
            'root_cause_hypothesis': 'Confirmar a origem da divergência na revisão.',
            'action_5w2h': {
                'what': 'Adicionar código de lote ao registro.',
                'why': 'Permitir a conferência pela expedição.',
                'where': 'Área de expedição',
                'when': 'Até 15/12/2026',
                'who': 'Coordenação logística',
                'how': 'Adicionar a coluna e conferir um lote-piloto.',
                'how_much': 'Dois turnos de trabalho',
            },
        }],
    }
    sources = [{'id': 14, 'document_id': 31, 'text': 'Registro de saída do lote sem código.'}]
    result = compose_work('nc_5w2h', payload, sources, SimpleNamespace(id=19))
    finding = result['data']['finding_drafts'][0]
    action = result['data']['corrective_action_drafts'][0]
    assert (finding['company_id'], finding['document_id'], finding['source_ids']) == (19, 31, [14])
    assert (action['owner'], action['due_date'], action['how_much']) == (
        'Coordenação logística', '2026-12-15', 'Dois turnos de trabalho'
    )
    assert action['status'] == 'planejada'


@pytest.mark.parametrize('source_ids', [[777], ['14'], [True]])
def test_only_typed_references_to_available_evidence_are_accepted(source_ids):
    from sgi.deterministic_work import MissingStructuredInput, compose_work

    payload = {
        'title': 'Procedimento de entrega',
        'sections': [
            {
                'heading': heading,
                'text': 'Registrar os volumes no sistema informado pelo consultor.',
                'source_ids': source_ids,
            }
            for heading in ('Finalidade', 'Abrangência', 'Registros', 'Revisão')
        ],
    }
    with pytest.raises(MissingStructuredInput, match='source_ids|trecho'):
        compose_work('procedimento', payload, [{'id': 14}], SimpleNamespace(id=19))


def test_supplied_procedure_cannot_self_authorize_a_normative_claim():
    from sgi.deterministic_work import compose_work

    payload = {
        'title': 'Conservação de registros',
        'sections': [
            {
                'heading': heading,
                'text': body,
                'source_ids': [],
            }
            for heading, body in [
                ('Finalidade', 'Organizar os registros de remessa nos arquivos da operação.'),
                ('Abrangência', 'Conferir o setor informado para cada registro da operação.'),
                ('Registros', 'Verificar se o arquivo contém o número da expedição.'),
                ('Revisão', 'O formato é obrigatório e será mantido conforme NR-17.'),
            ]
        ],
    }
    result = compose_work('procedimento', payload, [], SimpleNamespace(id=19))
    assert result['review_state'] == 'requer_correcao'
    assert any('NR-17' in warning for warning in result['quality_warnings'])


@pytest.mark.parametrize('tool', ['formulario', 'processos', 'procedimento', 'nc_5w2h'])
def test_missing_input_requires_specific_followup(tool):
    from sgi.deterministic_work import MissingStructuredInput, compose_work

    with pytest.raises(MissingStructuredInput) as problem:
        compose_work(tool, None, [], SimpleNamespace(id=19))
    assert tool in str(problem.value)
