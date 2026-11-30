"""Long-course generation in bounded typed stages; no invented duration or accreditation."""
import re,math,json
from pydantic import Field
from .consultation import Strict,Question,CourseDraft

class Outline(Strict):
    title:str=Field(min_length=5,max_length=180)
    audience:str=Field(min_length=3,max_length=180)
    objectives:str=Field(min_length=25,max_length=2000)
    prerequisites:str=Field(min_length=3,max_length=1000)
    topics:list[str]=Field(min_length=2,max_length=16)
    promotional_text:str=Field(min_length=45,max_length=1500)
    uncertainties:list[str]=Field(max_length=20)
class Unit(Strict):
    content:str=Field(min_length=600,max_length=5500)
    source_ids:list[int]=Field(max_length=30)
    questions:list[Question]=Field(min_length=2,max_length=4)

def hours_requested(prompt):
    m=re.search(r'\b(\d{1,3}(?:[,.]\d+)?)\s*(?:horas?\b|h\b)',prompt,re.I)
    return float(m[1].replace(',','.')) if m else None

def build_course(prompt,sources,opts,company,call):
    hours=hours_requested(prompt)
    if hours is None or hours<3:
        result,meta=call(CourseDraft,prompt,sources,opts,company)
        if hours is not None and abs(result['duration_hours']-hours)>.01:raise ValueError('Modelo não respeitou a carga horária solicitada.')
        return result,meta
    if hours>40:raise ValueError('Divida cursos acima de 40 horas em programas separados para revisão.')
    count=max(3,min(16,math.ceil(hours)))
    outline,meta=call(Outline,prompt+f'\nPlaneje exatamente {count} unidades distintas, em ordem pedagógica. Não redija o texto das unidades ainda.',sources,opts,company)
    if len(outline['topics'])!=count or len(set(x.casefold() for x in outline['topics']))!=count:raise ValueError('Plano de curso incompleto ou repetido.')
    modules=[];questions=[];models=[meta]
    total=round(hours*60);q,r=divmod(total,count)
    for i,topic in enumerate(outline['topics']):
        minutes=q+(i<r)
        request=prompt+f'\nProduza exclusivamente a unidade {i+1} de {count}: {topic}. Tempo previsto: {minutes} minutos. Inclua explicação, caso explicitamente hipotético, atividade prática com instruções e critérios de avaliação, síntese e perguntas justificadas. Não invente dados de campo ou requisitos legais.'
        unit,m=call(Unit,request,sources,opts,company)
        valid={s['id'] for s in sources}
        if not set(unit['source_ids'])<=valid:raise ValueError('Unidade citou fonte inexistente.')
        if len(unit['content'].split())<95:raise ValueError('Unidade muito superficial; revisão/retentativa necessária.')
        modules.append({'title':topic[:160],'content':f'Plano de tempo: {minutes} min (estimativa a validar pelo instrutor).\n'+unit['content'],'source_ids':unit['source_ids']})
        questions.extend(unit['questions']);models.append(m)
    data={k:outline[k] for k in ('title','audience','objectives','prerequisites','promotional_text','uncertainties')}
    data.update(duration_hours=hours,modules=modules,questions=questions[:40])
    data['uncertainties']=(data['uncertainties']+['Carga horária planejada; instrutor deve validar profundidade e duração real.'])[:20]
    return CourseDraft.model_validate(data).model_dump(),{**meta,'stages':len(models),'models':[x.get('model') for x in models]}
