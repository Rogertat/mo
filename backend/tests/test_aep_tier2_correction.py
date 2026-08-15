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
    sanitize_rule_component_create_payload,
    sanitize_rule_restore_attributes,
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


def test_sanitize_rule_restore_attributes_drops_readonly_fields():
    cleaned = sanitize_rule_restore_attributes(
        {
            "name": "01|Global|Page Load",
            "enabled": True,
            "created_at": "2026-07-21T17:51:40.186Z",
            "dirty": True,
            "revision_number": 0,
            "published": False,
        }
    )
    assert cleaned == {"name": "01|Global|Page Load", "enabled": True}


def test_sanitize_rule_component_create_payload_from_reactor_get_snapshot():
    saved = {
        "id": "RCe9ce43151d3f44e7962d9f822c4c45fa",
        "type": "rule_components",
        "attributes": {
            "created_at": "2026-07-22T06:12:39.828Z",
            "delegate_descriptor_id": "adobe-analytics::actions::set-variables",
            "deleted_at": None,
            "dirty": False,
            "name": "Set Variables",
            "negate": False,
            "order": 0,
            "rule_order": 50.0,
            "timeout": 2000,
            "delay_next": True,
            "published": False,
            "revision_number": 0,
            "settings": "{\"trackerProperties\":{}}",
        },
        "relationships": {
            "updated_with_extension": {
                "links": {"related": "https://reactor.adobe.io/x"},
                "data": {"id": "EX5293e44c62d74018af8d810ee3478c8c", "type": "extensions"},
            },
            "extension": {
                "links": {"related": "https://reactor.adobe.io/y"},
                "data": {"id": "EXcafddfdd93394843a433c0501d8910ed", "type": "extensions"},
            },
            "notes": {"links": {"related": "https://reactor.adobe.io/notes"}},
            "rules": {
                "links": {
                    "related": "https://reactor.adobe.io/rule_components/RC/rules"
                }
            },
        },
    }
    payload = sanitize_rule_component_create_payload(
        saved, rule_id="RLb92f4613c24f4218b475df56369da8f1"
    )
    assert payload["data"]["type"] == "rule_components"
    assert payload["data"]["attributes"] == {
        "delegate_descriptor_id": "adobe-analytics::actions::set-variables",
        "name": "Set Variables",
        "settings": "{\"trackerProperties\":{}}",
        "order": 0,
        "rule_order": 50.0,
        "timeout": 2000,
        "delay_next": True,
        "negate": False,
    }
    assert payload["data"]["relationships"] == {
        "extension": {
            "data": {
                "id": "EXcafddfdd93394843a433c0501d8910ed",
                "type": "extensions",
            }
        },
        "rules": {
            "data": [{"id": "RLb92f4613c24f4218b475df56369da8f1", "type": "rules"}]
        },
    }


@pytest.mark.asyncio
async def test_restore_sanitizes_dirty_reactor_get_snapshots():
    service = SimpleNamespace(base_url="https://reactor.test")
    service._reactor_request_headers = lambda *a, **k: {"Authorization": "Bearer tok"}
    dirty_component = {
        "id": "RC1",
        "attributes": {
            "created_at": "2026-07-22T06:12:39.828Z",
            "delegate_descriptor_id": SEND_EVENT_DELEGATE,
            "dirty": True,
            "name": "Send Event",
            "order": 50,
            "settings": "{}",
        },
        "relationships": {
            "extension": {
                "links": {"related": "https://reactor.adobe.io/extension"},
                "data": {"id": "EXalloy", "type": "extensions"},
            },
            "rules": {"links": {"related": "https://reactor.adobe.io/rules"}},
            "notes": {"links": {"related": "https://reactor.adobe.io/notes"}},
        },
    }
    prior_state = {
        "attributes": {
            "name": "Page Rule",
            "enabled": True,
            "created_at": "2026-07-21T17:51:40.186Z",
            "dirty": True,
            "revision_number": 0,
        },
        "components": [dirty_component],
    }

    async def list_components(access_token, credentials, rule_id):
        del access_token, credentials, rule_id
        return [dirty_component]

    service.list_launch_rule_components = list_components
    patched: list[dict] = []
    created: list[dict] = []

    async def fake_reactor_request(client, method, url, **kwargs):
        if method == "PATCH" and "/rules/RL1" in url:
            patched.append(kwargs.get("json") or {})
            return SimpleNamespace(status_code=200, text="{}")
        if method == "DELETE":
            return SimpleNamespace(status_code=204, text="")
        if method == "POST" and "/rule_components" in url:
            created.append(kwargs.get("json") or {})
            resp = SimpleNamespace(status_code=201, text='{"data":{"id":"RCnew"}}')
            resp.json = lambda: {"data": {"id": "RCnew"}}
            return resp
        raise AssertionError(f"unexpected reactor call {method} {url}")

    service._reactor_request = fake_reactor_request

    result = await restore_aep_firing_rule_from_prior_state(
        service, "tok", object(), "PR1", "RL1", prior_state
    )

    assert result["restored"] is True
    assert patched[0]["data"]["attributes"] == {"name": "Page Rule", "enabled": True}
    assert "created_at" not in created[0]["data"]["attributes"]
    assert "dirty" not in created[0]["data"]["attributes"]
    assert created[0]["data"]["relationships"]["rules"]["data"] == [
        {"id": "RL1", "type": "rules"}
    ]
    assert set(created[0]["data"]["relationships"]) == {"extension", "rules"}


def test_sanitize_rule_component_requires_extension():
    with pytest.raises(Tier2CorrectionError, match="missing extension"):
        sanitize_rule_component_create_payload(
            {
                "attributes": {
                    "delegate_descriptor_id": SEND_EVENT_DELEGATE,
                    "name": "Send Event",
                },
                "relationships": {},
            },
            rule_id="RL1",
        )
