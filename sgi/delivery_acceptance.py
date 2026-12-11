"""Verificação pré-entrega, independente do sucesso técnico do job.

Não confundir arquivo gerado, objetivo automatizado ou auditoria sintética
com aceite da consultora, laudo, certificação ou aprovação contratual.
Nenhum conteúdo documental/critério licenciado entra neste resumo.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any, Mapping, Iterable


_READY_STATES = {"aguardando revisão", "concluído", "encerrado"}
_OK_DOCUMENT_STATES = {"extraído", "extraido", "indexado", "ok"}
_BLOCKED_STEP_STATES = {
    "pendente de insumo", "requer_correcao", "pesquisa inconclusiva",
    "erro", "falha", "bloqueado",
}
_CHECK_TITLES = {
    "job_not_finished": "Processamento em andamento",
    "goal_incomplete": "Objetivo ainda incompleto",
    "no_deliverables": "Nenhuma entrega disponível",
    "missing_answers": "Dados indispensáveis pendentes",
    "step_blocked": "Etapas que exigem correção",
    "step_missing": "Etapas planejadas sem resultado",
    "step_state_unknown": "Estado de revisão não reconhecido",
    "step_state_unclassified": "Resultados que ainda exigem conferência",
    "quality_warnings": "Alertas técnicos pendentes",
    "stale_evidence": "Evidências desatualizadas",
    "source_document_missing": "Fontes documentais ausentes",
    "source_revision_changed": "Revisões dos documentos alteradas",
    "source_unreadable": "Documentos sem extração confiável",
    "no_document_sources": "Fontes de origem a conferir",
    "technical_scope_review": "Conferência técnica do escopo",
    "pedagogic_review": "Conferência de curso e carga horária",
    "numerical_review": "Conferência dos cálculos e indicadores",
    "human_approval": "Aprovação da profissional responsável",
    "course_depth_insufficient": "Profundidade do curso insuficiente",
    "course_audit_missing": "Auditoria pedagógica não encontrada",
}
_QUESTION_LABELS = {
    "procedure_code": "código do procedimento",
    "procedure_responsibilities": "responsabilidades no procedimento",
    "action_owner": "responsável pelas ações",
    "action_due_date": "prazo do plano de ação",
    "course_audience": "público-alvo do treinamento",
    "spreadsheet_input": "planilha do indicador",
    "course_sources": "referências do curso",
    "company_activity": "atividade real do estabelecimento",
}


def _check(code: str, status: str, detail: str, action: str) -> dict[str, str]:
    return {"code": code, "title": _CHECK_TITLES.get(code, "Conferência técnica pendente"),
            "status": status, "detail": detail, "recommended_action": action}


def review_delivery(
    *,
    company: Mapping[str, Any],
    job: Mapping[str, Any],
    source_documents: Iterable[Mapping[str, Any]] = (),
    expected_document_ids: Iterable[int] = (),
    as_of: date | None = None,
) -> dict[str, Any]:
    """Pré-aceite local: nenhum HTTP, nenhuma inferência de conformidade.

    Campos de entrada que poderiam conter dados confidenciais permanecem fora
    do relatório. Somente IDs, situações, contagens e instruções são serializados.
    """
    if not str(company.get("name") or "").strip():
        raise ValueError("Empresa sem identificação.")
    if job.get("id") is None:
        raise ValueError("Trabalho não identificado.")
    today = as_of or date.today()
    if not isinstance(today, date):
        raise TypeError("as_of deve ser uma data.")
    steps = list(job.get("steps") or [])
    results = [r for r in (job.get("results") or []) if isinstance(r, Mapping)]
    questions = [q for q in (job.get("missing_questions") or []) if isinstance(q, Mapping)]
    sources = [s for s in source_documents if isinstance(s, Mapping)]
    refs = sorted(set(int(x) for x in expected_document_ids))
    by_id = {int(s["id"]):s for s in sources if s.get("id") is not None}
    blocked: list[dict[str,str]] = []
    notices: list[dict[str,str]] = []

    def fail(code: str, detail: str, action: str) -> None:
        blocked.append(_check(code, "blocked", detail, action))

    def caution(code: str, detail: str, action: str) -> None:
        notices.append(_check(code, "professional_review", detail, action))

    if job.get("status") not in _READY_STATES:
        fail("job_not_finished", "O trabalho ainda não concluiu todas as etapas de execução.",
             "Concluir ou recuperar o processamento antes de enviar materiais.")
    if job.get("goal_met") is not True:
        fail("goal_incomplete", "O objetivo técnico automatizado não foi comprovado.",
             "Conferir condições de conclusão, entradas e resultados dos agentes.")
    if not results:
        fail("no_deliverables", "Nenhum resultado disponível para revisão.",
             "Executar as etapas e validar os entregáveis solicitados.")
    # Um goal_met legado ou manipulado não substitui o contrato de execução:
    # cada etapa planejada deve ter um resultado, inclusive etapas repetidas.
    pending_steps = Counter(str(step) for step in steps) - Counter(
        str(result.get("tool") or "") for result in results
    )
    if pending_steps:
        fail("step_missing", f"{sum(pending_steps.values())} etapa(s) planejada(s) sem resultado rastreável.",
             "Reexecutar ou investigar as etapas faltantes antes de revisar a entrega.")
    # Resultados locais legados podem não possuir review_state: requerem
    # conferência humana, mas isso NÃO é uma falha de execução comprovada.
    unclassified_states = [
        result for result in results
        if not str(result.get("review_state") or "").strip()
    ]
    if unclassified_states:
        caution("step_state_unclassified",
                f"{len(unclassified_states)} resultado(s) sem classificação explícita de revisão.",
                "Abra os materiais dessas etapas e confirme seu conteúdo antes de encaminhar a entrega.")
    unknown_states = [
        result for result in results
        if (state := str(result.get("review_state") or "").strip().lower())
        and state not in (_READY_STATES | _BLOCKED_STEP_STATES)
    ]
    if unknown_states:
        fail("step_state_unknown", f"{len(unknown_states)} etapa(s) com classificação desconhecida.",
             "Conferir os resultados incompletos ou incompatíveis com o contrato atual.")
    if questions:
        keys = [str(q.get("key") or "pergunta")[:80] for q in questions]
        descriptions = [
            _QUESTION_LABELS.get(key, "informação adicional da etapa") for key in keys
        ]
        fail("missing_answers", f"{len(keys)} respostas indispensáveis pendentes: " + ", ".join(descriptions[:12]),
             "Obter respostas da empresa e reprocessar apenas as etapas afetadas.")
    any_blocked = [r for r in results if str(r.get("review_state") or "").strip().lower() in _BLOCKED_STEP_STATES]
    if any_blocked:
        fail("step_blocked", f"{len(any_blocked)} etapa(s) exigem insumo, correção ou nova pesquisa.",
             "Resolver as pendências da etapa antes da entrega.")
    warnings = sum(len(r.get("quality_warnings") or ()) for r in results)
    if warnings:
        fail("quality_warnings", f"{warnings} aviso(s) de qualidade pendentes.",
             "Conferir e corrigir os alertas sinalizados pelo Quality Gate.")
    # O próprio autor de cursos já calcula a qualidade pedagógica. O gate
    # não pode ignorar a classificação 'insuficiente' só porque existe PPTX.
    for entry in results:
        if entry.get("tool") != "curso":
            continue
        audit = entry.get("pedagogical_audit")
        if not isinstance(audit, Mapping) or not audit.get("depth_status"):
            fail("course_audit_missing",
                 "O curso não contém a avaliação independente de profundidade.",
                 "Refazer a auditoria pedagógica antes de enviar apostila e slides.")
        elif "insuficiente" in str(audit.get("depth_status")).lower():
            count = int(audit.get("issues_count") or 0)
            fail("course_depth_insufficient",
                 f"A auditoria pedagógica identificou {count} lacuna(s) de profundidade.",
                 "Revisar programa, material-fonte, duração e diversidade de questões antes do aceite.")
    stale = [r for r in results if r.get("stale") or r.get("stale_parts")]
    if stale:
        fail("stale_evidence", f"{len(stale)} resultado(s) usam fonte ou passagem alterada.",
             "Atualizar apenas os artefatos afetados e rever as evidências.")
    missing = [ref for ref in refs if ref not in by_id]
    if missing:
        fail("source_document_missing",f"{len(missing)} fonte(s) informadas não estão disponíveis neste escopo.",
             "Verificar a empresa/unidade ativa e recuperar arquivos autorizados.")
    obsolete = [ref for ref in refs if ref in by_id and by_id[ref].get("is_current") is False]
    if obsolete:
        fail("source_revision_changed",f"{len(obsolete)} fonte(s) já possuem revisão mais recente.",
             "Reavaliar as entregas usando a revisão vigente.")
    unreadable = [
        ref for ref in refs if ref in by_id and
        str(by_id[ref].get("status") or "").strip().lower() not in _OK_DOCUMENT_STATES
    ]
    if unreadable:
        fail("source_unreadable",f"{len(unreadable)} documento(s) sem extração confiável.",
             "Conferir OCR/indexação ou fonte estruturada antes de assumir evidência.")

    if not refs:
        caution("no_document_sources",
                "Não foi vinculado documento de origem a este trabalho.",
                "Verificar se a pesquisa pública/critério licenciado é suficiente e rastreável.")
    if any(t in steps for t in (
        "auditoria","nrs","gro_pgr","inspecao_sst","normas_fontes","riscos_fmea"
    )):
        caution("technical_scope_review",
                "Avaliação de qualidade ou SST depende de escopo e condições reais.",
                "Conferir fontes oficiais, edição, inspeções e responsável técnico.")
    if any(t in steps for t in ("curso","plano_aula","slides","apostila")):
        caution("pedagogic_review",
                "Material gerado não comprova duração, aprendizagem ou habilitação do instrutor.",
                "Aplicar avaliação editorial, técnica e piloto com o público real.")
    if any(t in steps for t in ("bi_auto","spc_msa","indicadores")):
        caution("numerical_review",
                "Indicadores exigem conferência de fórmulas, denominadores e intervalos.",
                "Validar amostra e semântica dos dados originais com a empresa.")
    caution("human_approval",
            "Aceite da consultora ou do contratante não pode ser inferido pela automação.",
            "Revisar o material final, registrar o aceite e manter histórico.")

    if blocked:
        state = "blocked_incomplete"
        headline = "Não encaminhar ao cliente: há condições técnicas pendentes."
    else:
        state = "professional_review_required"
        headline = "Rascunhos prontos para revisão humana, ainda sem aceite comercial."
    next_actions: list[dict[str, str]] = [
        {"type": "fix_blocker" if item["status"] == "blocked" else "professional_review",
         "code": item["code"], "action": item["recommended_action"]}
        for item in blocked + notices
    ]
    next_actions.append({
        "type": "human_signoff", "code": "commercial_signoff",
        "action": "Registrar aprovação explícita da consultora/cliente após revisar os entregáveis.",
    })
    return {
        "schema_version": "1.0",
        "generated_on": today.isoformat(),
        "scope": "pre_delivery_quality_control",
        "state": state,
        "headline": headline,
        "company": {"id": company.get("id"), "name": str(company["name"])},
        "job_id": int(job["id"]),
        "automated_goal_met": job.get("goal_met") is True,
        "commercially_approved": False,
        "professional_signoff": False,
        "summary": {
            "planned_steps": len(steps), "produced_results": len(results),
            "linked_documents": len(refs),
            "blocking_checks": len(blocked), "professional_reviews": len(notices),
            "missing_answers": len(questions),
        },
        "checks": blocked + notices,
        "next_actions": next_actions,
        "limitations": [
            "A ferramenta não certifica ISO, atendimento a NR ou habilitação profissional.",
            "A ausência de alerta automatizado não prova qualidade ou conformidade.",
            "Dados de clientes e texto de normas licenciadas não são exportados neste relatório.",
            "O aceite comercial necessita aprovação humana explícita e documentação.",
        ],
    }
