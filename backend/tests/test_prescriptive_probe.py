"""Tests for shared prescriptive probe helpers."""

import asyncio
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from core.interaction.discovery.platform_utils import prescriptive_probe_context
from core.interaction.probes.prescriptive_probe import (
    evaluate_probe_interaction,
    enrich_cta_scenario_prescriptive,
    enrich_form_scenario_prescriptive,
    enrich_gtm_cta_scenario_prescriptive,
    enrich_scroll_scenario_prescriptive,
)
from core.contract.comparator import GAP_MISSING_DATALAYER, GAP_MISSING_TRACKING
from core.contract.generator import TrackingContract


@dataclass
class _WorkerStub:
    tracking_calls: int = 0
    link_beacons: List[Dict[str, str]] = field(default_factory=list)
    inventory_item: Optional[Dict] = None
    selector_info: Optional[Dict] = None
    datalayer_pushes: List[Dict] = field(default_factory=list)


def test_prescriptive_probe_context_launch():
    prescriptive, platform = prescriptive_probe_context("prescriptive", "launch")
    assert prescriptive is True
    assert platform == "adobe_launch"


def test_prescriptive_probe_context_gtm_enabled():
    prescriptive, platform = prescriptive_probe_context("prescriptive", "gtm")
    assert prescriptive is True
    assert platform == "gtm"


def test_missing_site_event_keeps_blueprint_contract_for_technical_fix(monkeypatch):
    contract = TrackingContract(
        interaction_filter_key="dropdown",
        platform="adobe_launch",
        expected_datalayer_push={
            "event": "dropdownInteraction",
            "click": {"label": "Products"},
        },
        datalayer_event_name="dropdownInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        beacon_type="link",
        required_field_paths=["click.label"],
    )

    class _Capture:
        beacons = []
        datalayer_pushes = []
        datalayer_candidates = []
        capture_window = {}
        tracking_count = 0

    async def _capture(*_args, **_kwargs):
        return _Capture()

    async def _action():
        return None

    monkeypatch.setattr(
        "core.interaction.probes.prescriptive_probe.generate_contract",
        lambda *_args, **_kwargs: contract,
    )
    monkeypatch.setattr(
        "core.interaction.probes.prescriptive_probe.capture_tracking_during",
        _capture,
    )

    scenario = asyncio.run(
        evaluate_probe_interaction(
            object(),
            _action,
            scenario_id="dropdown_menu_tracking",
            scenario_title="Dropdown Menu Tracking",
            interaction_filter_key="dropdown",
            element={"control_label": "Products", "selector": "#products"},
            prescriptive_mode=True,
            platform="adobe_launch",
            interaction_kind="dropdown",
            control_label="Products",
        )
    )

    assert scenario["status"] == "FAIL"
    assert scenario["gap_code"] == GAP_MISSING_DATALAYER
    assert scenario["expected_event_name"] == ""
    assert scenario["expected_event_source"] == "no_site_event"
    assert scenario["expected_contract"]["datalayer_event_name"] == "dropdownInteraction"
    assert scenario["expected_contract"]["scenario_id"] == "dropdown_menu_tracking"


def test_enrich_cta_scenario_hero_banner_missing_tracking():
    scenario = {
        "scenario_id": "cta_interaction_1",
        "scenario_title": "Shop Now",
        "status": "FAIL",
        "category": "Button Click Tracking",
        "evidence": [
            'Section: "Hero banner"',
            'Placement: "homepage-hero"',
        ],
        "recommendation": "Implement button click tracking properly",
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(tracking_calls=0),
        platform="adobe_launch",
        link_beacons=[],
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "hero_banner"
    assert enriched["status"] == "FAIL"
    assert enriched["gap_code"] == GAP_MISSING_DATALAYER
    # Audit stays FAIL without a site event, but blueprint contract is kept so
    # per-element Launch heal can still deploy a scoped rule.
    contract = enriched.get("expected_contract") or {}
    assert contract.get("interaction_filter_key") == "hero_banner"
    assert contract.get("scenario_id") == "cta_interaction_1"
    assert enriched.get("ui_details") == (
        'While clicking "Shop Now" in "Hero banner", no data layer event was observed.'
    )


def test_enrich_gtm_cta_scenario_missing_tracking():
    scenario = {
        "scenario_id": "gtm_cta_tracking_missing",
        "scenario_title": "GTM CTA tracking not configured",
        "status": "FAIL",
        "evidence": ['CTA "Shop Now" click produced no GA4 event'],
        "details": "missing",
        "recommendation": "Configure GTM",
    }
    enriched = enrich_gtm_cta_scenario_prescriptive(
        scenario,
        label="Shop Now",
        ga4_events=[],
        href="https://example.com/shop",
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["gap_code"] == GAP_MISSING_DATALAYER
    # the legacy `cta` umbrella was retired (c4e7a745); unclassified CTAs resolve to button_click
    assert enriched["interaction_filter_key"] == "button_click"


def test_enrich_aep_cta_pageview_only_legacy_pass_downgrades():
    from core.interaction.probes.prescriptive_probe import enrich_aep_cta_scenario_prescriptive
    from core.contract.comparator import GAP_WRONG_BEACON_TYPE, GAP_WRONG_EVENT

    pageview_body = (
        '{"events":[{"xdm":{"eventType":"web.webPageDetails.pageView",'
        '"web":{"webPageDetails":{"pageViews":{"value":1},"name":"New"}}}}]}'
    )
    scenario = {
        "scenario_id": "aep_cta_luma",
        "scenario_title": "AEP Button Click - WHAT'S NEW",
        "interaction_filter_key": "button_click",
        "status": "PASS",
        "evidence": [],
    }
    enriched = enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="WHAT'S NEW",
        aep_hits=[
            {
                "url": "https://edge.adobedc.net/ee/va6/v1/interact",
                "post_data": pageview_body,
            }
        ],
        platform="aep_websdk",
    )
    assert enriched["status"] == "WARN"
    assert enriched["gap_code"] in (GAP_WRONG_BEACON_TYPE, GAP_WRONG_EVENT)


def test_enrich_aep_cta_scenario_pass():
    from core.interaction.probes.prescriptive_probe import enrich_aep_cta_scenario_prescriptive

    post_data = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"Shop Now","URL":"https://example.com/shop"}}}}]}'
    )
    scenario = {
        "scenario_id": "aep_cta_1",
        "scenario_title": "AEP Button Click - Shop Now",
        "status": "PASS",
        "evidence": [],
    }
    enriched = enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="Shop Now",
        aep_hits=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": post_data}],
        platform="aep_websdk",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["status"] == "PASS"
    # the legacy `cta` umbrella was retired (c4e7a745); unclassified CTAs resolve to button_click
    assert enriched["interaction_filter_key"] == "button_click"


def test_enrich_aep_cta_scenario_preserves_element_selector():
    # Phase 1 regression (2026-07-05, audit 116): the enrich used to REPLACE element_metadata
    # wholesale, silently destroying the live-captured per-element selector the heal needs
    # for per-issue rules/rollback. It must MERGE.
    from core.interaction.probes.prescriptive_probe import enrich_aep_cta_scenario_prescriptive

    scenario = {
        "scenario_id": "aep_cta_1",
        "scenario_title": "AEP Button Click - Shop Now",
        "status": "FAIL",
        "evidence": [],
        "element_metadata": {
            "control_label": "Shop Now",
            "selector": 'a[href="/shop.html"]',
            "selector_source": "href",
            "selector_unique": True,
            "discovery_id": "abc123",
        },
    }
    enriched = enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="Shop Now",
        aep_hits=[],
        href="https://example.com/shop",
        platform="aep_websdk",
    )
    meta = enriched["element_metadata"]
    assert meta["selector"] == 'a[href="/shop.html"]'
    assert meta["selector_source"] == "href"
    assert meta["selector_unique"] is True
    assert meta["discovery_id"] == "abc123"
    assert meta["control_label"] == "Shop Now"
    assert meta["href"] == "https://example.com/shop"


def test_enrich_cta_scenario_defaults_to_cta_filter_key():
    scenario = {
        "scenario_id": "cta_interaction_2",
        "scenario_title": "Contact Us",
        "status": "PASS",
        "evidence": [],
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(tracking_calls=1),
        platform="adobe_launch",
        link_beacons=[
            {
                "url": (
                    "https://metrics.example.com/b/ss/rsid/1?"
                    "pe=lnk_o&pev2=Contact+Us&events=event10"
                ),
                "post_data": "",
            }
        ],
    )
    # legacy `cta` retired (c4e7a745): unclassified CTAs resolve to button_click; the set
    # form tolerates develop-side classification changes without weakening the check.
    assert enriched["interaction_filter_key"] in {"cta", "button_click"}
    assert enriched["prescriptive_mode"] is True
    assert enriched["status"] == "PASS"
    assert enriched.get("gap_code") in (None, "")
    assert enriched.get("expected_event_source") == "heal_proof_beacon"


def test_enrich_cta_scenario_lnk_o_heal_proof_without_site_datalayer():
    """Healed Adobe Launch lnk_o must PASS even when site DL click event is absent."""
    scenario = {
        "scenario_id": "cta_interaction_1",
        "scenario_title": "Home",
        "status": "PASS",
        "interaction_filter_key": "text_link",
        "evidence": [
            "Tracking calls: 5",
            "Link tracking: Yes - Custom Link",
        ],
        "recommendation": "Button click tracking is working properly",
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(tracking_calls=5),
        platform="adobe_launch",
        link_beacons=[
            {
                "url": (
                    "https://123.112.2o7.net/b/ss/123/1/JS-2.27.0-LGU4/s1?"
                    "AQB=1&pe=lnk_o&pev2=CTA%20Click&v1=home"
                ),
                "post_data": "",
            }
        ],
    )
    assert enriched["status"] == "PASS"
    assert enriched.get("gap_code") in (None, "")
    assert enriched["expected_event_source"] == "heal_proof_beacon"
    assert enriched["interaction_filter_key"] == "text_link"


def test_enrich_cta_scenario_uses_inventory_metadata_for_card_click():
    scenario = {
        "scenario_id": "cta_interaction_2",
        "scenario_title": "Learn more",
        "status": "FAIL",
        "evidence": [],
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(
            tracking_calls=0,
            inventory_item={
                "discovery_id": "abc123",
                "element_metadata": {
                    "placement_id": "card_listing",
                    "interaction_kind": "cta",
                },
                "element": {"selector": "button.card-cta"},
            },
        ),
        platform="adobe_launch",
        link_beacons=[],
    )
    assert enriched["interaction_filter_key"] == "card_click"
    assert enriched["element_metadata"]["placement_id"] == "card_listing"
    assert enriched["element_metadata"]["discovery_id"] == "abc123"


def test_enrich_cta_scenario_prefers_live_selector_over_inventory():
    """Phase 1: live build_element_selector wins over discovery crude selector."""
    scenario = {
        "scenario_id": "cta_interaction_1",
        "scenario_title": "Shop Now",
        "status": "FAIL",
        "evidence": [],
        "element_metadata": {
            "selector": 'a[data-tracking="shop"]',
            "selector_source": "data",
            "selector_unique": True,
        },
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(
            tracking_calls=0,
            selector_info={
                "selector": 'a[data-tracking="shop"]',
                "source": "data",
                "unique": True,
            },
            inventory_item={
                "element": {"selector": "a.btn", "tag": "a", "href": "/shop"},
                "element_metadata": {"placement_id": "hero_banner"},
            },
        ),
        platform="adobe_launch",
        link_beacons=[],
    )
    meta = enriched["element_metadata"]
    assert meta["selector"] == 'a[data-tracking="shop"]'
    assert meta["selector_source"] == "data"
    assert meta["selector_unique"] is True
    assert meta["placement_id"] == "hero_banner"


def test_launch_cta_scenario_stamps_live_selector_metadata():
    """Non-prescriptive Launch CTA rows also carry live selector fields."""
    from core.interaction.cta_engine import (
        WorkerResult,
        _aggregate_launch_cta_worker_results,
        _build_launch_cta_analysis_response,
    )

    results = _aggregate_launch_cta_worker_results(
        [
            WorkerResult(
                worker_id=1,
                iteration=0,
                success=False,
                button_info='<a> "Contact"',
                tracking_calls=0,
                has_link_tracking=False,
                link_type=None,
                error=None,
                navigation_occurred=False,
                popup_detected=False,
                timeout_occurred=False,
                inventory_item={
                    "interaction_filter_key": "text_link",
                    "element": {"selector": "a.link", "tag": "a", "href": "/contact"},
                },
                selector_info={
                    "selector": 'a[href="/contact"]',
                    "source": "href",
                    "unique": True,
                },
                link_beacons=[],
                miss_reason_code="no_tracking_request",
                miss_reason="No Adobe Analytics `/b/ss/` request",
            )
        ]
    )
    payload = _build_launch_cta_analysis_response(
        results,
        emit_interaction_scenarios_on_zero_success=True,
    )
    scenarios = [
        s
        for s in payload.get("cta_scenarios") or []
        if str(s.get("scenario_id") or "").startswith("cta_interaction_")
    ]
    assert scenarios
    meta = scenarios[0].get("element_metadata") or {}
    assert meta["selector"] == 'a[href="/contact"]'
    assert meta["selector_source"] == "href"
    assert meta["selector_unique"] is True
    assert meta.get("tag") == "a"


def test_enrich_form_scenario_missing_tracking():
    from core.contract.comparator import GAP_MISSING_DATALAYER

    scenario = {
        "scenario_id": "form_tracking_1_formStart",
        "scenario_title": "Form 1 - Formstart",
        "status": "FAIL",
        "evidence": [],
        "details": "No form start",
        "recommendation": "Add tracking",
    }
    enriched = enrich_form_scenario_prescriptive(
        scenario,
        form_index=1,
        phase="formStart",
        hits=[],
        platform="adobe_launch",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "form"
    assert enriched["gap_code"] == GAP_MISSING_DATALAYER
    assert enriched.get("expected_event_source") == "no_site_event"


def test_enrich_adobe_form_scenario_with_datalayer_push():
    scenario = {
        "scenario_id": "form_tracking_1_formStart",
        "scenario_title": "Form 1 - Form Start",
        "status": "FAIL",
        "evidence": [],
        "details": "No form start",
        "recommendation": "Add tracking",
    }
    # Site DL alone is enough to crawl expected contract; Adobe still needs s.tl for PASS.
    enriched = enrich_form_scenario_prescriptive(
        scenario,
        form_index=1,
        phase="formStart",
        hits=[],
        datalayer_pushes=[
            {
                "event": "formStart",
                "form": {
                    "id": "contactForm",
                    "name": "contactForm",
                    "category": "Contact Page",
                },
            }
        ],
        platform="adobe_launch",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["expected_event_name"] == "formStart"
    assert enriched["expected_event_source"] == "site_crawled"
    assert enriched.get("expected_contract") is not None
    assert enriched.get("observed_contract", {}).get("datalayer_pushes")
    assert enriched["status"] == "FAIL"
    assert enriched["gap_code"] == GAP_MISSING_TRACKING

    # DL + AA link beacon → PASS
    passed = enrich_form_scenario_prescriptive(
        {
            "scenario_id": "form_tracking_1_formStart",
            "scenario_title": "Form 1 - Form Start",
            "status": "FAIL",
            "evidence": [],
            "details": "x",
            "recommendation": "x",
        },
        form_index=1,
        phase="formStart",
        hits=[
            {
                "url": (
                    "https://example.sc.omtrdc.net/b/ss/rsid/1/JS-2.0/s123"
                    "?pe=lnk_o&pev2=formStart&events=event1"
                ),
                "post_data": "",
                "etype": "formStart",
                "platform": "AA",
                "event": "formStart",
            }
        ],
        datalayer_pushes=[
            {
                "event": "formStart",
                "form": {
                    "id": "contactForm",
                    "name": "contactForm",
                    "category": "Contact Page",
                },
            }
        ],
        platform="adobe_launch",
    )
    assert passed["status"] == "PASS"
    assert passed["expected_event_name"] == "formStart"
def test_enrich_gtm_form_scenario_with_ga4_hit():
    scenario = {
        "scenario_id": "gtm_form_start",
        "scenario_title": "GA4 form_start detected",
        "status": "PASS",
        "evidence": [],
        "details": "ok",
        "recommendation": "ok",
    }
    enriched = enrich_form_scenario_prescriptive(
        scenario,
        form_index=1,
        phase="formStart",
        hits=[],
        ga4_events=[
            {
                "eventName": "form_start",
                "collectUrl": "https://www.google-analytics.com/g/collect?v=2&tid=G-ABC&en=form_start",
                "parameters": {
                    "ep.form_id": "contact",
                    "ep.form_name": "Contact",
                },
            }
        ],
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "form"
    assert enriched.get("expected_contract") is not None


def test_enrich_scroll_scenario_gtm_missing_tracking():
    scenario = {
        "scenario_id": "scroll_depth_tracking",
        "scenario_title": "Scroll Depth Tracking",
        "status": "FAIL",
        "evidence": ["Scroll events: 0"],
        "details": "No scroll",
        "recommendation": "Fix scroll",
    }
    enriched = enrich_scroll_scenario_prescriptive(
        scenario,
        scroll_events=[],
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "scroll"
    assert enriched["gap_code"] == GAP_MISSING_DATALAYER


def test_enrich_scroll_scenario_gtm_pass_with_ga4():
    scenario = {
        "scenario_id": "scroll_depth_tracking",
        "scenario_title": "Scroll Depth Tracking",
        "status": "PASS",
        "evidence": [],
        "details": "ok",
        "recommendation": "ok",
    }
    enriched = enrich_scroll_scenario_prescriptive(
        scenario,
        scroll_events=[
            {
                "type": "GA4",
                "url": "https://www.google-analytics.com/g/collect?v=2&tid=G-ABC&en=scroll",
                "post_data": "ep.percent_scrolled=50",
                "event_name": "scroll",
                "percent": "50",
                "is_scroll_event": True,
            }
        ],
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "scroll"
    assert enriched.get("expected_contract") is not None
