"""Tests for interaction ledger recording from CDP slice outcomes."""

from __future__ import annotations

from core.audit.coverage.interaction_recorder import record_slice_interactions
from core.audit.coverage.ledger import CoverageLedger


def test_record_slice_interactions_marks_safety_blocks():
    ledger = CoverageLedger(scan_type="deep_scan")
    inventory = [
        {
            "discovery_id": "abc123",
            "interaction_filter_key": "cta_click",
            "element_metadata": {
                "safety_decision": "block",
                "safety_reason": "risky text or href token: buy now",
            },
        }
    ]
    scenarios = [
        {
            "interaction_filter_key": "cta_click",
            "status": "INFO",
            "details": "Skipped by CDP safety policy: risky text or href token: buy now.",
            "metadata": {
                "selector": "button.buy",
                "control_label": "Buy now",
                "safety_decision": "block",
                "safety_reason": "risky text or href token: buy now",
            },
            "evidence_window": {"correlated_beacon_ids": [], "matched": False},
        }
    ]
    count = record_slice_interactions(
        ledger,
        page_url="https://example.com/",
        inventory=inventory,
        scenarios=scenarios,
    )
    assert count >= 1
    snap = ledger.snapshot()
    row = snap.interactions["abc123"]
    assert row.state == "policy_excluded"
    assert "buy now" in row.reason
    assert row.eligible is False


def test_record_slice_interactions_marks_observed_pass():
    ledger = CoverageLedger(scan_type="deep_scan")
    scenarios = [
        {
            "interaction_filter_key": "cta_click",
            "status": "PASS",
            "details": "Launch click beacon observed.",
            "metadata": {
                "selector": "a.cta",
                "control_label": "Learn more",
                "safety_decision": "allow",
            },
            "evidence_window": {
                "correlated_beacon_ids": ["req-1"],
                "matched": True,
            },
        }
    ]
    record_slice_interactions(
        ledger,
        page_url="https://example.com/",
        scenarios=scenarios,
    )
    rows = list(ledger.snapshot().interactions.values())
    assert len(rows) == 1
    assert rows[0].state == "observed"
    assert rows[0].attempted is True
    assert rows[0].observed is True
    assert rows[0].correlated_beacon_ids == ["req-1"]
