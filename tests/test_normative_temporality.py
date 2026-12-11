from datetime import date
from pathlib import Path

import httpx

from sgi.enterprise_readiness import explain_standard_selection, official_standard_snapshot
from sgi.nr_rule_packs import evaluate_establishment_nrs
from sgi.official_nr import detail


def test_nr10_separates_official_links_by_edition_date(tmp_path: Path):
    url = "https://www.gov.br/trabalho-e-emprego/norma-regulamentadora-no-10-nr-10"
    html = """<html><body>
    <p><a href="/atual.pdf">NR-10 - Segurança em instalações</a>
    (Última modificação: Portaria SEPRT nº 915, de 30 de julho de 2019 - Vigente até 31/05/2027)</p>
    <p><a href="/nova.pdf">NR 10 - Segurança em instalações</a>
    (Portaria MTE nº 737, de 29 de maio de 2026 - Vigência em 01/06/2027)</p>
    </body></html>"""
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, text=html, headers={"Content-Type": "text/html; charset=utf-8"},
    ))
    item = {"code": "NR-10", "title": "Segurança em instalações", "url": url}
    result = detail(
        item, client_factory=lambda **kw: httpx.Client(transport=transport, **kw),
        cache_dir=tmp_path, use_cache=False, as_of=date(2026, 12, 10),
    )
    current, future = result["candidate_text_links"]
    assert current["vigencia_status"] == "vigente"
    assert current["effective_until"] == "2027-05-31"
    assert future["vigencia_status"] == "vigencia_futura"
    assert future["effective_from"] == "2027-06-01"
    assert "915" in result["official_version"] and "737" not in result["official_version"]


def test_nr10_offline_keeps_revision_future_without_hiding_current_nr():
    def nr10(as_of):
        result = evaluate_establishment_nrs(
            {"name": "QA"}, facts={"NR-10": "sim"}, as_of=as_of,
        )
        return next(row for row in result["rows"] if row["code"] == "NR-10")

    current = nr10(date(2027, 5, 31))
    assert current["vigencia_status"] == "vigente"
    assert current["epistemic_state"] == "condição confirmada"
    assert current["future_revision"]["effective_from"] == "2027-06-01"
    assert "915" in current["official_version"] and "737" not in current["official_version"]
    on_boundary = nr10(date(2027, 6, 1))
    assert "737" in on_boundary["official_version"]
    assert not on_boundary.get("future_revision")
    assert "instalações elétricas existentes" in " ".join(on_boundary["reasons"])


def test_iso_catalog_differentiates_history_audit_guidance_and_transition():
    today = date(2026, 12, 10)
    audit = official_standard_snapshot("ISO 19011", as_of=today)
    assert audit["edition"] == "ISO 19011:2026"
    assert audit["role"] == "audit_guidance"
    assert official_standard_snapshot("ISO 19011", as_of=date(2026, 5, 26))["edition"] == "ISO 19011:2018"
    for edition, deadline in (("ISO 9001:2015", "2029-09-30"), ("ISO 14001:2015", "2029-04-30")):
        selection = explain_standard_selection(edition, as_of=today)
        assert selection["state"] == "transition_requires_verification"
        assert selection["transition"]["ends_on"] == deadline
    assert explain_standard_selection("ISO 9001:2026", as_of=date(2026, 9, 15))["state"] == "not_yet_published"
    assert "amendment" not in official_standard_snapshot("ISO 45001", as_of=date(2023, 1, 1))


def test_nr_screening_lists_revoked_rules_even_without_obsolete_references():
    result = evaluate_establishment_nrs({"name": "QA"})
    by_code = {row["code"]: row for row in result["rows"]}
    assert set(by_code) == {f"NR-{i:02}" for i in range(1, 39)}
    for code in ("NR-02", "NR-27"):
        assert by_code[code]["epistemic_state"] == "revogada"
        assert by_code[code]["candidate"] is False
        assert by_code[code]["official_version"]
    assert result["revoked_alerts"] == []


def test_cnae_and_headcount_do_not_confirm_clt_or_rural_activity():
    result = evaluate_establishment_nrs({
        "name": "QA", "cnae_principal": {"codigo": "0111301", "descricao": "Cultivo de arroz"},
        "headcount": 35,
    })
    by_code = {row["code"]: row for row in result["rows"]}
    assert by_code["NR-01"]["epistemic_state"] == "informação insuficiente"
    assert by_code["NR-31"]["epistemic_state"] == "norma candidata"


def test_healthcare_sharps_plural_is_a_traceable_nr32_candidate():
    result = evaluate_establishment_nrs(
        {"name": "QA", "sector": "saúde"},
        [{
            "id": 91,
            "title": "Procedimento fictício da sala de coleta",
            "text": "Coletores de perfurocortantes devem ficar montados na bancada de coleta.",
        }],
        facts={},
        scope_info={"id": 7, "name": "Sala de coleta"},
    )
    row = next(item for item in result["rows"] if item["code"] == "NR-32")
    assert row["candidate"] is True
    assert "perfurocortantes" in row["signals_matched"]["equipment"]
    assert row["candidate_source_ids"] == [91]
    assert row["found_documents"]
