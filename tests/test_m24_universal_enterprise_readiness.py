"""TDD: triagem de entrada universal para clientes desconhecidos.

Os testes não pressupõem CNAE=norma aplicável ou certificação válida.
Mantêm versões ISO como metadados públicos (não conteúdo protegido).
"""
from __future__ import annotations

from datetime import date
import json

import pytest

from sgi.enterprise_readiness import (
    build_enterprise_readiness, official_standard_snapshot, explain_standard_selection,
)
from sgi.native_service import Service


@pytest.mark.parametrize("edition,valid_from", [
    ("ISO 9001:2026", "2026-09-16"),
    ("ISO 14001:2026", "2026-04-15"),
    ("ISO 45001:2018", "2018-03-12"),
    ("ISO/IEC 80079-34:2018", "2018-01-01"),
])
def test_standards_are_public_metadata_not_fake_licensed_requirements(edition, valid_from):
    entry=official_standard_snapshot(edition.split(":")[0], as_of=date(2026,12,6))
    assert entry["edition"] == edition
    assert entry["published_on"][:4] == valid_from[:4]
    assert entry["official_url"].startswith("https://www.iso.org/")
    assert entry["licensed_text_included"] is False
    assert entry["snapshot_verified_on"] == "2026-12-10"
    assert "status" in entry and entry["status"] == "published"


def test_reference_date_and_transition_do_not_invalidate_existing_certificate():
    old = official_standard_snapshot("ISO 9001", as_of=date(2026,1,1))
    assert old["edition"] == "ISO 9001:2015"
    current = official_standard_snapshot("ISO 9001", as_of=date(2026,12,6))
    assert current["edition"] == "ISO 9001:2026"
    transition = explain_standard_selection("ISO 9001:2015", as_of=date(2026,12,6))
    assert transition["state"] == "transition_requires_verification"
    assert transition["latest_edition"] == "ISO 9001:2026"
    assert "certificação" in transition["guidance"].lower()
    # Snapshot é datado; nunca simular consulta online depois dele.
    future=official_standard_snapshot("ISO 9001", as_of=date(2027,12,1))
    assert future["status"] == "requires_live_verification"
    assert future["edition"] == "ISO 9001:2026"


@pytest.mark.parametrize(
    ("standard", "edition", "as_of"),
    [
        ("ISO 19011", "ISO 19011:2018", date(2017, 5, 1)),
        ("ISO 9001", "ISO 9001:2015", date(2014, 5, 1)),
    ],
)
def test_historical_standard_selection_requires_archival_verification(standard, edition, as_of):
    snapshot = official_standard_snapshot(standard, as_of=as_of)
    assert snapshot["status"] == "requires_archival_verification"
    selection = explain_standard_selection(edition, as_of=as_of)
    assert selection["state"] == "requires_archival_verification"
    assert "arquivo histórico" in selection["guidance"].casefold()


def test_nr1_update_is_not_a_universal_legal_conclusion():
    result=official_standard_snapshot("NR-01", as_of=date(2026,12,6))
    assert result["edition"] == "NR-01"
    assert result["effective_change_on"] == "2026-05-26"
    assert "gov.br" in result["official_url"]
    assert result["normative_compliance_determined"] is False


@pytest.mark.parametrize("name,sector,cnae",[
    ("Consultório Novo Horizonte","serviços de saúde","8630-5/03"),
    ("Mar Azul Aquicultura","aquicultura","0321-3/01"),
    ("Aurora Comércio Digital","comércio eletrônico","4791-3/00"),
    ("Vila Nova Associação","serviços comunitários","9499-5/00"),
    ("Oficina Solar","energia solar","4321-5/00"),
    ("Norte Ponto Logística","armazenagem","5211-7/01"),
    ("Redes Ártico Tecnologia","software","6201-5/01"),
    ("Brisa do Vale Turismo","hospedagem","5510-8/01"),
    ("Café de Bairro","alimentação","5611-2/01"),
    ("Sítio Pomares","produção rural","0121-1/01"),
])
def test_ten_unknown_enterprises_are_not_assumed_compliant(name,sector,cnae):
    report=build_enterprise_readiness(
        {"name":name,"sector":sector,"cnae_principal":cnae,"headcount":None,
         "description":"","uf":"","cnpj":""}, docs=[], as_of=date(2026,12,6)
    )
    assert report["company"]["name"] == name
    assert report["company"]["sector"] == sector
    assert report["classification"] == "triage_not_compliance"
    assert set(report["areas"]) == {"qualidade","seguranca","dados","treinamento"}
    assert report["readiness"] == "needs_input"
    assert not report["determinations"]["nr_compliance"]
    assert not report["determinations"]["iso_certified"]
    assert all(area["questions"] for area in report["areas"].values())
    assert "ISO 9001:2026" in {v["edition"] for v in report["standard_references"].values()}


def test_coverage_adapts_to_evidence_and_never_claims_automatic_cnae_obligation():
    company={"name":"Polo Fresagem", "sector":"Fabricação de peças",
             "description":"Usinagem e tratamento de peças", "headcount":30,
             "cnae_principal":"2599-3/01","uf":"RJ"}
    docs=[
        {"id":1,"title":"POP de inspeção","filename":"pop.pdf","status":"ok",
         "confidentiality":"local","revision_index":2},
        {"id":2,"title":"Planilha de indicadores","filename":"indicadores.xlsx","status":"ok",
         "confidentiality":"local","revision_index":1},
    ]
    result=build_enterprise_readiness(company, docs, as_of=date(2026,12,6))
    assert result["document_inventory"]["count"] == 2
    assert result["document_inventory"]["file_types"] == [".pdf",".xlsx"]
    assert result["areas"]["dados"]["status"] == "can_start_reviewable_draft"
    assert result["areas"]["treinamento"]["status"] == "needs_input"
    assert any("exposi" in q["question"].lower() for q in result["areas"]["seguranca"]["questions"])
    assert all("obrigatória" not in q.get("answer","").lower() for q in result["areas"]["seguranca"]["questions"])
    assert "local" in result["document_inventory"]["confidentiality"]


def test_cross_tenant_readiness_rejects_wrong_scope(tmp_path):
    from sgi.enterprise_memory import require_scope
    svc=Service(tmp_path / "db")
    try:
        c1=svc.add_company("Empresa da Unidade Um", cnpj="")
        c2=svc.add_company("Outra Empresa Completamente Distinta",cnpj="")
        s2=svc.add_scope(c2, "estabelecimento", "Filial Secreta")
        with pytest.raises(ValueError):
            svc.enterprise_readiness(c1, scope_id=s2)
        report=svc.enterprise_readiness(c1)
        assert report["company"]["name"]=="Empresa da Unidade Um"
        assert "Filial Secreta" not in json.dumps(report, ensure_ascii=False)
    finally:
        svc.close()


def test_native_app_contains_business_readiness_entrypoint():
    from native_main import Window
    assert callable(getattr(Window,"show_enterprise_readiness",None))


def test_cooperative_request_must_block_missing_course_source_even_with_diagnostic_fallback(tmp_path):
    svc=Service(tmp_path/"coordinator")
    try:
        cid=svc.add_company("Consultoria de Eventos Sem Arquivos", sector="eventos")
        result=svc.start_cooperative_work(
            cid,
            "Crie um treinamento completo de quatro horas com apostila, slides, avaliação e gabarito",
            ai=False,
        )
        assert result["needs_input"] is True
        assert result["job_id"] is None
        assert any(q["key"]=="course_sources" for q in result["plan"]["indispensable_questions"])
        assert svc.jobs(cid) == []
    finally:
        svc.close()


def test_cooperative_request_must_block_fake_indicator_without_spreadsheet(tmp_path):
    svc=Service(tmp_path/"metrics")
    try:
        cid=svc.add_company("Centro de Distribuição Simulado",sector="logística")
        result=svc.start_cooperative_work(
            cid,
            "Analise a planilha de indicadores de entregas, calcule médias e gere plano 5W2H",
            ai=False,
        )
        assert result["needs_input"] is True
        assert result["job_id"] is None
        assert any(q["key"]=="spreadsheet_input" for q in result["plan"]["indispensable_questions"])
        assert svc.jobs(cid) == []
    finally:
        svc.close()


def test_cooperative_planner_rejects_foreign_establishment_scope(tmp_path):
    svc=Service(tmp_path/"scope")
    try:
        cid=svc.add_company("Empresa Matriz")
        foreign=svc.add_company("Empresa Concorrente")
        bad_scope=svc.add_scope(foreign,"estabelecimento","Operação de Outra Empresa")
        with pytest.raises(ValueError,match="fora desta empresa"):
            svc.plan_cooperative_work(cid,"Preparar auditoria de qualidade",scope_id=bad_scope)
        with pytest.raises(ValueError,match="fora desta empresa"):
            svc.start_cooperative_work(cid,"Preparar auditoria de qualidade",scope_id=bad_scope)
        assert svc.jobs(cid)==[]
    finally:
        svc.close()


def test_failed_ocr_is_not_considered_available_document_evidence():
    report=build_enterprise_readiness(
        {"name":"Oficina Modelo","sector":"serviços"},
        docs=[{"filename":"scan.pdf","status":"parcial: indexação ampliada","confidentiality":"local"}],
        as_of=date(2026,12,6),
    )
    assert report["document_inventory"]["count"] == 1
    assert report["document_inventory"]["usable_count"] == 0
    assert report["areas"]["dados"]["status"] == "needs_input"
    assert any("OCR" in q["question"] or "extração" in q["question"] for q in report["areas"]["dados"]["questions"])


def test_cooperative_large_library_retains_matching_reference_and_scope(tmp_path):
    from sgi.goals import ExecutionProfile

    svc = Service(tmp_path / "large-library")
    try:
        cid = svc.add_company("Controle de embalagens sintético")
        other = svc.add_company("Controle de embalagens semelhante")
        relevant = tmp_path / "Cromatografia.md"
        relevant.write_text("# Cromatografia\nInspecionar o equipamento de cromatografia por lote.", encoding="utf-8")
        wanted = svc.import_file(cid, relevant, execution_profile=ExecutionProfile.SYMBOLIC)
        foreign = svc.import_file(other, relevant, execution_profile=ExecutionProfile.SYMBOLIC)
        for index in range(30):
            doc = tmp_path / f"arquivo-{index}.md"
            doc.write_text(f"Registro administrativo interno número {index}.", encoding="utf-8")
            svc.import_file(cid, doc, execution_profile=ExecutionProfile.SYMBOLIC)

        started = svc.start_cooperative_work(
            cid, "Planeje auditoria de cromatografia.", execution_profile=ExecutionProfile.SYMBOLIC,
        )
        selected = started["plan"]["selected_document_ids"]
        assert len(selected) == 30
        assert selected[0] == wanted
        assert foreign not in selected
        assert started["plan"]["unselected_document_count"] == 1
        assert started["job_id"]
    finally:
        svc.close()


def test_company_authorized_iso_edition_is_read_from_its_own_criteria(tmp_path):
    from sgi.native_review import add_criterion
    svc=Service(tmp_path/"criteria")
    try:
        cid1=svc.add_company("Estúdio de Serviços A")
        cid2=svc.add_company("Fábrica Exemplar B")
        add_criterion(svc,cid1,"ISO 9001","2015","6.1",
            "Resumo licenciado e autorizado pelo consultor.",
            "Acervo autorizado", "Consultora Teste", ai_allowed=False)
        a=svc.enterprise_readiness(cid1,as_of=date(2026,12,6))
        b=svc.enterprise_readiness(cid2,as_of=date(2026,12,6))
        assert a["standard_selections"][0]["selected_edition"] == "ISO 9001:2015"
        assert a["standard_selections"][0]["state"] == "transition_requires_verification"
        assert b["standard_selections"] == []
        assert "Resumo licenciado" not in json.dumps(a,ensure_ascii=False)
        assert a["determinations"]["iso_certified"] is False
    finally:
        svc.close()


def test_one_request_covering_four_agents_does_not_drop_an_explicit_domain(tmp_path):
    from openpyxl import Workbook
    from sgi.goals import ExecutionProfile
    svc=Service(tmp_path/"integrated")
    try:
        cid=svc.add_company("Ventilação Genérica QA",sector="ventiladores e assistência técnica",
             description="Montagem e inspeção de ventiladores industriais")
        doc=tmp_path/"instrucao.md"
        doc.write_text(
            "# Montagem e Inspeção de Ventiladores Industriais\n"
            "Conferir proteções fixas das máquinas e rotina de bloqueio durante manutenção.\n"
            "Registrar medição de temperatura, vibração e inspeção de peças.\n"
            "Registrar pendências de manutenção, ações corretivas e novos treinamentos.\n",
            encoding="utf-8"
        )
        docid=svc.import_file(cid,doc,execution_profile=ExecutionProfile.SYMBOLIC)
        wb=Workbook();sheet=wb.active;sheet.append(["data","temperatura","falhas"])
        sheet.append(["2026-11-01",31,2]);sheet.append(["2026-11-02",30,0])
        excel=tmp_path/"indicadores.xlsx";wb.save(excel)
        xlsxid=svc.import_file(cid,excel,execution_profile=ExecutionProfile.SYMBOLIC)
        request=(
            "Prepare uma auditoria do procedimento e plano de ação 5W2H, "
            "avalie NRs da montagem, calcule indicadores da planilha de falhas, "
            "crie um formulário de inspeção e um treinamento com apostila, slides e avaliação."
        )
        plan=svc.plan_cooperative_work(cid,request,doc_ids=[docid,xlsxid],ai=False)
        needed={"auditoria","nrs","bi_auto","formulario","curso"}
        assert needed <= set(plan["deliverables"]),plan
        assert plan["multi_domain"] is True
        assert plan["indispensable_questions"] == []
    finally:
        svc.close()


def test_mixed_audit_and_numeric_indicator_requires_xlsx_instead_of_omitting_calculation(tmp_path):
    svc=Service(tmp_path/"audit_missing_data")
    try:
        cid=svc.add_company("Empresa Mista Sem Indicadores",sector="serviços")
        plan=svc.plan_cooperative_work(
            cid,
            "Faça uma auditoria de qualidade e calcule os indicadores das planilhas "
            "de atendimento, apontando causas e um plano 5W2H.",
            ai=False
        )
        assert any(q["key"]=="spreadsheet_input" for q in plan["indispensable_questions"])
        started=svc.start_cooperative_work(
            cid,
            "Faça uma auditoria de qualidade e calcule os indicadores das planilhas "
            "de atendimento, apontando causas e um plano 5W2H.",
            ai=False
        )
        assert started["job_id"] is None and started["needs_input"]
    finally:
        svc.close()


def test_imperative_audite_is_never_ignored_in_mixed_document_request():
    from types import SimpleNamespace
    from sgi.routine_coordinator import analyze_work_request
    company=SimpleNamespace(name="Empresa Genérica",description="Inspeção de peças")
    documents=[SimpleNamespace(id=1,title="POP",filename="processo.md")]
    plan=analyze_work_request(
        "Audite o procedimento de montagem, revise as NRs e prepare formulário de inspeção.",
        company, documents, ai_enabled=False,
    )
    assert "auditoria" in plan["deliverables"]
    assert "nrs" in plan["deliverables"]
    assert "formulario" in plan["deliverables"]


@pytest.mark.parametrize(("request_text", "expected"), [
    ("Prepare um plano de implantação de SGQ com base nos processos documentados.",
     {"implantacao_sgi"}),
    ("Gere plano de auditoria, uma matriz de riscos e um plano 5W2H.",
     {"auditoria", "riscos_fmea", "nc_5w2h"}),
    ("Mapeie o ensaio final de motores e prepare auditoria.",
     {"auditoria", "sipoc_bpmn"}),
    ("Avalie os registros de segurança de máquinas e gere uma lista de verificações.",
     {"nrs", "inspecao_sst"}),
    ("Planeje auditoria e treinamentos para as NRs do estabelecimento.",
     {"auditoria", "nrs", "curso"}),
])
def test_coordinator_preserves_contracted_deliverables(request_text, expected):
    from types import SimpleNamespace
    from sgi.routine_coordinator import analyze_work_request

    company = SimpleNamespace(description="Montagem e inspeção de equipamentos")
    docs = [SimpleNamespace(id=1, title="Procedimento", filename="processo.md")]
    assert expected <= set(analyze_work_request(request_text, company, docs)["deliverables"])


def test_diagnostic_candidate_is_not_converted_to_nonconformity():
    from types import SimpleNamespace
    from sgi.deterministic_work import _derive_nc_5w2h

    payload, _ = _derive_nc_5w2h(
        {'tables': []}, [{'id': 1, 'text': 'Procedimento identificado'}],
        SimpleNamespace(name='Laboratório sintético'),
        job_ctx={'upstream_data': {'diagnostico': {'checks': [
            {'area': 'Controle documental', 'state': 'trechos candidatos para verificar', 'source_ids': [1]},
            {'area': 'Monitoramento', 'state': 'evidência não localizada na amostra', 'source_ids': []},
        ]}}},
    )
    assert len(payload['findings']) == 1
    finding = payload['findings'][0]
    assert finding['kind'] == 'observação'
    assert 'Monitoramento' in finding['title']
    assert finding['source_ids'] == []


def test_generic_course_request_uses_authorized_pop_topic_instead_of_refusing(tmp_path):
    """Pedido genérico 'baseado no POP' é legítimo quando POP contém etapas úteis."""
    import time
    from sgi.goals import ExecutionProfile
    svc=Service(tmp_path / "generic_course")
    try:
        cid=svc.add_company("Hotel Sintético de QA",sector="hotelaria",
                            description="Reservas, recepção, quartos, limpeza")
        pop=tmp_path / "recepcao_hotel.md"
        pop.write_text(
            "# Recepção e Check-in\n"
            "Conferir reserva, confirmar os dados cadastrais e registrar horário de chegada.\n"
            "Verificar disponibilidade do quarto, documentar demandas e manter privacidade dos dados.\n"
            "Informar canais de atendimento, segurança e horários aos hóspedes.\n"
            "Tratar reclamações com registro e responsável, registrar a solução e acompanhar eficácia.\n"
            "Etapa prática: simular check-in, preencher o checklist e corrigir erros de cadastro.\n",
            encoding="utf-8"
        )
        did=svc.import_file(cid,pop,execution_profile=ExecutionProfile.SYMBOLIC)
        jid=svc.create_job(
            cid,"treinamento",
            "Produza um treinamento de meia hora com apostila, slides, exercícios, "
            "avaliação e gabarito baseados no POP autorizado.",
            [did],execution_profile=ExecutionProfile.SYMBOLIC,
        )
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            job=next(j for j in svc.jobs(cid) if j["id"]==jid)
            if job["status"] in ("aguardando revisão","pausado","cancelado"):
                break
            time.sleep(.10)
        assert job["status"]=="aguardando revisão"
        assert job["goal_met"] is True,job["results"]
        from zipfile import ZipFile
        from io import BytesIO
        archive=tmp_path / "curso.zip"
        svc.export(cid,jid,archive)
        with ZipFile(archive) as z:
            names=z.namelist()
            assert any(n.endswith("apostila.pdf") for n in names)
            assert any(n.endswith("slides.pptx") for n in names)
    finally:
        svc.close()


def test_explicit_unrelated_training_topic_is_not_invented_from_a_pop(tmp_path):
    """Generic course can use a POP, but a specific unrelated topic must fail closed."""
    import time
    from sgi.goals import ExecutionProfile
    svc=Service(tmp_path / "unrelated_course")
    try:
        cid=svc.add_company("Hotel de Teste Escopo",sector="hotelaria")
        pop=tmp_path / "recepcao.md"
        pop.write_text(
            "# Recepção de hóspedes\n"
            "Registrar chegada, confirmar reserva e identificar necessidades de atendimento.\n"
            "Conferir os horários de limpeza, preparar o quarto, oferecer serviços e resolver reclamações.\n",
            encoding="utf-8"
        )
        did=svc.import_file(cid,pop,execution_profile=ExecutionProfile.SYMBOLIC)
        jid=svc.create_job(cid,"treinamento",
            "Produza um treinamento sobre radioterapia nuclear, dosimetria e proteção radiológica "
            "para técnicos com apostila, slides e avaliação.",
            [did],execution_profile=ExecutionProfile.SYMBOLIC)
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            job=next(j for j in svc.jobs(cid) if j["id"]==jid)
            if job["status"] in ("aguardando revisão","cancelado","pausado"):
                break
            time.sleep(.1)
        assert job["status"]=="aguardando revisão"
        assert job["goal_met"] is False
        assert any(r.get("review_state")=="pendente de insumo" for r in job["results"])
    finally:
        svc.close()
