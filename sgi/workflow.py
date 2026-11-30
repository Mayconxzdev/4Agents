"""Motor de planos local: ferramentas permitidas, aprovação explícita e idempotência.

NÃO pretende ser um agente conversacional de IA. É um coordenador auditável e
uma base funcional para posterior integração com Pydantic AI/LLMs.
"""
from __future__ import annotations
import re
from sqlalchemy import select
from .models import WorkItem, Engagement, AuditPlan, AuditCheck, NRReview, Requirement, utcnow
from .analysis import calculate_readiness


def propose(request: str) -> list[dict]:
    """Interpretação deliberadamente conservadora de pedidos do consultor.

    A alternativa é uma tarefa de análise, sem simular execução de ações.
    """
    request = request.strip()
    if not 10 <= len(request) <= 2500:
        raise ValueError("Descreva uma solicitação de 10 a 2500 caracteres")
    lower=request.lower()
    steps=[]
    wants_audit = any(x in lower for x in ("auditoria", "auditório", "checklist de auditoria"))
    wants_nr = bool(re.search(r"\bnrs?\b", lower)) or "normas regulamentadoras" in lower
    if wants_audit:
        steps.append({"tool":"create_audit_followups", "summary":"Abrir pendências do checklist de auditoria, sem presumir conformidade"})
    if wants_nr:
        steps.append({"tool":"create_nr_followups", "summary":"Gerar tarefas de investigação das NRs revisadas e pendentes"})
    if any(x in lower for x in ("diagnóstico", "diagnostico")) or (
        any(x in lower for x in ("pendências", "pendencias")) and not (wants_audit or wants_nr)):
        steps.append({"tool":"create_diagnostic_tasks", "summary":"Gerar tarefas reais a partir das pendências de completude"})
    if "atendimento" in lower:
        steps.append({"tool":"create_engagement", "summary":"Abrir atendimento a partir do pedido", "title":request[:160]})
    if any(x in lower for x in ("tarefa", "lembrete", "solicitar", "verificar")) and not steps:
        steps.append({"tool":"create_task", "summary":"Registrar tarefa do consultor", "title":request[:160]})
    if not steps:
        steps.append({"tool":"create_task", "summary":"Registrar solicitação para análise manual", "title":request[:160]})
    return steps[:4]


def execute(db, company, steps:list) -> list[str]:
    """Execução restrita a ferramentas locais previamente definidas e testadas.
    Chamador controla transação SQL, autorização e mudança de status do plano.
    """
    allowed={"create_diagnostic_tasks", "create_engagement", "create_task",
             "create_audit_followups", "create_nr_followups"}
    if not steps or len(steps)>4 or any(s.get("tool") not in allowed for s in steps):
        raise ValueError("Plano contém ferramenta não autorizada")
    def create_once(title, details):
        existing=db.scalar(select(WorkItem).where(WorkItem.company_id==company.id,
            WorkItem.title==title,WorkItem.status!="concluído"))
        if existing:return False
        db.add(WorkItem(company_id=company.id,title=title[:180],kind="pendência",details=details[:5000]))
        db.flush()
        return True

    results=[]
    for step in steps:
        tool=step["tool"]
        if tool=="create_diagnostic_tasks":
            diag=calculate_readiness(db, company)
            created=0
            for item in diag["checks"]:
                if item["level"] != "pendente": continue
                exists=db.scalar(select(WorkItem).where(WorkItem.company_id==company.id,
                    WorkItem.title==item["action"],WorkItem.status!="concluído"))
                if not exists:
                    db.add(WorkItem(company_id=company.id,title=item["action"],kind="pendência",details=item["explanation"]))
                    db.flush();created+=1
            results.append(f"{created} tarefa(s) novas criadas a partir das verificações locais")
        elif tool=="create_audit_followups":
            plans=db.scalars(select(AuditPlan).where(AuditPlan.company_id==company.id)).all()
            made=0
            if not plans:
                made+=create_once("Planejar auditoria interna e checklist de verificação",
                    "Definir escopo, auditor responsável, critérios autorizados e amostragem antes de avaliar")
            for plan in plans:
                checks=db.scalars(select(AuditCheck).where(AuditCheck.company_id==company.id,
                    AuditCheck.plan_id==plan.id)).all()
                for check in checks:
                    if check.outcome not in ("não atende","não determinado","não verificado"):
                        continue
                    title=f"Auditoria #{plan.id}: investigar verificação #{check.id}"
                    details=(f"Pergunta: {check.question}; resultado registrado: {check.outcome}; "
                             f"critério: {check.criterion or 'a definir'}; "
                             f"documento: #{check.document_id or 'não vinculado'}. "
                             f"Observação: {check.evidence_note or 'Não avaliada'}. "
                             "Averiguar informações e validar com o auditor; não concluir automaticamente.")
                    made+=create_once(title,details)
            results.append(f"{made} tarefa(s) de auditoria cadastrada(s)")
        elif tool=="create_nr_followups":
            reviews=db.scalars(select(NRReview).where(NRReview.company_id==company.id)).all()
            made=0
            if not reviews:
                made+=create_once("Preparar triagem inicial de NRs para avaliação profissional",
                    "Descrever atividades, instalações, equipamentos e exposições; consultar fontes oficiais vigentes")
            for review in reviews:
                if review.status in ("avaliado pelo profissional","não aplicável (justificado)"):
                    continue
                req=db.get(Requirement,review.requirement_id)
                code=req.code if req else f"#{review.requirement_id}"
                made+=create_once(f"Investigar {code}: dados e evidências pendentes",
                    f"Situação: {review.status}; justificativa: {review.justification}. "
                    "Validar com profissional habilitado quando a atividade exigir.")
            results.append(f"{made} tarefa(s) de triagem NR cadastrada(s)")
        elif tool=="create_engagement":
            title=step.get("title","").strip()
            if not title: raise ValueError("Atendimento sem título")
            e=Engagement(company_id=company.id,title=title[:200],objective="Criado a partir de plano aprovado; detalhar escopo com o consultor")
            db.add(e);db.flush()
            results.append(f"Atendimento #{e.id} criado")
        elif tool=="create_task":
            title=step.get("title","").strip()
            if not title: raise ValueError("Tarefa sem título")
            w=WorkItem(company_id=company.id,title=title[:180],kind="atividade",details="Criada após aprovação explícita do plano")
            db.add(w);db.flush()
            results.append(f"Tarefa #{w.id} registrada")
    return results
