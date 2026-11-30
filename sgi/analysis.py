"""Diagnóstico de COMPLETUDE operacional, sem inferir conformidade.

Não interpreta texto protegido nem inventa exigências normativas.
Retorna pendências verificáveis a partir dos dados efetivamente cadastrados.
"""
from datetime import date
from sqlalchemy import select
from .models import (Document, Requirement, NRReview, EvidenceLink, Finding,
    CorrectiveAction, Indicator, Measurement, FormTemplate, FormSubmission, Course)


def calculate_readiness(db, company):
    company_id = company.id
    def rows(cls):
        return db.scalars(select(cls).where(cls.company_id == company_id)).all()
    docs, reviews, links = rows(Document), rows(NRReview), rows(EvidenceLink)
    findings, actions = rows(Finding), rows(CorrectiveAction)
    indicators, measurements = rows(Indicator), rows(Measurement)
    forms, subs, courses = rows(FormTemplate), rows(FormSubmission), rows(Course)
    required=db.scalars(select(Requirement)).all()
    checks=[]
    def check(label, good, explanation, action):
        checks.append({"label":label,"level":"verificado" if good else "pendente",
                       "explanation":explanation,"action":action})
    check("Dados do estabelecimento", bool(company.sector and company.description and company.headcount is not None),
          "Registrar setor, descrição de atividades e quantidade de trabalhadores; informações atuais podem estar incompletas.",
          "Completar perfil e atividades do estabelecimento")
    check("Documentos do atendimento", bool(docs),
          "Nenhum arquivo de referência foi cadastrado; ausência de documento não significa ausência de procedimento na empresa.",
          "Solicitar e inventariar documentos do estabelecimento")
    check("Extração documental", bool(docs) and all(d.extraction_status=="extraído" for d in docs),
          "Há arquivo sem texto extraível ou não foram enviados documentos; revisar leitura e evidências físicas.",
          "Revisar documentos com extração ausente ou insuficiente")
    check("Triagem de NRs", len(reviews)>=len(required) and all(r.justification and r.reviewer for r in reviews),
          "Há perguntas normativas sem análise documentada. A marcação de triagem não é avaliação de aplicabilidade.",
          "Completar triagem fundamentada das NRs pertinentes")
    check("Matriz requisito × documento", bool(links),
          "Ainda não existe relação documentada entre perguntas normativas e arquivos coletados.",
          "Relacionar evidências aos requisitos investigados")
    check("Achados com evidência e critério", bool(findings) and all(f.criterion and f.document_id for f in findings),
          "Achados ainda não foram registrados ou carecem de critério/evidência; confirmar investigação em campo.",
          "Conferir critérios e evidências dos achados")
    check("Planos de ação", bool(actions) and all(a.owner and a.due_date for a in actions),
          "Não há ações ou algumas estão sem responsável e prazo definido.",
          "Definir responsáveis e prazos das ações corretivas")
    check("Indicadores com origem", bool(indicators) and all(i.formula_note and any(m.indicator_id==i.id and m.source for m in measurements) for i in indicators),
          "Indicadores inexistentes ou medições sem fonte/fórmula documentadas.",
          "Definir indicadores e registrar medições de origem verificável")
    check("Registros de formulários", bool(forms) and bool(subs),
          "Não há formulário executável com respostas; esta verificação pode não ser pertinente a todos os atendimentos.",
          "Avaliar necessidade de formulário e registros de inspeção")
    check("Materiais de treinamento", bool(courses) and all(c.objectives and all(m.get('content') for m in c.modules) for c in courses),
          "Materiais inexistentes ou com conteúdo e objetivos incompletos; esta etapa pode não fazer parte do escopo contratado.",
          "Definir programa e materiais do treinamento previsto")
    overdue=[a for a in actions if a.due_date and a.due_date<date.today().isoformat() and a.status!="concluída"]
    unverified=[a for a in actions if a.status in ("executada","verificação de eficácia") and not a.efficacy_verified]
    return {"checks":checks,"complete":sum(c["level"]=="verificado" for c in checks),
            "pending":sum(c["level"]=="pendente" for c in checks),
            "overdue":overdue,"unverified":unverified,
            "totals":{"documents":len(docs),"reviews":len(reviews),"links":len(links),
                      "findings":len(findings),"actions":len(actions),"indicators":len(indicators),
                      "forms":len(forms),"courses":len(courses)}}
