"""Fase 25 — generalização por operações e gate independente de entrega.

Não substitui a revisão/aceite real da consultora e profissional habilitado.
"""
from __future__ import annotations

from datetime import date
import json
import pytest

from sgi.enterprise_readiness import build_enterprise_readiness
from sgi.delivery_acceptance import review_delivery
from sgi.native_service import Service


@pytest.mark.parametrize("description,expected",[
    ("Manutenção de tornos CNC e inspeção das proteções de máquinas", "machines"),
    ("Instalação de quadros elétricos e manutenção energizada", "electricity"),
    ("Manutenção em telhado com andaimes e trabalho em altura", "height"),
    ("Manipulação de solventes e tratamento químico", "chemicals"),
    ("Análises clínicas com coleta de sangue e perfurocortantes", "biological"),
    ("Transporte rodoviário com frota e carga de mercadorias", "transport"),
    ("Refeições, cozinha, recebimento e armazenamento de alimentos", "food"),
    ("Armazenamento refrigerado em câmara fria", "cold_chain"),
    ("Coleta de dados pessoais, cadastros de pacientes e prontuários", "personal_data"),
    ("Entrada e saída de mercadorias, estoque e inventário", "inventory"),
])
def test_operation_signals_adapt_to_declared_work_without_automatic_legal_obligation(description, expected):
    report=build_enterprise_readiness(
        {"name":"Cliente Sintético","sector":"outras atividades",
         "description":description,"headcount":14,"cnae_principal":"0000-0/00"},
        docs=[],as_of=date(2026,12,6),
    )
    signals={s["id"]:s for s in report["operation_signals"]}
    assert expected in signals,signals
    assert signals[expected]["basis"]=="client_declared_operations"
    assert signals[expected]["compliance_determined"] is False
    assert signals[expected]["risk_confirmed"] is False
    area=signals[expected]["area"]
    assert any(q["key"] == "operation_"+expected for q in report["areas"][area]["questions"])
    assert report["classification"]=="triage_not_compliance"


def test_uninformative_sector_and_cnae_do_not_invent_operational_exposure():
    r=build_enterprise_readiness(
        {"name":"Teste Desconhecido","sector":"clínica hospitalar",
         "description":"","cnae_principal":"8630-5/03"},
        docs=[],as_of=date(2026,12,6),
    )
    assert r["operation_signals"] == []
    assert any(q["key"]=="activities" for q in r["areas"]["seguranca"]["questions"])
    assert r["determinations"]["regulatory_applicability"] is False


def test_multiple_operations_generate_distinct_questions_not_one_sector_template():
    r=build_enterprise_readiness(
        {"name":"Empresa Técnica","description":"Soldagem e máquinas, trabalho em altura em telhado e instalação elétrica."},
        docs=[],as_of=date(2026,12,6),
    )
    ids={s["id"] for s in r["operation_signals"]}
    assert {"machines","height","electricity"} <= ids
    assert len({q["key"] for area in r["areas"].values() for q in area["questions"]}) >= 8


def sample_job(*,goal_met=True,status="aguardando revisão",results=None,missing=None):
    return {
        "id":17,"request":"Auditar os procedimentos e construir indicadores",
        "status":status,"goal_met":goal_met,"steps":["auditoria","bi_auto"],
        "results":results if results is not None else [
            {"tool":"auditoria","review_state":"aguardando revisão",
             "quality_warnings":[],"stale":False},
            {"tool":"bi_auto","review_state":"aguardando revisão",
             "quality_warnings":[],"stale":False},
        ],
        "missing_questions":missing or [],
    }


def test_successful_automated_job_is_never_called_commercially_approved():
    report=review_delivery(
        company={"id":2,"name":"Amostra"},
        job=sample_job(),
        source_documents=[{"id":4,"status":"extraído","is_current":True}],
        expected_document_ids=[4],
    )
    assert report["state"]=="professional_review_required"
    assert report["automated_goal_met"] is True
    assert report["commercially_approved"] is False
    assert report["professional_signoff"] is False
    assert report["scope"]=="pre_delivery_quality_control"
    assert all("content" not in c for c in report["checks"])
    assert any(action["type"]=="human_signoff" for action in report["next_actions"])


@pytest.mark.parametrize("job,expected_issue",[
    (sample_job(goal_met=False),"goal_incomplete"),
    (sample_job(missing=[{"key":"action_owner","label":"Quem responde pela ação?"}]),"missing_answers"),
    (sample_job(results=[{"tool":"auditoria","review_state":"pendente de insumo"}]),"step_blocked"),
    (sample_job(results=[{"tool":"auditoria","review_state":"aguardando revisão",
                          "quality_warnings":["Cálculo ausente"]}]),"quality_warnings"),
    (sample_job(results=[{"tool":"auditoria","review_state":"aguardando revisão",
                          "stale":True}]),"stale_evidence"),
])
def test_delivery_gate_blocks_false_professional_completion(job,expected_issue):
    r=review_delivery(company={"id":1,"name":"Indústria Sintética"},
        job=job,source_documents=[],expected_document_ids=[])
    assert r["state"]=="blocked_incomplete"
    assert expected_issue in {x["code"] for x in r["checks"] if x["status"]=="blocked"}
    assert not r["commercially_approved"]


def test_missing_or_foreign_document_reference_blocks_release():
    r=review_delivery(company={"id":1,"name":"Indústria"},
        job=sample_job(),source_documents=[{"id":5,"status":"extraído","is_current":True}],
        expected_document_ids=[4])
    assert r["state"]=="blocked_incomplete"
    assert "source_document_missing" in {x["code"] for x in r["checks"]}


def test_source_with_failed_ocr_prevents_mistaken_report_evidence():
    r=review_delivery(company={"id":1,"name":"Cliente"},job=sample_job(),
        source_documents=[{"id":3,"status":"parcial: indexação ampliada","is_current":True}],
        expected_document_ids=[3])
    assert r["state"]=="blocked_incomplete"
    assert "source_unreadable" in {x["code"] for x in r["checks"]}


def test_service_review_does_not_cross_companies_or_units(tmp_path):
    svc=Service(tmp_path/"isolated")
    try:
        a=svc.add_company("Cliente A")
        b=svc.add_company("Cliente B")
        scope=svc.add_scope(b,"estabelecimento","Filial de B")
        with pytest.raises(ValueError):
            svc.delivery_acceptance(a,job_id=9999,scope_id=scope)
        with pytest.raises(ValueError):
            svc.delivery_acceptance(a,job_id=9999)
    finally:
        svc.close()


def test_gui_exposes_acceptance_step_without_external_model():
    from native_main import Window
    assert callable(getattr(Window,"show_delivery_acceptance",None))


def test_pedagogic_depth_insufficient_blocks_pre_delivery_even_with_goal_met():
    """Apostila e PPTX válidos não provam curso com profundidade suficiente."""
    job=sample_job(
        results=[{"tool":"curso", "review_state":"aguardando revisão",
                  "pedagogical_audit":{"depth_status":"insuficiente",
                                       "issues_count":1,"duration_hours":0.5,
                                       "objective_questions":0}}],
    )
    report=review_delivery(company={"id":1,"name":"Cliente"},
        job=job,source_documents=[{"id":4,"status":"extraído","is_current":True}],
        expected_document_ids=[4])
    assert report["state"]=="blocked_incomplete"
    codes={c["code"] for c in report["checks"] if c["status"]=="blocked"}
    assert "course_depth_insufficient" in codes
    assert report["commercially_approved"] is False


def test_missing_pedagogic_audit_for_course_is_not_accepted():
    job=sample_job(results=[{"tool":"curso", "review_state":"aguardando revisão"}])
    r=review_delivery(company={"id":1,"name":"Cliente"},
        job=job,source_documents=[],expected_document_ids=[])
    assert r["state"]=="blocked_incomplete"
    assert "course_audit_missing" in {c["code"] for c in r["checks"]}


def test_sufficient_pedagogic_audit_still_requires_human_review():
    job=sample_job(results=[{"tool":"curso","review_state":"aguardando revisão",
                             "pedagogical_audit":{"depth_status":"adequada (sujeita a validação do instrutor)",
                                                  "issues_count":0,"duration_hours":1.0}}])
    # O plano do teste deve representar o curso realmente executado; se
    # também previsse auditoria/BI, o novo gate deve bloquear etapas ausentes.
    job["steps"]=["curso"]
    r=review_delivery(company={"id":1,"name":"Cliente"},job=job,
        source_documents=[{"id":4,"status":"extraído","is_current":True}],
        expected_document_ids=[4])
    assert r["state"]=="professional_review_required"
    assert r["commercially_approved"] is False


def test_intake_answers_are_persisted_by_company_and_not_exported_as_private_text(tmp_path):
    from sgi.enterprise_memory import verified_context
    svc=Service(tmp_path/"interview")
    try:
        a=svc.add_company("Clínica do Cliente A",sector="saúde",
                          description="Coleta de sangue e prontuários de pacientes.")
        b=svc.add_company("Empresa Independente B",sector="indústria")
        key="operation_biological"
        number=svc.record_intake_answer(
            a,key,"Realizamos coleta por uma equipe específica, ainda sem vistoria.",
            "Consultora Teste",scope_id=None)
        assert number > 0
        records=svc.intake_answers(a)
        assert records[key]["state"]=="declaração"
        assert "coleta" in records[key]["answer"]
        assert svc.intake_answers(b)=={}
        r=svc.enterprise_readiness(a,as_of=date(2026,12,7))
        assert r["intake_answer_summary"]["recorded"]==1
        assert r["intake_answer_summary"]["verified"]==0
        assert r["intake_answer_summary"]["pending_review"]==1
        assert any(q.get("answered") for q in r["areas"]["seguranca"]["questions"])
        assert "Realizamos coleta por uma equipe" not in json.dumps(r,ensure_ascii=False)
        with svc.factory() as db:
            assert verified_context(db,a,None,"coleta de sangue")==[]
    finally:
        svc.close()


def test_changing_intake_answer_preserves_revision_and_marks_conflict(tmp_path):
    svc=Service(tmp_path/"revision")
    try:
        cid=svc.add_company("Central de Estoques",sector="logística",
                            description="Inventário de estoque diário")
        key="operation_inventory"
        svc.record_intake_answer(cid,key,"Contagem semanal declarada.","Consultora A")
        svc.record_intake_answer(cid,key,"Contagem diária declarada.","Consultora A")
        record=svc.intake_answers(cid)[key]
        assert record["revision"]==2
        assert record["state"]=="contradição"
        assert record["answer"]=="Contagem diária declarada."
        history=[x for x in svc.memory(cid,history=True)
                 if x["title"].startswith("Triagem: ")]
        assert len(history)==2
        assert any(row["stale"] for row in history)
    finally:
        svc.close()


def test_intake_answer_rejects_unknown_keys_blank_actor_and_private_scope(tmp_path):
    svc=Service(tmp_path/"cross")
    try:
        a=svc.add_company("Empresa A",description="Manutenção de máquinas")
        b=svc.add_company("Empresa B")
        bs=svc.add_scope(b,"estabelecimento","Filial B")
        with pytest.raises(ValueError):
            svc.record_intake_answer(a,"operation_machines","Possuímos 10 equipamentos","Consultora",scope_id=bs)
        with pytest.raises(ValueError):
            svc.record_intake_answer(a,"__unknown__","Algo","Consultora")
        with pytest.raises(ValueError):
            svc.record_intake_answer(a,"operation_machines"," ","Consultora")
        with pytest.raises(ValueError):
            svc.record_intake_answer(a,"operation_machines","Há máquinas","")
        with pytest.raises(ValueError):
            svc.record_intake_answer(a,"operation_machines","x"*3000,"Consultora")
        with pytest.raises(ValueError):
            svc.intake_answers(a,scope_id=bs)
    finally:
        svc.close()


def test_triage_answer_survives_backup_and_restoration(tmp_path):
    svc=Service(tmp_path/"source")
    try:
        cid=svc.add_company("Mercado Sintético",description="Coleta de dados pessoais para cadastro.")
        svc.record_intake_answer(cid,"operation_personal_data",
                                 "Cadastros internos são mantidos sem acesso externo.",
                                 "Consultora QA")
        backup=tmp_path/"triagem-backup.zip"
        svc.backup(backup)
        restored_folder=svc.restore_backup_copy(backup,tmp_path/"restored")
    finally:
        svc.close()
    restored=Service(restored_folder)
    try:
        answers=restored.intake_answers(cid)
        assert answers["operation_personal_data"]["revision"]==1
        assert answers["operation_personal_data"]["state"]=="declaração"
        assert "Cadastros internos" in answers["operation_personal_data"]["answer"]
    finally:
        restored.close()


def test_generic_new_businesses_do_not_inherit_unrelated_operational_signals():
    import random
    rng=random.Random(25)
    terms=[
        "máquinas industriais","instalação elétrica","andaimes e telhados",
        "armazenamento refrigerado","desenvolvimento de software",
        "coleta de sangue","estoque de mercadorias",
        "cozinha de alimentos","solventes químicos",
        "transportes rodoviários",
    ]
    for i in range(300):
        description=", ".join(rng.sample(terms,k=rng.randint(0,4)))
        report=build_enterprise_readiness(
            {"name":f"Cliente novo {i}","description":description,
             "sector":"segmento indefinido","cnae_principal":"0000-0/00"},
            docs=[],as_of=date(2026,12,7),
        )
        assert report["determinations"]["iso_certified"] is False
        assert report["determinations"]["nr_compliance"] is False
        assert len(report["operation_signals"])<=12
        assert all(x["risk_confirmed"] is False for x in report["operation_signals"])
        if not description:
            assert report["operation_signals"]==[]


def test_professional_can_verify_intake_answer_only_with_current_owned_readable_evidence(tmp_path):
    from sgi.enterprise_memory import verified_context
    from sgi.goals import ExecutionProfile
    svc=Service(tmp_path/"verification")
    try:
        cid=svc.add_company("Empresa de Tornearia",description="Manutenção de máquinas")
        key="operation_machines"
        svc.record_intake_answer(cid,key,"Executamos inspeção de máquinas.","Consultora")
        source=tmp_path/"inspecao-maquinas.md"
        source.write_text("# Inspeção de máquinas\nMáquinas são inspecionadas pelo responsável e o registro de inspeção é arquivado.",
                          encoding="utf-8")
        did=svc.import_file(cid,source,execution_profile=ExecutionProfile.SYMBOLIC)
        proof=svc.verify_intake_answer(
            cid,key,did,"Consultora Responsável",
            "Conferi o registro de inspeção no POP autorizado vigente.",
        )
        assert proof>0
        record=svc.intake_answers(cid)[key]
        assert record["state"]=="verificado"
        assert record["revision"]==2
        summary=svc.enterprise_readiness(cid)
        assert summary["intake_answer_summary"]["verified"]==1
        assert summary["intake_answer_summary"]["pending_review"]==0
        with svc.factory() as db:
            ctx=verified_context(db,cid,None,"inspeção de máquinas")
            assert any(item.get("value",{}).get("answer")=="Executamos inspeção de máquinas." for item in ctx)
    finally:
        svc.close()


def test_intake_verification_fails_with_foreign_or_missing_document(tmp_path):
    from sgi.goals import ExecutionProfile
    svc=Service(tmp_path/"verification_foreign")
    try:
        a=svc.add_company("Empresa A",description="estoque de peças")
        b=svc.add_company("Empresa B")
        key="operation_inventory"
        svc.record_intake_answer(a,key,"Contagem mensal por setor.","Consultora")
        doc=tmp_path/"inventario.md"
        doc.write_text("# Inventário\nContagem mensal por setor e registro de saldo.",encoding="utf-8")
        foreign=svc.import_file(b,doc,execution_profile=ExecutionProfile.SYMBOLIC)
        with pytest.raises(ValueError):
            svc.verify_intake_answer(a,key,foreign,"Consultora","Conferi toda a fonte documental autorizada.")
        with pytest.raises(ValueError):
            svc.verify_intake_answer(a,key,999999,"Consultora","Conferi a fonte documental autorizada.")
        with pytest.raises(ValueError):
            svc.verify_intake_answer(a,key,None,"Consultora","Conferi a fonte documental autorizada.")
        assert svc.intake_answers(a)[key]["state"]=="declaração"
    finally:
        svc.close()
