"""Tests for GTM and AEP prescriptive comparator paths."""

import json

from core.contract.blueprint.defaults import PLATFORM_AEP_WEBSDK, PLATFORM_GTM
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.comparator import (
    GAP_DUPLICATE_TRACKING,
    GAP_MISSING_FIELD,
    GAP_MISSING_TRACKING,
    GAP_WRONG_EVENT,
    build_observed_tracking,
    compare,
)
from core.contract.generator import generate_contract_from_blueprint


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _blueprint_contract(platform: str, key: str):
    from core.contract.blueprint.defaults import default_tracking_blueprint_rows

    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows[(platform, key)]))
    return generate_contract_from_blueprint(
        blueprint,
        {"text": "Shop Now", "href": "https://example.com/shop"},
    )


def test_compare_gtm_missing_tracking():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    result = compare(contract, build_observed_tracking())
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING


def test_compare_gtm_pass_with_datalayer():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    observed = build_observed_tracking(
        datalayer_pushes=[
            {"event": "cta_click", "link_text": "Shop Now", "link_url": "https://example.com/shop"},
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_gtm_pass_with_ga4_collect():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    ga4_url = "https://www.google-analytics.com/g/collect?en=cta_click&ep.link_text=Shop+Now"
    observed = build_observed_tracking(beacons=[{"url": ga4_url, "post_data": ""}])
    result = compare(contract, observed)
    assert result.status == "PASS"


def test_compare_gtm_wrong_event():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    # Site-crawled contracts supply the expected event; blueprints leave it empty.
    contract.datalayer_event_name = "cta_click"
    observed = build_observed_tracking(
        datalayer_pushes=[{"event": "page_view", "page_location": "https://example.com"}],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_WRONG_EVENT


def test_compare_gtm_pass_with_internalcampaignclick_collect():
    contract = _blueprint_contract(PLATFORM_GTM, "card_click")
    ga4_url = (
        "https://www.google-analytics.com/g/collect?"
        "v=2&en=internalcampaignClick&dl=https%3A%2F%2Fxerabankaep.xerago.com%2Fabout.html"
    )
    observed = build_observed_tracking(beacons=[{"url": ga4_url, "post_data": ""}])
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_gtm_multiple_distinct_click_events_still_pass():
    """Different click proof names in one window are not same-event duplicates."""
    contract = _blueprint_contract(PLATFORM_GTM, "card_click")
    observed = build_observed_tracking(
        beacons=[
            {
                "url": "https://www.google-analytics.com/g/collect?en=internalcampaignClick",
                "post_data": "",
            },
            {
                "url": "https://www.google-analytics.com/g/collect?en=banner_click",
                "post_data": "",
            },
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_gtm_duplicate_exact_click_events_are_mistracked():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    observed = build_observed_tracking(
        datalayer_pushes=[
            {"event": "cta_click", "link_text": "A", "link_url": "https://example.com/a"},
            {"event": "cta_click", "link_text": "B", "link_url": "https://example.com/b"},
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_DUPLICATE_TRACKING


def test_compare_gtm_missing_field():
    contract = _blueprint_contract(PLATFORM_GTM, "button_click")
    observed = build_observed_tracking(
        datalayer_pushes=[{"event": "cta_click", "link_url": "https://example.com"}],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_FIELD


def test_compare_gtm_multiple_form_events_pass_not_duplicate():
    """Multiple formLoad/formStart hits (e.g. two forms on page) must stay Accurate."""
    from core.contract.generator import TrackingContract

    contract = TrackingContract(
        interaction_filter_key="form",
        platform=PLATFORM_GTM,
        expected_datalayer_push={"event": "formLoad"},
        datalayer_event_name="formLoad",
        datalayer_root="",
        event_trigger_type="load",
        required_field_paths=[],
    )
    observed = build_observed_tracking(
        datalayer_pushes=[
            {"event": "formLoad", "ep.formName": "Newsletter Form"},
            {"event": "formLoad", "ep.formName": "Contact Form"},
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_gtm_multiple_page_view_events_warn_duplicate():
    from core.contract.generator import TrackingContract

    contract = TrackingContract(
        interaction_filter_key="page_load",
        platform=PLATFORM_GTM,
        expected_datalayer_push={"event": "page_view"},
        datalayer_event_name="page_view",
        datalayer_root="",
        event_trigger_type="load",
        required_field_paths=[],
    )
    observed = build_observed_tracking(
        datalayer_pushes=[
            {"event": "page_view", "page_location": "https://example.com/a"},
            {"event": "page_view", "page_location": "https://example.com/b"},
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_DUPLICATE_TRACKING


def test_compare_aep_link_click_pass():
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "cta")
    post_data = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"Shop Now","URL":"https://example.com/shop"}}}}]}'
    )
    observed = build_observed_tracking(
        beacons=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": post_data}],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"


def test_compare_aep_missing_tracking():
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "click_phone")
    result = compare(contract, build_observed_tracking())
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING


def test_compare_aep_pageview_only_not_pass():
    """Luma-style: click navigates and only web.webPageDetails.pageView fires — Dark Data."""
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "cta")
    pageview_body = (
        '{"events":[{"xdm":{"eventType":"web.webPageDetails.pageView",'
        '"web":{"webPageDetails":{"pageViews":{"value":1},"name":"Shop"}}}}]}'
    )
    observed = build_observed_tracking(
        beacons=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": pageview_body}],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code in (GAP_MISSING_TRACKING, GAP_WRONG_EVENT)


def test_compare_aep_pageview_with_empty_webinteraction_not_pass():
    """Prescriptive path must not PASS on any webInteraction dict without linkClicks."""
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "cta")
    body = (
        '{"events":[{"xdm":{"eventType":"web.webPageDetails.pageView",'
        '"web":{"webPageDetails":{"pageViews":{"value":1}},'
        '"webInteraction":{"name":"Shop Now","URL":"https://example.com"}}}}]}'
    )
    observed = build_observed_tracking(
        beacons=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": body}],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"


def test_compare_aep_batched_pageview_linkclick_passes_not_duplicate():
    """Batched pageView+linkClick in one /ee body must stay Accurate (not mistracked duplicate)."""
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "cta")
    post_data = json.dumps({
        "events": [
            {
                "xdm": {
                    "eventType": "web.webPageDetails.pageView",
                    "web": {"webPageDetails": {"pageViews": {"value": 1}}},
                }
            },
            {
                "xdm": {
                    "eventType": "web.webinteraction.linkClicks",
                    "web": {
                        "webInteraction": {
                            "name": "Know More",
                            "URL": "https://example.com/know-more",
                            "linkClicks": {"value": 1},
                        }
                    },
                }
            },
        ]
    })
    observed = build_observed_tracking(
        beacons=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": post_data}],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_aep_two_distinct_linkclick_bodies_are_mistracked_duplicate():
    """Two /ee bodies for one click are Mistracked (duplicate tracking)."""
    contract = _blueprint_contract(PLATFORM_AEP_WEBSDK, "cta")
    single = json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webinteraction.linkClicks",
                "web": {
                    "webInteraction": {
                        "name": "Know More",
                        "URL": "https://example.com/know-more",
                        "linkClicks": {"value": 1},
                    }
                },
            }
        }]
    })
    observed = build_observed_tracking(
        beacons=[
            {"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": single},
            {"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": single},
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_DUPLICATE_TRACKING
