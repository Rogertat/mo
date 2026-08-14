"""Phase 4 — heal correlation id stamped into the deployed XDM (backward-compatible).

The runtime proof matches ``xdm._{tenant}.healCorrelationId``; these tests prove the deploy side
stamps it ONLY when a correlation id is supplied (default behavior byte-identical), and that the
coordinator threads the SAME id it uses for proof into the deploy.
"""

from __future__ import annotations

import json

import pytest

from core.heal.aep.orchestrator import AepHealOrchestrator
from core.heal.aep.plan import build_aep_heal_plan
from core.platform.aep_websdk.tags_client import MockTagsClient
from core.platform.aep_websdk.rules import build_xdm_data_element_payload


def _data_map(payload):
    return json.loads(payload["data"]["attributes"]["settings"])["data"]


def test_payload_without_correlation_is_unchanged():
    payload = build_xdm_data_element_payload("DE", "EX1", "web.webInteraction.linkClicks", "web.webinteraction.linkClicks")
    data = _data_map(payload)
    # NESTED data map (2026-07-04, per the live rule samples) — the proof's tenant-namespace
    # scan and alloy's XDM serialization both need real nesting, not dotted flat keys.
    assert data == {"web": {"webInteraction": {"linkClicks": "%event%"}}, "eventType": "web.webinteraction.linkClicks"}
    assert "healCorrelationId" not in json.dumps(data)


def test_payload_stamps_correlation_under_tenant_namespace():
    payload = build_xdm_data_element_payload(
        "DE", "EX1", "web.webInteraction.linkClicks", "web.webinteraction.linkClicks",
        correlation_id="heal-1", tenant="xerago",
    )
    data = _data_map(payload)
    # Nested tenant object — the exact shape aep_heal_runtime_proof scans for.
    assert data["_xerago"]["healCorrelationId"] == "heal-1"


def test_tenant_normalization_idempotent_leading_underscore():
    p1 = build_xdm_data_element_payload("DE", "EX", "x", correlation_id="c", tenant="xerago")
    p2 = build_xdm_data_element_payload("DE", "EX", "x", correlation_id="c", tenant="_xerago")
    assert _data_map(p1)["_xerago"]["healCorrelationId"] == "c"
    assert _data_map(p2)["_xerago"]["healCorrelationId"] == "c"


def test_correlation_without_tenant_adds_nothing():
    data = _data_map(build_xdm_data_element_payload("DE", "EX", "x", correlation_id="heal-1", tenant=""))
    assert "healCorrelationId" not in json.dumps(data)


async def test_mock_client_accepts_and_echoes_correlation():
    out = await MockTagsClient().create_xdm_data_element("P", "DE", "x", "evt", correlation_id="heal-9", tenant="_xerago")
    assert out["correlation_id"] == "heal-9"


async def test_run_aep_heal_fix_accepts_correlation_kwargs():
    from core.platform.launch.manifest import new_adobe_deploy_manifest
    from core.heal.aep.setup import run_aep_heal_fix

    plan = build_aep_heal_plan(None, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(property_id="P")
    result = await run_aep_heal_fix(
        MockTagsClient(), heal_plan=plan, manifest=manifest, property_id="P",
        correlation_id="heal-1", tenant="_xerago",
    )
    assert result["applied"]  # ran end-to-end with the new kwargs


def _match_driver():
    async def driver(payload):
        if payload.get("_control"):
            return {"fired_filters": []}
        xdm = {"eventType": payload["expected_event_type"], "web": {"webInteraction": {"name": "x"}},
               "_xerago": {"healCorrelationId": payload["_correlation_id"]}}
        return {"beacons": [{"url": "https://x.adobedc.net/ee/v2/interact", "post_data": json.dumps({"events": [{"xdm": xdm}]})}]}
    return driver


async def test_orchestrator_threads_same_correlation_and_tenant_to_deploy(monkeypatch):
    captured = {}

    async def fake_deploy(_tags_client, **kw):
        captured.update(kw)
        return {"applied": [{"scenario_id": "aep_button_click_tracking"}], "manifest": {}, "mock": True}

    monkeypatch.setattr("core.heal.aep.orchestrator.run_aep_heal_fix", fake_deploy)
    plan = build_aep_heal_plan(None, {"scenario_ids": ["aep_button_click_tracking"]})
    res = await AepHealOrchestrator(MockTagsClient()).execute(
        heal_plan=plan, url="https://site.com", property_id="P",
        environment_id="ENdev1",
        proof_driver=_match_driver(), correlation_id="heal-77", retry_delay_s=0,
    )
    assert captured["correlation_id"] == "heal-77"  # same id used for proof
    assert captured["tenant"] == "_aeppsemea"  # env default (AEP_TENANT; demo-org tenant)
    assert captured["environment_id"] == "ENdev1"  # publish pinned to the site's env
    assert res.correlation_id == "heal-77"
