"""Tests for Phase 5 journey executor wiring helpers."""

from __future__ import annotations

import pytest

from core.audit.deep_scan.journey_executor import (
    journey_result_to_ledger_state,
    parse_journey_definitions,
)
from models.journey_schemas import JourneyDefinition


def test_parse_journey_definitions_accepts_dicts():
    journeys = parse_journey_definitions(
        [
            {
                "name": "smoke",
                "version": "1",
                "allowed_domains": ["example.com"],
                "actions": [{"action": "click", "target": "a.cta"}],
            }
        ]
    )
    assert len(journeys) == 1
    assert isinstance(journeys[0], JourneyDefinition)
    assert journeys[0].name == "smoke"


def test_journey_result_to_ledger_state_maps_blocked():
    state, reason = journey_result_to_ledger_state(
        {"status": "blocked", "reason": "domain_not_allowed"}
    )
    assert state == "skipped"
    assert reason == "domain_not_allowed"


@pytest.mark.asyncio
async def test_execute_journeys_skips_without_browser(monkeypatch):
    from core.audit.deep_scan import journey_executor as mod

    monkeypatch.setattr(mod, "nodriver_enabled", lambda: False, raising=False)

    # Patch at import site used inside function
    import core.browser.nodriver_pool as pool

    monkeypatch.setattr(pool, "nodriver_enabled", lambda: False)

    recorded = []

    def _fake_record(ledger, audit_id, audit_session_id, result):
        recorded.append(result)

    monkeypatch.setattr(mod, "_record_journey", _fake_record)
    monkeypatch.setattr(mod, "_stamp_journey_results", lambda *a, **k: None)

    results = await mod.execute_journeys_for_scan(
        journeys=[
            {
                "name": "smoke",
                "version": "1",
                "allowed_domains": ["example.com"],
                "actions": [{"action": "click", "target": "a.cta"}],
            }
        ],
        entry_url="https://example.com/",
        audit_id=1,
        audit_session_id="sess-1",
    )
    assert len(results) == 1
    assert results[0]["status"] == "skipped"
    assert results[0]["reason"] == "browser_engine_unavailable"
    assert recorded
