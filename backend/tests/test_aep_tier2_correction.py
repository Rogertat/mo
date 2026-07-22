"""Release 7B — live AEP Tier-2 firing correction."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.heal.aep.tier2_correction import (
    Tier2CorrectionError,
    _analyze_rule_components,
    _select_target_rule,
    correct_aep_firing_rule,
    restore_aep_firing_rule_from_prior_state,
    restored_components_match_prior_state,
)
from core.platform.aep_websdk.rules import (
    MAX_FREQUENCY_CONDITION_DELEGATE,
    SEND_EVENT_DELEGATE,
)


def _send_event(cid: str, order: int = 50) -> dict:
    return {
        "id": cid,
        "type": "rule_components",
        "attributes": {
            "name": f"Send Event {cid}",
            "delegate_descriptor_id": SEND_EVENT_DELEGATE,
            "order": order,
        },
        "relationships": {
            "extension": {"data": {"id": "EXalloy", "type": "extensions"}},
            "rules": {"data": [{"id": "RL1", "type": "rules"}]},
        },
    }


def _rule(rid: str, name: str) -> dict:
    return {"id": rid, "type": "rules", "attributes": {"name": name}}


def test_analyze_rule_components_counts_send_events():
    components = [_send_event("RC1"), _send_event("RC2", order=51)]
    analysis = _analyze_rule_components(components)
    assert analysis["send_event_count"] == 2
    assert analysis["has_max_frequency"] is False


def test_select_dedupe_target_requires_multiple_send_events():
    rules = [_rule("RL1", "Duplicate Rule")]
    components_by_rule = {"RL1": [_send_event("RC1"), _send_event("RC2")]}
    target, _ = _select_target_rule(
        correction="dedupe",
        rule_name_hint="",
        rules=rules,
        components_by_rule=components_by_rule,
    )
    assert target["id"] == "RL1"


def test_select_dedupe_ambiguous_when_multiple_rules_match():
    rules = [_rule("RL1", "Rule A"), _rule("RL2", "Rule B")]
    components_by_rule = {
        "RL1": [_send_event("RC1"), _send_event("RC2")],
        "RL2": [_send_event("RC3"), _send_event("RC4")],
    }
    with pytest.raises(Tier2CorrectionError, match="Multiple rules match"):
        _select_target_rule(
            correction="dedupe",
            rule_name_hint="",
            rules=rules,
            components_by_rule=components_by_rule,
        )


def test_select_dedupe_no_match_returns_manual_fix_error():
    rules = [_rule("RL1", "Single Send")]
    components_by_rule = {"RL1": [_send_event("RC1")]}
    with pytest.raises(Tier2CorrectionError, match="No Launch rule"):
        _select_target_rule(
            correction="dedupe",
            rule_name_hint="",
            rules=rules,
            components_by_rule=components_by_rule,
        )


def test_select_throttle_target_single_send_event_without_max_frequency():
    rules = [_rule("RL1", "Hot Rule")]
    components_by_rule = {"RL1": [_send_event("RC1")]}
    target, _ = _select_target_rule(
        correction="throttle",
        rule_name_hint="",
        rules=rules,
        components_by_rule=components_by_rule,
    )
    assert target["id"] == "RL1"


def test_select_throttle_skips_rules_with_existing_max_frequency():
    rules = [_rule("RL1", "Already throttled")]
    components_by_rule = {
        "RL1": [
            _send_event("RC1"),
            {
                "id": "RCmf",
                "attributes": {
                    "delegate_descriptor_id": MAX_FREQUENCY_CONDITION_DELEGATE,
                    "order": 1,
                },
            },
        ]
    }
    with pytest.raises(Tier2CorrectionError, match="No Launch rule"):
        _select_target_rule(
            correction="throttle",
            rule_name_hint="",
            rules=rules,
            components_by_rule=components_by_rule,
        )


def test_restored_components_match_prior_state():
    prior = {"components": [_send_event("RC1"), _send_event("RC2", 51)]}
    current = [_send_event("RC9", 50), _send_event("RC8", 51)]
    assert restored_components_match_prior_state(current, prior) is True
    assert restored_components_match_prior_state([_send_event("RC1")], prior) is False


@pytest.mark.asyncio
async def test_correct_aep_firing_rule_dedupe_deletes_extra_send_events(monkeypatch):
    service = SimpleNamespace(base_url="https://reactor.test")
    service._reactor_request_headers = lambda *a, **k: {"Authorization": "Bearer tok"}
    service.list_launch_rule_components = AsyncMock(
        return_value=[_send_event("RC1", 10), _send_event("RC2", 20)]
    )
    service.get_core_extension = AsyncMock(return_value={"id": "EXcore"})

    deleted: list[str] = []

    async def fake_reactor_request(client, method, url, **kwargs):
        if method == "GET" and "/properties/PR1/rules" in url:
            resp = SimpleNamespace(status_code=200)
            resp.json = lambda: {"data": [_rule("RL1", "Duplicate Rule")], "meta": {"pagination": {}}}
            return resp
        if method == "DELETE" and "/rule_components/" in url:
            deleted.append(url.split("/")[-1])
            return SimpleNamespace(status_code=204, text="")
        raise AssertionError(f"unexpected reactor call {method} {url}")

    service._reactor_request = fake_reactor_request

    result = await correct_aep_firing_rule(
        service, "tok", object(), "PR1", "Duplicate Rule", "dedupe"
    )

    assert result["rule_id"] == "RL1"
    assert result["applied"] is True
    assert result["correction"] == "dedupe"
    assert "prior_state" in result
    assert len(result["prior_state"]["components"]) == 2
    assert deleted == ["RC2"]


@pytest.mark.asyncio
async def test_correct_aep_firing_rule_throttle_adds_max_frequency(monkeypatch):
    service = SimpleNamespace(base_url="https://reactor.test")
    service._reactor_request_headers = lambda *a, **k: {"Authorization": "Bearer tok"}
    service.list_launch_rule_components = AsyncMock(return_value=[_send_event("RC1")])
    service.get_core_extension = AsyncMock(return_value={"id": "EXcore"})

    created_payloads: list[dict] = []

    async def fake_reactor_request(client, method, url, **kwargs):
        if method == "GET" and "/properties/PR1/rules" in url:
            resp = SimpleNamespace(status_code=200)
            resp.json = lambda: {"data": [_rule("RL1", "Hot Rule")], "meta": {"pagination": {}}}
            return resp
        if method == "POST" and "/rule_components" in url:
            created_payloads.append(kwargs.get("json") or {})
            resp = SimpleNamespace(status_code=201, text='{"data":{"id":"RCnew"}}')
            resp.json = lambda: {"data": {"id": "RCnew"}}
            return resp
        raise AssertionError(f"unexpected reactor call {method} {url}")

    service._reactor_request = fake_reactor_request

    result = await correct_aep_firing_rule(
        service, "tok", object(), "PR1", "Hot Rule", "throttle"
    )

    assert result["rule_id"] == "RL1"
    assert result["correction"] == "throttle"
    assert len(created_payloads) == 1
    delegate = created_payloads[0]["data"]["attributes"]["delegate_descriptor_id"]
    assert delegate == MAX_FREQUENCY_CONDITION_DELEGATE


@pytest.mark.asyncio
async def test_restore_aep_firing_rule_recreates_prior_components():
    service = SimpleNamespace(base_url="https://reactor.test")
    service._reactor_request_headers = lambda *a, **k: {"Authorization": "Bearer tok"}
    prior_state = {"components": [_send_event("RC1"), _send_event("RC2", 51)]}

    async def list_components(access_token, credentials, rule_id):
        del access_token, credentials, rule_id
        return list(prior_state["components"])

    service.list_launch_rule_components = list_components

    deleted: list[str] = []
    created = 0

    async def fake_reactor_request(client, method, url, **kwargs):
        nonlocal created
        if method == "DELETE":
            deleted.append(url.split("/")[-1])
            return SimpleNamespace(status_code=204, text="")
        if method == "POST" and "/rule_components" in url:
            created += 1
            resp = SimpleNamespace(status_code=201, text='{"data":{"id":"RCrestored"}}')
            resp.json = lambda: {"data": {"id": "RCrestored"}}
            return resp
        raise AssertionError(f"unexpected reactor call {method} {url}")

    service._reactor_request = fake_reactor_request

    result = await restore_aep_firing_rule_from_prior_state(
        service, "tok", object(), "PR1", "RL1", prior_state
    )

    assert result["restored"] is True
    assert result.get("verified") is True
    assert deleted == ["RC1", "RC2"]
    assert created == 2
