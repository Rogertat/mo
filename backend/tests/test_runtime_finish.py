"""Phase 6 runtime verification finish spine tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.audit.aggregation.runtime_finish import (
    _scenario_rows_as_dicts,
    apply_terminal_audit_fields,
    build_audit_data_from_row,
    map_engine_validation_to_contract,
    merge_page_collection_into_audit_data,
    resolve_terminal_overall_status,
)


def test_map_engine_validation_passed_to_no_issues():
    mapped = map_engine_validation_to_contract(
        {"status": "passed", "exact_validation_run": True}
    )
    assert mapped["validation_status"] == "no_issues"
    assert mapped["exact_validation_pass"] is True


def test_map_engine_validation_failed_pages_to_issues_found():
    mapped = map_engine_validation_to_contract(
        {"status": "failed", "exact_validation_run": True}
    )
    assert mapped["validation_status"] == "issues_found"
    assert mapped["exact_validation_pass"] is False


def test_map_engine_lock_denied_stays_not_run():
    mapped = map_engine_validation_to_contract(
        {
            "status": "failed",
            "exact_validation_run": False,
            "reason": "validation_lock_denied",
        }
    )
    assert mapped["validation_status"] == "not_run"
    assert mapped["exact_validation_run"] is False


def test_merge_page_collection_into_audit_data_is_idempotent():
    data = merge_page_collection_into_audit_data(
        {},
        url="https://example.com/",
        scenarios=[{"interaction_filter_key": "cta_click", "status": "PASS"}],
        inventory=[{"discovery_id": "a"}],
    )
    data = merge_page_collection_into_audit_data(
        data,
        url="https://example.com/",
        scenarios=[{"interaction_filter_key": "cta_click", "status": "PASS"}],
        inventory=[{"discovery_id": "a"}],
    )
    assert len(data["technical_details"]["page_collections"]) == 1
    assert data["technical_details"]["successful_urls"] == ["https://example.com/"]
    assert len(data["scenario_results"]) == 1


def test_build_audit_data_from_row_reads_page_collections():
    audit = MagicMock()
    audit.id = None
    audit.audit_session_id = "legacy-sess"
    audit.technical_details = {
        "requested_urls": ["https://example.com/"],
        "page_collections": {
            "https://example.com/": {
                "scenarios": [{"interaction_filter_key": "page_load", "status": "PASS"}],
                "inventory": [{"discovery_id": "x"}],
            }
        },
        "journeys": [{"name": "smoke", "state": "completed"}],
    }
    audit.evidence_summary = {}
    audit.scenario_results = None
    # No page-collection rows → legacy technical_details.page_collections fallback.
    with patch("database.get_db_session", side_effect=RuntimeError("no db")):
        data = build_audit_data_from_row(audit)
    assert len(data["scenario_results"]) == 1
    assert len(data["discovered_interactions"]) == 1
    assert data["journey_results"][0]["state"] == "completed"


def test_resolve_terminal_overall_status_failed_gate_is_fail():
    assert resolve_terminal_overall_status(completeness_status="failed", health_score=95) == "FAIL"
    assert resolve_terminal_overall_status(completeness_status="complete", health_score=95) == "COMPLETED"
    assert resolve_terminal_overall_status(completeness_status="partial", health_score=50) == "WARN"


def test_apply_terminal_audit_fields_leaves_cancelled_alone():
    audit = MagicMock()
    audit.overall_status = "CANCELLED"
    audit.health_score = 12
    audit.recommendations = ["Audit in progress..."]
    result = apply_terminal_audit_fields(
        audit,
        scenarios=[{"status": "PASS", "interaction_filter_key": "button_click"}],
        completeness_status="complete",
    )
    assert result["skipped"] is True
    assert audit.overall_status == "CANCELLED"
    assert audit.health_score == 12


def test_apply_terminal_audit_fields_exits_running():
    audit = MagicMock()
    audit.overall_status = "RUNNING"
    audit.health_score = 0
    audit.technical_details = {}
    audit.evidence_summary = {}
    audit.recommendations = ["Audit in progress..."]
    with patch(
        "core.audit.aggregation.runtime_finish.calculate_weighted_health_score",
        return_value={"health_score": 88, "category_scores": {}},
    ):
        result = apply_terminal_audit_fields(
            audit,
            scenarios=[
                {
                    "status": "PASS",
                    "interaction_filter_key": "button_click",
                    "scenario_id": "cta",
                    "title": "CTA",
                }
            ],
            completeness_status="complete",
        )
    assert result["skipped"] is False
    assert audit.overall_status == "COMPLETED"
    assert audit.health_score == 88
    assert audit.recommendations != ["Audit in progress..."]


def test_scenario_rows_as_dicts_normalizes_orm_like_rows():
    orm_row = MagicMock()
    orm_row.scenario_id = "s1"
    orm_row.scenario_title = "CTA click"
    orm_row.status = "PASS"
    orm_row.source_url = "https://example.com/"
    orm_row.interaction_filter_key = "button_click"
    orm_row.details = None
    orm_row.evidence = None
    orm_row.recommendation = None
    orm_row.element_metadata = None
    rows = _scenario_rows_as_dicts([orm_row, {"scenario_id": "s2", "status": "FAIL"}])
    assert rows[0]["interaction_filter_key"] == "button_click"
    assert rows[0]["page_url"] == "https://example.com/"
    assert rows[1]["scenario_id"] == "s2"


@pytest.mark.asyncio
async def test_finish_runtime_verification_stamps_validation_and_gate(monkeypatch):
    from core.audit.aggregation import runtime_finish as mod

    audit = MagicMock()
    audit.id = 9
    audit.project_id = 3
    audit.audit_session_id = "sess-9"
    audit.overall_status = "RUNNING"
    audit.health_score = 0
    audit.recommendations = ["Audit in progress..."]
    audit.technical_details = {
        "requested_urls": ["https://example.com/"],
        "successful_urls": ["https://example.com/"],
        "page_collections": {
            "https://example.com/": {
                "scenarios": [
                    {
                        "page_url": "https://example.com/",
                        "interaction_filter_key": "button_click",
                        "status": "PASS",
                        "title": "CTA",
                        "scenario_id": "cta_1",
                    }
                ],
                "inventory": [
                    {"discovery_id": "a", "interaction_filter_key": "button_click"}
                ],
            }
        },
        "journeys": [],
    }
    audit.evidence_summary = {}
    audit.scenario_results = None

    session = MagicMock()
    session.get.return_value = audit
    session.exec.return_value = MagicMock(all=MagicMock(return_value=[]))
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = None

    async def fake_ev(**kwargs):
        return {"status": "passed", "exact_validation_run": True, "result": {"failed_pages": 0}}

    monkeypatch.setattr(mod, "get_db_session", lambda: session_cm, raising=False)
    with patch("database.get_db_session", return_value=session_cm), patch(
        "core.audit.aggregation.exact_validation_adapter.run_exact_validation_from_runtime",
        new=fake_ev,
    ), patch.object(mod, "_emit_audit_completed_once") as emit, patch(
        "core.audit.aggregation.runtime_finish.calculate_weighted_health_score",
        return_value={"health_score": 92, "category_scores": {}},
    ):
        # Import get_db_session inside function — patch at use site
        with patch("sqlmodel.select"):
            result = await mod.finish_runtime_verification(
                audit_id=9,
                audit_session_id="sess-9",
                scan_type="deep_scan",
                project_id=3,
                run_ev=True,
                emit_websocket=True,
                frontier_empty=True,
            )

    assert result["ok"] is True
    assert result["validation_status"] == "no_issues"
    assert result["exact_validation_run"] is True
    assert result["completeness_status"] in {"complete", "partial"}
    assert result["overall_status"] == "COMPLETED"
    assert audit.overall_status == "COMPLETED"
    assert audit.health_score == 92
    assert audit.evidence_summary["validation_status"] == "no_issues"
    assert "coverage_summary" in audit.evidence_summary
    # Regression: never assign plain dicts onto the ORM relationship attribute.
    assert audit.scenario_results is None
    emit.assert_called_once()
    assert session.add.called
