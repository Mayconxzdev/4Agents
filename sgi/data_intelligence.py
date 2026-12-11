"""Deterministic Document Intelligence, ETL Quality Audit, Hybrid Search, DOCX Autofill,
and Multi-Source Cross-Reference Engine for Agent 03.

Zero hidden LLM calls, zero silent guessing on ambiguous joins or incompatible units.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import difflib
from decimal import Decimal
import io
import math
from pathlib import Path
import re
from typing import Any

from docx import Document as DocxDocument
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .analytics import enrich_measurements, parse_value_with_unit, period, table
from .evidence import normalize, search_passages

# Unit conversion families (to base unit) — only compatible within same dimension
_UNIT_FAMILIES: dict[str, tuple[str, Decimal]] = {
    'kg': ('mass', Decimal('1')),
    'g': ('mass', Decimal('0.001')),
    'mg': ('mass', Decimal('0.000001')),
    't': ('mass', Decimal('1000')),
    'h': ('time', Decimal('3600')),
    'min': ('time', Decimal('60')),
    's': ('time', Decimal('1')),
    'm': ('length', Decimal('1')),
    'cm': ('length', Decimal('0.01')),
    'mm': ('length', Decimal('0.001')),
    'L': ('volume', Decimal('1')),
    'mL': ('volume', Decimal('0.001')),
    'm³': ('volume', Decimal('1000')),
    'R$': ('currency_brl', Decimal('1')),
    'US$': ('currency_usd', Decimal('1')),
    '%': ('percent', Decimal('1')),
    'un': ('count', Decimal('1')),
    'm²': ('area', Decimal('1')),
}


def classify_document(filename: str, text: str, *, tables_count: int = 0) -> dict[str, Any]:
    """Deterministically classify an imported document by extension, headings, and content cues."""
    ext = Path(filename or '').suffix.lower()
    norm = normalize(f'{filename} {text[:8000]}')

    if ext in ('.xlsx', '.csv'):
        if re.search(r'\b(checklist|inspecao|verificacao|nao conformidade)\b', norm):
            return {'category': 'formulario_registro', 'label': 'Planilha de registro / checklist', 'confidence': 0.85}
        return {'category': 'planilha_indicadores', 'label': 'Planilha de dados / indicadores', 'confidence': 0.92}
    if ext == '.pptx':
        return {'category': 'apresentacao', 'label': 'Apresentação / material de treinamento', 'confidence': 0.9}

    rules = [
        ('laudo_sst', 'Laudo / programa de SST ou NRs', r'\b(pgr|pcmso|ltcat|nr-\d+|insalubridade|periculosidade|aso|epi|cipa|sesmt)\b', 0.9),
        ('procedimento_pop', 'Procedimento operacional / instrução (POP/IT)', r'\b(procedimento|instrucao de trabalho|pop[-\s]?\d*|objetivo|responsabilidades|sequencia operacional)\b', 0.88),
        ('manual', 'Manual organizacional / qualidade', r'\b(manual de processos|manual da qualidade|manual operacional|macroprocesso|escopo do sgi)\b', 0.88),
        ('relatorio_auditoria', 'Relatório de auditoria / inspeção / NC', r'\b(relatorio de auditoria|auditoria interna|nao conformidade|evidencia objetiva|achado)\b', 0.86),
        ('formulario_registro', 'Formulário / ficha de verificação', r'\b(formulario|ficha de registro|checklist|\[\s?\]|☐)\b', 0.84),
        ('politica_contrato', 'Política, norma interna ou contrato', r'\b(politica da qualidade|diretrizes gerais|clausula|contrato|termo de referencia)\b', 0.82),
    ]
    best = {'category': 'documento_geral', 'label': 'Documento geral de referência', 'confidence': 0.55}
    best_hits = 0
    for cat, lbl, pat, base_conf in rules:
        hits = len(re.findall(pat, norm))
        if hits > best_hits:
            best_hits = hits
            best = {'category': cat, 'label': lbl, 'confidence': round(min(0.98, base_conf + 0.02 * hits), 2)}
    if best_hits == 0 and tables_count > 0:
        return {'category': 'formulario_registro', 'label': 'Documento tabular estruturado', 'confidence': 0.72}
    return best


def _shingles(text: str, k: int = 3) -> set[str]:
    words = re.findall(r'[a-z0-9]{2,}', normalize(text))
    if len(words) < k:
        return set(words)
    return {' '.join(words[i:i + k]) for i in range(len(words) - k + 1)}


def find_document_duplicates(docs: list[Any]) -> dict[str, Any]:
    """Identify exact SHA-256 duplicates and near-duplicate textual documents."""
    by_hash: dict[str, list[Any]] = defaultdict(list)
    for d in docs:
        sha = getattr(d, 'sha256', None) or (d.get('sha256') if isinstance(d, dict) else None)
        if sha:
            by_hash[sha].append(d)

    exact_duplicates = []
    for sha, items in by_hash.items():
        if len(items) > 1:
            exact_duplicates.append({
                'sha256': sha,
                'documents': [
                    {'id': getattr(x, 'id', x.get('id') if isinstance(x, dict) else None),
                     'title': getattr(x, 'title', x.get('title', '') if isinstance(x, dict) else ''),
                     'edition': getattr(x, 'edition', x.get('edition', '') if isinstance(x, dict) else '')}
                    for x in items
                ],
            })

    near_duplicates = []
    shingle_cache: list[tuple[Any, set[str]]] = []
    for d in docs:
        txt = getattr(d, 'extracted_text', None) or (d.get('extracted_text', '') if isinstance(d, dict) else '')
        sh = _shingles(txt[:25000])
        if len(sh) >= 4:
            shingle_cache.append((d, sh))

    for i in range(len(shingle_cache)):
        da, sa = shingle_cache[i]
        sha_a = getattr(da, 'sha256', None) or (da.get('sha256') if isinstance(da, dict) else None)
        id_a = getattr(da, 'id', None) or (da.get('id') if isinstance(da, dict) else None)
        title_a = getattr(da, 'title', None) or (da.get('title', '') if isinstance(da, dict) else '')
        for j in range(i + 1, len(shingle_cache)):
            db_, sb = shingle_cache[j]
            sha_b = getattr(db_, 'sha256', None) or (db_.get('sha256') if isinstance(db_, dict) else None)
            if sha_a and sha_a == sha_b:
                continue
            inter = len(sa & sb)
            union = len(sa | sb)
            sim = round(inter / union, 3) if union else 0.0
            if sim >= 0.65:
                id_b = getattr(db_, 'id', None) or (db_.get('id') if isinstance(db_, dict) else None)
                title_b = getattr(db_, 'title', None) or (db_.get('title', '') if isinstance(db_, dict) else '')
                near_duplicates.append({
                    'similarity': sim,
                    'doc_a': {'id': id_a, 'title': title_a},
                    'doc_b': {'id': id_b, 'title': title_b},
                })

    return {
        'exact_duplicates': exact_duplicates,
        'near_duplicates': near_duplicates,
        'total_alerts': len(exact_duplicates) + len(near_duplicates),
    }


def compare_documents(
    doc_a: Any,
    doc_b: Any,
    lines_a: list[str] | None = None,
    lines_b: list[str] | None = None,
) -> dict[str, Any]:
    """Structured comparison between two revisions or two distinct documents."""
    title_a = getattr(doc_a, 'title', None) or (doc_a.get('title', 'Doc A') if isinstance(doc_a, dict) else 'Doc A')
    title_b = getattr(doc_b, 'title', None) or (doc_b.get('title', 'Doc B') if isinstance(doc_b, dict) else 'Doc B')
    ed_a = getattr(doc_a, 'edition', None) or (doc_a.get('edition', '1') if isinstance(doc_a, dict) else '1')
    ed_b = getattr(doc_b, 'edition', None) or (doc_b.get('edition', '1') if isinstance(doc_b, dict) else '1')
    a = lines_a if lines_a is not None else (getattr(doc_a, 'extracted_text', '') or '').splitlines()
    b = lines_b if lines_b is not None else (getattr(doc_b, 'extracted_text', '') or '').splitlines()

    diff_lines = list(difflib.unified_diff(a, b, fromfile=f'{title_a} (rev {ed_a})', tofile=f'{title_b} (rev {ed_b})', lineterm=''))
    added = [ln[1:] for ln in diff_lines if ln.startswith('+') and not ln.startswith('+++')]
    removed = [ln[1:] for ln in diff_lines if ln.startswith('-') and not ln.startswith('---')]
    ratio = round(difflib.SequenceMatcher(None, '\n'.join(a)[:40000], '\n'.join(b)[:40000]).ratio(), 3)
    return {
        'doc_a': {'id': getattr(doc_a, 'id', None), 'title': title_a, 'edition': ed_a},
        'doc_b': {'id': getattr(doc_b, 'id', None), 'title': title_b, 'edition': ed_b},
        'similarity_ratio': ratio,
        'added_count': len(added),
        'removed_count': len(removed),
        'added_sample': added[:25],
        'removed_sample': removed[:25],
        'unified_diff': diff_lines[:300],
    }


def hybrid_search_documents(
    db,
    company_id: int,
    query: str,
    *,
    scope_id=None,
    limit: int = 25,
    semantic_model: str | None = None,
    allowed_doc_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Hybrid search combining SQLite FTS5 BM25 ranking, passage match and optional local semantic rerank."""
    from .models import Document, DocumentPassage
    from .search import document_match_ids

    lexical_hits = search_passages(db, company_id, query, limit=max(limit * 2, 40), scope_id=scope_id)
    if allowed_doc_ids is not None:
        lexical_hits = [h for h in lexical_hits if h.get('document_id') in allowed_doc_ids]
    fts_doc_ids: list[int] = []
    try:
        fts_doc_ids = document_match_ids(db, company_id, query, scope_id=scope_id, limit=60)
        if allowed_doc_ids is not None:
            fts_doc_ids = [did for did in fts_doc_ids if did in allowed_doc_ids]
    except Exception:
        fts_doc_ids = []

    fts_rank = {did: (len(fts_doc_ids) - idx) / max(1, len(fts_doc_ids)) for idx, did in enumerate(fts_doc_ids)}
    _cmd_stop = frozenset({
        'de', 'da', 'do', 'das', 'dos', 'em', 'no', 'na', 'nos', 'nas', 'para', 'por', 'com', 'sem', 'ou', 'que',
        'sobre', 'como', 'qual', 'quais', 'fazer', 'gerar', 'criar', 'cruzar', 'consultar', 'verificar',
        'documento', 'documentos', 'planilha', 'planilhas', 'modelo', 'dados', 'automatico', 'graficos',
        'preencher', 'arquivo', 'arquivos', 'empresa', 'docx', 'xlsx', 'csv', 'pdf',
    })
    words_all = [w for w in re.findall(r'[^\W_]+', normalize(query), flags=re.UNICODE) if len(w) >= 2]
    words = [w for w in words_all if w not in _cmd_stop] or words_all

    # Include top FTS document opening/matching passages if not already captured by strict all-words match
    seen_pid = {h['passage_id'] for h in lexical_hits}
    from sqlalchemy import select
    if fts_doc_ids and len(lexical_hits) < limit:
        extra_rows = db.execute(
            select(DocumentPassage, Document)
            .join(Document, DocumentPassage.document_id == Document.id)
            .where(Document.id.in_(fts_doc_ids[:20]), Document.company_id == company_id, Document.is_current.is_(True))
            .order_by(DocumentPassage.position)
        ).all()
        for p, doc in extra_rows:
            if p.id in seen_pid:
                continue
            pnorm = normalize(f'{doc.title} {p.body}')
            overlap = sum(1 for w in words if w in pnorm)
            if overlap >= max(1, len(words) // 2):
                seen_pid.add(p.id)
                lexical_hits.append({
                    'document_id': doc.id,
                    'passage_id': p.id,
                    'title': doc.title,
                    'location': p.location,
                    'snippet': p.body[:620],
                    'text': p.body,
                    'sha256': doc.sha256,
                    'edition': doc.edition,
                    'confidentiality': doc.confidentiality,
                })

    # Natural-language / multi-topic query fallback: rank passages by significant term coverage
    if not lexical_hits and words:
        stmt = (
            select(DocumentPassage, Document)
            .join(Document, DocumentPassage.document_id == Document.id)
            .where(
                DocumentPassage.company_id == company_id,
                Document.company_id == company_id,
                Document.scope_id == scope_id,
                Document.is_current.is_(True),
            )
            .order_by(Document.id.desc(), DocumentPassage.position)
            .limit(400)
        )
        all_rows = db.execute(stmt).all()
        for p, doc in all_rows:
            if allowed_doc_ids is not None and doc.id not in allowed_doc_ids:
                continue
            pnorm = normalize(f'{doc.title} {p.body}')
            hits_cnt = sum(1 for w in words if len(w) >= 3 and re.search(r'(?<!\w)' + re.escape(w), pnorm))
            if hits_cnt >= 1:
                lexical_hits.append({
                    'document_id': doc.id,
                    'passage_id': p.id,
                    'title': doc.title,
                    'location': p.location,
                    'snippet': p.body[:620],
                    'text': p.body,
                    'sha256': doc.sha256,
                    'edition': doc.edition,
                    'confidentiality': doc.confidentiality,
                })

    scored = []
    for idx, hit in enumerate(lexical_hits):
        text_val = hit.get('text') or hit.get('snippet') or ''
        pnorm = normalize(text_val)
        term_cov = sum(1 for w in words if w in pnorm) / max(1, len(words)) if words else 0.0
        fts_bonus = fts_rank.get(hit['document_id'], 0.0)
        lex_score = round(0.65 * term_cov + 0.35 * fts_bonus, 4)
        scored.append({**hit, 'text': text_val, 'score': lex_score})

    scored.sort(key=lambda x: -x['score'])
    mode = 'lexical_fts5' if fts_doc_ids else 'lexical_passagens'

    if semantic_model and scored:
        from .semantic import rerank
        reranked, ok = rerank(query, scored, semantic_model)
        if ok:
            scored = reranked
            mode = 'hibrida_fts5_semantica'

    return {
        'query': query,
        'mode': mode,
        'fts_matched_docs': len(fts_doc_ids),
        'hits': scored[:limit],
    }


def build_grounded_qa(
    db,
    company: Any,
    docs: list[Any],
    sources: list[dict[str, Any]],
    query: str,
    *,
    scope_id=None,
    semantic_model: str | None = None,
) -> dict[str, Any]:
    """Answer document queries strictly grounded in verifiable passages, without inventing facts."""
    allowed_ids = {d.id for d in docs} if docs else None
    search_res = hybrid_search_documents(
        db, company.id, query, scope_id=scope_id, limit=12,
        semantic_model=semantic_model, allowed_doc_ids=allowed_ids,
    )
    hits = search_res['hits']

    classifications = [
        {
            'document_id': d.id,
            'title': d.title,
            'edition': d.edition,
            **classify_document(d.filename, d.extracted_text or ''),
        }
        for d in docs
    ]
    dups = find_document_duplicates(docs)

    comp_res = None
    if len(docs) >= 2 and re.search(r'\b(compar|diferenc|revis|alterac|mudanc)\b', normalize(query)):
        # Prefer same series revisions if available, else first two documents
        by_series = defaultdict(list)
        for d in docs:
            by_series[d.series_id or d.id].append(d)
        pair = next((sorted(v, key=lambda x: x.revision_index) for v in by_series.values() if len(v) >= 2), None)
        if not pair:
            pair = docs[:2]
        comp_res = compare_documents(pair[0], pair[-1])

    if not hits:
        answer_text = (
            f'Nenhuma passagem diretamente correspondente a "{query}" foi localizada no acervo vigente '
            f'({len(docs)} documento(s) consultado(s)). Nenhuma informação ausente foi inferida.'
        )
    else:
        ev_lines = [
            f'• [{h["title"]} · {h["location"]} · ed. {h.get("edition", "1")}]: {h["snippet"][:260]}'
            for h in hits[:5]
        ]
        answer_text = (
            f'Foram localizados {len(hits)} trecho(s) fundamentado(s) no acervo ({search_res["mode"]}):\n'
            + '\n'.join(ev_lines)
        )

    return {
        'company': getattr(company, 'name', ''),
        'query': query,
        'search_mode': search_res['mode'],
        'grounded_answer': answer_text,
        'evidence_hits': hits,
        'classifications': classifications,
        'duplicates': dups,
        'comparison': comp_res,
        'uncertainties': [
            'Respostas estritamente limitadas aos trechos indexados vigentes; ausência de evidência não implica conformidade nem inexistência real.',
        ],
    }


def autofill_docx_template(
    template_bytes: bytes,
    context_map: dict[str, str],
    *,
    company: Any = None,
) -> tuple[bytes, dict[str, Any]]:
    """Fill {{placeholder}} or [PLACEHOLDER] tokens in a DOCX template preserving structure.

    Never fabricates missing fields: returns exact filled vs pending placeholders.
    """
    doc = DocxDocument(io.BytesIO(template_bytes))
    base_map: dict[str, str] = {}
    if company is not None:
        base_map.update({
            'empresa': str(getattr(company, 'name', '') or ''),
            'razao_social': str(getattr(company, 'name', '') or ''),
            'cnpj': str(getattr(company, 'cnpj', '') or ''),
            'setor': str(getattr(company, 'sector', '') or ''),
            'atividade': str(getattr(company, 'sector', '') or ''),
            'cnae': str(getattr(company, 'cnae_principal', '') or ''),
            'uf': str(getattr(company, 'uf', '') or ''),
            'trabalhadores': str(getattr(company, 'headcount', '') or '') if getattr(company, 'headcount', None) is not None else '',
        })
    for k, v in (context_map or {}).items():
        if v is not None and str(v).strip() != '':
            base_map[normalize(k).replace(' ', '_')] = str(v).strip()
            base_map[normalize(k)] = str(v).strip()

    token_re = re.compile(r'\{\{\s*([^{}]{1,80}?)\s*\}\}|\[\s*([A-Z0-9_ .-]{2,60})\s*\]')
    filled: list[str] = []
    missing: list[str] = []

    def replace_text(text: str) -> str:
        def _sub(match: re.Match) -> str:
            raw_key = (match.group(1) or match.group(2) or '').strip()
            norm_space = normalize(raw_key)
            norm_under = norm_space.replace(' ', '_')
            val = base_map.get(norm_under) or base_map.get(norm_space)
            if val:
                if raw_key not in filled:
                    filled.append(raw_key)
                return val
            if raw_key not in missing:
                missing.append(raw_key)
            return match.group(0)
        return token_re.sub(_sub, text)

    for p in doc.paragraphs:
        if token_re.search(p.text or ''):
            new_text = replace_text(p.text)
            if new_text != p.text:
                p.text = new_text

    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if token_re.search(p.text or ''):
                        new_text = replace_text(p.text)
                        if new_text != p.text:
                            p.text = new_text

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue(), {
        'filled_placeholders': filled,
        'missing_placeholders': missing,
        'filled_count': len(filled),
        'missing_count': len(missing),
    }


def _clean_cell(val: Any) -> str:
    return '' if val is None else ' '.join(str(val).split()).strip()


def _detect_key_score(col_name: str, non_empty_vals: list[str], is_period: bool) -> int:
    n = normalize(col_name)
    score = 0
    if is_period:
        score += 35
    if re.search(r'\b(id|codigo|cod|cpf|cnpj|sku|lote|matricula|setor|departamento|unidade|filial|produto|item|equipamento|processo|categoria|fornecedor)\b', n):
        score += 30
    if non_empty_vals:
        uniq_ratio = len(set(non_empty_vals)) / len(non_empty_vals)
        if 0.15 <= uniq_ratio <= 1.0:
            score += 15
    return score


def audit_tabular_dataset(
    raw: bytes,
    filename: str,
    sheet: str = '',
    *,
    document_id: int | None = None,
    sha256: str = '',
) -> dict[str, Any]:
    """Deep tabular profile & data-quality audit with shifted header detection, units,
    duplicates, missing cells, contradictory records, and physical cell lineage.
    """
    positions: list[int] = []
    header_info: dict[str, Any] = {}
    headers, rows = table(raw, filename, sheet, positions=positions, auto_detect_header=True, header_info=header_info)
    header_row = int(header_info.get('header_row') or 1)
    col_letters = header_info.get('column_letters') or {h: get_column_letter(i + 1) for i, h in enumerate(headers)}

    columns_meta: list[dict[str, Any]] = []
    unit_conflicts: list[dict[str, Any]] = []
    missing_cells: list[dict[str, Any]] = []
    parsed_col_values: dict[str, list[tuple[int, Decimal | None, str, str]]] = {}

    for col_idx, col_name in enumerate(headers):
        cl = col_letters[col_name]
        non_empty = []
        period_vals = []
        num_vals: list[tuple[int, Decimal, str]] = []
        units_count: Counter[str] = Counter()
        unit_cells: dict[str, list[str]] = defaultdict(list)
        col_missing = 0
        period_ok = 0
        num_ok = 0
        row_tuples: list[tuple[int, Decimal | None, str, str]] = []

        for r_idx, row in enumerate(rows):
            phys_row = positions[r_idx] if r_idx < len(positions) else (header_row + 1 + r_idx)
            cell_coord = f'{cl}{phys_row}'
            raw_v = row[col_idx] if col_idx < len(row) else None
            txt = _clean_cell(raw_v)
            if not txt:
                col_missing += 1
                if len(missing_cells) < 60:
                    missing_cells.append({'sheet': sheet or '-', 'column': col_name, 'cell': cell_coord, 'row': phys_row})
                row_tuples.append((phys_row, None, '', ''))
                continue
            non_empty.append(txt)
            is_p = False
            try:
                p_norm = period(raw_v)
                period_ok += 1
                period_vals.append(p_norm)
                is_p = True
            except Exception:
                p_norm = ''

            parsed_dec = None
            parsed_unit = ''
            if not is_p:
                try:
                    parsed_dec, parsed_unit = parse_value_with_unit(raw_v)
                    num_ok += 1
                    num_vals.append((phys_row, parsed_dec, parsed_unit))
                    if parsed_unit:
                        units_count[parsed_unit] += 1
                        if len(unit_cells[parsed_unit]) < 6:
                            unit_cells[parsed_unit].append(cell_coord)
                except ValueError:
                    pass
            row_tuples.append((phys_row, parsed_dec, parsed_unit, p_norm or txt))

        parsed_col_values[col_name] = row_tuples
        n_present = len(non_empty)
        is_period_col = bool(n_present and period_ok == n_present)
        is_numeric_col = bool(n_present and not is_period_col and num_ok == n_present)

        # Infer semantic type
        if is_period_col:
            inferred_type = 'period'
        elif is_numeric_col:
            inferred_type = 'unit_numeric' if units_count else 'numeric'
        elif n_present and num_ok >= max(2, int(0.6 * n_present)):
            inferred_type = 'mixed_numeric_text'
        elif n_present and len({x.casefold() for x in non_empty}) >= 2 and re.search(r'(^|[^a-z0-9])(id|codigo|cod|cpf|cnpj|protocolo|os|lote|matricula)([^a-z0-9]|$)', normalize(col_name)):
            inferred_type = 'identifier'
        else:
            inferred_type = 'categorical_or_text'

        # Check incompatible units in the same column
        distinct_units = sorted(units_count)
        if len(distinct_units) > 1:
            families = {_UNIT_FAMILIES.get(u, (u, Decimal(1)))[0] for u in distinct_units}
            unit_conflicts.append({
                'sheet': sheet or '-',
                'column': col_name,
                'units': dict(units_count),
                'same_dimension': len(families) == 1,
                'families': sorted(families),
                'sample_cells': {u: unit_cells[u] for u in distinct_units},
                'severity': 'média' if len(families) == 1 else 'alta',
                'message': (
                    f'Coluna "{col_name}" mistura unidades convertíveis ({", ".join(distinct_units)}) — padronizar antes de somar/comparar.'
                    if len(families) == 1 else
                    f'Unidades INCOMPATÍVEIS na coluna "{col_name}" ({", ".join(distinct_units)}) de dimensões distintas!'
                ),
            })

        columns_meta.append({
            'name': col_name,
            'letter': cl,
            'type': inferred_type,
            'numeric': is_numeric_col,
            'period': is_period_col,
            'present_count': n_present,
            'missing_count': col_missing,
            'distinct_count': len({x.casefold() for x in non_empty}),
            'units_detected': distinct_units,
            'unit_counts': dict(units_count),
        })

    # Detect exact duplicate rows (ignoring row number)
    seen_row_sig: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for r_idx, row in enumerate(rows):
        phys_row = positions[r_idx] if r_idx < len(positions) else (header_row + 1 + r_idx)
        sig = tuple(_clean_cell(row[i] if i < len(row) else None).casefold() for i in range(len(headers)))
        seen_row_sig[sig].append(phys_row)
    duplicate_rows = [
        {'rows': rlist, 'sample': list(sig[:5])}
        for sig, rlist in seen_row_sig.items() if len(rlist) > 1
    ]

    # Detect contradictory records: same candidate key (period or identifier) with conflicting numeric values
    contradictory_records: list[dict[str, Any]] = []
    key_candidates = [
        c['name'] for c in columns_meta
        if c['type'] in ('period', 'identifier') or (c['type'] == 'categorical_or_text' and 2 <= c['distinct_count'] <= max(2, len(rows)))
    ]
    val_cols = [c['name'] for c in columns_meta if c['numeric']]
    if key_candidates and val_cols:
        # Check primary key candidate (prefer identifier over period if both exist, or pair key+period)
        id_cols = [c['name'] for c in columns_meta if c['type'] == 'identifier']
        check_key = id_cols[0] if id_cols else key_candidates[0]
        by_key: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
        key_idx = headers.index(check_key)
        for r_idx, row in enumerate(rows):
            phys_row = positions[r_idx] if r_idx < len(positions) else (header_row + 1 + r_idx)
            kval = _clean_cell(row[key_idx])
            if not kval:
                continue
            vals_map = {vc: _clean_cell(row[headers.index(vc)]) for vc in val_cols[:4]}
            by_key[kval].append((phys_row, vals_map))
        # Only treat non-period keys (or exact duplicate periods when column is uniquely keyed in principle)
        for kval, entries in by_key.items():
            if len(entries) < 2:
                continue
            for vc in val_cols[:4]:
                distinct_vals = {e[1].get(vc, '') for e in entries if e[1].get(vc, '') != ''}
                if len(distinct_vals) > 1 and check_key in id_cols:
                    contradictory_records.append({
                        'sheet': sheet or '-',
                        'key_column': check_key,
                        'key_value': kval,
                        'value_column': vc,
                        'conflicting_values': sorted(distinct_vals),
                        'rows': [e[0] for e in entries],
                        'cells': [f'{col_letters[vc]}{e[0]}' for e in entries],
                    })

    return {
        'document_id': document_id,
        'filename': filename,
        'sha256': sha256,
        'sheet': sheet or '',
        'header_row': header_row,
        'header_deduplicated': bool(header_info.get('deduplicated')),
        'rows_count': len(rows),
        'headers': headers,
        'column_letters': col_letters,
        'columns': columns_meta,
        'positions': positions,
        'raw_rows': rows,
        'quality_issues': {
            'missing_cells': missing_cells,
            'missing_count': sum(c['missing_count'] for c in columns_meta),
            'duplicate_rows': duplicate_rows,
            'unit_conflicts': unit_conflicts,
            'contradictory_records': contradictory_records,
        },
    }


def _distinct_keys_for_column(ds: dict[str, Any], col_name: str, is_period: bool) -> set[str]:
    idx = ds['headers'].index(col_name)
    out = set()
    for row in ds['raw_rows']:
        raw_v = row[idx] if idx < len(row) else None
        txt = _clean_cell(raw_v)
        if not txt:
            continue
        if is_period:
            try:
                out.add(period(raw_v))
                continue
            except Exception:
                pass
        out.add(txt.casefold())
    return out


def discover_candidate_relationships(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify candidate join keys across multiple datasets/sheets, validate cardinality
    and unit compatibility, and surface explicit ambiguities without silent guessing.
    """
    if len(datasets) < 2:
        return {'candidates': [], 'ambiguities': [], 'missing_questions': []}

    candidates: list[dict[str, Any]] = []
    ambiguities: list[str] = []
    missing_questions: list[dict[str, Any]] = []

    for i in range(len(datasets)):
        da = datasets[i]
        for j in range(i + 1, len(datasets)):
            db_ = datasets[j]
            pair_matches: list[dict[str, Any]] = []
            for ca in da['columns']:
                if ca['numeric']:
                    continue
                keys_a = _distinct_keys_for_column(da, ca['name'], ca['period'])
                if not keys_a:
                    continue
                for cb in db_['columns']:
                    if cb['numeric']:
                        continue
                    keys_b = _distinct_keys_for_column(db_, cb['name'], cb['period'])
                    if not keys_b:
                        continue
                    common = keys_a & keys_b
                    if not common:
                        continue
                    overlap_a = len(common) / len(keys_a)
                    overlap_b = len(common) / len(keys_b)
                    if max(overlap_a, overlap_b) < 0.3:
                        continue

                    # Compute cardinality
                    ia = da['headers'].index(ca['name'])
                    ib = db_['headers'].index(cb['name'])
                    counts_a = Counter(
                        (period(r[ia]) if ca['period'] else _clean_cell(r[ia]).casefold())
                        for r in da['raw_rows'] if _clean_cell(r[ia])
                    )
                    counts_b = Counter(
                        (period(r[ib]) if cb['period'] else _clean_cell(r[ib]).casefold())
                        for r in db_['raw_rows'] if _clean_cell(r[ib])
                    )
                    max_a = max((counts_a[k] for k in common), default=1)
                    max_b = max((counts_b[k] for k in common), default=1)
                    if max_a == 1 and max_b == 1:
                        card = '1:1'
                    elif max_a > 1 and max_b == 1:
                        card = 'N:1'
                    elif max_a == 1 and max_b > 1:
                        card = '1:N'
                    else:
                        card = 'M:N'

                    name_sim = difflib.SequenceMatcher(None, normalize(ca['name']), normalize(cb['name'])).ratio()
                    pair_matches.append({
                        'dataset_a': f"{da['filename']}#{da['sheet'] or 'principal'}",
                        'dataset_b': f"{db_['filename']}#{db_['sheet'] or 'principal'}",
                        'index_a': i,
                        'index_b': j,
                        'key_col_a': ca['name'],
                        'key_col_b': cb['name'],
                        'join_mode': 'period' if (ca['period'] and cb['period']) else 'key',
                        'cardinality': card,
                        'matched_keys': len(common),
                        'overlap_pct': round(min(overlap_a, overlap_b) * 100.0, 1),
                        'unmatched_a_count': len(keys_a - keys_b),
                        'unmatched_b_count': len(keys_b - keys_a),
                        'score': round((len(common) * 2) + (overlap_a + overlap_b) * 30 + name_sim * 25 + (15 if ca['period'] and cb['period'] else 0), 2),
                    })

            pair_matches.sort(key=lambda m: -m['score'])
            candidates.extend(pair_matches)

            # Flag genuine ambiguity: >=2 strong distinct join keys or M:N relationship
            strong = [m for m in pair_matches if m['overlap_pct'] >= 40.0]
            distinct_pairs = {(m['key_col_a'], m['key_col_b']) for m in strong}
            if len(distinct_pairs) > 1:
                opts_lbl = [f"{m['key_col_a']} <-> {m['key_col_b']} ({m['cardinality']}, {m['overlap_pct']}%)" for m in strong[:4]]
                ambiguities.append(
                    f"Múltiplas chaves candidatas entre {da['filename']} e {db_['filename']}: {', '.join(opts_lbl)}."
                )
                missing_questions.append({
                    'key': 'join_key_pair',
                    'label': f'Qual par de chaves deve ligar "{da["filename"]}" e "{db_["filename"]}"?',
                    'reason': 'Mais de uma coluna apresentou sobreposição alta; confirmar evita cruzar pela chave errada.',
                    'field_type': 'choice',
                    'options': [f"{m['key_col_a']}::{m['key_col_b']}" for m in strong[:4]],
                    'default': f"{strong[0]['key_col_a']}::{strong[0]['key_col_b']}",
                })
            elif strong and strong[0]['cardinality'] == 'M:N':
                ambiguities.append(
                    f"Cardinalidade M:N detectada em {strong[0]['key_col_a']} <-> {strong[0]['key_col_b']}: agregação obrigatória antes do cálculo para não duplicar linhas."
                )

    candidates.sort(key=lambda m: -m['score'])
    return {
        'candidates': candidates,
        'ambiguities': list(dict.fromkeys(ambiguities)),
        'missing_questions': missing_questions,
    }


def _convert_unit_if_compatible(val: Decimal, unit: str, target_unit: str) -> Decimal:
    if not unit or not target_unit or unit == target_unit:
        return val
    fam_src = _UNIT_FAMILIES.get(unit)
    fam_dst = _UNIT_FAMILIES.get(target_unit)
    if not fam_src or not fam_dst or fam_src[0] != fam_dst[0]:
        raise ValueError(f'Unidades incompatíveis: "{unit}" e "{target_unit}".')
    return (val * fam_src[1]) / fam_dst[1]


def execute_multisource_join(
    datasets: list[dict[str, Any]],
    *,
    join_spec: dict[str, Any] | None = None,
    guided_answers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a verified multi-source cross-reference calculation with full cell/row/column lineage."""
    if len(datasets) < 2:
        raise ValueError('cruzamento_dados requer pelo menos duas planilhas ou abas com dados.')

    rel_info = discover_candidate_relationships(datasets)
    spec = dict(join_spec or {})
    guided = guided_answers or {}

    if not spec and guided.get('join_key_pair') and '::' in str(guided['join_key_pair']):
        ka, kb = [x.strip() for x in str(guided['join_key_pair']).split('::', 1)]
        spec.setdefault('key_col_a', ka)
        spec.setdefault('key_col_b', kb)

    if not spec.get('key_col_a') or not spec.get('key_col_b'):
        if rel_info['ambiguities'] and not guided.get('join_key_pair') and len(rel_info['missing_questions']) > 0:
            # Do not silently guess when multiple distinct key pairs exist
            raise ValueError(rel_info['ambiguities'][0] + ' Confirme o par de chaves nas lacunas guiadas.')
        if not rel_info['candidates']:
            raise ValueError('Nenhum relacionamento candidato com sobreposição suficiente foi encontrado entre as planilhas.')
        top = rel_info['candidates'][0]
        ds_a = datasets[top['index_a']]
        ds_b = datasets[top['index_b']]
        key_a = top['key_col_a']
        key_b = top['key_col_b']
        join_mode = top['join_mode']
        cardinality = top['cardinality']
    else:
        ds_a = datasets[int(spec.get('index_a', 0))]
        ds_b = datasets[int(spec.get('index_b', 1))]
        key_a = spec['key_col_a']
        key_b = spec['key_col_b']
        ca = next((c for c in ds_a['columns'] if c['name'] == key_a), {})
        cb = next((c for c in ds_b['columns'] if c['name'] == key_b), {})
        join_mode = spec.get('join_mode') or ('period' if ca.get('period') and cb.get('period') else 'key')
        cardinality = 'confirmada'

    # Select numeric value columns (not IDs)
    num_cols_a = [c for c in ds_a['columns'] if c['numeric']]
    num_cols_b = [c for c in ds_b['columns'] if c['numeric']]
    if not num_cols_a or not num_cols_b:
        raise ValueError('Ambas as fontes precisam possuir ao menos uma coluna numérica para cálculo cruzado.')

    def select_numeric_column(columns, name, filename):
        if not name:
            return columns[0]
        column = next((c for c in columns if c['name'] == name), None)
        if column is None:
            raise ValueError(f'Não foi encontrada a coluna numérica "{name}" em {filename}. Confirme a coluna para calcular.')
        return column

    col_meta_a = select_numeric_column(num_cols_a, spec.get('value_col_a'), ds_a['filename'])
    col_meta_b = select_numeric_column(num_cols_b, spec.get('value_col_b'), ds_b['filename'])
    val_col_a = col_meta_a['name']
    val_col_b = col_meta_b['name']
    operation = spec.get('operation') or 'razao'
    if operation not in ('percentual', 'razao', 'diferenca', 'soma'):
        raise ValueError('Operação de cruzamento inválida.')

    units_a = list(col_meta_a.get('units_detected') or [])
    units_b = list(col_meta_b.get('units_detected') or [])
    target_unit_a = units_a[0] if units_a else ''
    target_unit_b = units_b[0] if units_b else ''

    # Intra-column unit incompatibility check
    for ds_lbl, col_n, us in ((ds_a['filename'], val_col_a, units_a), (ds_b['filename'], val_col_b, units_b)):
        if len(us) > 1:
            fams = {_UNIT_FAMILIES.get(u, (u, Decimal(1)))[0] for u in us}
            if len(fams) > 1:
                raise ValueError(f'Unidades incompatíveis na coluna "{col_n}" de {ds_lbl}: {", ".join(us)}. Corrija a planilha antes de calcular.')

    fam_a = _UNIT_FAMILIES.get(target_unit_a, (target_unit_a, Decimal(1)))[0]
    fam_b = _UNIT_FAMILIES.get(target_unit_b, (target_unit_b, Decimal(1)))[0]
    same_dimension = fam_a == fam_b
    both_labelled = bool(target_unit_a and target_unit_b)
    if not same_dimension and operation != 'razao':
        raise ValueError(
            f'Unidades incompatíveis entre fontes ("{val_col_a}" em {target_unit_a or "sem unidade"} '
            f'e "{val_col_b}" em {target_unit_b or "sem unidade"}) para a operação "{operation}". '
            'Padronize as unidades na planilha antes de calcular.'
        )

    def aggregate_ds(ds: dict[str, Any], kcol: str, vcol: str, conv_unit: str) -> tuple[dict[str, Decimal], dict[str, list[str]], dict[str, list[int]]]:
        ki = ds['headers'].index(kcol)
        vi = ds['headers'].index(vcol)
        kl = ds['column_letters'][kcol]
        vl = ds['column_letters'][vcol]
        sums: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
        cells: dict[str, list[str]] = defaultdict(list)
        rnums: dict[str, list[int]] = defaultdict(list)
        for r_idx, row in enumerate(ds['raw_rows']):
            phys_row = ds['positions'][r_idx] if r_idx < len(ds['positions']) else (ds['header_row'] + 1 + r_idx)
            raw_k = row[ki]
            if not _clean_cell(raw_k):
                continue
            k = period(raw_k) if join_mode == 'period' else _clean_cell(raw_k)
            val_dec, u = parse_value_with_unit(row[vi])
            if conv_unit and not u:
                raise ValueError(
                    f'{ds["filename"]}, célula {vl}{phys_row}: valor sem unidade na coluna "{vcol}". '
                    'Padronize as unidades na planilha antes de calcular.'
                )
            val_dec = _convert_unit_if_compatible(val_dec, u, conv_unit)
            sums[k] += val_dec
            rnums[k].append(phys_row)
            if len(cells[k]) < 16:
                cells[k].extend([f'{kl}{phys_row}', f'{vl}{phys_row}'])
        return sums, cells, rnums

    normalized_unit_b = target_unit_a if same_dimension else target_unit_b
    sums_a, cells_a, rows_a = aggregate_ds(ds_a, key_a, val_col_a, target_unit_a)
    sums_b, cells_b, rows_b = aggregate_ds(ds_b, key_b, val_col_b, normalized_unit_b)
    result_unit = target_unit_a or 'índice'
    if operation == 'percentual':
        result_unit = '%'
    elif operation == 'razao':
        result_unit = 'índice' if same_dimension else f'{target_unit_a or val_col_a}/{target_unit_b or val_col_b}'

    common_keys = sorted(set(sums_a) & set(sums_b))
    if not common_keys:
        raise ValueError('Nenhuma chave correspondente encontrada entre as colunas numéricas válidas.')

    measurements = []
    lineage_records = []
    for k in common_keys:
        va = sums_a[k]
        vb = sums_b[k]
        if operation in ('percentual', 'razao') and vb == 0:
            raise ValueError(f'Denominador zero encontrado na chave "{k}" ({ds_b["filename"]}).')
        if operation == 'percentual':
            res_val = (va / vb) * Decimal(100)
        elif operation == 'razao':
            res_val = va / vb
        elif operation == 'diferenca':
            res_val = va - vb
        else:
            res_val = va + vb

        measurements.append({
            'period': k,
            'key': k,
            'value': float(res_val.quantize(Decimal('0.0001'))),
            'rows': len(rows_a[k]) + len(rows_b[k]),
            'numerator': str(va),
            'denominator': str(vb),
        })
        lineage_records.append({
            'key': k,
            'value_a': str(va),
            'value_b': str(vb),
            'result': str(res_val.quantize(Decimal('0.0001'))),
            'source_a_file': ds_a['filename'],
            'source_a_sheet': ds_a['sheet'] or '-',
            'source_a_rows': rows_a[k],
            'source_a_cells': cells_a[k],
            'source_b_file': ds_b['filename'],
            'source_b_sheet': ds_b['sheet'] or '-',
            'source_b_rows': rows_b[k],
            'source_b_cells': cells_b[k],
        })

    target = spec.get('target')
    higher = spec.get('higher_is_better', True)
    measurements = enrich_measurements(measurements, target=target, higher_is_better=higher)

    # A categorical key has no temporal order. Never interpret its sort order as a trend.
    trend = None if join_mode == 'key' else 'estável'
    if join_mode != 'key' and len(measurements) >= 2:
        ys = [m['value'] for m in measurements]
        n = len(ys)
        xs = list(range(n))
        mx = sum(xs) / n
        my = sum(ys) / n
        num_t = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den_t = sum((x - mx) ** 2 for x in xs)
        slope = (num_t / den_t) if den_t > 0 else 0.0
        if slope > max(1e-6, abs(my) * 0.01):
            trend = 'crescente'
        elif slope < -max(1e-6, abs(my) * 0.01):
            trend = 'decrescente'

    return {
        'operation': operation,
        'join_mode': join_mode,
        'target': target,
        'higher_is_better': bool(higher),
        'cardinality': cardinality,
        'unit': result_unit,
        'trend': trend,
        'source_a': {'filename': ds_a['filename'], 'sheet': ds_a['sheet'], 'header_row': ds_a['header_row'], 'key_col': key_a, 'value_col': val_col_a, 'document_id': ds_a.get('document_id'), 'sha256': ds_a.get('sha256', '')},
        'source_b': {'filename': ds_b['filename'], 'sheet': ds_b['sheet'], 'header_row': ds_b['header_row'], 'key_col': key_b, 'value_col': val_col_b, 'document_id': ds_b.get('document_id'), 'sha256': ds_b.get('sha256', '')},
        'matched_keys': len(common_keys),
        'unmatched_a': sorted(set(sums_a) - set(sums_b)),
        'unmatched_b': sorted(set(sums_b) - set(sums_a)),
        'measurements': measurements,
        'lineage': lineage_records,
        'relationships': rel_info['candidates'][:10],
        'datasets_quality': [
            {
                'filename': d['filename'],
                'sheet': d['sheet'],
                'header_row': d['header_row'],
                'rows_count': d['rows_count'],
                'quality_issues': d['quality_issues'],
            }
            for d in datasets
        ],
    }
