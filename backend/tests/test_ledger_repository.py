"""Tests for ledger_repository DB persistence helpers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.audit.coverage.ledger import CoverageLedger
from core.audit.coverage.ledger_repository import (
    LedgerRepository,
    sync_ledger_from_audit,
    url_hash,
)


def test_url_hash_is_stable():
    value = url_hash("https://example.com/page")
    assert len(value) == 64
    assert value == url_hash("https://example.com/page")


def test_sync_ledger_from_audit_maps_success_and_failure():
    ledger = CoverageLedger(scan_type="page_scan")
    audit = MagicMock()
    audit.technical_details = {
        "requested_urls": ["https://example.com/a", "https://example.com/b"],
        "successful_urls": ["https://example.com/a"],
        "failed_urls": ["https://example.com/b"],
    }
    sync_ledger_from_audit(ledger, audit)
    summary = ledger.coverage_summary()
    assert summary["urls_declared"] == 2
    assert summary["urls_checked"] == 1
    assert summary["urls_failed"] == 1


def test_ledger_repository_persists_page_rows():
    ledger = CoverageLedger(scan_type="deep_scan")
    ledger.record_url_discovered("https://example.com", discovery_source="request")
    ledger.record_page_result("https://example.com", state="audited")

    repo = LedgerRepository(audit_id=7, audit_session_id="sess-7")
    db = MagicMock()

    with patch("core.audit.coverage.ledger_repository.create_or_get_page") as mock_create, patch(
        "core.audit.coverage.ledger_repository.update_page_state"
    ) as mock_update:
        page = MagicMock()
        page.attempt_count = 0
        mock_create.return_value = page
        repo.sync_from_ledger(db, ledger)
        mock_create.assert_called()
        mock_update.assert_called()


def test_persist_discovery_inventory_marks_orphans_and_failures():
    repo = LedgerRepository(audit_id=3, audit_session_id="sess-3")
    db = MagicMock()
    with patch.object(repo, "persist_url_discovered") as mock_disc, patch.object(
        repo, "persist_page_result"
    ) as mock_result:
        out = repo.persist_discovery_inventory(
            db,
            urls=["https://example.com/", "https://example.com/orphan", "https://example.com/bad"],
            discovery_source="cdp_bfs",
            orphan_candidates=["https://example.com/orphan"],
            failed_urls={"https://example.com/bad": "timeout"},
        )
    assert out["pages_written"] == 3
    assert out["orphans"] == 1
    assert out["failed"] == 1
    assert mock_disc.call_count == 3
    orphan_call = [
        c for c in mock_disc.call_args_list
        if c.kwargs.get("normalized_url") == "https://example.com/orphan"
    ][0]
    assert "inventory_seed_orphan" in orphan_call.kwargs["discovery_sources"]
    mock_result.assert_called()
    assert mock_result.call_args.kwargs["state"] == "inaccessible"
