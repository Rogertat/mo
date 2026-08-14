"""In-process durable orchestrator tests (no Celery required)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.orchestrator import (
    cancel_durable_scan,
    mark_durable_scan_finished,
    prepare_durable_deep_scan,
)
from core.audit.deep_scan.page_ledger import clear_page_ledger
from core.audit.deep_scan.service import DeepScanService
from core.audit.deep_scan.state_machine import CANCELLED, COMPLETED, PARTIAL, clear_state_machine
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def test_prepare_durable_noop_when_flag_off(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_state_machine("dur1")
    meta = prepare_durable_deep_scan(audit_session_id="dur1", urls=["https://a.com/"])
    assert meta == {"durable_orchestration": False}


def test_prepare_and_finish_durable_path(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    clear_state_machine("dur2")
    clear_page_ledger("dur2")
    meta = prepare_durable_deep_scan(
        audit_session_id="dur2",
        urls=["https://example.com/", "https://example.com/about"],
    )
    assert meta["durable_orchestration"] is True
    assert meta["page_ledger"]["page_count"] == 2
    assert meta["state"] == "SCANNING_PAGES"

    finished = mark_durable_scan_finished(
        audit_session_id="dur2", success=True, reason="test"
    )
    assert finished["state"] == COMPLETED


def test_mark_durable_scan_finished_partial(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    clear_state_machine("dur-partial")
    clear_page_ledger("dur-partial")
    prepare_durable_deep_scan(
        audit_session_id="dur-partial",
        urls=["https://example.com/", "https://example.com/about"],
    )
    finished = mark_durable_scan_finished(
        audit_session_id="dur-partial",
        partial=True,
        reason="aggregate_partial",
    )
    assert finished["state"] == PARTIAL

    clear_state_machine("dur-partial-outcome")
    clear_page_ledger("dur-partial-outcome")
    prepare_durable_deep_scan(
        audit_session_id="dur-partial-outcome",
        urls=["https://example.com/"],
    )
    finished2 = mark_durable_scan_finished(
        audit_session_id="dur-partial-outcome",
        outcome="PARTIAL",
        reason="outcome_partial",
    )
    assert finished2["state"] == PARTIAL


def test_cancel_durable_scan_sets_terminal_state(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    clear_state_machine("dur3")
    prepare_durable_deep_scan(audit_session_id="dur3", urls=["https://example.com/"])
    with patch(
        "core.jobs.audit_task_config.set_cancel_requested",
        return_value=True,
    ):
        snap = cancel_durable_scan("dur3", reason="test_cancel")
    assert snap["state"] == CANCELLED


@pytest.mark.asyncio
async def test_deep_scan_service_enqueues_celery_when_durable(monkeypatch):
    pytest.importorskip("celery")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
    service = DeepScanService()
    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="deep_scan",
        audit_depth="all",
        audit_type="launch",
    )

    class _Result:
        id = "task-abc"

    from core.jobs import audit_tasks

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch.object(audit_tasks, "orchestrate_deep_scan_task") as mock_task:
            mock_task.delay.return_value = _Result()
            with patch("core.audit.deep_scan.service.RuntimeScanSession") as mock_session_cls:
                mock_session = MagicMock()
                mock_session_cls.return_value = mock_session
                with patch.object(service, "_stamp_discovery_source") as mock_stamp:
                    with patch(
                        "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit"
                    ) as mock_audit:
                        with patch(
                            "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery"
                        ) as mock_cdp:
                            with patch(
                                "core.browser.nodriver_pool.nodriver_enabled",
                                return_value=True,
                            ):
                                await service.run_deep_scan(request, "dur-svc", 42)

    mock_task.delay.assert_called_once()
    delay_args = mock_task.delay.call_args
    assert delay_args.args[0] == "dur-svc"
    assert delay_args.kwargs.get("urls") is None
    assert delay_args.kwargs.get("requested_page_target") == 20000
    mock_cdp.assert_not_called()
    mock_audit.assert_not_called()
    mock_stamp.assert_called_once()
    durable_meta = mock_stamp.call_args.kwargs["durable_meta"]
    assert durable_meta["enqueued"] is True
    assert durable_meta["durable_orchestration"] is True
    assert durable_meta["celery_task_id"] == "task-abc"
    assert durable_meta["mode"] == "celery_cutover"
    assert durable_meta["discovery_deferred_to_celery"] is True
    assert durable_meta["discovery_source"] == "pending_celery_discovery"
    mock_session.finish.assert_not_called()


@pytest.mark.asyncio
async def test_deep_scan_durable_passes_explicit_urls(monkeypatch):
    pytest.importorskip("celery")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    service = DeepScanService()
    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        urls=["https://example.com/", "https://example.com/about"],
        scan_type="deep_scan",
        audit_depth="all",
        audit_type="launch",
    )

    class _Result:
        id = "task-urls"

    from core.jobs import audit_tasks

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch.object(audit_tasks, "orchestrate_deep_scan_task") as mock_task:
            mock_task.delay.return_value = _Result()
            with patch("core.audit.deep_scan.service.RuntimeScanSession"):
                with patch.object(service, "_stamp_discovery_source") as mock_stamp:
                    with patch(
                        "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery"
                    ) as mock_cdp:
                        await service.run_deep_scan(request, "dur-urls", 7)

    assert mock_task.delay.call_args.kwargs.get("urls") == [
        "https://example.com/",
        "https://example.com/about",
    ]
    mock_cdp.assert_not_called()
    assert mock_stamp.call_args.kwargs["durable_meta"]["discovery_deferred_to_celery"] is False
    assert mock_stamp.call_args.kwargs["discovery_source"] == "request_urls"


def test_resolve_deep_scan_helpers():
    from core.audit.deep_scan.service import (
        durable_discovery_source,
        explicit_request_urls,
        resolve_deep_scan_depth,
    )

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="deep_scan",
        audit_depth="single",
    )
    depth, target = resolve_deep_scan_depth(req)
    assert depth == "all"
    assert target > 1
    assert explicit_request_urls(req) is None
    assert durable_discovery_source(None) == "pending_celery_discovery"
    req_urls = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        urls=["https://example.com/a"],
        scan_type="deep_scan",
    )
    assert explicit_request_urls(req_urls) == ["https://example.com/a"]
    assert durable_discovery_source(["https://example.com/a"]) == "request_urls"


def test_stamp_discovery_source_writes_flat_durable_markers():
    service = DeepScanService()
    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            service._stamp_discovery_source(
                audit_id=1,
                audit_session_id="sess-1",
                discovery_source="cdp_bfs",
                discovered_count=2,
                durable_meta={
                    "durable_orchestration": True,
                    "celery_task_id": "task-xyz",
                    "mode": "celery_cutover",
                },
            )

    technical = audit.technical_details
    assert technical["durable_orchestration"] is True
    assert technical["celery_task_id"] == "task-xyz"
    assert technical["mode"] == "celery_cutover"
    assert audit.evidence_summary["durable_orchestration"] is True


def test_stamp_discovery_source_skips_durable_when_false():
    service = DeepScanService()
    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            service._stamp_discovery_source(
                audit_id=1,
                audit_session_id="sess-2",
                discovery_source="legacy",
                discovered_count=1,
                durable_meta={
                    "durable_orchestration": False,
                    "fallback": "in_process_orchestrator",
                },
            )

    assert "durable_orchestration" not in audit.technical_details
    assert "celery_task_id" not in audit.technical_details
    assert "mode" not in audit.technical_details
    assert "durable_orchestration" not in audit.evidence_summary
