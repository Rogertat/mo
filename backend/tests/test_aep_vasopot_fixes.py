"""Fixes from the vasopotweb.netlify.app live diagnosis (2026-07-02, second session).

Pins:
  1. has_web_interaction_link_click no longer counts a declared NON-click subtype (scroll/hover)
     as a link click — the root cause of the prescriptive false-PASS on the 'W' wishlist button.
  2. Prescriptive probes with NO blueprint fall back to the legacy capture verdict on AEP
     (previously: hard FAIL with a fabricated "0 tracking calls" and the click never performed).
  3. enrich_aep_cta_scenario_prescriptive respects the row's classified subtype key and keeps the
     legacy verdict when no contract exists (previously: re-keyed everything to "cta" + forced FAIL).
  4. The detection-phase click sampler skips elements that would navigate the audited page
     (previously: plain-clicked nav links -> landed on shop.html -> false page_load failure).
  5. link_collector picks up RELATIVE hrefs (shop.html) and recognises index.html as logo/home.
  6. Scoped CTA collection also picks up unclassified generic buttons/links by tag.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from core.platform.aep_websdk.xdm_utils import has_web_interaction_link_click


# --------------------------------------------------------------------------------------------- #
# 1. Link-click matcher: declared non-click subtypes never count
# --------------------------------------------------------------------------------------------- #

def test_scroll_event_is_not_a_link_click():
    # vasopotweb 'W' click window contained only this scroll beacon -> must NOT match.
    push = {
        "event": "web.webinteraction.scroll",
        "web": {"webInteraction": {"name": "25% Scroll Depth", "type": "other"}},
    }
    assert has_web_interaction_link_click([push]) is False


def test_hover_event_is_not_a_link_click():
    push = {
        "event": "web.webinteraction.hover",
        "web": {"webInteraction": {"name": "hover", "linkClicks": {"value": 1}}},
    }
    assert has_web_interaction_link_click([push]) is False


def test_linkclicks_event_type_matches():
    assert has_web_interaction_link_click([{"event": "web.webinteraction.linkclicks"}]) is True


def test_custom_event_with_linkclicks_metric_matches():
    push = {
        "event": "myapp.customclick",
        "web": {"webInteraction": {"name": "Buy", "linkClicks": {"value": 1}}},
    }
    assert has_web_interaction_link_click([push]) is True


def test_custom_event_with_webinteraction_but_no_linkclicks_does_not_match():
    push = {"event": "", "web": {"webInteraction": {"name": "something"}}}
    assert has_web_interaction_link_click([push]) is False


# --------------------------------------------------------------------------------------------- #
# 2. No-blueprint fallback (probe layer, AEP only)
# --------------------------------------------------------------------------------------------- #

class _FakeCapture:
    def __init__(self, interaction_count=0, tracking_count=None):
        self.interaction_count = interaction_count
        self.tracking_count = tracking_count if tracking_count is not None else interaction_count
        self.beacons = []
        self.datalayer_pushes = []


def _run_probe(monkeypatch, *, platform, interaction_count):
    import core.interaction.probes.prescriptive_probe as pp
    monkeypatch.setattr(pp, "generate_contract", lambda *a, **k: None)

    async def _fake_capture(page, action, **kwargs):
        await action()
        return _FakeCapture(interaction_count=interaction_count)

    monkeypatch.setattr(pp, "capture_tracking_during", _fake_capture)

    performed = {"clicked": False}

    async def _action():
        performed["clicked"] = True

    scenario = asyncio.run(
        pp.evaluate_probe_interaction(
            object(),
            _action,
            scenario_id="image_click_tracking",
            scenario_title="Image Click Tracking",
            interaction_filter_key="image_click",
            element={"text": "Matt Black"},
            prescriptive_mode=True,
            platform=platform,
            control_label="Matt Black",
        )
    )
    return scenario, performed


def test_aep_no_blueprint_falls_back_to_legacy_pass(monkeypatch):
    scenario, performed = _run_probe(monkeypatch, platform="aep_websdk", interaction_count=2)
    assert performed["clicked"] is True  # the interaction actually ran
    assert scenario["status"] == "PASS"
    assert scenario.get("gap_code") is None
    assert scenario["interaction_filter_key"] == "image_click"


def test_aep_no_blueprint_fallback_fail_keeps_gap_code(monkeypatch):
    scenario, performed = _run_probe(monkeypatch, platform="aep_websdk", interaction_count=0)
    assert performed["clicked"] is True
    assert scenario["status"] == "FAIL"
    assert scenario.get("gap_code") == "no_blueprint"


def test_non_aep_platform_keeps_hard_no_blueprint_fail(monkeypatch):
    scenario, performed = _run_probe(monkeypatch, platform="adobe_launch", interaction_count=2)
    assert performed["clicked"] is False  # unchanged legacy behaviour: no capture on this path
    assert scenario["status"] == "FAIL"
    assert scenario.get("gap_code") == "no_blueprint"


# --------------------------------------------------------------------------------------------- #
# 3. AEP CTA enrich: subtype key respected; no-contract keeps legacy verdict
# --------------------------------------------------------------------------------------------- #

def test_enrich_keeps_classified_subtype_and_legacy_status(monkeypatch):
    import core.interaction.probes.prescriptive_probe as pp
    monkeypatch.setattr(pp, "generate_contract", lambda *a, **k: None)
    scenario = {
        "scenario_id": "aep_cta_1",
        "scenario_title": "AEP Button Click - W",
        "interaction_filter_key": "card_click",
        "status": "WARN",
        "evidence": [],
    }
    linkclick_body = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"W","linkClicks":{"value":1}}}}}]}'
    )
    out = pp.enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="W",
        aep_hits=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": linkclick_body}],
        platform="aep_websdk",
    )
    assert out["interaction_filter_key"] == "card_click"  # NOT re-keyed to "cta"
    assert out["status"] == "WARN"  # legacy verdict preserved, not forced FAIL


def test_enrich_no_contract_fail_row_gets_gap_annotation(monkeypatch):
    import core.interaction.probes.prescriptive_probe as pp
    monkeypatch.setattr(pp, "generate_contract", lambda *a, **k: None)
    scenario = {
        "scenario_id": "aep_cta_2",
        "scenario_title": "AEP Button Click - X",
        "interaction_filter_key": "card_click",
        "status": "FAIL",
        "evidence": [],
    }
    out = pp.enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="X",
        aep_hits=[
            {
                "url": "https://edge.adobedc.net/ee/va6/v1/interact",
                "post_data": (
                    '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
                    '"web":{"webInteraction":{"name":"X","linkClicks":{"value":1}}}}}]}'
                ),
            }
        ],
        platform="aep_websdk",
    )
    assert out["gap_code"] == "no_blueprint"
    assert out["status"] == "FAIL"


def test_enrich_falls_back_to_generic_cta_contract(monkeypatch):
    import core.interaction.probes.prescriptive_probe as pp
    calls = []

    def _contract(key, platform, element, **kwargs):
        calls.append(key)
        return None  # none for the subtype AND for cta -> annotate-only path

    monkeypatch.setattr(pp, "generate_contract", _contract)
    scenario = {
        "scenario_id": "aep_cta_3",
        "scenario_title": "AEP Button Click - Y",
        "interaction_filter_key": "card_click",
        "status": "PASS",
        "evidence": [],
    }
    linkclick_body = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"Y","linkClicks":{"value":1}}}}}]}'
    )
    pp.enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="Y",
        aep_hits=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": linkclick_body}],
        platform="aep_websdk",
    )
    assert calls == ["card_click", "button_click"]  # tried the subtype, then the generic click contract


# --------------------------------------------------------------------------------------------- #
# 4. Detection click sampler: navigation guard
# --------------------------------------------------------------------------------------------- #

class _FakeEl:
    def __init__(self, meta):
        self._meta = meta

    async def evaluate(self, script):
        return self._meta


def _navigates(meta):
    from core.audit.engines.aep import _element_navigates_document

    return asyncio.run(_element_navigates_document(_FakeEl(meta)))


def test_real_href_anchor_navigates():
    assert _navigates({"tag": "a", "href": "shop.html", "type": "", "inForm": False}) is True
    assert _navigates({"tag": "a", "href": "/shop", "type": "", "inForm": False}) is True
    assert _navigates({"tag": "a", "href": "https://x.com/", "type": "", "inForm": False}) is True


def test_hash_and_js_anchors_do_not_navigate():
    assert _navigates({"tag": "a", "href": "#top", "type": "", "inForm": False}) is False
    assert _navigates({"tag": "a", "href": "javascript:void(0)", "type": "", "inForm": False}) is False
    assert _navigates({"tag": "a", "href": "", "type": "", "inForm": False}) is False


def test_buttons():
    assert _navigates({"tag": "button", "href": "", "type": "submit", "inForm": True}) is True
    assert _navigates({"tag": "button", "href": "", "type": "", "inForm": True}) is True  # default submit
    assert _navigates({"tag": "button", "href": "", "type": "button", "inForm": True}) is False
    assert _navigates({"tag": "button", "href": "", "type": "", "inForm": False}) is False


# --------------------------------------------------------------------------------------------- #
# 5. link_collector: relative hrefs + index.html logo rule
# --------------------------------------------------------------------------------------------- #

def test_logo_home_recognises_relative_index():
    from core.interaction.discovery.collectors.link_collector import _is_probable_logo_home

    assert _is_probable_logo_home("index.html", "VasoPot", "header_nav") is True
    assert _is_probable_logo_home("https://x.com/index.html", "Brand", "header_nav") is True
    assert _is_probable_logo_home("shop.html", "SHOP", "header_nav") is False
    assert _is_probable_logo_home("index.html", "VasoPot", "body") is False
    # Plain nav "Home" is text_link, not logo — unless logo chrome is present.
    assert _is_probable_logo_home("index.html", "Home", "header_nav") is False
    assert _is_probable_logo_home("/", "Home", "header_nav") is False
    assert (
        _is_probable_logo_home(
            "index.html",
            "Xera Bank — Home",
            "header_nav",
            "logo-link",
        )
        is True
    )
    assert _is_probable_logo_home("/", "", "header_nav", "site-logo") is True
    # Footer brand logo with logo* class must still be logo_home.
    assert (
        _is_probable_logo_home(
            "index.html",
            "XeraBANK",
            "footer",
            "logo-link",
        )
        is True
    )
    assert _is_probable_logo_home("index.html", "XeraBANK", "footer", "logo-text") is True
    assert _is_probable_logo_home("index.html", "Products", "footer") is False


def test_logo_class_token_classifies_footer_logo():
    from core.interaction.discovery.gtm_click_segregation import (
        classify_gtm_click_interaction,
        class_has_logo_pattern,
        class_has_search_pattern,
    )

    assert class_has_logo_pattern("logo-link") is True
    assert class_has_logo_pattern("logo_home") is True
    assert class_has_logo_pattern("site-logo") is True
    assert class_has_logo_pattern("brand_logo") is True
    assert class_has_logo_pattern("custom-logo-link") is True
    assert class_has_logo_pattern("logo") is True
    assert class_has_logo_pattern("nav-link home-link") is False
    assert class_has_logo_pattern("dialog") is False

    assert class_has_search_pattern("search-toggle") is True
    assert class_has_search_pattern("site-search") is True
    assert class_has_search_pattern("search_panel") is True
    assert class_has_search_pattern("btn-primary") is False
    assert class_has_search_pattern("research-link") is False

    key, _conf, signals = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "index.html",
            "class": "logo-link",
            "text": "XeraBANK",
            "placement_id": "footer",
            "link_kind": "text_link",
        }
    )
    assert key == "logo_home"
    assert signals.get("rule") == "logo_home"

    key2, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "index.html",
            "class": "brand_logo footer-brand",
            "text": "XeraBANK",
            "placement_id": "footer",
        }
    )
    assert key2 == "logo_home"


def test_search_toggle_classifies_as_search_not_button():
    from core.interaction.discovery.classifier import classify_interaction

    key, conf, signals = classify_interaction(
        {
            "tag": "button",
            "class": "search-toggle",
            "aria_label": "Open search",
            "text": "Open search",
            "placement_id": "header_nav",
        }
    )
    assert key == "search"
    assert signals.get("rule") == "search_class"
    # Class-token heuristics are demoted (Phase 2); typed interaction_kind stays high.
    assert conf <= 0.6

    key2, conf2, signals2 = classify_interaction(
        {
            "tag": "button",
            "class": "btn btn-primary",
            "interaction_kind": "search",
            "text": "Search",
        }
    )
    assert key2 == "search"
    assert signals2.get("rule") in {"search_class", "explicit_interaction_kind", "interaction_kind_filter_key"}
    assert conf2 >= 0.9


def test_nav_dropdown_toggle_classifies_as_hover_dropdown():
    from core.interaction.discovery.classifier import classify_interaction
    from core.interaction.discovery.gtm_click_segregation import class_has_dropdown_pattern

    assert class_has_dropdown_pattern("nav-dropdown-toggle") is True
    assert class_has_dropdown_pattern("nav-dropdown") is True
    assert class_has_dropdown_pattern("dropdown-menu") is True
    assert class_has_dropdown_pattern("btn-primary") is False

    key, conf, signals = classify_interaction(
        {
            "tag": "button",
            "class": "nav-dropdown-toggle",
            "aria_haspopup": "true",
            "text": "Products",
            "placement_id": "header_nav",
        }
    )
    assert key == "hover_dropdown"
    assert signals.get("rule") == "dropdown_class"
    # Class-token heuristics are demoted (Phase 2).
    assert conf <= 0.6

    # Inner menu destination links stay text links (no dropdown class on the <a>).
    key2, _, signals2 = classify_interaction(
        {
            "tag": "a",
            "href": "products.html#savings",
            "text": "Savings Account",
            "link_kind": "text_link",
            "placement_id": "header_nav",
        }
    )
    assert key2 == "text_link"


def test_link_selector_matches_any_href():
    from core.interaction.discovery.collectors.link_collector import (
        LINK_SELECTOR,
        _SKIP_HREF_SCHEMES,
    )

    assert LINK_SELECTOR == "a[href]"
    assert "javascript:" in _SKIP_HREF_SCHEMES and "mailto:" in _SKIP_HREF_SCHEMES


# --------------------------------------------------------------------------------------------- #
# 6. Scoped CTA collection picks up unclassified generic clicks by tag
# --------------------------------------------------------------------------------------------- #

class _FakeLocator:
    def __init__(self):
        self.first = self

    async def count(self):
        return 1

    async def is_visible(self):
        return True


class _FakePage:
    def locator(self, selector):
        return _FakeLocator()


def _collect(inventory, filter_keys):
    from core.interaction.probes.inventory_utils import collect_cta_locators_from_inventory

    return asyncio.run(
        collect_cta_locators_from_inventory(_FakePage(), inventory, filter_keys=filter_keys)
    )


UNCLASSIFIED_BUTTON = {
    "interaction_filter_key": None,
    "element": {"tag": "button", "selector": "button.btn", "text": "SHOP COLLECTION"},
    "element_metadata": {},
    "discovery_id": "d1",
}
UNCLASSIFIED_ANCHOR = {
    "interaction_filter_key": None,
    "element": {"tag": "a", "selector": "a.nav-link", "href": "shop.html", "text": "SHOP"},
    "element_metadata": {},
    "discovery_id": "d2",
}
CLASSIFIED_CARD = {
    "interaction_filter_key": "card_click",
    "element": {"tag": "button", "selector": "button.wishlist-btn", "text": "W"},
    "element_metadata": {},
    "discovery_id": "d3",
}


def test_scoped_button_click_picks_up_unclassified_buttons():
    pairs = _collect([UNCLASSIFIED_BUTTON, UNCLASSIFIED_ANCHOR, CLASSIFIED_CARD], ["button_click"])
    ids = [p[1].get("discovery_id") for p in pairs]
    assert "d1" in ids and "d2" not in ids and "d3" not in ids


def test_scoped_text_link_picks_up_unclassified_anchors():
    pairs = _collect([UNCLASSIFIED_BUTTON, UNCLASSIFIED_ANCHOR], ["text_link"])
    ids = [p[1].get("discovery_id") for p in pairs]
    assert ids == ["d2"]


def test_scoped_click_family_picks_up_all_unclassified():
    # the `cta` umbrella was retired (c4e7a745): the click family scope is button_click+text_link
    pairs = _collect([UNCLASSIFIED_BUTTON, UNCLASSIFIED_ANCHOR, CLASSIFIED_CARD], ["button_click", "text_link"])
    ids = [p[1].get("discovery_id") for p in pairs]
    assert "d1" in ids and "d2" in ids and "d3" not in ids


def test_scoped_specific_keys_still_match_classified_items():
    pairs = _collect([CLASSIFIED_CARD, UNCLASSIFIED_BUTTON], ["card_click"])
    ids = [p[1].get("discovery_id") for p in pairs]
    assert ids == ["d3"]


def test_no_duplicates_when_scope_has_generic_and_specific():
    pairs = _collect([UNCLASSIFIED_BUTTON, CLASSIFIED_CARD], ["cta", "button_click", "card_click"])
    ids = [p[1].get("discovery_id") for p in pairs]
    assert sorted(ids) == ["d1", "d3"]


# --------------------------------------------------------------------------------------------- #
# 7. Ambiguous selectors disambiguate by href (same-card-clicked-4x noise)
# --------------------------------------------------------------------------------------------- #

class _CountingLocator:
    def __init__(self, n):
        self._n = n
        self.first = self

    async def count(self):
        return self._n

    async def is_visible(self):
        return True


class _AmbiguousPage:
    """a.category-card matches 4 elements; the href-scoped selector matches exactly 1."""

    def __init__(self):
        self.requested = []

    def locator(self, selector):
        self.requested.append(selector)
        if "[href=" in selector:
            return _CountingLocator(1)
        return _CountingLocator(4)


def test_ambiguous_selector_disambiguates_by_href():
    from core.interaction.probes.inventory_utils import resolve_locator_from_discovery

    page = _AmbiguousPage()
    item = {
        "element": {
            "tag": "a",
            "selector": "a.category-card",
            "href": "/shop?search=planters",
        }
    }
    asyncio.run(resolve_locator_from_discovery(page, item))
    assert 'a.category-card[href="/shop?search=planters"]' in page.requested


def test_unique_selector_needs_no_href_disambiguation():
    from core.interaction.probes.inventory_utils import resolve_locator_from_discovery

    class _UniquePage(_AmbiguousPage):
        def locator(self, selector):
            self.requested.append(selector)
            return _CountingLocator(1)

    page = _UniquePage()
    item = {"element": {"tag": "a", "selector": "a#nav-logo", "href": "index.html"}}
    asyncio.run(resolve_locator_from_discovery(page, item))
    assert page.requested == ["a#nav-logo"]
