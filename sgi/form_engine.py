"""Structured form schema; conditional rules, safe AST calculated fields, validation, CSV/XLSX reimport and KPI binding."""
from __future__ import annotations
import ast
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import io
import math
import operator
from pathlib import Path
import re
from datetime import date, datetime
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .analytics import enrich_measurements, period as parse_period

TYPES = {'text', 'textarea', 'number', 'calculated', 'date', 'yesno', 'choice', 'document', 'signature'}

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def validate_formula_ast(formula: str, available_keys: set[str]) -> ast.Expression:
    """Validate declarative arithmetic formula using strict AST whitelist (no eval/calls/attrs)."""
    expr_str = (formula or '').strip()
    if not expr_str or len(expr_str) > 200:
        raise ValueError('Informe uma fórmula aritmética de até 200 caracteres.')
    try:
        tree = ast.parse(expr_str, mode='eval')
    except SyntaxError as exc:
        raise ValueError(f'Fórmula inválida: {exc.msg}') from None

    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Load, ast.operator, ast.unaryop)):
            continue
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            continue
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            continue
        if isinstance(node, ast.Name):
            if node.id not in available_keys:
                raise ValueError(f'Fórmula referencia campo desconhecido ou posterior: "{node.id}".')
            continue
        raise ValueError('Fórmula aceita apenas operações aritméticas (+, -, *, /), números e referências a campos anteriores.')
    return tree


def evaluate_formula(formula: str, values: dict[str, object], available_keys: set[str] | None = None) -> float | None:
    """Safely evaluate a validated arithmetic formula via AST interpreter (returns None if inputs absent or div-by-zero)."""
    allowed = available_keys if available_keys is not None else set(values)
    tree = validate_formula_ast(formula, allowed)

    def _eval(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return Decimal(str(node.value))
        if isinstance(node, ast.UnaryOp):
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BinOp):
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                raise ZeroDivisionError('Divisão por zero')
            return _BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.Name):
            raw = values.get(node.id)
            if raw is None or str(raw).strip() == '':
                raise KeyError(node.id)
            return Decimal(str(raw).replace(',', '.'))
        raise ValueError('Expressão não suportada')

    try:
        res = _eval(tree)
        if not res.is_finite():
            return None
        return float(round(res, 4))
    except (KeyError, ZeroDivisionError, InvalidOperation):
        return None


def schema_from_lines(text):
    fields=[]
    current_section=''
    for n,line in enumerate(text.splitlines(),1):
        stripped=line.strip()
        if not stripped: continue
        sec_match=(
            re.fullmatch(r'\[(.{1,100})\]',stripped)
            or re.fullmatch(r'##\s+(.{1,100})',stripped)
            or re.fullmatch(r'(?:SE[ÇC][ÃA]O|GRUPO)\s*:\s*(.{1,100})',stripped,re.I)
        )
        if sec_match and '|' not in stripped:
            current_section=sec_match.group(1).strip()
            continue
        pieces=[x.strip() for x in stripped.split('|')]
        if not 2<=len(pieces)<=6: raise ValueError(f'Linha {n}: use Campo | tipo | obrigatório/opcional | opções | condição | seção')
        label,typ=pieces[:2];required=(len(pieces)>=3 and pieces[2] in ('obrigatório','obrigatorio','required'))
        if len(pieces)>=3 and pieces[2] not in ('obrigatório','obrigatorio','required','opcional','optional'):raise ValueError(f'Linha {n}: exigência inválida')
        options=[s.strip() for s in pieces[3].split(';') if s.strip()] if len(pieces)>=4 else []
        cond=None
        if len(pieces)>=5 and pieces[4]:
            k,sep,value=pieces[4].partition('=')
            if not sep:raise ValueError(f'Linha {n}: condição deve ter f_N=valor')
            cond={'field':k.strip(),'equals':value.strip()}
        section=pieces[5] if len(pieces)==6 and pieces[5] else current_section
        entry={'key':f'f_{len(fields)+1}','label':label,'type':typ,'required':required,'options':options,'condition':cond}
        if section:
            entry['section']=section
        fields.append(entry)
    return validate_schema(fields)


def validate_schema(fields, *, indicator_binding: dict | None = None):
    if not 1 <= len(fields) <= 50:
        raise ValueError('Defina de 1 a 50 campos')
    prior = {}
    output = []
    labels = set()
    sections = []
    numeric_prior_keys: set[str] = set()
    for i, raw in enumerate(fields, 1):
        f = dict(raw)
        key = f'f_{i}'
        f['key'] = key
        label = f.get('label', '')
        typ = f.get('type')
        if not isinstance(label, str) or not 1 <= len(label) <= 90 or typ not in TYPES or type(f.get('required')) is not bool:
            raise ValueError(f'Campo {i} inválido')
        if label.casefold() in labels:
            raise ValueError('Rótulos duplicados')
        labels.add(label.casefold())
        section = f.get('section', '')
        if section is None:
            section = ''
        if not isinstance(section, str) or len(section.strip()) > 100:
            raise ValueError(f'Campo {i}: seção inválida')
        section = section.strip()
        if section and section not in sections:
            sections.append(section)
        options = f.get('options') or []
        if typ == 'choice':
            if not 2 <= len(options) <= 30 or any(not isinstance(x, str) or not 1 <= len(x) <= 100 for x in options) or len(set(options)) != len(options):
                raise ValueError(f'Campo {i}: defina de 2 a 30 opções distintas')
        elif options:
            raise ValueError(f'Campo {i}: opções só são aceitas em choice')
        formula = str(f.get('formula') or '').strip()
        if typ == 'calculated':
            validate_formula_ast(formula, numeric_prior_keys)
            f['formula'] = formula
        else:
            f.pop('formula', None)
        # Optional numeric / regex validation rules
        for bound_k in ('min_value', 'max_value'):
            if f.get(bound_k) is not None and f.get(bound_k) != '':
                try:
                    f[bound_k] = float(f[bound_k])
                except (ValueError, TypeError):
                    raise ValueError(f'Campo {i}: limite {bound_k} inválido') from None
        if f.get('min_value') is not None and f.get('max_value') is not None and f['min_value'] > f['max_value']:
            raise ValueError(f'Campo {i}: min_value não pode ser maior que max_value')
        if f.get('pattern'):
            try:
                re.compile(str(f['pattern']))
            except re.error as exc:
                raise ValueError(f'Campo {i}: padrão regex inválido ({exc})') from None
        condition = f.get('condition')
        if condition:
            previous = prior.get(condition.get('field'))
            if not previous or previous['type'] not in ('yesno', 'choice'):
                raise ValueError(f'Campo {i}: condição deve referenciar um campo anterior de escolha')
            valid = ['sim', 'não'] if previous['type'] == 'yesno' else previous['options']
            if condition.get('equals') not in valid:
                raise ValueError(f'Campo {i}: valor de condição inválido')
        f['options'] = options
        f['condition'] = condition
        f['section'] = section
        prior[key] = f
        if typ in ('number', 'calculated'):
            numeric_prior_keys.add(key)
        output.append(f)
    res = {'fields': output, 'sections': sections}
    if isinstance(indicator_binding, dict) and indicator_binding.get('indicator_name'):
        res['indicator_binding'] = dict(indicator_binding)
    return res


def validate_response(schema, raw, resolve_document):
    values = {}
    prior_numeric_keys: set[str] = set()
    for f in schema.get('fields', []):
        key = f['key']
        condition = f.get('condition')
        if condition and values.get(condition['field']) != condition['equals']:
            values[key] = ''
            if f['type'] in ('number', 'calculated'):
                prior_numeric_keys.add(key)
            continue
        typ = f['type']
        if typ == 'calculated':
            calc_val = evaluate_formula(f.get('formula', ''), values, prior_numeric_keys)
            if f['required'] and calc_val is None:
                raise ValueError(f'Campo calculado obrigatório não pôde ser apurado: {f["label"]}')
            values[key] = calc_val if calc_val is not None else ''
            prior_numeric_keys.add(key)
            continue

        raw_val = raw.get(key, '')
        if typ == 'signature' and isinstance(raw_val, dict):
            signer = str(raw_val.get('name') or raw_val.get('signer') or '').strip()
            role = str(raw_val.get('role') or raw_val.get('cargo') or '').strip()
            signed_at = str(raw_val.get('date') or raw_val.get('signed_at') or '').strip()
            parts = [p for p in (signer, role, signed_at) if p]
            value = ' — '.join(parts)
        else:
            value = str(raw_val).strip()
        if f['required'] and not value:
            raise ValueError(f'Campo obrigatório: {f["label"]}')
        if len(value) > 2000:
            raise ValueError('Texto excessivamente longo')
        if value and typ == 'number':
            try:
                value = float(value.replace(',', '.'))
            except ValueError:
                raise ValueError(f'Número inválido: {f["label"]}')
            if not math.isfinite(value) or not -1e15 < value < 1e15:
                raise ValueError('Número fora dos limites')
            if f.get('min_value') is not None and value < float(f['min_value']):
                raise ValueError(f'{f["label"]}: valor abaixo do mínimo ({f["min_value"]})')
            if f.get('max_value') is not None and value > float(f['max_value']):
                raise ValueError(f'{f["label"]}: valor acima do máximo ({f["max_value"]})')
        if value and typ in ('text', 'textarea') and f.get('pattern'):
            if not re.fullmatch(str(f['pattern']), value):
                raise ValueError(f'{f["label"]}: formato não atende ao padrão esperado')
        if value and typ == 'date':
            date.fromisoformat(value)
        if value and typ in ('yesno', 'choice') and value not in (['sim', 'não'] if typ == 'yesno' else f.get('options', [])):
            raise ValueError('Resposta inválida')
        if value and typ == 'document':
            try:
                ident = int(value)
            except ValueError:
                raise ValueError('Documento inválido')
            value = resolve_document(ident)
        if value and typ == 'signature' and len(value) < 2:
            raise ValueError(f'Assinatura inválida: {f["label"]}')
        values[key] = value
        if typ == 'number':
            prior_numeric_keys.add(key)
    return values


def order_generated_fields(fields: list[dict]) -> list[dict]:
    """Compile positional dependencies in draft fields without changing their meaning."""
    if not 1 <= len(fields) <= 50:
        raise ValueError('Defina de 1 a 50 campos')

    original = {f'f_{n}': field for n, field in enumerate(fields, 1)}
    active = set()
    positions = {}
    ordered = []

    def place(key):
        if key in positions:
            return
        if key in active:
            raise ValueError(f'Campo {key}: condição circular ou autorreferente')
        active.add(key)
        field = dict(original[key])
        options = field.get('options') or []
        if field['type'] == 'yesno' and len(options) == 2 and {option.casefold() for option in options} == {'sim', 'não'}:
            field['options'] = []
        condition = field.get('condition')
        if condition:
            dependency = condition['field']
            if dependency not in original:
                raise ValueError(f'Campo {key}: condição referencia o campo inexistente {dependency}')
            place(dependency)
            equals = condition['equals']
            if original[dependency]['type'] == 'yesno':
                equals = equals.casefold()
            field['condition'] = {'field': positions[dependency], 'equals': equals}
        ordered.append(field)
        positions[key] = f'f_{len(ordered)}'
        active.remove(key)

    for key in original:
        place(key)
    validate_schema(ordered)
    return ordered


def _safe_cell_text(val):
    if val is None:
        return ''
    if isinstance(val, (int, float)):
        return val
    text = str(val)
    if text and text[0] in ('=', '+', '-', '@'):
        return "'" + text
    return text


def _submission_parts(sub):
    if isinstance(sub, dict):
        sid = sub.get('id', '')
        created = sub.get('created_at', '')
        payload = sub.get('payload') or {}
    else:
        sid = getattr(sub, 'id', '')
        created = getattr(sub, 'created_at', '')
        payload = getattr(sub, 'payload', None) or {}
    if isinstance(created, datetime):
        created_str = created.strftime('%Y-%m-%d %H:%M:%S')
    else:
        created_str = str(created or '')
    return sid, created_str, payload


def _submission_headers_and_rows(schema, submissions):
    fields = schema.get('fields', []) if isinstance(schema, dict) else []
    headers = ['ID', 'Data/Hora']
    for f in fields:
        sec = (f.get('section') or '').strip()
        headers.append(f'{sec} — {f["label"]}' if sec else f['label'])
    rows = []
    for sub in submissions:
        sid, created_str, payload = _submission_parts(sub)
        row = [sid, created_str]
        for f in fields:
            row.append(payload.get(f['key'], ''))
        rows.append(row)
    return headers, rows


def export_submissions_csv(schema, submissions, *, delimiter=';') -> bytes:
    """Export consolidated FormSubmission records to UTF-8 BOM CSV."""
    headers, rows = _submission_headers_and_rows(schema, submissions)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator='\n')
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe_cell_text(v) for v in row])
    return buf.getvalue().encode('utf-8-sig')


def export_submissions_xlsx(schema, submissions, *, title='Submissões') -> bytes:
    """Export consolidated FormSubmission records to styled XLSX."""
    headers, rows = _submission_headers_and_rows(schema, submissions)
    wb = Workbook()
    ws = wb.active
    ws.title = (title or 'Submissões')[:31]
    ws.append(headers)
    for row in rows:
        ws.append([_safe_cell_text(v) if isinstance(v, str) else v for v in row])

    header_fill = PatternFill('solid', fgColor='0F4C5C')
    zebra_fill = PatternFill('solid', fgColor='F4F7F9')
    header_font = Font(name='Calibri', size=10.5, bold=True, color='FFFFFF')
    body_font = Font(name='Calibri', size=10, color='1F2933')
    thin = Side(border_style='thin', color='CBD2D9')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 24

    for r_idx in range(2, ws.max_row + 1):
        for cell in ws[r_idx]:
            if cell.data_type == 'f':
                cell.data_type = 's'
            cell.font = body_font
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = border
            if r_idx % 2 == 1:
                cell.fill = zebra_fill

    for col_idx, h in enumerate(headers, 1):
        max_len = max([len(str(h))] + [len(str(ws.cell(r, col_idx).value or '')) for r in range(2, min(ws.max_row + 1, 200))])
        ws.column_dimensions[get_column_letter(col_idx)].width = min(48, max(14, max_len + 4))

    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_submissions(schema, submissions, fmt='xlsx', *, title='Submissões') -> tuple[bytes, str]:
    """Unified exporter for FormSubmission rows in CSV or XLSX."""
    fmt_norm = (fmt or 'xlsx').lower().strip()
    if fmt_norm == 'csv':
        return export_submissions_csv(schema, submissions), 'text/csv; charset=utf-8'
    if fmt_norm == 'xlsx':
        return export_submissions_xlsx(schema, submissions, title=title), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    raise ValueError('Formato inválido; use csv ou xlsx')


def import_submissions_from_file(schema: dict, raw: bytes, filename: str, resolve_document=None) -> tuple[list[dict], list[str]]:
    """Re-import filled form submissions from a CSV or XLSX spreadsheet and validate against schema."""
    ext = Path(filename or '').suffix.lower()
    if ext == '.csv':
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252')
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        rows_raw = list(csv.reader(io.StringIO(text), dialect))
    elif ext == '.xlsx':
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            ws = wb[wb.sheetnames[0]]
            rows_raw = [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        raise ValueError('Use arquivo CSV ou XLSX para reimportar respostas.')

    rows_raw = [r for r in rows_raw if any(c is not None and str(c).strip() != '' for c in r)]
    if len(rows_raw) < 2:
        raise ValueError('A planilha não contém cabeçalho e linhas de resposta.')

    headers = [str(h or '').strip() for h in rows_raw[0]]
    fields = schema.get('fields') or []
    col_to_key: dict[int, str] = {}
    for idx, h in enumerate(headers):
        h_low = h.casefold()
        for f in fields:
            sec = (f.get('section') or '').strip()
            full = f'{sec} — {f["label"]}'.casefold() if sec else f['label'].casefold()
            if h_low in (f['key'].casefold(), f['label'].casefold(), full):
                col_to_key[idx] = f['key']
                break

    if not col_to_key:
        raise ValueError('Nenhuma coluna da planilha corresponde aos campos do formulário.')

    doc_resolver = resolve_document or (lambda did: int(did))
    valid_payloads: list[dict] = []
    errors: list[str] = []
    for line_no, r in enumerate(rows_raw[1:], 2):
        raw_map = {}
        for col_idx, f_key in col_to_key.items():
            val = r[col_idx] if col_idx < len(r) else ''
            if isinstance(val, (date, datetime)):
                val = val.strftime('%Y-%m-%d')
            raw_map[f_key] = '' if val is None else str(val)
        try:
            valid_payloads.append(validate_response(schema, raw_map, doc_resolver))
        except ValueError as exc:
            errors.append(f'Linha {line_no}: {exc}')
    return valid_payloads, errors


def aggregate_submissions_to_measurements(schema: dict, submissions: list, binding: dict) -> list[dict]:
    """Aggregate FormSubmission records into verifiable monthly KPI measurements with lineage IDs."""
    op = str(binding.get('operation') or 'média').strip().lower()
    if op not in ('soma', 'média', 'contagem', 'percentual'):
        raise ValueError('Operação inválida para vínculo de indicador.')
    period_field = str(binding.get('period_field') or '').strip()
    value_field = str(binding.get('value_field') or '').strip()
    denom_field = str(binding.get('denominator_field') or '').strip()

    groups: dict[str, dict] = defaultdict(lambda: {'num': Decimal(0), 'den': Decimal(0), 'count': 0, 'sub_ids': []})
    for sub in submissions:
        sid, created_str, payload = _submission_parts(sub)
        p_raw = payload.get(period_field) if period_field else ''
        try:
            p_str = parse_period(p_raw) if p_raw else parse_period(created_str[:10])
        except Exception:
            p_str = created_str[:7] if len(created_str) >= 7 else 'sem-data'
        g = groups[p_str]
        if op == 'contagem':
            g['count'] += 1
            g['num'] += Decimal(1)
            g['sub_ids'].append(sid)
            continue

        val_raw = payload.get(value_field, '')
        if val_raw is None or str(val_raw).strip() == '':
            continue
        if op == 'percentual' and not denom_field:
            # Boolean/yesno compliance rate: 'sim' -> 1/1, 'não' -> 0/1
            v_low = str(val_raw).strip().casefold()
            if v_low in ('sim', '1', 'true', 'ok', 'atendido'):
                g['num'] += Decimal(1)
                g['den'] += Decimal(1)
                g['count'] += 1
                g['sub_ids'].append(sid)
            elif v_low in ('não', 'nao', '0', 'false', 'não atendido'):
                g['den'] += Decimal(1)
                g['count'] += 1
                g['sub_ids'].append(sid)
            continue

        try:
            num_dec = Decimal(str(val_raw).replace(',', '.'))
        except InvalidOperation:
            continue
        if op == 'percentual':
            den_raw = payload.get(denom_field, '')
            try:
                den_dec = Decimal(str(den_raw).replace(',', '.'))
            except InvalidOperation:
                continue
            g['den'] += den_dec
        g['num'] += num_dec
        g['count'] += 1
        g['sub_ids'].append(sid)

    out = []
    for per, g in sorted(groups.items()):
        if g['count'] == 0:
            continue
        if op == 'percentual':
            if g['den'] == 0:
                continue
            val = (g['num'] / g['den']) * Decimal(100)
        elif op == 'média':
            val = g['num'] / Decimal(g['count'])
        elif op == 'soma':
            val = g['num']
        else:
            val = Decimal(g['count'])
        out.append({
            'period': per,
            'value': float(val.quantize(Decimal('0.0001'))),
            'rows': g['count'],
            'submission_ids': [x for x in g['sub_ids'] if x != ''],
        })
    return enrich_measurements(
        out,
        target=binding.get('target'),
        higher_is_better=binding.get('higher_is_better', True),
    )
