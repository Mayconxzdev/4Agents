"""Deterministic, explicit column mapping; no arbitrary SQL or formula evaluation."""
from __future__ import annotations
import csv, io, re, math
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from openpyxl import load_workbook
from pathlib import Path


def _detect_header_row(raw_rows: list[tuple[Any, ...]]) -> int:
    """Detect physical 0-based header row in the first 20 non-empty candidate rows."""
    best_idx = 0
    best_score = -10**9
    limit = min(len(raw_rows), 20)
    for idx in range(limit):
        row = raw_rows[idx]
        non_empty = [str(v).strip() for v in row if v is not None and str(v).strip() != '']
        if len(non_empty) < 2:
            continue
        text_labels = 0
        num_or_date = 0
        for cell_txt in non_empty:
            is_num_or_date = False
            try:
                decimal(cell_txt)
                is_num_or_date = True
            except ValueError:
                try:
                    period(cell_txt)
                    is_num_or_date = True
                except Exception:
                    pass
            if is_num_or_date:
                num_or_date += 1
            else:
                text_labels += 1
        unique_ratio = len({x.casefold() for x in non_empty}) / max(1, len(non_empty))
        # Prefer row where next rows exist and current row is predominantly unique non-numeric labels
        following = sum(1 for r in raw_rows[idx + 1:idx + 4] if sum(1 for v in r if v is not None and str(v).strip()) >= 2)
        score = text_labels * 12 - num_or_date * 10 + int(unique_ratio * 20) + following * 5
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _make_unique_headers(raw_header: list[Any]) -> tuple[list[str], bool]:
    """Build clean unique headers, deduplicating empties/repeats transparently."""
    seen: dict[str, int] = {}
    out: list[str] = []
    deduped = False
    for idx, cell in enumerate(raw_header, 1):
        base = str(cell).strip() if cell is not None and str(cell).strip() else f'Coluna_{idx}'
        if cell is None or not str(cell).strip():
            deduped = True
        key = base.casefold()
        if key in seen:
            seen[key] += 1
            deduped = True
            out.append(f'{base}_{seen[key]}')
        else:
            seen[key] = 1
            out.append(base)
    return out, deduped


def table(raw, filename, sheet='', *, positions=None, auto_detect_header=False, header_info=None):
    ext = Path(filename).suffix.lower()
    raw_rows_with_pos: list[tuple[int, tuple[Any, ...]]] = []
    if ext == '.csv':
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252')
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
        except csv.Error:
            try:
                dialect = csv.Sniffer().sniff('\n'.join(line for line in sample.splitlines() if line.strip()), delimiters=',;\t')
            except csv.Error:
                dialect = csv.excel
        it = csv.reader(io.StringIO(text), dialect)
        if not auto_detect_header:
            header = next(it, [])
            rows = []
            previous_line = it.line_num
            for row in it:
                physical_line, previous_line = previous_line + 1, it.line_num
                if not any(row):
                    continue
                if len(row) != len(header):
                    raise ValueError('Linha CSV com número de colunas divergente')
                rows.append(row)
                if positions is not None:
                    positions.append(physical_line)
                if len(rows) > 50000:
                    raise ValueError('Limite de 50 mil linhas; divida o arquivo')
        else:
            previous_line = 0
            for row in it:
                physical_line, previous_line = previous_line + 1, it.line_num
                if not any(str(c).strip() for c in row):
                    continue
                raw_rows_with_pos.append((physical_line, tuple(row)))
                if len(raw_rows_with_pos) > 50020:
                    raise ValueError('Limite de 50 mil linhas; divida o arquivo')
    elif ext == '.xlsx':
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            if sheet and sheet not in wb.sheetnames:
                raise ValueError('Aba não encontrada')
            ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
            if (ws.max_column or 0) > 150:
                raise ValueError('Planilha excede 150 colunas')
            it = ws.values
            if not auto_detect_header:
                header = next(it, [])
                rows = []
                for physical_line, row in enumerate(it, 2):
                    if not any(v is not None for v in row):
                        continue
                    rows.append(row)
                    if positions is not None:
                        positions.append(physical_line)
                    if len(rows) > 50000:
                        raise ValueError('Limite de 50 mil linhas; divida a planilha')
            else:
                for physical_line, row in enumerate(it, 1):
                    if not any(v is not None and str(v).strip() != '' for v in row):
                        continue
                    raw_rows_with_pos.append((physical_line, tuple(row)))
                    if len(raw_rows_with_pos) > 50020:
                        raise ValueError('Limite de 50 mil linhas; divida a planilha')
        finally:
            wb.close()
    else:
        raise ValueError('Escolha CSV ou XLSX')

    if auto_detect_header:
        if not raw_rows_with_pos:
            raise ValueError('Tabela sem dados')
        h_idx = _detect_header_row([r for _, r in raw_rows_with_pos])
        phys_header_row, raw_header_tuple = raw_rows_with_pos[h_idx]
        # Trim trailing empty cells in header row
        h_list = list(raw_header_tuple)
        while h_list and (h_list[-1] is None or str(h_list[-1]).strip() == ''):
            h_list.pop()
        if not h_list:
            raise ValueError('Cabeçalhos vazios ou duplicados')
        header, deduped = _make_unique_headers(h_list)
        width = len(header)
        rows = []
        for phys_line, row in raw_rows_with_pos[h_idx + 1:]:
            row_trimmed = list(row[:width])
            if len(row_trimmed) < width:
                row_trimmed.extend([''] * (width - len(row_trimmed)))
            if not any(v is not None and str(v).strip() != '' for v in row_trimmed):
                continue
            rows.append(tuple(row_trimmed))
            if positions is not None:
                positions.append(phys_line)
        if not rows:
            raise ValueError('Tabela sem dados')
        if header_info is not None:
            from openpyxl.utils import get_column_letter
            header_info.update({
                'header_row': phys_header_row,
                'deduplicated': deduped,
                'column_letters': {name: get_column_letter(i + 1) for i, name in enumerate(header)},
            })
        return header, rows

    header = [str(x).strip() if x is not None else '' for x in header]
    if not header or any(not x for x in header) or len(header) != len(set(header)):
        raise ValueError('Cabeçalhos vazios ou duplicados')
    if not rows:
        raise ValueError('Tabela sem dados')
    if header_info is not None:
        from openpyxl.utils import get_column_letter
        header_info.update({
            'header_row': 1,
            'deduplicated': False,
            'column_letters': {name: get_column_letter(i + 1) for i, name in enumerate(header)},
        })
    return header, rows


_UNIT_PAT = re.compile(
    r'^(?:(?P<prefix>R\$|US\$)\s*)?'
    r'(?P<num>[+-]?(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d+)?)'
    r'(?:\s*(?P<suffix>%|kg|g|t|ton|mg|l|ml|m3|m2|m|cm|mm|h|hr|hrs|min|s|un|und|unid|pcs))?$',
    re.I,
)
_UNIT_ALIASES = {
    'r$': 'R$', 'us$': 'US$', '%': '%',
    'kg': 'kg', 'g': 'g', 't': 't', 'ton': 't', 'mg': 'mg',
    'l': 'L', 'ml': 'mL', 'm3': 'm³', 'm2': 'm²', 'm': 'm', 'cm': 'cm', 'mm': 'mm',
    'h': 'h', 'hr': 'h', 'hrs': 'h', 'min': 'min', 's': 's',
    'un': 'un', 'und': 'un', 'unid': 'un', 'pcs': 'un',
}


def parse_value_with_unit(value) -> tuple[Decimal, str]:
    """Parse BR/US numbers with optional currency or measurement units without hiding ambiguity."""
    if value is None or isinstance(value, bool) or str(value).strip() == '':
        raise ValueError('Valor numérico ausente')
    if isinstance(value, (int, float, Decimal)):
        val = Decimal(str(value))
        if not val.is_finite() or abs(val) > Decimal('1e15'):
            raise ValueError('Valor numérico fora dos limites')
        return val, ''
    raw_text = ' '.join(str(value).strip().split())
    m = _UNIT_PAT.match(raw_text)
    if not m:
        raise ValueError('Valor numérico inválido')
    num_str = m.group('num')
    unit_raw = (m.group('prefix') or m.group('suffix') or '').lower()
    unit = _UNIT_ALIASES.get(unit_raw, unit_raw)
    if ',' in num_str and '.' in num_str:
        # Distinguish 1.250,50 (BR) vs 1,250.50 (US) vs truly ambiguous
        if num_str.rfind(',') > num_str.rfind('.'):
            # BR format: dots must be thousands groups of 3 digits
            int_part = num_str.split(',')[0].lstrip('+-')
            if all(len(p) == 3 for p in int_part.split('.')[1:]):
                num_str = num_str.replace('.', '').replace(',', '.')
            else:
                raise ValueError('Separador numérico ambíguo')
        else:
            int_part = num_str.split('.')[0].lstrip('+-')
            if all(len(p) == 3 for p in int_part.split(',')[1:]):
                num_str = num_str.replace(',', '')
            else:
                raise ValueError('Separador numérico ambíguo')
    elif ',' in num_str:
        num_str = num_str.replace(',', '.')
    try:
        val = Decimal(num_str)
    except InvalidOperation:
        raise ValueError('Valor numérico inválido')
    if not val.is_finite() or abs(val) > Decimal('1e15'):
        raise ValueError('Valor numérico fora dos limites')
    return val, unit


def decimal(value):
    if value is None or str(value).strip()=='': raise ValueError('Valor numérico ausente')
    text=str(value).strip()
    if ',' in text:
        if '.' in text: raise ValueError('Separador numérico ambíguo; normalize os valores')
        text=text.replace(',','.')
    try: val=Decimal(text)
    except InvalidOperation: raise ValueError('Valor numérico inválido')
    if not val.is_finite() or abs(val)>Decimal('1e15'): raise ValueError('Valor numérico fora dos limites')
    return val


def period(value):
    if isinstance(value,(date,datetime)): return value.strftime('%Y-%m')
    text=str(value).strip()
    if re.fullmatch(r'\d{4}-\d{2}',text):
        date.fromisoformat(text+'-01'); return text
    try:return date.fromisoformat(text).strftime('%Y-%m')
    except ValueError:
        # Brazilian exports commonly use DD/MM/YYYY; no ambiguous US date guessing.
        if re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}',text):return datetime.strptime(text,'%d/%m/%Y').strftime('%Y-%m')
        if re.fullmatch(r'\d{1,2}/\d{4}',text):return datetime.strptime(text,'%m/%Y').strftime('%Y-%m')
        return datetime.fromisoformat(text.replace('Z','+00:00')).strftime('%Y-%m')


def enrich_measurements(measurements, *, target=None, higher_is_better=True):
    """Attach Month-over-Month (MoM) variation and optional target comparison to ordered measurements."""
    target_dec = decimal(target) if target is not None else None
    enriched = []
    prev_val = None
    previous_month = None
    for item in measurements:
        entry = dict(item)
        val_dec = Decimal(str(entry['value']))
        year_month = re.fullmatch(r'(\d{4})-(0[1-9]|1[0-2])', str(entry.get('period', '')))
        month_index = int(year_month[1]) * 12 + int(year_month[2]) if year_month else None
        if previous_month is None or month_index != previous_month + 1:
            entry['mom_abs'] = None
            entry['mom_pct'] = None
        else:
            diff = val_dec - prev_val
            entry['mom_abs'] = float(diff.quantize(Decimal('0.0001')))
            if prev_val == 0:
                entry['mom_pct'] = None
            else:
                pct = (diff / abs(prev_val)) * Decimal(100)
                entry['mom_pct'] = float(pct.quantize(Decimal('0.01')))
        if target_dec is not None:
            dev = val_dec - target_dec
            entry['target'] = float(target_dec)
            entry['target_deviation'] = float(dev.quantize(Decimal('0.0001')))
            if target_dec == 0:
                entry['target_deviation_pct'] = None
            else:
                dev_pct = (dev / abs(target_dec)) * Decimal(100)
                entry['target_deviation_pct'] = float(dev_pct.quantize(Decimal('0.01')))
            if higher_is_better:
                entry['target_status'] = 'atingida' if val_dec >= target_dec else 'abaixo da meta'
            else:
                entry['target_status'] = 'atingida' if val_dec <= target_dec else 'acima da meta'
        enriched.append(entry)
        prev_val = val_dec
        previous_month = month_index
    return enriched


def calculate(raw, filename, sheet, period_col, value_col, operation, denominator_col='', *, target=None, higher_is_better=True, trace=False, auto_detect_header=False):
    positions = [] if trace else None
    header_info: dict = {}
    headers, rows = table(raw, filename, sheet, positions=positions, auto_detect_header=auto_detect_header, header_info=header_info)
    if operation not in ('soma', 'média', 'contagem', 'percentual'):
        raise ValueError('Operação inválida')
    if period_col not in headers or (operation != 'contagem' and value_col not in headers) or (operation == 'percentual' and denominator_col not in headers):
        raise ValueError('Colunas não encontradas: ' + ', '.join(headers)[:500])
    groups = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
    pi = headers.index(period_col)
    vi = headers.index(value_col) if operation != 'contagem' else None
    di = headers.index(denominator_col) if operation == 'percentual' else None
    ranges = defaultdict(list)
    sample_cells = defaultdict(list)
    # The series (including its intermonth comparisons) must use one scale.
    # Keep the empty unit during validation: a cell without a label does not
    # establish that it uses the same unit as an explicitly labeled cell.
    expected_unit: str | None = None
    start_row_num = (header_info.get('header_row') or 1) + 1
    from openpyxl.utils import get_column_letter
    col_letters = [get_column_letter(headers.index(name) + 1) for name in dict.fromkeys(
        [period_col] + ([value_col] if operation != 'contagem' else []) + ([denominator_col] if operation == 'percentual' else [])
    )]
    for i, row in enumerate(rows, start_row_num):
        try:
            p = period(row[pi])
            g = groups[p]
            g[2] += 1
            physical = positions[i - start_row_num] if trace and positions else i
            if trace:
                if ranges[p] and ranges[p][-1][1] == physical - 1:
                    ranges[p][-1][1] = physical
                else:
                    ranges[p].append([physical, physical])
                if len(sample_cells[p]) < 12:
                    for cl in col_letters:
                        sample_cells[p].append(f'{cl}{physical}')
            if operation != 'contagem':
                num, unit = parse_value_with_unit(row[vi]) if auto_detect_header else (decimal(row[vi]), '')
                if expected_unit is None:
                    expected_unit = unit
                elif unit != expected_unit:
                    raise ValueError(
                        f'Unidades inconsistentes na coluna "{value_col}": '
                        f'{expected_unit or "sem unidade"} e {unit or "sem unidade"}. '
                        'Padronize os valores na planilha antes de calcular.'
                    )
                g[0] += num
            if operation == 'percentual':
                den, denominator_unit = parse_value_with_unit(row[di]) if auto_detect_header else (decimal(row[di]), '')
                if denominator_unit != expected_unit:
                    raise ValueError(
                        f'Unidades inconsistentes entre "{value_col}" e "{denominator_col}": '
                        f'{expected_unit or "sem unidade"} e {denominator_unit or "sem unidade"}. '
                        'Padronize o numerador e o denominador na planilha antes de calcular.'
                    )
                if num < 0 or den < 0 or num > den:
                    raise ValueError('Percentual requer 0 <= numerador <= denominador por linha')
                g[1] += den
        except (ValueError, IndexError) as exc:
            raise ValueError(f'Linha {i}: {exc}') from exc
    values = []
    for p, (num, den, n) in sorted(groups.items()):
        if operation == 'percentual' and den == 0:
            raise ValueError(f'Denominador zero em {p}')
        val = {'soma': lambda: num, 'média': lambda: num / n, 'contagem': lambda: Decimal(n), 'percentual': lambda: 100 * num / den}[operation]()
        values.append({'period': p, 'value': float(val), 'rows': n, 'numerator': str(num), 'denominator': str(den) if operation == 'percentual' else None})
    values = enrich_measurements(values, target=target, higher_is_better=higher_is_better)
    result = {
        'headers': headers,
        'rows': len(rows),
        'header_row': header_info.get('header_row', 1),
        'sheet': sheet,
        'operation': operation,
        'units_detected': [expected_unit] if expected_unit else [],
        'measurements': values,
    }
    if trace:
        for entry in values:
            coords = {
                'row_ranges': ranges[entry['period']],
                'columns': col_letters,
            }
            if auto_detect_header:
                coords.update({
                    'sheet': sheet or '-',
                    'header_row': header_info.get('header_row', 1),
                    'sample_cells': sample_cells[entry['period']],
                })
            entry['coordinates'] = coords
    if target is not None:
        result['target'] = float(decimal(target))
        result['higher_is_better'] = bool(higher_is_better)
    return result


def _aggregate_by_key(headers, rows, key_col, value_col, agg, join_mode):
    if agg not in ('soma', 'média', 'contagem'):
        raise ValueError(f'Agregação inválida: {agg}')
    if key_col not in headers:
        raise ValueError(f'Coluna de chave/período não encontrada: {key_col}')
    if agg != 'contagem' and value_col not in headers:
        raise ValueError(f'Coluna de valor não encontrada: {value_col}')
    ki = headers.index(key_col)
    vi = headers.index(value_col) if agg != 'contagem' else None
    groups = defaultdict(lambda: [Decimal(0), 0])
    for i, row in enumerate(rows, 2):
        try:
            raw_key = row[ki]
            if join_mode == 'period':
                key = period(raw_key)
            else:
                key = '' if raw_key is None else str(raw_key).strip()
                if not key:
                    raise ValueError('Chave vazia')
            g = groups[key]
            g[1] += 1
            if agg != 'contagem':
                g[0] += decimal(row[vi])
        except (ValueError, IndexError) as exc:
            raise ValueError(f'Linha {i}: {exc}') from exc
    out = {}
    for key, (total, count) in groups.items():
        if agg == 'soma':
            val = total
        elif agg == 'média':
            val = total / Decimal(count)
        else:
            val = Decimal(count)
        out[key] = (val, count)
    return out


def join_and_calculate(
    raw_a,
    name_a,
    raw_b,
    name_b,
    *,
    sheet_a='',
    sheet_b='',
    key_col_a='',
    key_col_b='',
    period_col_a='',
    period_col_b='',
    value_col_a='',
    value_col_b='',
    operation='percentual',
    agg_a='soma',
    agg_b='soma',
    join_mode='period',
    how='inner',
    target=None,
    higher_is_better=True,
):
    """Cross two spreadsheets/sheets by period or common key and compute ratio, percentage, difference or sum.

    Also computes Month-over-Month (MoM %) variation and optional target deviation/status.
    """
    if operation not in ('percentual', 'razao', 'diferenca', 'soma'):
        raise ValueError('Operação de cruzamento inválida; use percentual, razao, diferenca ou soma')
    if join_mode not in ('period', 'key'):
        raise ValueError('Modo de cruzamento inválido; use period ou key')
    if how not in ('inner', 'left'):
        raise ValueError('Tipo de junção inválido; use inner ou left')

    col_a = key_col_a or period_col_a
    col_b = key_col_b or period_col_b
    if not col_a or not col_b:
        raise ValueError('Informe as colunas de chave/período de ambas as planilhas')

    headers_a, rows_a = table(raw_a, name_a, sheet_a)
    headers_b, rows_b = table(raw_b, name_b, sheet_b)

    groups_a = _aggregate_by_key(headers_a, rows_a, col_a, value_col_a, agg_a, join_mode)
    groups_b = _aggregate_by_key(headers_b, rows_b, col_b, value_col_b, agg_b, join_mode)

    keys_a = set(groups_a)
    keys_b = set(groups_b)
    selected_keys = sorted(keys_a & keys_b) if how == 'inner' else sorted(keys_a)
    if not selected_keys:
        raise ValueError('Nenhuma chave/período em comum entre as duas planilhas')

    values = []
    for k in selected_keys:
        val_a, count_a = groups_a[k]
        if k not in groups_b:
            if operation in ('percentual', 'razao'):
                raise ValueError(f'Denominador ausente na planilha B para {k}')
            val_b, count_b = Decimal(0), 0
        else:
            val_b, count_b = groups_b[k]

        if operation in ('percentual', 'razao') and val_b == 0:
            raise ValueError(f'Denominador zero em {k}')

        if operation == 'percentual':
            val = (val_a / val_b) * Decimal(100)
        elif operation == 'razao':
            val = val_a / val_b
        elif operation == 'diferenca':
            val = val_a - val_b
        else:
            val = val_a + val_b

        values.append({
            'period': k,
            'key': k,
            'value': float(val),
            'rows': count_a + count_b,
            'rows_a': count_a,
            'rows_b': count_b,
            'numerator': str(val_a),
            'denominator': str(val_b),
        })

    values = enrich_measurements(values, target=target, higher_is_better=higher_is_better)
    avg_val = round(sum(v['value'] for v in values) / len(values), 4) if values else None
    latest = values[-1] if values else None

    return {
        'source_a': {
            'filename': name_a,
            'sheet': sheet_a,
            'headers': headers_a,
            'rows': len(rows_a),
            'key_col': col_a,
            'value_col': value_col_a,
            'agg': agg_a,
        },
        'source_b': {
            'filename': name_b,
            'sheet': sheet_b,
            'headers': headers_b,
            'rows': len(rows_b),
            'key_col': col_b,
            'value_col': value_col_b,
            'agg': agg_b,
        },
        'operation': operation,
        'join_mode': join_mode,
        'how': how,
        'target': float(decimal(target)) if target is not None else None,
        'higher_is_better': bool(higher_is_better),
        'matched_keys': len(values),
        'unmatched_a': sorted(keys_a - keys_b),
        'unmatched_b': sorted(keys_b - keys_a),
        'measurements': values,
        'summary': {
            'count': len(values),
            'latest_period': latest['period'] if latest else None,
            'latest_value': latest['value'] if latest else None,
            'latest_mom_pct': latest['mom_pct'] if latest else None,
            'latest_target_status': latest.get('target_status') if latest else None,
            'average': avg_val,
            'min': min((v['value'] for v in values), default=None),
            'max': max((v['value'] for v in values), default=None),
        },
    }


def profile(raw, filename, sheet='', *, auto_detect_header=False):
    """Describe columns without automatically assigning business meaning to them."""
    sheet_names = []
    if Path(filename).suffix.lower() == '.xlsx':
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            sheet_names = wb.sheetnames
        finally:
            wb.close()
    header_info: dict = {}
    headers, rows = table(raw, filename, sheet, auto_detect_header=auto_detect_header, header_info=header_info)
    sample = rows[:200]
    columns = []
    for i, name in enumerate(headers):
        present = [r[i] for r in sample if i < len(r) and r[i] is not None and str(r[i]).strip() != '']

        def valid(parser, value):
            try:
                parser(value)
                return True
            except (ValueError, TypeError, OverflowError):
                return False

        num_parser = parse_value_with_unit if auto_detect_header else decimal
        columns.append({
            'name': name,
            'sample_count': len(present),
            'missing_in_sample': len(sample) - len(present),
            'numeric': bool(present) and all(valid(num_parser, v) for v in present),
            'period': bool(present) and all(valid(period, v) for v in present),
        })
    return {
        'sheets': sheet_names,
        'sheet': sheet or (sheet_names[0] if sheet_names else ''),
        'header_row': header_info.get('header_row', 1),
        'rows': len(rows),
        'sample_size': len(sample),
        'columns': columns,
        'notice': 'Tipos estimados na amostra. Confira o significado e as colunas antes de calcular; o cálculo valida todas as linhas.',
    }
