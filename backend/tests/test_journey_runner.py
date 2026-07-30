from __future__ import annotations

import pytest

from core.audit.deep_scan.journey_runner import run_journey
from models.journey_schemas import JourneyDefinition


@pytest.mark.asyncio
async def test_run_journey_completes_and_cleans_up():
    cleanup_calls = []
    journey = JourneyDefinition(
        name="checkout-smoke",
        version="1",
        allowed_domains=["example.com"],
        actions=[
            {
                "action": "click",
                "target": "button.start",
                "expected_page_state": {"path": "/step-2"},
                "expected_evidence": {"event": "start_checkout"},
            }
        ],
        expected_page_state={"path": "/step-2"},
        expected_analytics_evidence={"event": "start_checkout"},
        cleanup=[{"action": "reset_cart"}],
        test_identity_reference="qa-user-1",
    )

    async def execute_step(step):
        return {"ok": True, "selector": step["target"]}

    async def observe_evidence(expected):
        return bool(expected)

    async def check_page_state(expected):
        return bool(expected)

    async def cleanup(steps):
        cleanup_calls.extend(list(steps))

    result = await run_journey(
        journey,
        current_url="https://example.com/checkout",
        execute_step=execute_step,
        observe_evidence=observe_evidence,
        check_page_state=check_page_state,
        cleanup=cleanup,
    )
    assert result["status"] == "completed"
    assert result["identity_reference"] == "qa-user-1"
    assert cleanup_calls == [{"action": "reset_cart"}]


@pytest.mark.asyncio
async def test_run_journey_blocks_unapproved_domain():
    journey = JourneyDefinition(
        name="blocked",
        version="1",
        allowed_domains=["example.com"],
        actions=[{"action": "click", "target": "a.cta"}],
    )

    async def execute_step(step):
        return {"ok": True}

    async def observe_evidence(expected):
        return True

    async def check_page_state(expected):
        return True

    result = await run_journey(
        journey,
        current_url="https://other.example.org/",
        execute_step=execute_step,
        observe_evidence=observe_evidence,
        check_page_state=check_page_state,
    )
    assert result["status"] == "blocked"
    assert result["reason"] == "domain_not_allowed"
