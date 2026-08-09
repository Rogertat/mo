"""Tests for CDP claim ordering, multi-map execute-once, and handoff emission."""

from __future__ import annotations

import pytest

from core.audit.cdp_slice import runner
from core.audit.cdp_slice.runner import (
    _BROAD_CLAIM_LAST_KEYS,
    _CLAIM_PRIORITY_KEYS,
    _build_scenario,
    _catalog_specs_for_platform,
    _order_catalog_specs,
    _pick_primary_filter_key,
    _register_mapped_control,
)


class _Spec:
    def __init__(self, key: str, label: str = "", category: str = "Click", action: str = "click"):
        self.key = key
        self.label = label or key
        self.category = category
        self.action = action
        self.selector = "button"


def test_order_catalog_specs_puts_specific_keys_before_button_click():
    specs = [
        _Spec("button_click"),
        _Spec("hover"),
        _Spec("hamburger_menu"),
        _Spec("search"),
        _Spec("logo_home"),
        _Spec("text_link"),
        _Spec("scroll"),
    ]
    ordered = [s.key for s in _order_catalog_specs(specs)]
    assert ordered.index("logo_home") < ordered.index("button_click")
    assert ordered.index("search") < ordered.index("button_click")
    assert ordered.index("hamburger_menu") < ordered.index("button_click")
    assert ordered.index("text_link") < ordered.index("button_click")
    assert ordered.index("button_click") < ordered.index("hover")
    assert ordered.index("scroll") < ordered.index("button_click")


def test_catalog_specs_for_platform_preserves_claim_priority():
    keys = {
        "button_click",
        "hamburger_menu",
        "search",
        "logo_home",
        "click_phone",
        "text_link",
        "page_load",
    }
    specs = _catalog_specs_for_platform("aep_websdk", keys)
    discrete = [s.key for s in specs]
    assert discrete.index("logo_home") < discrete.index("button_click")
    assert discrete.index("hamburger_menu") < discrete.index("button_click")
    assert discrete.index("search") < discrete.index("button_click")
    assert "button_click" in _BROAD_CLAIM_LAST_KEYS
    assert "hamburger_menu" in _CLAIM_PRIORITY_KEYS


def test_pick_primary_filter_key_prefers_specific_over_broad():
    assert _pick_primary_filter_key({"hover", "image_click", "button_click"}) == "image_click"
    assert _pick_primary_filter_key({"hover_zoom", "button_click"}) == "button_click"
    assert _pick_primary_filter_key({"checkbox_selection", "button_click"}) == "checkbox_selection"


def test_register_mapped_control_keeps_discovering_and_canonical_keys(monkeypatch):
    registry: dict = {}
    control = {
        "tag": "button",
        "text": "Back to top",
        "class_name": "back-to-top",
        "href": "",
        "aria_label": "Back to top",
    }

    def fake_canonical(key, _control):
        if key == "button_click":
            return "click_to_top"
        return key

    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", fake_canonical)
    _register_mapped_control(
        registry,
        control=control,
        discovering_key="button_click",
        scoped_keys={"button_click", "click_to_top"},
    )
    assert len(registry) == 1
    entry = next(iter(registry.values()))
    assert "button_click" in entry["mapped_keys"]
    assert "click_to_top" in entry["mapped_keys"]


def test_build_scenario_handoff_gap_code_is_not_interaction_not_on_page():
    row = _build_scenario(
        platform_id="aep_websdk",
        page_url="https://example.com/",
        filter_key="hamburger_menu",
        title="Hamburger menu Tracking",
        category="Navigation Interactions",
        status="INFO",
        details="Hamburger menu control(s) present on page but not exercised under this key "
        "(2 control(s) already claimed by another interaction).",
        evidence=[],
        gap_code="discovered_not_audited",
    )
    assert row["gap_code"] == "discovered_not_audited"
    assert row["status"] == "INFO"
    assert "another interaction key" in row["recommendation"].lower() or "subtype" in row["recommendation"].lower()


def test_build_scenario_stamps_canonical_metadata_for_info_and_fail():
    info = _build_scenario(
        platform_id="aep_websdk",
        page_url="https://example.com/",
        filter_key="hamburger_menu",
        title="Hamburger menu Tracking",
        category="click",
        status="INFO",
        details="No matching control on this page.",
        evidence=[],
    )
    meta = info["element_metadata"]
    assert meta.get("filter_key") == "hamburger_menu"
    assert meta.get("platform_id") == "aep_websdk"
    assert meta.get("control_present") is False
    assert meta.get("engine") == "nodriver_cdp"

    fail = _build_scenario(
        platform_id="gtm",
        page_url="https://example.com/",
        filter_key="button_click",
        title="Button Click Tracking",
        category="click",
        status="FAIL",
        details="Expected tracking not observed.",
        evidence=[],
        metadata={"control_label": "Go", "selector": "#go", "tag": "BUTTON"},
    )
    fmeta = fail["element_metadata"]
    assert fmeta.get("filter_key") == "button_click"
    assert fmeta.get("platform_id") == "gtm"
    assert fmeta.get("control_present") is True
    assert fmeta.get("selector") == "#go"


def test_build_scenario_default_info_still_not_on_page():
    row = _build_scenario(
        platform_id="aep_websdk",
        page_url="https://example.com/",
        filter_key="login",
        title="Login Tracking",
        category="Authentication Interactions",
        status="INFO",
        details="No login control found on this page.",
        evidence=[],
    )
    assert row["gap_code"] == "interaction_not_on_page"


@pytest.mark.asyncio
async def test_multi_map_execute_once_fans_out_to_hover_and_image_click(monkeypatch):
    """Same DOM node matched by image_click + hover → one action, two scored rows."""

    async def fake_warm(_tab) -> None:
        return None

    async def fake_prepare(_tab, _key: str) -> None:
        return None

    shared = {
        "selector": "[data-cdp-audit-btn='shared:1']",
        "text": "(opens in a new tab)",
        "aria_label": "(opens in a new tab)",
        "heading": "Hero",
        "tag": "a",
        "class_name": "hero-image-link",
        "href": "https://example.com/promo",
        "index": 1,
    }

    async def fake_discover(_tab, *, css_selector=None, prefix=None, max_items=0, require_visible=True):
        if prefix in {"image_click", "hover", "hover_zoom"}:
            return [dict(shared)]
        return []

    perform_calls = {"n": 0}

    async def fake_perform(*_a, **_k):
        perform_calls["n"] += 1
        return True

    async def fake_wait(*_a, **_k):
        return None

    async def fake_drain(*_a, **_k):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_warm)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_prepare)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover)
    monkeypatch.setattr(runner, "_perform_action", fake_perform)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain)
    monkeypatch.setattr(
        runner,
        "_catalog_specs_for_platform",
        lambda *_a, **_k: [
            type(
                "S",
                (),
                {
                    "key": "image_click",
                    "label": "Image click",
                    "category": "Click Interactions",
                    "action": "click",
                    "selector": "a img, a[href]",
                },
            )(),
            type(
                "S",
                (),
                {
                    "key": "hover",
                    "label": "Hover",
                    "category": "Hover Interactions",
                    "action": "hover",
                    "selector": "a[href]",
                },
            )(),
            type(
                "S",
                (),
                {
                    "key": "hover_zoom",
                    "label": "Hover zoom",
                    "category": "Hover Interactions",
                    "action": "hover",
                    "selector": "img",
                },
            )(),
        ],
    )
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    bucket = [{"platform": "aep_websdk", "url": "edge", "body": "{}"}]
    rows = await runner._run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"image_click", "hover", "hover_zoom"},
        platform="aep_websdk",
    )

    by_key = {r["interaction_filter_key"]: r for r in rows}
    assert set(by_key) >= {"image_click", "hover", "hover_zoom"}
    assert perform_calls["n"] == 1
    assert by_key["hover"]["element_metadata"].get("shared_execution") is True
    assert by_key["hover"]["element_metadata"].get("executed_as_filter_key") == "image_click"
    assert "discovered_not_audited" not in {
        str(r.get("gap_code") or "") for r in rows
    }
