"""F1 — `_compare_aep` activity gate accepts ANY interaction XDM, not only link clicks.

Phase-4 fix tests for the AEP interaction-detection campaign
(docs/AEP-Interaction-Detection-Fix-Plan.md, fix F1). Covered audit-wizard rows include
"Authentication Interactions → Login" (formStart-shaped contracts) and
"Scroll Interactions → Vertical scroll" (web.webinteraction.scroll contract), which
previously FAILed GAP_MISSING_TRACKING even when the exact expected payload was captured.
Ground truth: docs/aep-interaction-call-log/ (2026-07-12).
"""

import json

from core.contract.blueprint.defaults import (
    PLATFORM_AEP_WEBSDK,
    default_tracking_blueprint_rows,
)
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.comparator import (
    GAP_MISSING_TRACKING,
    GAP_WRONG_EVENT,
    build_observed_tracking,
    compare,
)
from core.contract.generator import generate_contract_from_blueprint
from util.aep_xdm_utils import push_is_xdm_interaction

EDGE_URL = "https://edge.adobedc.net/ee/v1/interact?configId=test"


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _aep_contract(filter_key: str, element: dict):
    rows = {
        row["interaction_filter_key"]: row
        for row in default_tracking_blueprint_rows()
        if row["platform"] == PLATFORM_AEP_WEBSDK
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows[filter_key]))
    return generate_contract_from_blueprint(blueprint, element)


def _edge_beacon(event_type: str, web_interaction: dict) -> dict:
    return {
        "url": EDGE_URL,
        "post_data": json.dumps(
            {"events": [{"xdm": {"eventType": event_type,
                                 "web": {"webInteraction": web_interaction}}}]}
        ),
    }


def _scroll_contract():
    return _aep_contract("scroll", {"text": "page"})


def test_scroll_contract_passes_on_scroll_payload():
    """Scroll Interactions → Vertical scroll: the exact payload our own heal rule deploys
    (eventType web.webinteraction.scroll + webInteraction.name) must PASS — before F1 it
    FAILed missing_tracking because only linkClicks pushes counted as activity."""
    contract = _scroll_contract()
    observed = build_observed_tracking(
        beacons=[_edge_beacon("web.webinteraction.scroll",
                              {"name": "Scroll Depth 50", "type": "other"})]
    )
    result = compare(contract, observed)
    assert result.status == "PASS", (result.gap_code, result.gap_details)


def test_scroll_contract_still_fails_with_no_tracking():
    contract = _scroll_contract()
    result = compare(contract, build_observed_tracking())
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING


def test_scroll_contract_page_view_only_is_not_activity():
    """Page-view XDM never counts as interaction activity (spelling variants included)."""
    contract = _scroll_contract()
    observed = build_observed_tracking(
        beacons=[_edge_beacon("web.webPageDetails.pageViews", {})]
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING


def test_scroll_contract_wrong_event_reports_wrong_event_not_missing():
    """A tracked-but-wrong eventType now surfaces GAP_WRONG_EVENT with the observed list,
    instead of the misleading 'No AEP /interact or /ee XDM payloads captured'."""
    contract = _scroll_contract()
    observed = build_observed_tracking(
        beacons=[_edge_beacon("web.webinteraction.linkClicks",
                              {"name": "Open an Account", "linkClicks": {"value": 1}})]
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_WRONG_EVENT
    assert any("web.webinteraction" in detail for detail in result.gap_details)


def test_link_click_contract_regression_unchanged():
    """Click Interactions → Click to phone (linkClicks contract) keeps passing on a
    linkClicks payload — byte-for-byte regression guard for the pre-F1 behavior."""
    contract = _aep_contract("click_phone", {"text": "Call Us", "href": "tel:+18005551212"})
    observed = build_observed_tracking(
        beacons=[_edge_beacon("web.webinteraction.linkClicks",
                              {"name": "Call Us", "linkClicks": {"value": 1}})]
    )
    result = compare(contract, observed)
    assert result.status == "PASS", (result.gap_code, result.gap_details)


def test_push_is_xdm_interaction_predicate():
    assert push_is_xdm_interaction({"event": "web.webinteraction.scroll"})
    assert push_is_xdm_interaction({"event": "web.webinteraction.formstart"})
    assert push_is_xdm_interaction({"event": "custom.interaction"})
    assert push_is_xdm_interaction({"event": "", "web": {"webInteraction": {"linkClicks": {"value": 1}}}})
    assert push_is_xdm_interaction({"event": "", "siteSearch": {"term": "shoes"}})
    assert not push_is_xdm_interaction({"event": "web.webpagedetails.pageviews"})
    assert not push_is_xdm_interaction({"event": "pageView"})
    assert not push_is_xdm_interaction({"event": "decisioning.propositionFetch"})
    assert not push_is_xdm_interaction({"event": ""})
