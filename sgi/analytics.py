"""Deterministic, explicit column mapping; no arbitrary SQL or formula evaluation."""
from __future__ import annotations
import csv, io, re, math
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from openpyxl import load_workbook
from pathlib import Path


def table(raw, filename, sheet='', *, positions=None):
    ext=Path(filename).suffix.lower()
    if ext=='.csv':
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError: text=raw.decode('cp1252')
        sample=text[:8192]
        try: dialect=csv.Sniffer().sniff(sample,delimiters=',;\t')
        except csv.Error:
            try: dialect=csv.Sniffer().sniff('\n'.join(line for line in sample.splitlines() if line.strip()),delimiters=',;\t')
            except csv.Error: dialect=csv.excel
        it=csv.reader(io.StringIO(text),dialect)
        header=next(it,[]); rows=[]
        previous_line=it.line_num
        for row in it:
            physical_line, previous_line = previous_line + 1, it.line_num
            if not any(row):continue
            if len(row)!=len(header): raise ValueError('Linha CSV com número de colunas divergente')
            rows.append(row)
            if positions is not None:
                positions.append(physical_line)
            if len(rows)>50000: raise ValueError('Limite de 50 mil linhas; divida o arquivo')
    elif ext=='.xlsx':
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:
            if sheet and sheet not in wb.sheetnames: raise ValueError('Aba não encontrada')
            ws=wb[sheet] if sheet else wb[wb.sheetnames[0]]
            if (ws.max_column or 0)>150: raise ValueError('Planilha excede 150 colunas')
            it=ws.values; header=next(it,[]); rows=[]
            for physical_line,row in enumerate(it,2):
                if not any(v is not None for v in row):continue
                rows.append(row)
                if positions is not None:
                    positions.append(physical_line)
                if len(rows)>50000: raise ValueError('Limite de 50 mil linhas; divida a planilha')
        finally: wb.close()
    else: raise ValueError('Escolha CSV ou XLSX')
    header=[str(x).strip() if x is not None else '' for x in header]
    if not header or any(not x for x in header) or len(header)!=len(set(header)): raise ValueError('Cabeçalhos vazios ou duplicados')
    if not rows: raise ValueError('Tabela sem dados')
    return header,rows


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
    for item in measurements:
        entry = dict(item)
        val_dec = Decimal(str(entry['value']))
        if prev_val is None:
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
    return enriched


def calculate(raw, filename, sheet, period_col, value_col, operation, denominator_col='', *, target=None, higher_is_better=True, trace=False):
    positions=[] if trace else None
    headers,rows=table(raw,filename,sheet,positions=positions)
    if operation not in ('soma','média','contagem','percentual'): raise ValueError('Operação inválida')
    if period_col not in headers or (operation!='contagem' and value_col not in headers) or (operation=='percentual' and denominator_col not in headers): raise ValueError('Colunas não encontradas: '+', '.join(headers)[:500])
    groups=defaultdict(lambda:[Decimal(0),Decimal(0),0]); pi=headers.index(period_col)
    ranges=defaultdict(list)
    for i,row in enumerate(rows,2):
        try:
            p=period(row[pi]); g=groups[p]; g[2]+=1
            if trace:
                physical=positions[i-2]
                if ranges[p] and ranges[p][-1][1] == physical-1:
                    ranges[p][-1][1]=physical
                else:
                    ranges[p].append([physical,physical])
            if operation!='contagem': g[0]+=decimal(row[headers.index(value_col)])
            if operation=='percentual':
                num=decimal(row[headers.index(value_col)]); den=decimal(row[headers.index(denominator_col)])
                if num<0 or den<0 or num>den: raise ValueError('Percentual requer 0 <= numerador <= denominador por linha')
                g[1]+=den
        except (ValueError,IndexError) as exc: raise ValueError(f'Linha {i}: {exc}') from exc
    values=[]
    for p,(num,den,n) in sorted(groups.items()):
        if operation=='percentual' and den==0: raise ValueError(f'Denominador zero em {p}')
        val={'soma':lambda:num,'média':lambda:num/n,'contagem':lambda:Decimal(n),'percentual':lambda:100*num/den}[operation]()
        values.append({'period':p,'value':float(val),'rows':n,'numerator':str(num),'denominator':str(den) if operation=='percentual' else None})
    values = enrich_measurements(values, target=target, higher_is_better=higher_is_better)
    result = {'headers':headers,'rows':len(rows),'operation':operation,'measurements':values}
    if trace:
        from openpyxl.utils import get_column_letter

        columns = [period_col]
        if operation != 'contagem':
            columns.append(value_col)
        if operation == 'percentual':
            columns.append(denominator_col)
        coordinates = [get_column_letter(headers.index(name) + 1) for name in dict.fromkeys(columns)]
        for entry in values:
            entry['coordinates'] = {'row_ranges': ranges[entry['period']], 'columns': coordinates}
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


def profile(raw,filename,sheet=''):
    """Describe columns without automatically assigning business meaning to them."""
    sheet_names=[]
    if Path(filename).suffix.lower()=='.xlsx':
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:sheet_names=wb.sheetnames
        finally:wb.close()
    headers,rows=table(raw,filename,sheet)
    sample=rows[:200]
    columns=[]
    for i,name in enumerate(headers):
        present=[r[i] for r in sample if i<len(r) and r[i] is not None and str(r[i]).strip()]
        def valid(parser,value):
            try:parser(value);return True
            except (ValueError,TypeError,OverflowError):return False
        columns.append({'name':name,'sample_count':len(present),'missing_in_sample':len(sample)-len(present),'numeric':bool(present) and all(valid(decimal,v) for v in present),'period':bool(present) and all(valid(period,v) for v in present)})
    return {'sheets':sheet_names,'sheet':sheet or (sheet_names[0] if sheet_names else ''),'rows':len(rows),'sample_size':len(sample),'columns':columns,'notice':'Tipos estimados na amostra. Confira o significado e as colunas antes de calcular; o cálculo valida todas as linhas.'}
