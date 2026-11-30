"""Conferência objetiva de materiais pedagógicos; NÃO valida conteúdo técnico."""
from __future__ import annotations

def course_quality(course):
    modules=course.modules or []
    questions=course.questions or []
    checks=[
        ('Objetivos de aprendizagem',len((course.objectives or '').strip())>=25,
         'Definir objetivos observáveis, compatíveis com o público.'),
        ('Público e pré-requisitos',bool((course.audience or '').strip()) and bool((course.prerequisites or '').strip()),
         'Registrar participantes-alvo e pré-requisitos.'),
        ('Carga horária',bool(course.duration_hours and course.duration_hours>0),
         'Estabelecer carga horária coerente com o programa.'),
        ('Programa por unidade',len(modules)>=2 and all(len(m.get('title','').strip())>=5 for m in modules),
         'Estruturar pelo menos duas unidades temáticas com títulos objetivos.'),
        ('Conteúdo da apostila',bool(modules) and all(len(m.get('content','').strip())>=180 for m in modules),
         'Desenvolver conteúdo suficiente para todas as unidades; não usar somente tópicos.'),
        ('Instrumento de avaliação',len(questions)>=3 and all(q.get('question','').strip() and q.get('answer','').strip() for q in questions),
         'Cadastrar no mínimo três questões com respostas esperadas.'),
        ('Fundamentação de respostas',bool(questions) and all(len(q.get('rationale','').strip())>=25 for q in questions),
         'Acrescentar justificativas verificáveis para cada resposta.'),
        ('Referências identificáveis',len((course.references or '').strip())>=18,
         'Indicar fontes, edições e condições de uso dos materiais.'),
        ('Texto de divulgação',len((course.promotional_text or '').strip())>=45,
         'Criar texto de divulgação sem promessa ou certificação não validada.'),
    ]
    return {'checks':[{'label':n,'passed':ok,'action':action} for n,ok,action in checks],
            'passed':sum(ok for _,ok,_ in checks),'total':len(checks),
            'state':'Pronto para revisão técnica e editorial' if all(ok for _,ok,_ in checks) else 'Rascunho com pendências',
            'disclaimer':'Estes critérios checam completude estrutural. Não comprovam precisão normativa, qualidade pedagógica, habilitação do instrutor ou autorização de uso das fontes.'}
