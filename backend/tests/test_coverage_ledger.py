from __future__ import annotations

import pytest

from core.audit.coverage.ledger import CoverageLedger


def test_coverage_ledger_builds_summary():
    ledger = CoverageLedger(scan_type="deep_scan")
    ledger.record_url_discovered("https://example.com/", discovery_source="seed")
    ledger.record_page_result("https://example.com/", state="audited")
    ledger.record_interaction_discovered(
        "int-1",
        interaction_filter_key="button_click",
        safety_classification="allow",
    )
    ledger.record_interaction_result(
        "int-1",
        state="observed",
        attempted=True,
        observed=True,
    )
    summary = ledger.coverage_summary()
    assert summary["urls_declared"] == 1
    assert summary["urls_checked"] == 1
    assert summary["interactions_discovered"] == 1
    assert summary["interactions_observed"] == 1


def test_coverage_ledger_requires_reason_for_terminal_failures():
    ledger = CoverageLedger(scan_type="deep_scan")
    ledger.record_url_discovered("https://example.com/")
    with pytest.raises(ValueError):
        ledger.record_page_result("https://example.com/", state="failed")


def test_coverage_ledger_interaction_is_idempotent():
    ledger = CoverageLedger(scan_type="page_scan")
    ledger.record_interaction_discovered(
        "int-1",
        interaction_filter_key="button_click",
    )
    ledger.record_interaction_discovered(
        "int-1",
        interaction_filter_key="button_click",
    )
    assert len(ledger.snapshot().interactions) == 1
