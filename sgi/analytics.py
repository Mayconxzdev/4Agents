"""Deterministic, explicit column mapping; no arbitrary SQL or formula evaluation."""
from __future__ import annotations
import csv, io, re, math
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from openpyxl import load_workbook
from pathlib import Path


def table(raw, filename, sheet=''):
    ext=Path(filename).suffix.lower()
    if ext=='.csv':
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError: text=raw.decode('cp1252')
        try: dialect=csv.Sniffer().sniff(text[:8192],delimiters=',;\t')
        except csv.Error: dialect=csv.excel
        it=csv.reader(io.StringIO(text),dialect)
        header=next(it,[]); rows=[]
        for row in it:
            if not any(row):continue
            if len(row)!=len(header): raise ValueError('Linha CSV com número de colunas divergente')
            rows.append(row)
            if len(rows)>50000: raise ValueError('Limite de 50 mil linhas; divida o arquivo')
    elif ext=='.xlsx':
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:
            if sheet and sheet not in wb.sheetnames: raise ValueError('Aba não encontrada')
            ws=wb[sheet] if sheet else wb[wb.sheetnames[0]]
            if (ws.max_column or 0)>150: raise ValueError('Planilha excede 150 colunas')
            it=ws.values; header=next(it,[]); rows=[]
            for row in it:
                if not any(v is not None for v in row):continue
                rows.append(row)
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


def calculate(raw, filename, sheet, period_col, value_col, operation, denominator_col=''):
    headers,rows=table(raw,filename,sheet)
    if operation not in ('soma','média','contagem','percentual'): raise ValueError('Operação inválida')
    if period_col not in headers or (operation!='contagem' and value_col not in headers) or (operation=='percentual' and denominator_col not in headers): raise ValueError('Colunas não encontradas: '+', '.join(headers)[:500])
    groups=defaultdict(lambda:[Decimal(0),Decimal(0),0]); pi=headers.index(period_col)
    for i,row in enumerate(rows,2):
        try:
            p=period(row[pi]); g=groups[p]; g[2]+=1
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
    return {'headers':headers,'rows':len(rows),'operation':operation,'measurements':values}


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
