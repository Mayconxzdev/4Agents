"""Structured form schema; conditional rules can reference only earlier choice fields."""
from __future__ import annotations
import csv
import io
import math
import re
from datetime import date, datetime
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

TYPES={'text','textarea','number','date','yesno','choice','document','signature'}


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


def validate_schema(fields):
    if not 1<=len(fields)<=50:raise ValueError('Defina de 1 a 50 campos')
    prior={};output=[];labels=set();sections=[]
    for i,raw in enumerate(fields,1):
        f=dict(raw);key=f'f_{i}';f['key']=key;label=f.get('label','');typ=f.get('type')
        if not isinstance(label,str) or not 1<=len(label)<=90 or typ not in TYPES or type(f.get('required')) is not bool:raise ValueError(f'Campo {i} inválido')
        if label.casefold() in labels: raise ValueError('Rótulos duplicados')
        labels.add(label.casefold())
        section=f.get('section','')
        if section is None: section=''
        if not isinstance(section,str) or len(section.strip())>100:raise ValueError(f'Campo {i}: seção inválida')
        section=section.strip()
        if section and section not in sections:
            sections.append(section)
        options=f.get('options') or []
        if typ=='choice':
            if not 2<=len(options)<=30 or any(not isinstance(x,str) or not 1<=len(x)<=100 for x in options) or len(set(options))!=len(options):raise ValueError(f'Campo {i}: defina de 2 a 30 opções distintas')
        elif options:raise ValueError(f'Campo {i}: opções só são aceitas em choice')
        condition=f.get('condition')
        if condition:
            previous=prior.get(condition.get('field'))
            if not previous or previous['type'] not in ('yesno','choice'):raise ValueError(f'Campo {i}: condição deve referenciar um campo anterior de escolha')
            valid=['sim','não'] if previous['type']=='yesno' else previous['options']
            if condition.get('equals') not in valid:raise ValueError(f'Campo {i}: valor de condição inválido')
        f['options']=options;f['condition']=condition;f['section']=section;prior[key]=f;output.append(f)
    return {'fields':output,'sections':sections}


def validate_response(schema,raw,resolve_document):
    values={}
    for f in schema.get('fields',[]):
        key=f['key'];condition=f.get('condition')
        if condition and values.get(condition['field'])!=condition['equals']:
            values[key]='';continue
        raw_val=raw.get(key,'')
        typ=f['type']
        if typ=='signature' and isinstance(raw_val,dict):
            signer=str(raw_val.get('name') or raw_val.get('signer') or '').strip()
            role=str(raw_val.get('role') or raw_val.get('cargo') or '').strip()
            signed_at=str(raw_val.get('date') or raw_val.get('signed_at') or '').strip()
            parts=[p for p in (signer,role,signed_at) if p]
            value=' — '.join(parts)
        else:
            value=str(raw_val).strip()
        if f['required'] and not value:raise ValueError(f'Campo obrigatório: {f["label"]}')
        if len(value)>2000:raise ValueError('Texto excessivamente longo')
        if value and typ=='number':
            try: value=float(value.replace(',','.'))
            except ValueError:raise ValueError(f'Número inválido: {f["label"]}')
            if not math.isfinite(value) or not -1e15<value<1e15:raise ValueError('Número fora dos limites')
        if value and typ=='date':date.fromisoformat(value)
        if value and typ in ('yesno','choice') and value not in (['sim','não'] if typ=='yesno' else f.get('options',[])):raise ValueError('Resposta inválida')
        if value and typ=='document':
            try: ident=int(value)
            except ValueError:raise ValueError('Documento inválido')
            value=resolve_document(ident)
        if value and typ=='signature' and len(value)<2:
            raise ValueError(f'Assinatura inválida: {f["label"]}')
        values[key]=value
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
