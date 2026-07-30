"""In-process durable orchestrator tests (no Celery required)."""

from __future__ import annotations

from core.audit.deep_scan.orchestrator import (
    mark_durable_scan_finished,
    prepare_durable_deep_scan,
)
from core.audit.deep_scan.page_ledger import clear_page_ledger
from core.audit.deep_scan.state_machine import COMPLETED, clear_state_machine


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
