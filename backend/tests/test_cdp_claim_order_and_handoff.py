"""Tests for CDP claim ordering and silent exercised==0 handoff emission."""

from __future__ import annotations

from core.audit.cdp_slice.runner import (
    _BROAD_CLAIM_LAST_KEYS,
    _CLAIM_PRIORITY_KEYS,
    _build_scenario,
    _catalog_specs_for_platform,
    _order_catalog_specs,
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
    ordered = [s.key for s in specs if s.key != "page_load"]
    # page_load is special-cased outside the discrete loop; remaining claim order matters.
    discrete = [s.key for s in specs]
    assert discrete.index("logo_home") < discrete.index("button_click")
    assert discrete.index("hamburger_menu") < discrete.index("button_click")
    assert discrete.index("search") < discrete.index("button_click")
    assert "button_click" in _BROAD_CLAIM_LAST_KEYS
    assert "hamburger_menu" in _CLAIM_PRIORITY_KEYS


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
