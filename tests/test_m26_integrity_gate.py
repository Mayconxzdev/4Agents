"""Regressão de integridade: o pré-aceite não confia apenas no goal_met."""
from __future__ import annotations

from sgi.delivery_acceptance import review_delivery


def _job(*, steps=None, results=None):
    return {
        "id": 31,
        "status": "aguardando revisão",
        "goal_met": True,
        "steps": steps if steps is not None else ["auditoria", "indicadores"],
        "results": results if results is not None else [
            {"tool": "auditoria", "review_state": "aguardando revisão"},
            {"tool": "indicadores", "review_state": "aguardando revisão"},
        ],
        "missing_questions": [],
    }


def _review(job):
    return review_delivery(company={"id": 7, "name": "Empresa Sintética"},
                           job=job, source_documents=[], expected_document_ids=[])


def _block_codes(result):
    return {item["code"] for item in result["checks"]
            if item["status"] == "blocked"}


def test_all_planned_steps_present_keeps_professional_review_required():
    result = _review(_job())
    assert result["state"] == "professional_review_required"
    assert not result["commercially_approved"]
    assert "step_missing" not in _block_codes(result)
    assert "step_state_unknown" not in _block_codes(result)


def test_goal_met_cannot_hide_missing_planned_step():
    result = _review(_job(results=[
        {"tool": "auditoria", "review_state": "aguardando revisão"},
    ]))
    assert result["state"] == "blocked_incomplete"
    assert "step_missing" in _block_codes(result)


def test_duplicate_planned_step_requires_two_individual_results():
    result = _review(_job(
        steps=["auditoria", "auditoria"],
        results=[{"tool": "auditoria", "review_state": "aguardando revisão"}],
    ))
    assert "step_missing" in _block_codes(result)


def test_unknown_nonempty_step_state_is_fail_closed():
    for state in ("desconhecido", "pendente_sem_classificacao"):
        result = _review(_job(results=[
            {"tool": "auditoria", "review_state": state},
            {"tool": "indicadores", "review_state": "aguardando revisão"},
        ]))
        assert result["state"] == "blocked_incomplete"
        assert "step_state_unknown" in _block_codes(result)


def test_legacy_unclassified_step_requires_human_review_not_false_block():
    for state in (None, ""):
        result = _review(_job(results=[
            {"tool": "auditoria", "review_state": state},
            {"tool": "indicadores", "review_state": "aguardando revisão"},
        ]))
        assert result["state"] == "professional_review_required"
        assert "step_state_unknown" not in _block_codes(result)
        assert any(c["code"] == "step_state_unclassified" for c in result["checks"])


def test_step_blocked_remains_blocked_after_new_integrity_checks():
    result = _review(_job(results=[
        {"tool": "auditoria", "review_state": "pendente de insumo"},
        {"tool": "indicadores", "review_state": "aguardando revisão"},
    ]))
    assert "step_blocked" in _block_codes(result)


def test_integrity_report_does_not_repeat_content_of_missing_step():
    result = _review(_job(steps=["auditoria", "indicadores", "referencia sigilosa x"],
                          results=[{"tool": "auditoria", "review_state": "aguardando revisão"},
                                   {"tool": "indicadores", "review_state": "aguardando revisão"}]))
    serialized = str(result)
    assert "referencia sigilosa x" not in serialized
