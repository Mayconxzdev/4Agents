"""Deterministic structural extraction from common business documents (no LLM).

Extracts hierarchical sections, typed tables, key-value metadata, checklists,
process logs (Directly-Follows Graph), findings/actions, and didactic blocks
from PDF, DOCX, XLSX, CSV, Markdown, and plain text while preserving exact
source_id lineage.
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pypdf import PdfReader

from .evidence import normalize

_NUMBERED_HEADING = re.compile(
    r'^(?:(?:\d+(?:\.\d+){0,3})\s*[-–.)]?\s+|(?:CAP[ÍI]TULO|M[ÓO]DULO|UNIDADE|SE[ÇC][ÃA]O|PARTE|ANEXO)\s+\w+[:.\-–]?\s+)(.+)$',
    re.I,
)
_MD_HEADING = re.compile(r'^(#{1,4})\s+(.+?)\s*#*$')
_KV_LINE = re.compile(r'^([A-Za-zÀ-ÿ0-9 /()_-]{2,48})\s*:\s*(.+)$')
_BULLET_LINE = re.compile(r'^(?:[-*•▪●–—]|\[\s*[xX ]?\s*\]|☐|☑|\d+[.)]|[a-zA-Z][.)])\s+(.+)$')
_CHECKBOX_LINE = re.compile(r'^(?:\[\s*[xX ]?\s*\]|☐|☑)\s*(.+)$')
_QUESTION_PREFIX = re.compile(r'^(?:quest[ãa]o|pergunta|q)\s*\d*\s*[:.\-–)]\s*(.+)$', re.I)
_ANSWER_PREFIX = re.compile(r'^(?:resposta|gabarito|r)\s*[:.\-–)]\s*(.+)$', re.I)
_RATIONALE_PREFIX = re.compile(r'^(?:justificativa|fundamento|explica[çc][ãa]o|coment[áa]rio)\s*[:.\-–)]\s*(.+)$', re.I)
_DATE_FORMATS = (
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d',
    '%d/%m/%Y %H:%M:%S',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y',
    '%Y/%m/%d',
)


def _clean(value: Any) -> str:
    if value is None:
        return ''
    return ' '.join(str(value).replace('\xa0', ' ').split()).strip()


def _parse_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    text = _clean(value)
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        return None


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r'[a-z0-9]{3,}', normalize(text or ''))}


def match_source_id(doc_id: int | None, text: str, sources: list[dict[str, Any]], *, location_hint: str = '') -> int | None:
    """Resolve the best matching source_id from the job's authorized sources."""
    if not sources:
        return None
    scoped = [s for s in sources if doc_id is not None and s.get('document_id') == doc_id]
    pool = scoped or sources
    if len(pool) == 1:
        return pool[0]['id']
    loc_norm = normalize(location_hint)
    if loc_norm:
        for src in pool:
            if loc_norm in normalize(str(src.get('location') or '')):
                return src['id']
    q_tokens = _tokens(text)
    if not q_tokens:
        return pool[0]['id']
    best_id = pool[0]['id']
    best_score = -1
    for src in pool:
        s_tokens = _tokens(str(src.get('text') or '') + ' ' + str(src.get('location') or ''))
        score = len(q_tokens & s_tokens)
        if score > best_score:
            best_score = score
            best_id = src['id']
    return best_id


def classify_table_kind(headers: list[str]) -> str:
    """Classify a table purely from normalized header vocabulary (no domain hardcoding)."""
    norm = [normalize(h) for h in headers if _clean(h)]
    joined = ' | '.join(norm)
    has_case = any(re.search(r'\b(caso|case|lote|os|ordem|chamado|ticket|protocolo|pedido|registro|id)\b', h) for h in norm)
    has_act = any(re.search(r'\b(atividade|etapa|passo|acao|tarefa|evento|fase|status|estagio)\b', h) for h in norm)
    has_time = any(re.search(r'\b(data|hora|timestamp|inicio|termino|emissao|quando|dt)\b', h) for h in norm)
    if has_case and has_act and has_time:
        return 'event_log'

    if (
        any(re.search(r'\b(achado|nao conformidade|nc|desvio|ocorrencia|pendencia|problema)\b', h) for h in norm)
        and any(re.search(r'\b(acao|o que|what|plano|responsavel|quem|prazo|quando|causa|evidencia)\b', h) for h in norm)
    ):
        return 'finding_action'

    if (
        any(re.search(r'\b(processo|macroprocesso|atividade|etapa)\b', h) for h in norm)
        and any(re.search(r'\b(entrada|input|insumo|saida|output|entrega|responsavel|dono|risco|indicador|kpi)\b', h) for h in norm)
    ):
        return 'process'

    if (
        any(re.search(r'\b(modulo|unidade|topico|tema|aula|conteudo)\b', h) for h in norm)
        and any(re.search(r'\b(minuto|duracao|carga|objetivo|exercicio|atividade|pergunta|questao|gabarito|resposta)\b', h) for h in norm)
    ):
        return 'course_plan'

    if (
        any(re.search(r'\b(item|pergunta|requisito|verificacao|campo|checklist|criterio|clausula)\b', h) for h in norm)
        and (
            len(norm) <= 6
            or any(re.search(r'\b(tipo|obrigatorio|condicao|opcoes|resposta|evidencia|conforme|status|norma)\b', h) for h in norm)
        )
    ):
        return 'checklist_form'

    if re.search(r'\b(o que|por que|onde|quando|quem|como|quanto)\b', joined):
        return 'finding_action'
    return 'generic'


def _detect_header_row(rows: list[list[Any]]) -> int:
    """Detect header row index even when shifted down by title banners (rows 0..7)."""
    best_idx = 0
    best_score = -1
    for idx, row in enumerate(rows[:8]):
        cells = [_clean(c) for c in row]
        non_empty = [c for c in cells if c]
        if len(non_empty) < 2:
            continue
        alpha_cells = sum(1 for c in non_empty if re.search(r'[A-Za-zÀ-ÿ]', c))
        short_cells = sum(1 for c in non_empty if len(c) <= 45)
        score = alpha_cells * 3 + short_cells - (2 if len(non_empty) == 1 else 0)
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _rows_to_table_dict(
    headers: list[str],
    data_rows: list[list[str]],
    *,
    title: str,
    location: str,
    doc_id: int | None,
    sources: list[dict[str, Any]],
) -> dict[str, Any] | None:
    clean_headers = [_clean(h) or f'coluna_{i + 1}' for i, h in enumerate(headers)]
    if len([h for h in clean_headers if not h.startswith('coluna_')]) < 1:
        return None
    records: list[dict[str, str]] = []
    for row in data_rows:
        padded = list(row) + [''] * max(0, len(clean_headers) - len(row))
        item = {clean_headers[i]: _clean(padded[i]) for i in range(len(clean_headers))}
        if any(item.values()):
            records.append(item)
    if not records:
        return None
    sample_text = ' '.join(clean_headers) + ' ' + ' '.join(' '.join(r.values()) for r in records[:3])
    return {
        'title': title,
        'headers': clean_headers,
        'rows': records,
        'kind': classify_table_kind(clean_headers),
        'location': location,
        'document_id': doc_id,
        'source_id': match_source_id(doc_id, sample_text, sources, location_hint=location),
    }


def _parse_markdown_tables(lines: list[str], *, title: str, location: str, doc_id: int | None, sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tables = []
    i = 0
    while i < len(lines) - 1:
        line = lines[i].strip()
        nxt = lines[i + 1].strip()
        if '|' in line and re.fullmatch(r'\|?[\s:\-|]+\|?', nxt) and '-' in nxt:
            headers = [c.strip() for c in line.strip('|').split('|')]
            data_rows = []
            j = i + 2
            while j < len(lines) and '|' in lines[j]:
                row_line = lines[j].strip()
                if not row_line:
                    break
                data_rows.append([c.strip() for c in row_line.strip('|').split('|')])
                j += 1
            tbl = _rows_to_table_dict(headers, data_rows, title=title, location=location, doc_id=doc_id, sources=sources)
            if tbl:
                tables.append(tbl)
            i = j
            continue
        i += 1
    return tables


def _extract_from_text_blocks(
    blocks: list[tuple[str, str, int]],
    *,
    doc_title: str,
    doc_id: int | None,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Parse (text, location, heading_level_hint) blocks into sections, kv, checklists, Q&A and md tables."""
    sections: list[dict[str, Any]] = []
    kv_pairs: list[dict[str, Any]] = []
    checklist_items: list[dict[str, Any]] = []
    qa_items: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []

    current = {
        'heading': doc_title,
        'level': 1,
        'paragraphs': [],
        'bullets': [],
        'kv_pairs': {},
        'location': blocks[0][1] if blocks else 'início',
        'document_id': doc_id,
        'source_id': match_source_id(doc_id, doc_title, sources),
    }
    pending_qa: dict[str, Any] | None = None

    def flush_qa():
        nonlocal pending_qa
        if pending_qa and pending_qa.get('question') and pending_qa.get('answer'):
            qa_items.append(pending_qa)
        pending_qa = None

    def push_section():
        if current['paragraphs'] or current['bullets'] or current['kv_pairs']:
            body_sample = current['heading'] + ' ' + ' '.join(current['paragraphs'][:2] + current['bullets'][:3])
            current['source_id'] = match_source_id(doc_id, body_sample, sources, location_hint=current['location'])
            sections.append(dict(current))

    for raw_text, loc, level_hint in blocks:
        lines = [ln.rstrip() for ln in (raw_text or '').splitlines()]
        tables.extend(_parse_markdown_tables(lines, title=current['heading'], location=loc, doc_id=doc_id, sources=sources))

        for raw_line in lines:
            line = _clean(raw_line)
            if not line or (line.startswith('|') and line.endswith('|')):
                continue
            if re.fullmatch(r'[-=_*]{3,}', line):
                continue

            md_h = _MD_HEADING.match(line)
            num_h = _NUMBERED_HEADING.match(line) if len(line) <= 130 and not line.endswith('.') else None
            is_upper_heading = (
                level_hint == 0
                and 4 <= len(line) <= 90
                and line == line.upper()
                and any(c.isalpha() for c in line)
                and ':' not in line
                and not line.startswith(('-', '*', '•'))
            )

            if level_hint > 0 or md_h or num_h or is_upper_heading:
                flush_qa()
                push_section()
                heading_text = md_h.group(2).strip() if md_h else (line if not md_h else line)
                lvl = level_hint if level_hint > 0 else (len(md_h.group(1)) if md_h else 2)
                current = {
                    'heading': heading_text[:160],
                    'level': lvl,
                    'paragraphs': [],
                    'bullets': [],
                    'kv_pairs': {},
                    'location': loc,
                    'document_id': doc_id,
                    'source_id': match_source_id(doc_id, heading_text, sources, location_hint=loc),
                }
                continue

            q_match = _QUESTION_PREFIX.match(line)
            if q_match:
                flush_qa()
                pending_qa = {
                    'question': q_match.group(1).strip(),
                    'answer': '',
                    'rationale': '',
                    'section': current['heading'],
                    'location': loc,
                    'document_id': doc_id,
                    'source_id': match_source_id(doc_id, line, sources, location_hint=loc),
                }
                continue
            if pending_qa is not None:
                a_match = _ANSWER_PREFIX.match(line)
                if a_match:
                    pending_qa['answer'] = a_match.group(1).strip()
                    continue
                r_match = _RATIONALE_PREFIX.match(line)
                if r_match:
                    pending_qa['rationale'] = r_match.group(1).strip()
                    flush_qa()
                    continue

            cb_match = _CHECKBOX_LINE.match(line)
            if cb_match:
                item_text = cb_match.group(1).strip()
                checklist_items.append({
                    'text': item_text,
                    'section': current['heading'],
                    'location': loc,
                    'document_id': doc_id,
                    'source_id': match_source_id(doc_id, item_text, sources, location_hint=loc),
                })
                current['bullets'].append(item_text)
                continue

            kv_match = _KV_LINE.match(line)
            if kv_match and not line.lower().startswith(('http://', 'https://')):
                k, v = kv_match.group(1).strip(), kv_match.group(2).strip()
                if len(k.split()) <= 6 and v:
                    current['kv_pairs'][k] = v
                    kv_pairs.append({
                        'key': k,
                        'key_norm': normalize(k),
                        'value': v,
                        'section': current['heading'],
                        'location': loc,
                        'document_id': doc_id,
                        'source_id': match_source_id(doc_id, line, sources, location_hint=loc),
                    })
                    continue

            b_match = _BULLET_LINE.match(line)
            if b_match:
                item_text = b_match.group(1).strip()
                current['bullets'].append(item_text)
                if item_text.endswith('?') or re.search(r'\b(verificar|inspecionar|confirmar|checar|possui|existe|obrigatorio|registrar|evidenciar)\b', normalize(item_text)):
                    checklist_items.append({
                        'text': item_text,
                        'section': current['heading'],
                        'location': loc,
                        'document_id': doc_id,
                        'source_id': match_source_id(doc_id, item_text, sources, location_hint=loc),
                    })
                continue

            current['paragraphs'].append(line)
            if line.endswith('?') and 12 <= len(line) <= 220:
                checklist_items.append({
                    'text': line,
                    'section': current['heading'],
                    'location': loc,
                    'document_id': doc_id,
                    'source_id': match_source_id(doc_id, line, sources, location_hint=loc),
                })

    flush_qa()
    push_section()
    return {
        'sections': sections,
        'tables': tables,
        'kv_pairs': kv_pairs,
        'checklist_items': checklist_items,
        'qa_items': qa_items,
    }


def extract_document_structure(doc, raw: bytes | None, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract deterministic structure from a single Document (PDF/DOCX/XLSX/CSV/MD/TXT)."""
    filename = getattr(doc, 'filename', '') or ''
    doc_title = getattr(doc, 'title', '') or filename or 'Documento'
    doc_id = getattr(doc, 'id', None)
    ext = Path(filename).suffix.lower()

    result: dict[str, Any] = {
        'document_id': doc_id,
        'title': doc_title,
        'filename': filename,
        'ext': ext,
        'sections': [],
        'tables': [],
        'kv_pairs': [],
        'checklist_items': [],
        'qa_items': [],
        'issues': [],
    }

    if raw:
        try:
            if ext == '.docx':
                d = DocxDocument(io.BytesIO(raw))
                blocks: list[tuple[str, str, int]] = []
                for idx, p in enumerate(d.paragraphs, 1):
                    txt = _clean(p.text)
                    if not txt:
                        continue
                    style_name = (p.style.name if p.style else '') or ''
                    lvl = 0
                    if style_name.lower().startswith(('heading', 'título', 'titulo')):
                        m = re.search(r'(\d)', style_name)
                        lvl = int(m.group(1)) if m else 1
                    elif style_name.lower() == 'title':
                        lvl = 1
                    blocks.append((txt, f'parágrafo {idx}', lvl))
                parsed = _extract_from_text_blocks(blocks, doc_title=doc_title, doc_id=doc_id, sources=sources)
                result.update(parsed)
                for t_idx, table in enumerate(d.tables, 1):
                    rows = [[_clean(c.text) for c in row.cells] for row in table.rows]
                    if len(rows) >= 2:
                        h_idx = _detect_header_row(rows)
                        tbl = _rows_to_table_dict(
                            rows[h_idx],
                            rows[h_idx + 1:],
                            title=f'{doc_title} · Tabela {t_idx}',
                            location=f'tabela {t_idx}',
                            doc_id=doc_id,
                            sources=sources,
                        )
                        if tbl:
                            result['tables'].append(tbl)
                return result

            if ext == '.xlsx':
                wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
                try:
                    for sheet_name in wb.sheetnames[:12]:
                        ws = wb[sheet_name]
                        rows = [[_clean(c) for c in r] for r in ws.iter_rows(max_row=600, max_col=40, values_only=True)]
                        rows = [r for r in rows if any(r)]
                        if len(rows) < 2:
                            continue
                        h_idx = _detect_header_row(rows)
                        tbl = _rows_to_table_dict(
                            rows[h_idx],
                            rows[h_idx + 1:],
                            title=f'{doc_title} · {sheet_name}',
                            location=f'aba {sheet_name}',
                            doc_id=doc_id,
                            sources=sources,
                        )
                        if tbl:
                            result['tables'].append(tbl)
                finally:
                    wb.close()
                return result

            if ext == '.csv':
                text = raw.decode('utf-8-sig', errors='replace')
                sample = text[:4096]
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=';,\t|')
                except csv.Error:
                    dialect = csv.excel
                    dialect.delimiter = ';' if sample.count(';') >= sample.count(',') else ','
                rows = [r for r in csv.reader(io.StringIO(text), dialect) if any(_clean(c) for c in r)]
                if len(rows) >= 2:
                    h_idx = _detect_header_row(rows)
                    tbl = _rows_to_table_dict(
                        rows[h_idx],
                        rows[h_idx + 1:],
                        title=doc_title,
                        location='tabela CSV',
                        doc_id=doc_id,
                        sources=sources,
                    )
                    if tbl:
                        result['tables'].append(tbl)
                return result

            if ext == '.pdf':
                reader = PdfReader(io.BytesIO(raw))
                blocks = []
                for p_idx, page in enumerate(reader.pages[:80], 1):
                    txt = (page.extract_text() or '').strip()
                    if txt:
                        blocks.append((txt, f'página {p_idx}', 0))
                if blocks:
                    result.update(_extract_from_text_blocks(blocks, doc_title=doc_title, doc_id=doc_id, sources=sources))
                else:
                    result['issues'].append(f'{doc_title}: PDF sem camada textual pesquisável.')
                return result

            if ext in ('.txt', '.md'):
                text = raw.decode('utf-8-sig', errors='replace')
                result.update(_extract_from_text_blocks([(text, 'texto', 0)], doc_title=doc_title, doc_id=doc_id, sources=sources))
                return result
        except Exception as exc:
            result['issues'].append(f'{doc_title}: leitura estrutural parcial ({type(exc).__name__}).')

    # Fallback: parse from already indexed passages in `sources`
    doc_sources = [s for s in sources if doc_id is not None and s.get('document_id') == doc_id]
    if doc_sources:
        blocks = [(str(s.get('text') or ''), str(s.get('location') or 'trecho'), 0) for s in doc_sources]
        result.update(_extract_from_text_blocks(blocks, doc_title=doc_title, doc_id=doc_id, sources=sources))
    return result


def extract_corpus(docs: list[Any], folder: Path | None, sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract unified deterministic structures across all selected documents and passages."""
    corpus: dict[str, Any] = {
        'documents': [],
        'sections': [],
        'tables': [],
        'kv_pairs': [],
        'checklist_items': [],
        'qa_items': [],
        'issues': [],
    }
    seen_doc_ids = set()
    for doc in docs or []:
        doc_id = getattr(doc, 'id', None)
        if doc_id is not None:
            seen_doc_ids.add(doc_id)
        raw = None
        storage_name = getattr(doc, 'storage_name', '')
        if folder is not None and storage_name:
            path = Path(folder) / 'uploads' / storage_name
            if path.is_file():
                raw = path.read_bytes()
        extracted = extract_document_structure(doc, raw, sources)
        corpus['documents'].append(extracted)
        corpus['sections'].extend(extracted['sections'])
        corpus['tables'].extend(extracted['tables'])
        corpus['kv_pairs'].extend(extracted['kv_pairs'])
        corpus['checklist_items'].extend(extracted['checklist_items'])
        corpus['qa_items'].extend(extracted['qa_items'])
        corpus['issues'].extend(extracted['issues'])

    # Include extra sources (e.g., public captures or research passages) not tied to `docs`.
    orphan_sources = [s for s in (sources or []) if s.get('document_id') not in seen_doc_ids]
    if orphan_sources:
        blocks = [(str(s.get('text') or ''), str(s.get('location') or s.get('title') or 'fonte'), 0) for s in orphan_sources]
        parsed = _extract_from_text_blocks(blocks, doc_title='Fontes do trabalho', doc_id=None, sources=orphan_sources)
        corpus['sections'].extend(parsed['sections'])
        corpus['tables'].extend(parsed['tables'])
        corpus['kv_pairs'].extend(parsed['kv_pairs'])
        corpus['checklist_items'].extend(parsed['checklist_items'])
        corpus['qa_items'].extend(parsed['qa_items'])
    return corpus


def mine_process_dfg(table: dict[str, Any]) -> dict[str, Any]:
    """Symbolic Directly-Follows Graph (DFG) process mining from an event log table."""
    headers = table.get('headers') or []
    rows = table.get('rows') or []
    if not headers or not rows:
        return {'activities': [], 'relationships': []}

    def pick_col(pattern: str) -> str | None:
        return next((h for h in headers if re.search(pattern, normalize(h))), None)

    case_col = pick_col(r'\b(caso|case|lote|os|ordem|chamado|ticket|protocolo|pedido|id)\b')
    act_col = pick_col(r'\b(atividade|etapa|passo|acao|tarefa|evento|fase|estagio)\b')
    time_col = pick_col(r'\b(data|hora|timestamp|inicio|termino|emissao|quando|dt)\b')
    owner_col = pick_col(r'\b(responsavel|recurso|executor|area|setor|equipe|operador|dono)\b')
    if not (case_col and act_col):
        return {'activities': [], 'relationships': []}

    cases: dict[str, list[tuple[datetime | None, int, str, str]]] = defaultdict(list)
    for idx, row in enumerate(rows):
        cid = _clean(row.get(case_col))
        act = _clean(row.get(act_col))
        if not cid or not act:
            continue
        dt = _parse_dt(row.get(time_col)) if time_col else None
        owner = _clean(row.get(owner_col)) if owner_col else ''
        cases[cid].append((dt, idx, act, owner))

    transitions: Counter[tuple[str, str]] = Counter()
    act_counts: Counter[str] = Counter()
    act_owners: dict[str, Counter[str]] = defaultdict(Counter)
    act_inputs: dict[str, set[str]] = defaultdict(set)
    act_outputs: dict[str, set[str]] = defaultdict(set)

    for trace in cases.values():
        trace.sort(key=lambda item: (item[0] is None, item[0] or datetime.min, item[1]))
        prev = None
        for _, _, act, owner in trace:
            act_counts[act] += 1
            if owner:
                act_owners[act][owner] += 1
            if prev is not None and prev != act:
                transitions[(prev, act)] += 1
                act_outputs[prev].add(f'Passagem para {act}')
                act_inputs[act].add(f'Conclusão de {prev}')
            prev = act

    activities = []
    for act, count in act_counts.most_common(20):
        top_owner = act_owners[act].most_common(1)[0][0] if act_owners[act] else 'A confirmar na revisão'
        activities.append({
            'name': act,
            'count': count,
            'owner': top_owner,
            'inputs': sorted(act_inputs[act]) or ['Entrada inicial registrada no log'],
            'outputs': sorted(act_outputs[act]) or ['Registro de conclusão no log'],
            'source_id': table.get('source_id'),
        })

    relationships = [
        {
            'from_process': src,
            'to_process': dst,
            'item': f'Transição observada no log ({freq} ocorrência(s))',
            'occurrences': freq,
            'state': 'transição verificada por log de eventos (DFG)',
        }
        for (src, dst), freq in transitions.most_common(40)
    ]
    return {'activities': activities, 'relationships': relationships, 'cases_count': len(cases)}
