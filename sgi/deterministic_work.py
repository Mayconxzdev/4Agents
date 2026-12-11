"""Compose and automatically derive reviewable SGI drafts without generative AI.

Supports two deterministic paths:
1. `compose_work`: validates and composes explicitly supplied structured inputs.
2. `derive_work`: extracts structures directly from common business documents
   (PDF, DOCX, XLSX, CSV, MD, TXT), prior job results (`job_ctx`), enterprise
   memory, and simple guided answers — never inventing unsupported facts.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .auditing import build_nc_5w2h_drafts
from .consultation import FormDraft, NC5W2HDraft, Procedure, ProcessDraft
from .document_extractor import extract_corpus, match_source_id, mine_process_dfg
from .evidence import normalize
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
    'formulario': 'anexe um checklist/requisito ou informe os campos desejados.',
    'processos': 'anexe documentos operacionais, planilhas SIPOC ou logs de atividades para extrair os processos.',
    'nc_5w2h': 'anexe registros de não conformidades/inspeções ou execute auditoria/NRs antes do plano 5W2H.',
    'procedimento': 'anexe o procedimento, manual ou instrução existente em PDF, Word, Markdown ou texto.',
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


def _check_references(data, rows_key, sources, *, authorized: str = ''):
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
        versioned.update(check_reference_versions(claim, relevant_sources, authorized))
        unversioned.update(check_unversioned_references(claim, relevant_sources, authorized))
    warnings = []
    if versioned:
        warnings.append('Referências com edição ausente nas fontes vinculadas: ' + ', '.join(sorted(versioned)))
    if unversioned:
        warnings.append('Referências normativas sem respaldo nas fontes vinculadas: ' + ', '.join(sorted(unversioned)))
    return warnings


def compose_work(tool, payload, sources, company, *, authorized: str = ''):
    """Validate, compose and preserve the origin of a user-supplied draft."""
    if tool not in _SCHEMAS:
        raise ValueError('Composição estruturada indisponível para esta etapa.')
    if not isinstance(payload, dict) or not payload:
        raise MissingStructuredInput(f'{tool}: {_MISSING_GUIDANCE[tool]}')

    try:
        data = _parse_input(tool, payload)
        warnings = _check_references(data, _EVIDENCE_ROWS.get(tool), sources, authorized=authorized)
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


def _split_items(raw: str, *, max_items: int = 8, max_len: int = 160) -> list[str]:
    if not raw:
        return []
    parts = re.split(r'[;\n•]+|(?:\s+/\s+)', str(raw))
    out: list[str] = []
    seen = set()
    for p in parts:
        cleaned = ' '.join(p.strip(' -–—*').split())
        if len(cleaned) < 2:
            continue
        cleaned = cleaned[:max_len]
        key = normalize(cleaned)
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
        if len(out) >= max_items:
            break
    return out


def _pick_col(headers: list[str], pattern: str) -> str | None:
    return next((h for h in headers if re.search(pattern, normalize(h))), None)


def _kv_lookup(kv_pairs: list[dict[str, Any]], pattern: str) -> tuple[str, int | None]:
    for item in kv_pairs:
        if re.search(pattern, item.get('key_norm') or ''):
            return item['value'], item.get('source_id')
    return '', None


def _default_source_ids(sources: list[dict[str, Any]], *candidate_ids: int | None) -> list[int]:
    valid = {s['id'] for s in sources}
    chosen = [sid for sid in candidate_ids if sid in valid]
    if chosen:
        return list(dict.fromkeys(chosen))
    return [sources[0]['id']] if sources else []


def _ensure_min_len(text: str, min_len: int, fallback_suffix: str) -> str:
    txt = ' '.join((text or '').split()).strip()
    if len(txt) >= min_len:
        return txt
    combined = f'{txt} — {fallback_suffix}'.strip(' —') if txt else fallback_suffix
    return combined[:max(min_len, len(combined))]


def _question(key: str, label: str, reason: str, *, field_type: str = 'text', default: str = '', options: list[str] | None = None) -> dict[str, Any]:
    return {
        'key': key,
        'label': label,
        'reason': reason,
        'field_type': field_type,
        'default': default,
        'options': options or [],
    }


def _derive_processes(
    corpus: dict[str, Any],
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    guided = guided_answers or {}
    processes_by_key: dict[str, dict[str, Any]] = {}
    extra_relationships: list[dict[str, Any]] = []
    gaps: list[str] = []
    missing_questions: list[dict[str, Any]] = []
    default_owner = str(guided.get('process_owner') or '').strip()

    def add_process(
        name: str,
        owner: str = '',
        inputs: list[str] | None = None,
        outputs: list[str] | None = None,
        risks: list[str] | None = None,
        indicators: list[str] | None = None,
        source_ids: list[int] | None = None,
    ):
        clean_name = ' '.join((name or '').split()).strip()[:140]
        if len(clean_name) < 3:
            return
        k = ' '.join(clean_name.casefold().split())
        sids = _default_source_ids(sources, *(source_ids or []))
        if k in processes_by_key:
            existing = processes_by_key[k]
            for fld, vals in (('inputs', inputs), ('outputs', outputs), ('risk_hypotheses', risks), ('indicators_suggested', indicators)):
                for v in (vals or []):
                    if v and v not in existing[fld] and len(existing[fld]) < 12:
                        existing[fld].append(v[:160])
            for sid in sids:
                if sid not in existing['source_ids']:
                    existing['source_ids'].append(sid)
            if owner and existing['responsible_hypothesis'] == 'A confirmar na revisão':
                existing['responsible_hypothesis'] = owner[:180]
            return
        purpose_text = _ensure_min_len(
            f'Execução e controle do processo "{clean_name}" conforme registros e documentos autorizados de {getattr(company, "name", "a empresa")}.',
            20,
            'Validar finalidade e escopo operacional na revisão.',
        )[:1000]
        processes_by_key[k] = {
            'name': clean_name,
            'purpose': purpose_text,
            'inputs': [x[:160] for x in (inputs or []) if x][:12],
            'outputs': [x[:160] for x in (outputs or []) if x][:12],
            'responsible_hypothesis': (owner or default_owner or 'A confirmar na revisão')[:180],
            'risk_hypotheses': [x[:200] for x in (risks or []) if x][:12],
            'indicators_suggested': [x[:160] for x in (indicators or []) if x][:12],
            'source_ids': sids,
        }

    # 1. Process / SIPOC tables
    for tbl in corpus['tables']:
        if tbl['kind'] == 'process':
            headers = tbl['headers']
            name_col = _pick_col(headers, r'\b(processo|macroprocesso|atividade|etapa|nome)\b') or headers[0]
            owner_col = _pick_col(headers, r'\b(responsavel|dono|area|setor|gestor|equipe)\b')
            in_col = _pick_col(headers, r'\b(entrada|input|insumo|fornecedor)\b')
            out_col = _pick_col(headers, r'\b(saida|output|entrega|produto|registro|cliente)\b')
            risk_col = _pick_col(headers, r'\b(risco|perigo|falha|desvio)\b')
            ind_col = _pick_col(headers, r'\b(indicador|kpi|meta|metrica)\b')
            for row in tbl['rows'][:20]:
                add_process(
                    row.get(name_col, ''),
                    owner=row.get(owner_col, '') if owner_col else '',
                    inputs=_split_items(row.get(in_col, '')) if in_col else [],
                    outputs=_split_items(row.get(out_col, '')) if out_col else [],
                    risks=_split_items(row.get(risk_col, '')) if risk_col else [],
                    indicators=_split_items(row.get(ind_col, '')) if ind_col else [],
                    source_ids=[tbl.get('source_id')],
                )
        elif tbl['kind'] == 'event_log':
            mined = mine_process_dfg(tbl)
            for act in mined['activities']:
                add_process(
                    act['name'],
                    owner=act['owner'],
                    inputs=act['inputs'],
                    outputs=act['outputs'],
                    source_ids=[act.get('source_id')],
                )
            extra_relationships.extend(mined['relationships'])

    # 2. Sections describing processes / operational workflows
    for sec in corpus['sections']:
        kv = {normalize(k): v for k, v in (sec.get('kv_pairs') or {}).items()}
        has_process_kv = any(re.search(r'\b(entrada|insumo|saida|entrega|responsavel|risco|indicador|dono)\b', k) for k in kv)
        heading_is_proc = bool(re.search(r'\b(processo|etapa|fluxo|operac|inspec|recebimento|expedicao|compras|vendas|manutenc|atendimento|producao|montagem|qualidade|calibrac)\b', normalize(sec['heading'])))
        if has_process_kv or (heading_is_proc and (sec['paragraphs'] or sec['bullets'])):
            inputs = []
            outputs = []
            risks = []
            indicators = []
            owner = ''
            for k, v in kv.items():
                if re.search(r'\b(entrada|insumo)\b', k):
                    inputs.extend(_split_items(v))
                elif re.search(r'\b(saida|entrega|registro)\b', k):
                    outputs.extend(_split_items(v))
                elif re.search(r'\b(responsavel|dono|gestor|setor|area)\b', k):
                    owner = v
                elif re.search(r'\b(risco|perigo|falha)\b', k):
                    risks.extend(_split_items(v))
                elif re.search(r'\b(indicador|kpi|meta)\b', k):
                    indicators.extend(_split_items(v))
            if not outputs and sec['bullets']:
                outputs = [b[:160] for b in sec['bullets'][:3]]
            if not inputs and sec['paragraphs']:
                inputs = [f'Demanda documentada em {sec["heading"][:110]}']
            add_process(
                sec['heading'],
                owner=owner,
                inputs=inputs,
                outputs=outputs,
                risks=risks,
                indicators=indicators,
                source_ids=[sec.get('source_id')],
            )

    # 3. Enterprise memory (already verified or declared processes/activities)
    for mem in (enterprise_memory or []):
        if mem.get('kind') in ('processo', 'atividade') and mem.get('title'):
            payload = mem.get('payload') if isinstance(mem.get('payload'), dict) else {}
            add_process(
                str(mem['title']),
                owner=str(payload.get('owner') or payload.get('responsavel') or ''),
                inputs=_split_items(str(payload.get('inputs') or payload.get('entradas') or '')),
                outputs=_split_items(str(payload.get('outputs') or payload.get('saidas') or '')),
                risks=_split_items(str(payload.get('risks') or payload.get('riscos') or '')),
                indicators=_split_items(str(payload.get('indicators') or payload.get('indicadores') or '')),
            )

    if not processes_by_key:
        raise MissingStructuredInput(
            'processos: nenhum processo, tabela SIPOC, log de atividades ou etapa operacional foi encontrado nos documentos anexados. '
            'Anexe um manual, procedimento, planilha de etapas/log ou informe os processos conhecidos.'
        )

    processes = list(processes_by_key.values())[:20]
    missing_owners = [p['name'] for p in processes if p['responsible_hypothesis'] == 'A confirmar na revisão']
    missing_risks = [p['name'] for p in processes if not p['risk_hypotheses']]
    missing_indicators = [p['name'] for p in processes if not p['indicators_suggested']]

    for p in processes:
        if not p['inputs']:
            p['inputs'] = ['Entrada não especificada nos documentos (confirmar na revisão)']
        if not p['outputs']:
            p['outputs'] = ['Saída/registro não especificado nos documentos (confirmar na revisão)']
        if not p['risk_hypotheses']:
            p['risk_hypotheses'] = ['Risco operacional não especificado nos anexos (avaliar na revisão)']

    if missing_owners:
        gaps.append(f'Responsável não especificado nos documentos para: {", ".join(missing_owners[:5])}.')
        missing_questions.append(_question(
            'process_owner',
            'Responsável principal pelos processos sem dono identificado',
            f'Os documentos não informam o responsável de {len(missing_owners)} processo(s) ({", ".join(missing_owners[:3])}).',
        ))
    if missing_risks:
        gaps.append(f'Riscos operacionais não constam explicitamente nos anexos para {len(missing_risks)} processo(s); validar com a equipe.')
    if missing_indicators:
        gaps.append(f'Indicadores não citados nos anexos para {len(missing_indicators)} processo(s); cruzar com planilhas de desempenho.')
    if corpus['issues']:
        gaps.extend(corpus['issues'][:4])

    payload = {
        'processes': processes,
        'uncertainties': (gaps + ['Mapa estruturado a partir dos documentos fornecidos; confirmar relações e lacunas em campo.'])[:20],
    }
    return payload, extra_relationships, missing_questions


def _derive_procedure(
    corpus: dict[str, Any],
    sources: list[dict[str, Any]],
    company: Any,
    *,
    prompt: str = '',
    job_ctx: dict[str, Any] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    guided = guided_answers or {}
    kv_pairs = corpus['kv_pairs']
    gaps: list[str] = []
    missing_questions: list[dict[str, Any]] = []

    doc_title = corpus['documents'][0]['title'] if corpus['documents'] else ''
    title_val, _ = _kv_lookup(kv_pairs, r'^(titulo|procedimento|nome do procedimento|assunto)$')
    code_val, _ = _kv_lookup(kv_pairs, r'^(codigo|cod|identificacao|documento|pop|it)$')
    obj_val, _ = _kv_lookup(kv_pairs, r'^(objetivo|finalidade|proposito)$')
    scope_val, _ = _kv_lookup(kv_pairs, r'^(escopo|aplicacao|abrangencia|campo de aplicacao)$')
    resp_val, _ = _kv_lookup(kv_pairs, r'^(responsabilidades?|responsavel|responsaveis|autoridade)$')
    rec_val, _ = _kv_lookup(kv_pairs, r'^(registros?|evidencias?|formularios?|anexos?)$')

    sections_out: list[dict[str, Any]] = []
    responsibilities: list[str] = _split_items(resp_val)
    records: list[str] = _split_items(rec_val)

    for sec in corpus['sections']:
        h_norm = normalize(sec['heading'])
        body_lines = list(sec['paragraphs']) + [f'- {b}' for b in sec['bullets']]
        body_text = '\n'.join(body_lines).strip()
        if not body_text:
            continue
        if re.search(r'\b(objetivo|finalidade)\b', h_norm) and not obj_val:
            obj_val = body_text[:1000]
            continue
        if re.search(r'\b(escopo|aplicacao|abrangencia)\b', h_norm) and not scope_val:
            scope_val = body_text[:1000]
            continue
        if re.search(r'\b(responsabilidade|atribuic)\b', h_norm):
            responsibilities.extend(sec['bullets'] or _split_items(body_text))
        if re.search(r'\b(registro|evidencia|anexo|formulario)\b', h_norm):
            records.extend(sec['bullets'] or _split_items(body_text))

        sec_records = [
            b[:160] for b in sec['bullets']
            if re.search(r'\b(registro|ficha|formulario|checklist|planilha|relatorio|laudo|evidencia|ata)\b', normalize(b))
        ]
        records.extend(sec_records)
        sections_out.append({
            'heading': sec['heading'][:180],
            'text': _ensure_min_len(body_text[:5800], 35, 'Detalhar instruções operacionais e critérios de verificação na revisão.'),
            'source_ids': _default_source_ids(sources, sec.get('source_id')),
        })

    # Also capture operational tables (e.g., step tables) as editable procedure sections
    for tbl in corpus['tables']:
        if tbl['kind'] in ('process', 'checklist_form', 'generic') and len(sections_out) < 10:
            lines = []
            for row in tbl['rows'][:20]:
                lines.append(' | '.join(f'{k}: {v}' for k, v in row.items() if v))
            if lines:
                sections_out.append({
                    'heading': tbl['title'][:180],
                    'text': _ensure_min_len('\n'.join(lines)[:5800], 35, 'Confirmar etapas e registros extraídos da tabela original.'),
                    'source_ids': _default_source_ids(sources, tbl.get('source_id')),
                })

    if not sections_out:
        raise MissingStructuredInput(
            'procedimento: nenhum conteúdo textual estruturável foi encontrado nos documentos anexados. '
            'Anexe um procedimento, manual, instrução ou checklist em PDF, DOCX, MD ou TXT.'
        )

    code = str(guided.get('procedure_code') or code_val or '').strip()
    if not code:
        code = 'POP-A-DEFINIR'
        gaps.append('Código documental não encontrado nos anexos (preenchido provisoriamente como POP-A-DEFINIR).')
        missing_questions.append(_question(
            'procedure_code',
            'Código documental do procedimento (ex.: POP-QUA-001)',
            'Nenhum código oficial foi identificado no cabeçalho dos documentos importados.',
            default='POP-001',
        ))

    if guided.get('procedure_responsibilities'):
        responsibilities.extend(_split_items(str(guided['procedure_responsibilities'])))
    responsibilities = list(dict.fromkeys(r[:160] for r in responsibilities if len(r.strip()) >= 3))[:12]
    if not responsibilities:
        responsibilities = ['Responsabilidades não especificadas nos documentos anexados (definir na revisão)']
        gaps.append('Responsabilidades operacionais não estavam explícitas nos documentos.')
        missing_questions.append(_question(
            'procedure_responsibilities',
            'Responsáveis pela execução e aprovação do procedimento',
            'Os anexos não listam explicitamente os cargos/responsáveis pelo cumprimento das etapas.',
        ))

    records = list(dict.fromkeys(r[:160] for r in records if len(r.strip()) >= 3))[:12]
    if not records:
        records = ['Registros de evidência a confirmar na revisão']
        gaps.append('Nenhum registro/formulário de evidência explícito foi localizado nos anexos.')

    base_title = str(guided.get('procedure_title') or title_val or Path(doc_title).stem or 'Procedimento Operacional Estruturado').strip()
    if len(base_title) < 5:
        base_title = f'Procedimento Operacional — {getattr(company, "name", "Empresa")}'
    title = f'{code} — {base_title}'[:180] if code and code not in base_title else base_title[:180]

    objective = _ensure_min_len(
        str(guided.get('procedure_objective') or obj_val or f'Estabelecer em estrutura editável as orientações extraídas de {doc_title or "fontes autorizadas"} para {getattr(company, "name", "a empresa")}.'),
        35,
        'Confirmar objetivo operacional na revisão técnica.',
    )[:1000]
    scope = _ensure_min_len(
        str(guided.get('procedure_scope') or scope_val or f'Aplicável às atividades documentadas nos insumos anexados ({", ".join(d["title"] for d in corpus["documents"][:3]) or "acervo autorizado"}).'),
        35,
        'Confirmar escopo/unidades abrangidas.',
    )[:1000]

    default_sids = _default_source_ids(sources)
    structured_sections = [
        {'heading': '1. Objetivo e Identificação', 'text': _ensure_min_len(f'Código: {code}. {objective}', 35, 'Confirmar na revisão.'), 'source_ids': default_sids},
        {'heading': '2. Escopo e Responsabilidades', 'text': _ensure_min_len(f'{scope}\nResponsabilidades: ' + '; '.join(responsibilities), 35, 'Confirmar na revisão.'), 'source_ids': default_sids},
        *sections_out[:9],
        {'heading': 'Registros e Evidências', 'text': _ensure_min_len('Registros associados: ' + '; '.join(records), 35, 'Confirmar retenção e controle documental na revisão.'), 'source_ids': default_sids},
    ][:12]

    payload = {
        'title': title,
        'sections': structured_sections,
        'uncertainties': (gaps + ['Procedimento convertido deterministicamente a partir dos documentos anexados; revisar antes da emissão oficial.'])[:20],
    }
    return payload, missing_questions


def _infer_field_type(label: str, type_hint: str = '', options_raw: str = '') -> tuple[str, list[str]]:
    hint = normalize(type_hint)
    lbl = normalize(label)
    opts = _split_items(options_raw, max_items=12, max_len=80)
    if opts or 'choice' in hint or 'escolha' in hint or 'lista' in hint or 'selecao' in hint:
        return ('choice', opts or ['Conforme', 'Não conforme', 'Não aplicável'])
    if any(k in hint for k in ('sim/nao', 'yesno', 'booleano', 'sim ou nao')):
        return ('yesno', [])
    if any(k in hint for k in ('data', 'date', 'prazo', 'validade')):
        return ('date', [])
    if any(k in hint for k in ('numero', 'number', 'qtd', 'quantidade', 'valor', 'percent')):
        return ('number', [])
    if any(k in hint for k in ('assinatura', 'signature', 'visto')):
        return ('text', [])
    if any(k in hint for k in ('documento', 'anexo', 'evidencia', 'arquivo')):
        return ('document', [])
    if any(k in hint for k in ('texto longo', 'textarea', 'observac', 'descricao', 'justificativa')):
        return ('textarea', [])

    if re.search(r'\b(data|prazo|validade|vencimento|emissao)\b', lbl):
        return ('date', [])
    if re.search(r'\b(quantidade|qtd|numero de|percentual|taxa|valor|custo|medicao|temperatura|pressao)\b', lbl):
        return ('number', [])
    if re.search(r'\b(assinatura|visto|aprovacao do responsavel)\b', lbl):
        return ('text', [])
    if re.search(r'\b(observac|comentarios?|descricao detalhada|justificativa|plano de acao)\b', lbl):
        return ('textarea', [])
    if label.strip().endswith('?') or re.search(r'\b(possui|existe|esta conforme|atende|foi realizad|verificad|calibrad|disponivel|utiliza|treinad)\b', lbl):
        return ('yesno', [])
    return ('text', [])


def _derive_form(
    corpus: dict[str, Any],
    sources: list[dict[str, Any]],
    company: Any,
    *,
    prompt: str = '',
    job_ctx: dict[str, Any] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    guided = guided_answers or {}
    fields: list[dict[str, Any]] = []
    seen_labels: set[str] = set()
    gaps: list[str] = []
    missing_questions: list[dict[str, Any]] = []
    key_index: dict[str, str] = {}

    def add_field(
        label: str,
        *,
        ftype: str = 'text',
        required: bool = True,
        options: list[str] | None = None,
        section: str = '',
        condition: dict[str, str] | None = None,
    ) -> str | None:
        clean = ' '.join((label or '').split()).strip()[:90]
        if len(clean) < 2:
            return None
        norm = normalize(clean)
        if norm in seen_labels or len(fields) >= 28:
            return key_index.get(norm)
        seen_labels.add(norm)
        key_slug = re.sub(r'[^a-z0-9]+', '_', norm).strip('_')[:40] or f'campo_{len(fields) + 1}'
        entry: dict[str, Any] = {
            'label': clean,
            'type': ftype,
            'required': bool(required),
            'options': (options or []) if ftype == 'choice' else [],
        }
        if condition:
            entry['condition'] = condition
        fields.append(entry)
        key_index[norm] = key_slug
        return key_slug

    # Base identification fields (always helpful in field inspection / quality records)
    add_field('Unidade / Setor avaliado', ftype='text', required=True, section='Identificação')
    add_field('Data da verificação', ftype='date', required=True, section='Identificação')
    add_field('Responsável pelo preenchimento', ftype='text', required=True, section='Identificação')

    # 1. Checklist / form tables in documents
    for tbl in corpus['tables']:
        if tbl['kind'] == 'checklist_form':
            headers = tbl['headers']
            lbl_col = _pick_col(headers, r'\b(item|pergunta|requisito|verificacao|campo|checklist|descricao|criterio)\b') or headers[0]
            typ_col = _pick_col(headers, r'\b(tipo|formato|resposta)\b')
            req_col = _pick_col(headers, r'\b(obrigatorio|required|mandatorio)\b')
            opt_col = _pick_col(headers, r'\b(opcoes|alternativas|valores)\b')
            sec_col = _pick_col(headers, r'\b(secao|grupo|categoria|area|tema)\b')
            for row in tbl['rows'][:18]:
                lbl = row.get(lbl_col, '')
                if not lbl:
                    continue
                ftype, opts = _infer_field_type(lbl, row.get(typ_col, '') if typ_col else '', row.get(opt_col, '') if opt_col else '')
                req_raw = normalize(row.get(req_col, '')) if req_col else ''
                required = req_raw not in ('nao', 'false', '0', 'opcional', 'n')
                sec_name = row.get(sec_col, '') if sec_col else tbl['title'][:80]
                add_field(lbl, ftype=ftype, required=required, options=opts, section=sec_name)

    # 2. Explicit checklist items extracted from PDFs/DOCX/MD/TXT
    for item in corpus['checklist_items'][:16]:
        ftype, opts = _infer_field_type(item['text'])
        add_field(item['text'], ftype=ftype, required=True, options=opts, section=item.get('section') or 'Verificações documentais')

    # 2b. Explicit declarative `[campo: tipo]` / question bullets inside sections
    for sec in corpus['sections']:
        for bullet in (sec.get('bullets') or []):
            m_fld = re.match(r'^([^:\[\]]{3,90}?)\s*:\s*\[campo\s*:\s*([^\]]+)\]', bullet, re.I)
            if m_fld:
                lbl = m_fld.group(1).strip()
                hint = normalize(m_fld.group(2))
                ftype, opts = _infer_field_type(lbl, hint)
                add_field(lbl, ftype=ftype, required=True, options=opts, section=sec.get('heading') or 'Registros')
            elif bullet.rstrip().endswith('?'):
                ftype, opts = _infer_field_type(bullet)
                add_field(bullet, ftype=ftype, required=True, options=opts, section=sec.get('heading') or 'Verificações')

    # 3. Upstream results from other agents (`job_ctx`: auditoria, nrs, matriz, procedimento)
    upstream = (job_ctx or {}).get('upstream_data') or {}
    if isinstance(upstream.get('nrs'), dict):
        for row in (upstream['nrs'].get('rows') or [])[:8]:
            if row.get('state') in ('aplicável confirmado', 'investigar', 'pendente') or row.get('missing_documents'):
                code = row.get('code') or 'NR'
                q = row.get('question') or f'Condições e documentos da {code} verificados?'
                add_field(f'{code}: {q}', ftype='yesno', required=True, section='Verificações de Segurança / NRs')
    if isinstance(upstream.get('matriz'), dict):
        for row in (upstream['matriz'].get('rows') or [])[:8]:
            crit = row.get('code') or row.get('criterion') or ''
            summary = row.get('summary') or row.get('requirement') or ''
            if crit or summary:
                add_field(f'{crit} {summary}'.strip(), ftype='yesno', required=True, section='Critérios Autorizados')
    if isinstance(upstream.get('procedimento'), dict):
        for rec in (upstream['procedimento'].get('records') or [])[:6]:
            if rec and 'confirmar na revisão' not in rec.lower():
                add_field(f'Evidência disponível: {rec}', ftype='yesno', required=True, section='Registros do Procedimento')

    # 4. Guided answers extra fields (simple newline list)
    if guided.get('form_extra_fields'):
        for line in str(guided['form_extra_fields']).splitlines():
            clean = line.strip(' -•*')
            if clean:
                ftype, opts = _infer_field_type(clean)
                add_field(clean, ftype=ftype, required=True, options=opts, section='Complementos do consultor')

    if len(fields) <= 3:
        raise MissingStructuredInput(
            'formulario: nenhum checklist, requisito, pergunta de inspeção ou critério foi encontrado nos documentos anexados. '
            'Anexe um documento com itens a verificar ou execute diagnóstico/auditoria/NRs em conjunto.'
        )

    add_field('Observações gerais e desvios encontrados', ftype='textarea', required=False, section='Fechamento')
    add_field('Assinatura do responsável pela verificação', ftype='text', required=True, section='Fechamento')

    title = str(guided.get('form_title') or '').strip()
    if not title:
        base_name = corpus['documents'][0]['title'] if corpus['documents'] else getattr(company, 'name', 'Empresa')
        title = f'Formulário de Verificação — {Path(base_name).stem}'[:150]

    if not guided.get('form_title'):
        gaps.append('Título do formulário sugerido automaticamente a partir dos documentos; ajuste se desejar código próprio.')

    # Ensure schema passes strict validation before returning
    validate_schema(fields)
    payload = {
        'title': title[:150],
        'fields': fields,
        'uncertainties': (gaps + ['Formulário construído deterministicamente a partir dos requisitos e anexos; revisar antes de aplicar.'])[:20],
    }
    return payload, missing_questions


def _derive_nc_5w2h(
    corpus: dict[str, Any],
    sources: list[dict[str, Any]],
    company: Any,
    *,
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    guided = guided_answers or {}
    findings: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    gaps: list[str] = []
    missing_questions: list[dict[str, Any]] = []

    default_who = str(guided.get('action_owner') or '').strip()
    default_when = str(guided.get('action_due_date') or '').strip()
    default_how_much = str(guided.get('action_budget') or '').strip()

    def add_finding(
        title: str,
        description: str,
        *,
        severity: str = 'média',
        evidence: str = '',
        criterion: str = '',
        probable_cause: str = '',
        what: str = '',
        why: str = '',
        where: str = '',
        when: str = '',
        who: str = '',
        how: str = '',
        how_much: str = '',
        source_ids: list[int] | None = None,
    ):
        clean_title = ' '.join((title or '').split()).strip()[:160]
        if len(clean_title) < 5:
            return
        k = normalize(clean_title)
        if k in seen_titles or len(findings) >= 15:
            return
        seen_titles.add(k)
        sev_norm = normalize(severity)
        sev = 'alta' if any(x in sev_norm for x in ('alta', 'crit', 'grave', 'maior')) else ('baixa' if 'baix' in sev_norm else 'média')
        who_val = (who or default_who or 'A definir na revisão profissional')[:160]
        when_val = (when or default_when or 'A definir na revisão profissional')[:120]
        how_much_val = (how_much or default_how_much or 'A estimar pela empresa')[:200]
        findings.append({
            'title': clean_title[:200],
            'description': _ensure_min_len(description or clean_title, 20, 'Detalhar abrangência na análise técnica.')[:2000],
            'kind': 'observação',
            'severity': sev,
            'criterion': (criterion or 'Critério interno / requisito a confirmar')[:300],
            'evidence_summary': _ensure_min_len(evidence or 'Evidência registrada nos documentos selecionados', 10, 'Confirmar registro de origem.')[:1000],
            'source_ids': list(dict.fromkeys(
                sid for sid in (source_ids or []) if any(source['id'] == sid for source in sources)
            )),
            'root_cause_hypothesis': _ensure_min_len(probable_cause or 'Causa raiz pendente de investigação com a equipe (5 Porquês)', 10, 'Confirmar em análise de causa.')[:1000],
            'action_5w2h': {
                'what': _ensure_min_len(what or f'Tratar e regularizar: {clean_title}', 10, 'Definir entrega verificável.')[:300],
                'why': _ensure_min_len(why or 'Eliminar desvio identificado nas evidências e prevenir recorrência', 10, 'Mitigar risco operacional.')[:600],
                'where': _ensure_min_len(where or getattr(company, 'name', 'Estabelecimento avaliado'), 3, 'Unidade avaliada')[:200],
                'when': when_val,
                'who': who_val,
                'how': _ensure_min_len(how or 'Revisar o registro/condição, executar correção e arquivar evidência de eficácia', 10, 'Validar execução com o responsável.')[:1000],
                'how_much': how_much_val,
            },
        })

    # 1. Explicit finding / NC / action tables in documents
    for tbl in corpus['tables']:
        if tbl['kind'] == 'finding_action':
            headers = tbl['headers']
            title_col = _pick_col(headers, r'\b(achado|nao conformidade|nc|desvio|ocorrencia|pendencia|problema|titulo)\b') or headers[0]
            desc_col = _pick_col(headers, r'\b(descricao|detalhe|relato)\b')
            ev_col = _pick_col(headers, r'\b(evidencia|registro|documento|prova)\b')
            crit_col = _pick_col(headers, r'\b(criterio|norma|requisito|clausula)\b')
            sev_col = _pick_col(headers, r'\b(severidade|criticidade|gravidade|prioridade)\b')
            cause_col = _pick_col(headers, r'\b(causa|origem|motivo|por que)\b')
            what_col = _pick_col(headers, r'\b(acao|o que|what|plano|providencia)\b')
            why_col = _pick_col(headers, r'\b(por que|why|justificativa|objetivo)\b')
            where_col = _pick_col(headers, r'\b(onde|where|local|setor|area|unidade)\b')
            when_col = _pick_col(headers, r'\b(quando|when|prazo|data)\b')
            who_col = _pick_col(headers, r'\b(quem|who|responsavel|dono)\b')
            how_col = _pick_col(headers, r'\b(como|how|metodo|etapas)\b')
            cost_col = _pick_col(headers, r'\b(quanto|how much|custo|orcamento|valor)\b')
            status_col = _pick_col(headers, r'\b(status|situacao|resultado)\b')

            for row in tbl['rows'][:15]:
                st = normalize(row.get(status_col, '')) if status_col else ''
                if st in ('concluido', 'fechado', 'encerrado', 'atendido', 'conforme'):
                    continue
                add_finding(
                    row.get(title_col, ''),
                    row.get(desc_col, '') if desc_col else row.get(title_col, ''),
                    severity=row.get(sev_col, 'média') if sev_col else 'média',
                    evidence=row.get(ev_col, '') if ev_col else f'Tabela {tbl["title"]}',
                    criterion=row.get(crit_col, '') if crit_col else '',
                    probable_cause=row.get(cause_col, '') if cause_col else '',
                    what=row.get(what_col, '') if what_col else '',
                    why=row.get(why_col, '') if why_col else '',
                    where=row.get(where_col, '') if where_col else '',
                    when=row.get(when_col, '') if when_col else '',
                    who=row.get(who_col, '') if who_col else '',
                    how=row.get(how_col, '') if how_col else '',
                    how_much=row.get(cost_col, '') if cost_col else '',
                    source_ids=[tbl.get('source_id')],
                )
        elif tbl['kind'] == 'checklist_form':
            headers = tbl['headers']
            status_col = _pick_col(headers, r'\b(status|resultado|conforme|situacao|atende)\b')
            item_col = _pick_col(headers, r'\b(item|pergunta|requisito|verificacao|descricao)\b') or headers[0]
            ev_col = _pick_col(headers, r'\b(evidencia|observacao|nota)\b')
            if status_col:
                for row in tbl['rows'][:20]:
                    st = normalize(row.get(status_col, ''))
                    if any(flag in st for flag in ('nao conforme', 'nao atend', 'reprov', 'falha', 'pendente', 'critico', 'nc')):
                        add_finding(
                            f'Desvio em verificação: {row.get(item_col, "")}',
                            f'Item registrado como "{row.get(status_col)}" em {tbl["title"]}.',
                            evidence=row.get(ev_col, '') if ev_col else f'{tbl["title"]} ({row.get(status_col)})',
                            source_ids=[tbl.get('source_id')],
                        )

    # 2. Upstream structured findings (`job_ctx`: nrs missing documents, diagnostico gaps, auditoria checks)
    upstream = (job_ctx or {}).get('upstream_data') or {}
    if isinstance(upstream.get('nrs'), dict):
        for row in (upstream['nrs'].get('rows') or []):
            missing_docs = row.get('missing_documents') or []
            if missing_docs and row.get('state') in ('aplicável confirmado', 'investigar'):
                code = row.get('code') or 'NR'
                add_finding(
                    f'Pendência documental {code}: {missing_docs[0]}',
                    f'Triagem de SST identificou documentos candidatos ausentes no acervo para {code}: {", ".join(missing_docs[:4])}.',
                    severity='alta' if row.get('state') == 'aplicável confirmado' else 'média',
                    evidence=f'Ausência de evidência indexada para {code} no acervo atual',
                    criterion=f'{code} — {row.get("title", "")}',
                    what=f'Confirmar aplicabilidade de {code} e providenciar/arquivar: {", ".join(missing_docs[:3])}',
                    why=f'Atender requisitos documentais candidatos de {code} e eliminar lacunas para fiscalização',
                )
    if isinstance(upstream.get('diagnostico'), dict):
        for chk in (upstream['diagnostico'].get('checks') or []):
            diagnostic_state = normalize(chk.get('state') or chk.get('status') or '')
            if diagnostic_state in ('evidencia nao localizada na amostra', 'ausente', 'parcial', 'pendente'):
                area = chk.get('area') or chk.get('topic') or 'Área do SGI'
                add_finding(
                    f'Lacuna documental em {area}',
                    f'Diagnóstico inicial não localizou evidências suficientes para a área "{area}".',
                    severity='média',
                    evidence='Lacuna na amostra do diagnóstico; não determina desconformidade.',
                    source_ids=chk.get('source_ids') or [],
                    what=f'Levantar e indexar documentos comprobatórios da área {area}',
                    why='Garantir rastreabilidade e cobertura de evidências para auditoria',
                )

    if not findings:
        raise MissingStructuredInput(
            'nc_5w2h: nenhum achado, não conformidade, item reprovado ou lacuna estruturada foi identificado nos documentos ou etapas anteriores. '
            'Anexe uma planilha/relatório de não conformidades ou execute diagnóstico/NRs antes do plano 5W2H.'
        )

    missing_who = sum(1 for f in findings if f['action_5w2h']['who'].startswith('A definir'))
    missing_when = sum(1 for f in findings if f['action_5w2h']['when'].startswith('A definir'))
    if missing_who:
        gaps.append(f'{missing_who} ação(ões) 5W2H sem responsável informado nas fontes.')
        missing_questions.append(_question(
            'action_owner',
            'Responsável padrão pelas ações corretivas sem dono informado',
            f'{missing_who} achado(s) derivado(s) não traziam responsável explícito nos anexos.',
        ))
    if missing_when:
        gaps.append(f'{missing_when} ação(ões) 5W2H sem prazo informado nas fontes (nenhuma data foi inventada).')
        missing_questions.append(_question(
            'action_due_date',
            'Prazo alvo para as ações sem data definida (AAAA-MM-DD)',
            f'{missing_when} ação(ões) não possuíam prazo explícito nos documentos; o sistema não inventa datas.',
            field_type='date',
        ))

    payload = {
        'findings': findings,
        'uncertainties': (gaps + ['Ações derivadas sem IA generativa a partir de registros e lacunas verificadas; validar responsáveis e prazos.'])[:20],
    }
    return payload, missing_questions


def derive_work(
    tool: str,
    docs: list[Any],
    folder: Path | None,
    sources: list[dict[str, Any]],
    company: Any,
    *,
    prompt: str = '',
    job_ctx: dict[str, Any] | None = None,
    enterprise_memory: list[dict[str, Any]] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Automatically extract and compose a reviewable SGI draft without generative AI."""
    if tool not in _SCHEMAS:
        raise ValueError('Derivação estruturada indisponível para esta etapa.')

    corpus = extract_corpus(docs, folder, sources)
    extra_relationships: list[dict[str, Any]] = []
    missing_questions: list[dict[str, Any]] = []

    if tool == 'processos':
        payload, extra_relationships, missing_questions = _derive_processes(
            corpus, sources, company, job_ctx=job_ctx, enterprise_memory=enterprise_memory, guided_answers=guided_answers,
        )
    elif tool == 'procedimento':
        payload, missing_questions = _derive_procedure(
            corpus, sources, company, prompt=prompt, job_ctx=job_ctx, guided_answers=guided_answers,
        )
    elif tool == 'formulario':
        payload, missing_questions = _derive_form(
            corpus, sources, company, prompt=prompt, job_ctx=job_ctx, guided_answers=guided_answers,
        )
    elif tool == 'nc_5w2h':
        payload, missing_questions = _derive_nc_5w2h(
            corpus, sources, company, job_ctx=job_ctx, enterprise_memory=enterprise_memory, guided_answers=guided_answers,
        )
    else:
        raise MissingStructuredInput(f'{tool}: {_MISSING_GUIDANCE.get(tool, "insumo insuficiente")}')

    # Validate through the exact same strict Pydantic contracts used by `compose_work`
    result = compose_work(tool, payload, sources, company, authorized=(job_ctx or {}).get('authorized_hints', ''))
    if tool == 'processos' and extra_relationships:
        existing_pairs = {(r['from_process'], r['to_process']) for r in result['data'].get('relationships', [])}
        for rel in extra_relationships:
            if (rel['from_process'], rel['to_process']) not in existing_pairs:
                result['data'].setdefault('relationships', []).append(rel)

    result['quality_gate'] = {'method': 'extração e composição determinística (sem IA)', 'attempts': 1, 'retried': False}
    result['input_lineage'] = {
        'kind': 'derivado automaticamente de documentos e evidências',
        'version': 2,
        'documents_analyzed': len(corpus['documents']),
        'tables_analyzed': len(corpus['tables']),
        'sections_analyzed': len(corpus['sections']),
    }
    if missing_questions:
        result['missing_questions'] = missing_questions
    return result
