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


def test_build_audit_data_from_row_uses_caller_session_not_nested():
    """Finish must not open a nested DB session while one is already held.

    Nested checkout was failing with OperationalError on MySQL wait_timeout=60
    hosts; the error was swallowed and finish proceeded with zero scenarios.
    """
    from sqlalchemy.exc import OperationalError

    page_row = MagicMock()
    page_row.source_url = "https://example.com/"
    page_row.scenarios_json = [
        {
            "scenario_id": "cta_1",
            "scenario_title": "CTA",
            "status": "PASS",
            "interaction_filter_key": "button_click",
            "source_url": "https://example.com/",
        }
    ]
    page_row.inventory_json = [
        {"discovery_id": "a", "interaction_filter_key": "button_click"}
    ]
    page_row.status = "completed"
    page_row.scenario_count = 1
    page_row.passed_count = 1
    page_row.failed_count = 0

    caller_session = MagicMock()
    audit = MagicMock()
    audit.id = 914
    audit.audit_session_id = "audit_nested_guard"
    audit.project_id = 1
    audit.overall_status = "RUNNING"
    audit.health_score = 0
    audit.scenario_results = None
    # Phase 12 storage: no legacy blob — collections live only in the table.
    audit.technical_details = {
        "requested_urls": ["https://example.com/"],
        "page_collections_storage": "audit_page_collections",
    }
    audit.evidence_summary = {}

    def _boom_nested():
        raise OperationalError("SELECT 1", {}, Exception("MySQL server has gone away"))

    with patch(
        "core.audit.page_collections.list_page_collections",
        return_value=[page_row],
    ) as list_rows, patch(
        "database.get_db_session",
        side_effect=_boom_nested,
    ):
        data = build_audit_data_from_row(audit, session=caller_session)

    list_rows.assert_called_once()
    assert list_rows.call_args.args[0] is caller_session
    assert len(data["scenario_results"]) == 1
    assert data["scenario_results"][0]["interaction_filter_key"] == "button_click"
    assert len(data["discovered_interactions"]) == 1


@pytest.mark.asyncio
async def test_finish_runtime_verification_persists_page_collection_scenarios():
    """Behavioral: page-scan finish must copy audit_page_collections → scenario rows.

    Reproduces audit 914: collections had 138 scenarios but finish left
    analytics_presence_scenarios empty. Root causes were (1) nested DB session
    during finish and (2) MySQL OperationalError 1038 when SELECT … ORDER BY
    included large scenarios_json blobs — both swallowed, yielding health_score 0.
    """
    from sqlalchemy.exc import OperationalError

    from core.audit.aggregation import runtime_finish as mod

    page_row = MagicMock()
    page_row.source_url = "https://citibank.com.sg/"
    page_row.scenarios_json = [
        {
            "scenario_id": "cdp_aep_websdk_page_load",
            "scenario_title": "Page Load",
            "status": "PASS",
            "interaction_filter_key": "page_load",
            "source_url": "https://citibank.com.sg/",
            "details": "Page load beacon observed",
        },
        {
            "scenario_id": "cdp_aep_websdk_button_click_1",
            "scenario_title": "Button click",
            "status": "FAIL",
            "interaction_filter_key": "button_click",
            "source_url": "https://citibank.com.sg/",
            "details": "No click beacon",
        },
    ]
    page_row.inventory_json = [
        {"discovery_id": "inv-1", "interaction_filter_key": "button_click"}
    ]
    page_row.status = "completed"
    page_row.scenario_count = 2
    page_row.passed_count = 1
    page_row.failed_count = 1

    audit = MagicMock()
    audit.id = 914
    audit.project_id = 724
    audit.audit_session_id = "audit_bc50a89a-nested"
    audit.overall_status = "RUNNING"
    audit.health_score = 0
    audit.recommendations = ["Audit in progress..."]
    audit.technical_details = {
        "requested_urls": ["https://citibank.com.sg/"],
        "successful_urls": ["https://citibank.com.sg/"],
        "page_collections_storage": "audit_page_collections",
    }
    audit.evidence_summary = {}
    audit.scenario_results = None

    open_sessions = {"count": 0}
    persisted: list = []

    class _Session:
        def get(self, *_a, **_k):
            return audit

        def exec(self, *_a, **_k):
            return MagicMock(all=MagicMock(return_value=[]), first=MagicMock(return_value=audit))

        def add(self, obj):
            persisted.append(obj)

        def delete(self, _obj):
            return None

        def commit(self):
            return None

    class _CM:
        def __enter__(self):
            open_sessions["count"] += 1
            if open_sessions["count"] > 1:
                raise OperationalError(
                    "SELECT 1",
                    {},
                    Exception("MySQL server has gone away"),
                )
            return _Session()

        def __exit__(self, *_a):
            open_sessions["count"] = max(0, open_sessions["count"] - 1)
            return False

    async def fake_ev(**_kwargs):
        # Prove no DB session is held across ExactValidation await.
        assert open_sessions["count"] == 0
        return {
            "status": "passed",
            "exact_validation_run": True,
            "result": {"failed_pages": 0},
        }

    with patch("database.get_db_session", side_effect=lambda: _CM()), patch(
        "core.audit.page_collections.list_page_collections",
        return_value=[page_row],
    ), patch(
        "core.audit.aggregation.exact_validation_adapter.run_exact_validation_from_runtime",
        new=fake_ev,
    ), patch.object(mod, "_emit_audit_completed_once"), patch(
        "core.audit.aggregation.runtime_finish.calculate_weighted_health_score",
        return_value={"health_score": 55, "category_scores": {}},
    ), patch("sqlalchemy.orm.attributes.flag_modified"):
        result = await mod.finish_runtime_verification(
            audit_id=914,
            audit_session_id="audit_bc50a89a-nested",
            scan_type="page_scan",
            project_id=724,
            run_ev=True,
            emit_websocket=True,
            frontier_empty=True,
        )

    assert result["ok"] is True
    assert result["health_score"] == 55
    assert audit.overall_status != "RUNNING"
    # Scenario ORM rows must be written (not left empty like the production bug).
    scenario_adds = [
        row
        for row in persisted
        if getattr(row, "scenario_id", None)
        in {"cdp_aep_websdk_page_load", "cdp_aep_websdk_button_click_1"}
    ]
    assert len(scenario_adds) == 2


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


def test_persist_terminal_audit_failure_marks_failed():
    from core.audit.aggregation import runtime_finish as mod

    audit = MagicMock()
    audit.id = 42
    audit.overall_status = "RUNNING"
    audit.audit_session_id = "audit_sess"
    audit.project_id = 3
    audit.technical_details = {"audit_type": "launch"}
    audit.recommendations = ["Audit in progress..."]
    audit.evidence_summary = {}
    audit.total_scenarios = 0
    audit.passed_scenarios = 0
    audit.failed_scenarios = 0
    audit.warning_scenarios = 0
    audit.health_score = 0

    session = MagicMock()
    session.get.return_value = audit
    events = []

    with patch.object(mod, "get_db_session") as mock_db:
        mock_db.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_enqueue_contract.log_audit_trace",
            side_effect=lambda e, t, **k: events.append(e),
        ):
            with patch.object(mod, "maybe_writeback_schedule_on_terminal", return_value=False):
                ok = mod.persist_terminal_audit_failure(
                    audit_id=42,
                    audit_session_id="audit_sess",
                    reason="page_scan_durable_enqueue_failed",
                    phase="scheduled_durable_enqueue",
                    scan_type="page_scan",
                    audit_type="gtm",
                    schedule_id=9,
                    scheduled=True,
                )

    assert ok is True
    assert audit.overall_status == "FAILED"
    assert audit.technical_details["background_failure"]["reason"] == (
        "page_scan_durable_enqueue_failed"
    )
    assert audit.technical_details["scheduled"] is True
    assert audit.technical_details["scan_type"] == "page_scan"
    assert audit.technical_details["audit_type"] == "gtm"
    session.commit.assert_called_once()
    assert "terminal_failure_persisted" in events


def test_persist_terminal_audit_failure_skips_already_terminal():
    from core.audit.aggregation import runtime_finish as mod

    audit = MagicMock()
    audit.id = 5
    audit.overall_status = "WARN"
    audit.audit_session_id = "sess-warn"
    audit.technical_details = {"schedule_id": 2}

    session = MagicMock()
    session.get.return_value = audit

    with patch.object(mod, "get_db_session") as mock_db:
        mock_db.return_value.__enter__.return_value = session
        with patch.object(mod, "maybe_writeback_schedule_on_terminal", return_value=True) as wb:
            ok = mod.persist_terminal_audit_failure(
                audit_id=5,
                audit_session_id="sess-warn",
                reason="should_not_overwrite",
                phase="aggregate_scan",
            )

    assert ok is True
    assert audit.overall_status == "WARN"
    session.commit.assert_not_called()
    wb.assert_called_once()


def test_log_partial_failure_summary_emits_when_failed_pages():
    from core.audit.aggregation import runtime_finish as mod

    events = []
    with patch(
        "core.jobs.audit_enqueue_contract.log_audit_trace",
        side_effect=lambda e, t, **k: events.append((e, t)),
    ):
        mod.log_partial_failure_summary(
            audit_id=11,
            audit_session_id="sess-partial",
            failed_page_count=2,
            schedule_id=4,
            continued=True,
        )
        mod.log_partial_failure_summary(
            audit_id=11,
            audit_session_id="sess-partial",
            failed_page_count=0,
        )

    assert len(events) == 1
    assert events[0][0] == "partial_failure_summary"
    assert events[0][1]["failed_page_count"] == 2
    assert events[0][1]["continued"] is True
    assert events[0][1]["result_id"] == 11


def test_maybe_writeback_schedule_hook_delegates_to_phase05():
    from core.audit.aggregation import runtime_finish as mod

    audit = MagicMock()
    audit.technical_details = {"schedule_id": 99}
    audit.overall_status = "COMPLETED"
    audit.audit_session_id = "sess-wb"
    audit.id = 7

    with patch(
        "core.audit.schedule_lifecycle.writeback_schedule_on_terminal",
        return_value=True,
    ) as wb:
        assert mod.maybe_writeback_schedule_on_terminal(audit=audit) is True
    wb.assert_called_once()
    assert wb.call_args.kwargs["schedule_id"] == 99


def test_fail_closed_aggregate_terminal_persists_when_finish_missing():
    from core.jobs import audit_tasks

    with patch(
        "core.audit.aggregation.runtime_finish.persist_terminal_audit_failure",
        return_value=True,
    ) as persist:
        out = audit_tasks._fail_closed_aggregate_terminal(
            audit_session_id="sess-agg",
            audit_id=3,
            finish_scan_type="page_scan",
            verification={"ok": False, "reason": "audit_not_found"},
            schedule_id=8,
        )

    assert out["terminal_failure_persisted"] is True
    assert out["overall_status"] == "FAILED"
    persist.assert_called_once()
    assert persist.call_args.kwargs["phase"] == "aggregate_scan"


def test_fail_closed_aggregate_terminal_noop_when_ok():
    from core.jobs import audit_tasks

    verification = {"ok": True, "overall_status": "COMPLETED"}
    out = audit_tasks._fail_closed_aggregate_terminal(
        audit_session_id="sess-ok",
        audit_id=1,
        finish_scan_type="deep_scan",
        verification=verification,
    )
    assert out is verification


def test_persist_best_effort_terminal_result_from_scenarios():
    from core.audit.aggregation import runtime_finish as mod

    audit = MagicMock()
    audit.id = 7
    audit.overall_status = "RUNNING"
    audit.audit_session_id = "sess-7"
    audit.project_id = 1
    audit.technical_details = {"scan_type": "page_scan"}
    audit.evidence_summary = {}
    audit.scenario_results = []
    audit.recommendations = []
    audit.total_scenarios = 0
    audit.passed_scenarios = 0
    audit.failed_scenarios = 0
    audit.warning_scenarios = 0
    audit.health_score = 0

    session = MagicMock()
    session.get.return_value = audit

    with patch.object(mod, "get_db_session") as mock_db:
        mock_db.return_value.__enter__.return_value = session
        with patch.object(
            mod,
            "build_audit_data_from_row",
            return_value={
                "scenario_results": [
                    {"scenario_id": "s1", "status": "PASS", "title": "Click"}
                ]
            },
        ):
            with patch.object(mod, "persist_finish_scenario_rows", return_value=1):
                with patch.object(
                    mod,
                    "apply_terminal_audit_fields",
                    return_value={
                        "overall_status": "COMPLETED",
                        "health_score": 80,
                        "total_scenarios": 1,
                        "skipped": False,
                    },
                ) as apply_term:
                    with patch.object(mod, "after_terminal_persist") as after:
                        out = mod.persist_best_effort_terminal_result(
                            audit_id=7,
                            audit_session_id="sess-7",
                            scan_type="page_scan",
                            failure_reason="exact_validation_boom",
                        )

    assert out["ok"] is True
    assert out["fallback"] is True
    assert out["completeness_status"] == "partial"
    apply_term.assert_called_once()
    assert "verification_spine_fallback" in audit.technical_details
    session.commit.assert_called_once()
    after.assert_called_once()
