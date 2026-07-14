"""Exit/outbound-only tracking must be Mistracked (WARN) on Launch, GTM, and AEP."""

from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    default_tracking_blueprint_rows,
)
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.comparator import (
    GAP_EXIT_LINK,
    build_observed_tracking,
    compare,
)
from core.contract.generator import generate_contract_from_blueprint
from core.platform.gtm.ga4_collect_utils import (
    gtm_click_proofs_are_outbound_exit_only,
    is_ga4_preferred_intentional_click_event_name,
)
from util.aep_xdm_utils import aep_link_clicks_are_exit_only


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _contract(platform: str, filter_key: str = "click_phone"):
    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    row = rows[(platform, filter_key)]
    blueprint = TrackingBlueprint.from_row(_Row(row))
    contract = generate_contract_from_blueprint(
        blueprint,
        {"text": "Call Us", "href": "tel:+18005551212"},
    )
    if platform == PLATFORM_ADOBE_LAUNCH:
        contract.datalayer_event_name = "clickInteraction"
    if platform == PLATFORM_GTM and not str(contract.datalayer_event_name or "").strip():
        contract.datalayer_event_name = "phone_click"
    return contract


def test_gtm_helpers_outbound_only():
    assert is_ga4_preferred_intentional_click_event_name("cta_click") is True
    assert is_ga4_preferred_intentional_click_event_name("click") is False
    assert is_ga4_preferred_intentional_click_event_name("outbound_link") is False
    assert (
        gtm_click_proofs_are_outbound_exit_only(
            [{"event": "click", "ep.outbound": "true"}]
        )
        is True
    )
    assert (
        gtm_click_proofs_are_outbound_exit_only([{"event": "outbound_link"}]) is True
    )
    assert (
        gtm_click_proofs_are_outbound_exit_only(
            [{"event": "outbound_link"}, {"event": "phone_click"}]
        )
        is False
    )


def test_gtm_compare_outbound_only_is_mistracked():
    contract = _contract(PLATFORM_GTM)
    observed = build_observed_tracking(
        beacons=[
            "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=outbound_link"
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK


def test_gtm_compare_enhanced_measurement_click_is_mistracked():
    contract = _contract(PLATFORM_GTM)
    observed = build_observed_tracking(
        beacons=[
            "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=click&ep.outbound=1"
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK


def test_gtm_compare_intentional_click_stays_accurate():
    contract = _contract(PLATFORM_GTM)
    observed = build_observed_tracking(
        beacons=[
            "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=phone_click&ep.link_text=Call+Us"
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_aep_helpers_exit_only():
    exit_push = {
        "event": "web.webinteraction.linkClicks",
        "web": {
            "webInteraction": {
                "type": "exit",
                "linkClicks": {"value": 1},
                "name": "Call Us",
            }
        },
    }
    other_push = {
        "event": "web.webinteraction.linkClicks",
        "web": {
            "webInteraction": {
                "type": "other",
                "linkClicks": {"value": 1},
                "name": "Call Us",
            }
        },
    }
    assert aep_link_clicks_are_exit_only([exit_push]) is True
    assert aep_link_clicks_are_exit_only([exit_push, other_push]) is False
    assert aep_link_clicks_are_exit_only([other_push]) is False


def test_aep_compare_exit_type_only_is_mistracked():
    contract = _contract(PLATFORM_AEP_WEBSDK)
    import json

    body = json.dumps(
        {
            "events": [
                {
                    "xdm": {
                        "eventType": "web.webinteraction.linkClicks",
                        "web": {
                            "webInteraction": {
                                "type": "exit",
                                "linkClicks": {"value": 1},
                                "name": "Call Us",
                            }
                        },
                    }
                }
            ]
        }
    )
    observed = build_observed_tracking(
        beacons=[
            {
                "url": "https://edge.adobedc.net/ee/v2/interact?configId=x",
                "post_data": body,
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK


def test_aep_compare_type_other_stays_accurate():
    contract = _contract(PLATFORM_AEP_WEBSDK)
    import json

    body = json.dumps(
        {
            "events": [
                {
                    "xdm": {
                        "eventType": "web.webinteraction.linkClicks",
                        "web": {
                            "webInteraction": {
                                "type": "other",
                                "linkClicks": {"value": 1},
                                "name": "Call Us",
                            }
                        },
                    }
                }
            ]
        }
    )
    observed = build_observed_tracking(
        beacons=[
            {
                "url": "https://edge.adobedc.net/ee/v2/interact?configId=x",
                "post_data": body,
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None
