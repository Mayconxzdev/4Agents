"""Structured form schema; conditional rules can reference only earlier choice fields."""
from __future__ import annotations
from datetime import date
import math

TYPES={'text','textarea','number','date','yesno','choice','document'}


def schema_from_lines(text):
    fields=[]
    for n,line in enumerate(text.splitlines(),1):
        if not line.strip(): continue
        pieces=[x.strip() for x in line.split('|')]
        if not 2<=len(pieces)<=5: raise ValueError(f'Linha {n}: use Campo | tipo | obrigatório/opcional | opções | condição')
        label,typ=pieces[:2];required=(len(pieces)>=3 and pieces[2] in ('obrigatório','obrigatorio','required'))
        if len(pieces)>=3 and pieces[2] not in ('obrigatório','obrigatorio','required','opcional','optional'):raise ValueError(f'Linha {n}: exigência inválida')
        options=[s.strip() for s in pieces[3].split(';') if s.strip()] if len(pieces)>=4 else []
        cond=None
        if len(pieces)==5 and pieces[4]:
            k,sep,value=pieces[4].partition('=')
            if not sep:raise ValueError(f'Linha {n}: condição deve ter f_N=valor')
            cond={'field':k.strip(),'equals':value.strip()}
        fields.append({'key':f'f_{len(fields)+1}','label':label,'type':typ,'required':required,'options':options,'condition':cond})
    return validate_schema(fields)


def validate_schema(fields):
    if not 1<=len(fields)<=50:raise ValueError('Defina de 1 a 50 campos')
    prior={};output=[];labels=set()
    for i,raw in enumerate(fields,1):
        f=dict(raw);key=f'f_{i}';f['key']=key;label=f.get('label','');typ=f.get('type')
        if not isinstance(label,str) or not 1<=len(label)<=90 or typ not in TYPES or type(f.get('required')) is not bool:raise ValueError(f'Campo {i} inválido')
        if label.casefold() in labels: raise ValueError('Rótulos duplicados')
        labels.add(label.casefold())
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
        f['options']=options;f['condition']=condition;prior[key]=f;output.append(f)
    return {'fields':output}


def validate_response(schema,raw,resolve_document):
    values={}
    for f in schema.get('fields',[]):
        key=f['key'];condition=f.get('condition')
        if condition and values.get(condition['field'])!=condition['equals']:
            values[key]='';continue
        value=str(raw.get(key,'')).strip()
        if f['required'] and not value:raise ValueError(f'Campo obrigatório: {f["label"]}')
        if len(value)>2000:raise ValueError('Texto excessivamente longo')
        typ=f['type']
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
        values[key]=value
    return values
