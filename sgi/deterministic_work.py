"""Compose reviewable SGI drafts from explicitly supplied structured work inputs."""
from __future__ import annotations

import hashlib
import json
from datetime import date

from pydantic import ValidationError

from .auditing import build_nc_5w2h_drafts
from .consultation import FormDraft, NC5W2HDraft, Procedure, ProcessDraft
from .form_engine import schema_from_lines, validate_schema
from .quality_gate import check_reference_versions, check_unversioned_references


class MissingStructuredInput(ValueError):
    """The work needs valid supplied data before a draft can be composed."""


_SCHEMAS = {
    'formulario': FormDraft,
    'processos': ProcessDraft,
    'nc_5w2h': NC5W2HDraft,
    'procedimento': Procedure,
}
_MISSING_GUIDANCE = {
    'formulario': 'informe o título, os campos, seus tipos e condições de preenchimento.',
    'processos': 'informe os processos, suas entradas, saídas, responsáveis e riscos conhecidos.',
    'nc_5w2h': 'informe o achado, sua evidência e os sete dados da ação proposta.',
    'procedimento': 'forneça as seções revisáveis com as instruções, responsabilidades e registros conhecidos.',
}
_EVIDENCE_ROWS = {
    'processos': 'processes',
    'nc_5w2h': 'findings',
    'procedimento': 'sections',
}


def _parse_input(tool, payload):
    draft = {'uncertainties': [], **payload}
    if tool == 'formulario' and 'schema_lines' in draft:
        if 'fields' in draft:
            raise ValueError('Use fields ou schema_lines para definir os campos.')
        lines = draft.pop('schema_lines')
        if not isinstance(lines, str) or len(lines) > 24_000:
            raise ValueError('schema_lines deve conter até 24.000 caracteres de texto.')
        draft['fields'] = [
            {k: v for k, v in field.items() if k != 'key' and (k != 'section' or v)}
            for field in schema_from_lines(lines)['fields']
        ]
    try:
        return _SCHEMAS[tool].model_validate(draft, strict=True).model_dump()
    except ValidationError as exc:
        issues = exc.errors(include_url=False, include_context=False, include_input=False)
        details = ', '.join(
            f'{".".join(map(str, issue["loc"])) or "insumo"} ({issue["msg"]})'
            for issue in issues[:5]
        )
        raise ValueError(f'Confira os campos do insumo estruturado: {details}') from None


def _process_relationships(processes):
    names = set()
    consumers = {}
    for process in processes:
        name = process['name']
        key = ' '.join(name.casefold().split())
        if key in names:
            raise ValueError('Identifique cada processo com um nome distinto.')
        names.add(key)
        for field in ('inputs', 'outputs', 'risk_hypotheses', 'indicators_suggested'):
            if any(not item for item in process[field]):
                raise ValueError(f'Preencha ou remova os itens vazios em {field}.')
        for item in process['inputs']:
            consumers.setdefault(' '.join(item.casefold().split()), {})[name] = None

    relationships = []
    for process in processes:
        outputs = {' '.join(item.casefold().split()): item for item in process['outputs']}
        for output_key, item in outputs.items():
            for receiver in consumers.get(output_key, {}):
                if receiver != process['name']:
                    relationships.append({
                        'from_process': process['name'],
                        'to_process': receiver,
                        'item': item,
                        'state': 'vínculo candidato por entrada e saída informadas',
                    })
    return relationships


def _check_references(data, rows_key, sources):
    if rows_key:
        overview = {key: value for key, value in data.items() if key != rows_key}
        candidates = [(overview, sources)]
        by_id = {s['id']: s for s in sources}
        for row in data[rows_key]:
            try:
                row_sources = [by_id[ident] for ident in row['source_ids']]
            except KeyError as exc:
                raise ValueError(f'O trecho #{exc.args[0]} não está entre as fontes disponíveis deste trabalho.') from None
            candidates.append((row, row_sources))
    else:
        candidates = [(data, sources)]

    versioned = set()
    unversioned = set()
    for claim, relevant_sources in candidates:
        versioned.update(check_reference_versions(claim, relevant_sources))
        unversioned.update(check_unversioned_references(claim, relevant_sources))
    warnings = []
    if versioned:
        warnings.append('Referências com edição ausente nas fontes vinculadas: ' + ', '.join(sorted(versioned)))
    if unversioned:
        warnings.append('Referências normativas sem respaldo nas fontes vinculadas: ' + ', '.join(sorted(unversioned)))
    return warnings


def compose_work(tool, payload, sources, company):
    """Validate, compose and preserve the origin of a user-supplied draft."""
    if tool not in _SCHEMAS:
        raise ValueError('Composição estruturada indisponível para esta etapa.')
    if not isinstance(payload, dict) or not payload:
        raise MissingStructuredInput(f'{tool}: {_MISSING_GUIDANCE[tool]}')

    try:
        data = _parse_input(tool, payload)
        warnings = _check_references(data, _EVIDENCE_ROWS.get(tool), sources)
        if tool == 'formulario':
            validate_schema(data['fields'])
        if tool == 'processos':
            data['relationships'] = _process_relationships(data['processes'])
        if tool == 'nc_5w2h':
            data.update(build_nc_5w2h_drafts(company, data, sources))
            for action in data['corrective_action_drafts']:
                if action['due_date']:
                    try:
                        date.fromisoformat(action['due_date'])
                    except ValueError:
                        raise ValueError('Informe uma data de prazo válida para a ação 5W2H.') from None
        canonical_input = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except ValueError as exc:
        raise MissingStructuredInput(f'{tool}: {exc}') from None

    return {
        'data': data,
        'review_state': 'requer_correcao' if warnings else 'aguardando revisão',
        'quality_warnings': warnings,
        'quality_gate': {'method': 'composição local', 'attempts': 1, 'retried': False},
        'input_lineage': {
            'kind': 'insumo estruturado fornecido',
            'version': 1,
            'sha256': hashlib.sha256(canonical_input.encode('utf-8')).hexdigest(),
        },
    }
