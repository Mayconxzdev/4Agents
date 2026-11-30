"""Exemplo fictício opcional. Nunca é executado automaticamente.

Uso: python scripts/seed_demo.py --confirm
"""
import argparse
from sqlalchemy import select
from sgi.app import create_app
from sgi.models import Company, Engagement, WorkItem, Document, Finding, CorrectiveAction, Indicator, Measurement, Course


def seed():
    app=create_app()
    Factory=app.state.factory
    with Factory() as db:
        if db.scalar(select(Company).where(Company.name=='[DEMO] Indústria Horizonte')):
            print('Empresa de demonstração já existe.');return
        company=Company(name='[DEMO] Indústria Horizonte',sector='Manutenção e equipamentos industriais',
                        headcount=18,description='EMPRESA FICTÍCIA. Demonstração da navegação e fluxos, sem conclusão de conformidade.')
        db.add(company);db.flush()
        db.add(Engagement(company_id=company.id,title='Diagnóstico de levantamento inicial',
                          objective='Organizar evidências existentes, mapear o processo e preparar triagem de segurança.'))
        db.add(WorkItem(company_id=company.id,title='Solicitar registros de manutenção',kind='pendência',
                        details='Pedir evidências de serviços já executados; ausência no sistema não comprova inexistência.'))
        db.add(WorkItem(company_id=company.id,title='Rever riscos e processos da unidade',kind='revisão',
                        details='Conferir informações com responsáveis e fontes oficiais.'))
        f=Finding(company_id=company.id,title='Registros não localizados no material inicial',
                  description='No conjunto de arquivos do exemplo não constam registros individuais das manutenções.',
                  kind='observação',severity='média',criterion='A verificar no procedimento aprovado e na análise de campo.')
        db.add(f);db.flush()
        db.add(CorrectiveAction(company_id=company.id,finding_id=f.id,title='Solicitar registros e confirmar existência',
                                owner='Responsável a designar',due_date='2026-12-15'))
        ind=Indicator(company_id=company.id,name='Inspeções com registro anexado',unit='%',target=90,
                      formula_note='Número de inspeções com evidência / total de inspeções amostradas × 100. Valores fictícios para demonstração.')
        db.add(ind);db.flush()
        db.add_all([Measurement(company_id=company.id,indicator_id=ind.id,period='2026-09',value=72,source='Dados simulados'),
                    Measurement(company_id=company.id,indicator_id=ind.id,period='2026-10',value=83,source='Dados simulados'),
                    Measurement(company_id=company.id,indicator_id=ind.id,period='2026-11',value=86,source='Dados simulados')])
        db.add(Course(company_id=company.id,title='Registros de inspeção (DEMO)',audience='Equipe interna',
                      objectives='Demonstrar a organização de evidências documentais',duration_hours=2,
                      modules=[{'title':'Contexto','content':'Exemplo fictício de organização documental. Nenhuma norma específica é avaliada.'},
                               {'title':'Registros','content':'Exemplo de cadeia de evidências: identificação, registro, revisão e conferência.'}],
                      questions=[{'question':'Por que registrar a data de uma inspeção?','answer':'Permite localizar e ordenar verificações.','rationale':'Auxilia na rastreabilidade do registro.'}]))
        db.commit()
        print(f'Demonstração criada com ID {company.id}. Use apenas como dados fictícios.')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--confirm',action='store_true')
    args=ap.parse_args()
    if not args.confirm:ap.error('Use --confirm para criar dados exclusivamente fictícios')
    seed()
