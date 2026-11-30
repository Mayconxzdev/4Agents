"""Isolated real inference probe using the same CourseDraft schema as the application."""
import httpx,json,time
from pydantic import BaseModel,Field,ConfigDict
from pathlib import Path
class Strict(BaseModel):model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Module(Strict):
    title:str=Field(min_length=5,max_length=160)
    content:str=Field(min_length=180,max_length=6000)
    source_ids:list[int]=Field(max_length=30)
class Question(Strict):
    question:str=Field(min_length=10,max_length=600)
    answer:str=Field(min_length=5,max_length=1200)
    rationale:str=Field(min_length=25,max_length=1200)
    source_ids:list[int]=Field(max_length=30)
class CourseDraft(Strict):
    title:str=Field(min_length=5,max_length=180)
    audience:str=Field(min_length=3,max_length=180)
    objectives:str=Field(min_length=25,max_length=5000)
    prerequisites:str=Field(min_length=3,max_length=2000)
    duration_hours:float=Field(gt=0,le=1000,allow_inf_nan=False)
    modules:list[Module]=Field(min_length=2,max_length=16)
    questions:list[Question]=Field(min_length=3,max_length=40)
    promotional_text:str=Field(min_length=45,max_length=3000)
    uncertainties:list[str]=Field(max_length=20)
schema=CourseDraft.model_json_schema()
system="Voce e um assistente de consultoria SGI em portugues. Entregue exclusivamente JSON que satisfaça o esquema. Use somente ID 1 da fonte fornecida. Nao invente normas, obrigacoes legais, certificacao ou resultados de campo. Registre lacunas e incertezas. Produza rascunho tecnico para revisao humana. Esquema JSON: "+json.dumps(schema,ensure_ascii=False)
payload=json.dumps({"pedido":"Produza um treinamento introdutorio ficticio de 1 hora para equipe administrativa sobre registros e rastreabilidade. Exatamente 2 modulos com exemplos e exercicios, 3 questoes com gabarito fundamentado. Sem normas legais.","fontes":[{"id":1,"title":"Material proprio ficticio","text":"Registros identificam origem, data, escopo, responsavel e revisao. Quando falta dado, registre a lacuna e solicite confirmacao. Ausencia de evidencia nao prova descumprimento.","confidentiality":"local"}]},ensure_ascii=False)
t=time.monotonic()
with httpx.Client(timeout=240,follow_redirects=False,trust_env=False) as c:
    r=c.post('http://127.0.0.1:11434/api/chat',json={"model":"qwen3:4b","messages":[{"role":"system","content":system},{"role":"user","content":payload}],"stream":False,"think":False,"format":schema,"options":{"temperature":0.1,"num_predict":6500,"num_ctx":16384}})
    r.raise_for_status()
    out=r.json()
    if out.get('done_reason')=='length':raise RuntimeError('Limite de geracao atingido')
    raw=out['message']['content']
    Path('teste_ia_curso_resposta.json').write_text(raw,encoding='utf-8')
    d=CourseDraft.model_validate_json(raw)
    assert all(set(x.source_ids)<={1} for x in [*d.modules,*d.questions])
    print('CURSO_JSON_VALIDO',len(d.modules),'modulos',len(d.questions),'questoes',d.duration_hours,'horas', 'tempo',round(time.monotonic()-t,2),flush=True)
