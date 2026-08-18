import pytest

from core.audit.cdp_slice.runner import (
    _run_catalog_slice,
    _run_single_horizontal_scroll_scenario,
)
from core.platform.ids import PLATFORM_LAUNCH


class _Spec:
    key = "horizontal_scroll"
    label = "Horizontal scroll"
    category = "Scroll Interactions"
    action = "scroll_h"
    selector = ".carousel"


@pytest.mark.asyncio
async def test_horizontal_scroll_emits_single_standardized_scenario(monkeypatch):
    from core.audit.cdp_slice import runner

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [
            {"selector": ".carousel-1", "text": "Featured offers", "heading": "Hero", "index": 0},
            {"selector": ".carousel-2", "text": "Premium Savings", "heading": "Hero", "index": 1},
        ]

    async def fake_perform_action(*_args, **_kwargs):
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)

    bucket = [{"platform": "launch", "url": "before", "body": ""}]
    bucket.append({"platform": "launch", "url": "after", "body": "pe=lnk_o"})

    row = await _run_single_horizontal_scroll_scenario(
        object(),
        bucket,
        "https://example.com",
        platform=PLATFORM_LAUNCH,
        spec=_Spec(),
    )

    assert row["interaction_filter_key"] == "horizontal_scroll"
    assert row["scenario_title"] == "Adobe Analytics Horizontal scroll"


class _ButtonSpec:
    key = "button_click"
    label = "Button click"
    category = "Click Interactions"
    action = "click"
    selector = ".btn"


class _CardSpec:
    key = "card_click"
    label = "Card click"
    category = "Click Interactions"
    action = "click"
    selector = ".card a"


@pytest.mark.asyncio
async def test_catalog_slice_dedupes_same_control_to_canonical_key(monkeypatch):
    from core.audit.cdp_slice import runner

    control = {
        "selector": ".shared-control",
        "text": "Featured card",
        "heading": "Featured",
        "tag": "a",
        "href": "/featured",
        "class_name": "card btn",
        "placement_id": "card_listing",
    }

    async def fake_discover_by_selector(*_args, css_selector=None, **_kwargs):
        if css_selector == ".card a":
            return [dict(control)]
        if css_selector == ".btn":
            return [dict(control)]
        return []

    async def fake_perform_action(*_args, **_kwargs):
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.setattr(runner, "_catalog_specs_for_platform", lambda *_args, **_kwargs: [_CardSpec(), _ButtonSpec()])
    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain_hooks)
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda _spec_key, _control: "card_click")

    bucket = [{"platform": "launch", "url": "after", "body": "pe=lnk_o"}]
    rows = await _run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"card_click", "button_click"},
        platform=PLATFORM_LAUNCH,
    )

    keys = [row["interaction_filter_key"] for row in rows]
    assert "card_click" in keys
    assert all(
        (row.get("element_metadata") or {}).get("executed_as_filter_key") == "card_click"
        for row in rows
        if row.get("interaction_filter_key") in {"card_click", "button_click"}
    )


def test_discover_cap_defaults_to_unlimited(monkeypatch):
    from core.audit.cdp_slice.runner import _discover_cap

    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_FAST_PROBES", "false")
    assert _discover_cap() == 0


@pytest.mark.asyncio
async def test_catalog_slice_emits_all_matching_controls_without_cap(monkeypatch):
    from core.audit.cdp_slice import runner

    cards = [
        {
            "selector": f".card-{i}",
            "text": f"Card {i}",
            "heading": f"Card {i}",
            "tag": "a",
            "href": f"/card-{i}",
            "class_name": "card",
            "placement_id": "card_listing",
        }
        for i in range(1, 5)
    ]

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [dict(c) for c in cards]

    async def fake_perform_action(*_args, **_kwargs):
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_FAST_PROBES", "false")
    monkeypatch.setattr(runner, "_catalog_specs_for_platform", lambda *_a, **_k: [_CardSpec()])
    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain_hooks)
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    bucket = [{"platform": "launch", "url": "after", "body": "pe=lnk_o"}]
    rows = await _run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"card_click"},
        platform=PLATFORM_LAUNCH,
    )

    assert len(rows) == 4
    assert [row["interaction_filter_key"] for row in rows] == ["card_click"] * 4


@pytest.mark.asyncio
async def test_catalog_slice_inherits_shared_tag_when_capped(monkeypatch):
    from core.audit.cdp_slice import runner

    clicks = {"n": 0}
    cards = [
        {
            "selector": f".card-{i}",
            "text": f"Card {i}",
            "heading": f"Card {i}",
            "tag": "a",
            "href": f"/card-{i}",
            "class_name": "card",
            "placement_id": "card_listing",
            "audit_uid": f"u{i}",
        }
        for i in range(1, 5)
    ]

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [dict(c) for c in cards]

    async def fake_perform_action(*_args, **_kwargs):
        clicks["n"] += 1
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.setenv("AUDIT_CDP_MAX_PER_KEY", "1")
    monkeypatch.setenv("AUDIT_DEEP_FAST_PROBES", "false")
    monkeypatch.setenv("AUDIT_CLICK_EVERY_CTA", "false")
    monkeypatch.setattr(runner, "_catalog_specs_for_platform", lambda *_a, **_k: [_CardSpec()])
    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain_hooks)
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    def _pass_verdict(*_a, **_k):
        return "PASS", "beacon observed", {"url": "https://example/b/ss", "body": "pe=lnk_o"}

    monkeypatch.setattr(runner, "_generic_platform_verdict", _pass_verdict)

    rows = await _run_catalog_slice(
        object(),
        [],
        "https://example.com",
        {"card_click"},
        platform=PLATFORM_LAUNCH,
    )

    assert clicks["n"] == 1
    assert len(rows) == 4
    inherited = [
        row
        for row in rows
        if (row.get("element_metadata") or {}).get("shared_tag_inherited")
    ]
    assert len(inherited) == 3
    assert all(row["status"] == "PASS" for row in inherited)
    assert all(row.get("expected_contract") in (None, {}) for row in inherited)
    assert all(
        (row.get("element_metadata") or {}).get("heal_eligible") is False
        for row in inherited
    )


@pytest.mark.asyncio
async def test_catalog_slice_inherited_fail_is_info_without_heal_contract(monkeypatch):
    from core.audit.cdp_slice import runner

    clicks = {"n": 0}
    cards = [
        {
            "selector": f".card-{i}",
            "text": f"Card {i}",
            "heading": f"Card {i}",
            "tag": "a",
            "href": f"/card-{i}",
            "class_name": "card",
            "placement_id": "card_listing",
            "audit_uid": f"u{i}",
        }
        for i in range(1, 4)
    ]

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [dict(c) for c in cards]

    async def fake_perform_action(*_args, **_kwargs):
        clicks["n"] += 1
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.setenv("AUDIT_CDP_MAX_PER_KEY", "1")
    monkeypatch.setenv("AUDIT_DEEP_FAST_PROBES", "false")
    monkeypatch.setenv("AUDIT_CLICK_EVERY_CTA", "false")
    monkeypatch.setattr(runner, "_catalog_specs_for_platform", lambda *_a, **_k: [_CardSpec()])
    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain_hooks)
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    def _fail_verdict(*_a, **_k):
        return "FAIL", "no beacon", None

    monkeypatch.setattr(runner, "_generic_platform_verdict", _fail_verdict)

    rows = await _run_catalog_slice(
        object(),
        [],
        "https://example.com",
        {"card_click"},
        platform=PLATFORM_LAUNCH,
    )

    assert clicks["n"] == 1
    probed = [
        row
        for row in rows
        if not (row.get("element_metadata") or {}).get("shared_tag_inherited")
        and (row.get("element_metadata") or {}).get("heal_eligible") is not False
    ]
    inherited = [
        row
        for row in rows
        if (row.get("element_metadata") or {}).get("shared_tag_inherited")
    ]
    assert len(probed) == 1
    assert probed[0]["status"] == "FAIL"
    assert len(inherited) == 2
    assert all(row["status"] == "INFO" for row in inherited)
    assert all(row.get("expected_contract") in (None, {}) for row in inherited)
    assert all(
        (row.get("element_metadata") or {}).get("heal_eligible") is False
        for row in inherited
    )

