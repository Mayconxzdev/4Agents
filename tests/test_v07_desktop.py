from types import SimpleNamespace
from pathlib import Path
import pytest
from sgi.autonomy import plan,public_url,auto_bi
from sgi.adaptive_ai import recommendation,choose
from sgi.native_review import add_criterion,criteria,review_check
from sgi.native_service import Service
from sgi.course_builder import build_course,Outline,Unit

def test_composite_plan_and_guardrails():
    d=SimpleNamespace(filename='registros.csv')
    steps,notes=plan('qualidade','Crie auditoria e indicadores, e também treinamento e formulário.',[d],[1],True,{},False,False,True,'https://empresa.example/',True)
    assert {'pesquisa_empresa','diagnostico','matriz','processos','analise','auditoria','bi_auto','curso','formulario'}<=set(steps)
    assert steps.index('pesquisa_empresa')<steps.index('processos')
    steps,notes=plan('seguranca','Investigue as NRs.',[],[],False,{},False,False,True,'',True)
    assert steps==['normas_fontes','nrs']
    steps,notes=plan('qualidade','Auditoria com indicadores e treinamento.',[],[],False,{},False,False,False,'',True)
    assert 'curso' not in steps and 'indicadores' not in steps and notes

def test_private_url_rejected():
    for u in ('http://example.com','https://127.0.0.1/','https://user:password@example.com/','https://example.com:8888/'):
        with pytest.raises(ValueError):public_url(u)

def test_model_selection():
    assert recommendation(8)=='qwen3:1.7b'
    assert recommendation(16)=='qwen3:4b'
    assert choose([{'name':'translategemma:12b','size':8000000000},{'name':'nomic-embed-text:latest','size':200000000},{'name':'qwen3:4b','size':2500000000},{'name':'qwen3:8b','size':5200000000}],16)=='qwen3:4b'

def test_automatic_bi_uses_real_data(tmp_path):
    p=tmp_path/'uploads';p.mkdir();(p/'x.csv').write_text('Data;Volume;Codigo\n01/10/2026;8;111\n02/10/2026;12;222\n01/11/2026;5;333\n',encoding='utf-8')
    d=SimpleNamespace(filename='x.csv',storage_name='x.csv',sha256='hash',id=1)
    result=auto_bi([d],tmp_path)
    assert {(x['column'],x['operation']) for x in result['series']}=={('Volume','soma'),('Volume','média')}
    sums=next(x for x in result['series'] if x['operation']=='soma')
    assert [x['value'] for x in sums['measurements']]==[20,5]

def test_native_criterion_isolation(tmp_path):
    s=Service(tmp_path/'data')
    try:
        a=s.add_company('A');b=s.add_company('B')
        add_criterion(s,a,'Critério interno','1','A-01','Registre data e responsável.','Original de teste','Pessoa',True)
        assert len(criteria(s,a))==1 and criteria(s,b)==[]
        with pytest.raises(ValueError):add_criterion(s,a,'Critério interno','1','A-01','Outro','Original','Pessoa')
        with pytest.raises(ValueError):review_check(s,b,999,'atendido','Nota','Pessoa')
    finally:s.close()

def test_long_course_staged():
    src=[{'id':1}]
    calls=[]
    def call(schema,prompt,sources,opts,company):
        calls.append(schema.__name__)
        if schema is Outline:
            return {'title':'Controle de registros','audience':'Equipe técnica','objectives':'Organizar evidências e registros com clareza.','prerequisites':'Nenhum','topics':['Identificação','Revisão','Rastreabilidade'],'promotional_text':'Curso para equipes interessadas em registros rastreáveis.','uncertainties':[]},{'model':'mock'}
        if schema is Unit:
            q={'question':'Como identificar o registro corretamente?','answer':'Pelo código e revisão.','rationale':'A identificação permite localizar registros de forma consistente.','source_ids':[1]}
            return {'content':('Uma evidência verificável registra data, identificação, origem e responsável. ' * 14),'source_ids':[1],'questions':[q,q]},{'model':'mock'}
        raise AssertionError(schema)
    data,meta=build_course('Curso de 3 horas',src,{},None,call)
    assert data['duration_hours']==3 and len(data['modules'])==3 and len(data['questions'])==6
    assert calls==['Outline','Unit','Unit','Unit'] and meta['stages']==4
from sgi.quality_gate import check_reference_versions,review_generated
def test_wrong_normative_version_is_flagged():
    sources=[{'text':'A empresa divulga INMETRO 115:2022 e ISO 9001:2015.'}]
    assert check_reference_versions({'observation':'INMETRO 115:2026; ISO 9001:2015'},sources)==['INMETRO 115:2026']
    assert review_generated({'observation':'INMETRO 115:2026'},sources)
