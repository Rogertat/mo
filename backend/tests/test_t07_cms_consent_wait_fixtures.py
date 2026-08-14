"""T07 — CMS consent selectors, delayed_miss evidence, fixtures."""

from __future__ import annotations

from core.audit.cdp_slice.runner import (
    _build_scenario,
    _page_load_verdict_with_consent,
)
from core.audit.cdp_slice.runtime import CONSENT_SELECTORS
from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.interaction.discovery.classifier import (
    classify_interaction,
    should_skip_hover_in_cta_prober,
)
from tests.support.detection_fixtures import PAGES_DIR, load_element


def setup_function():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_cms_consent_selectors_present():
    assert "#cky-btn-accept" in CONSENT_SELECTORS
    assert ".cmplz-accept" in CONSENT_SELECTORS
    assert "#cn-accept-cookie" in CONSENT_SELECTORS
    assert "a.cli-plugin-main-button" in CONSENT_SELECTORS


def test_simple_static_fixture_immediate_beacon():
    html = (PAGES_DIR / "page_simple_static.html").read_text(encoding="utf-8")
    assert 'fixture-id" content="page_simple_static"' in html
    assert "pageName=simple%3Ahome" in html
    assert "cky-consent" not in html
    assert "cmp-banner" not in html
    assert 'id="cta-simple"' in html


def test_cms_like_fixture_overlay_and_delay():
    html = (PAGES_DIR / "page_cms_like.html").read_text(encoding="utf-8")
    assert 'fixture-id" content="page_cms_like"' in html
    assert 'id="cky-btn-accept"' in html
    assert "window.cookieyes" in html
    assert "DELAY_MS = 2500" in html
    assert "wp-block-button__link" in html
    assert 'id="cta-cms"' in html


def test_consent_blocked_vs_delayed_miss():
    status, details, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": True, "accepted": False, "vendor": "CookieYes"},
    )
    assert status == "WARN"
    assert blocked == "consent"
    assert "CookieYes" in details

    status2, details2, blocked2 = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={
            "cmp_detected": True,
            "accepted": True,
            "vendor": "CookieYes",
            "recollected": True,
        },
    )
    assert status2 == "FAIL"
    assert blocked2 == "delayed_miss"
    assert "delayed miss" in details2.lower()

    row = _build_scenario(
        platform_id="launch",
        page_url="https://example.com/",
        filter_key="page_load",
        title="Page View",
        category="Page Lifecycle",
        status=status2,
        details=details2,
        evidence=[],
        blocked_reason=blocked2,
        consent_state={"cmp_detected": True, "accepted": True, "vendor": "CookieYes"},
    )
    assert row["gap_code"] == "delayed_miss"
    assert row["finding_type"] == "delayed_miss"
    assert row["blocked_reason"] == "delayed_miss"


def test_cms_wp_menu_cta_not_hover_dropdown():
    meta = load_element("cms_wp_menu_cta")
    key, _, signals = classify_interaction(meta)
    assert key in {"button_click", "text_link"}
    assert key != "hover_dropdown"
    assert should_skip_hover_in_cta_prober(key, signals) is False
    assert "dropdown" in str(meta.get("parent_container") or "").lower()
