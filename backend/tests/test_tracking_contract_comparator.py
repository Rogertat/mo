"""Tests for prescriptive tracking contract comparator."""

from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH, default_tracking_blueprint_rows
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.comparator import (
    GAP_EXIT_LINK,
    GAP_MISSING_FIELD,
    GAP_MISSING_TRACKING,
    GAP_WRONG_BEACON_TYPE,
    GAP_WRONG_EVENT,
    build_observed_tracking,
    compare,
)
from core.contract.generator import generate_contract_from_blueprint


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _phone_contract() -> "TrackingContract":
    rows = {
        row["interaction_filter_key"]: row
        for row in default_tracking_blueprint_rows()
        if row["platform"] == PLATFORM_ADOBE_LAUNCH
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows["click_phone"]))
    contract = generate_contract_from_blueprint(
        blueprint,
        {"text": "Call Us", "href": "tel:+18005551212"},
    )
    # Site-crawled contracts supply the event name; blueprints leave it empty.
    contract.datalayer_event_name = "clickInteraction"
    return contract


def test_compare_no_tracking_fails_missing_tracking():
    contract = _phone_contract()
    observed = build_observed_tracking()
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING
    assert result.matched is False


def test_compare_page_beacon_fails_wrong_beacon_type():
    contract = _phone_contract()
    page_url = "https://metrics.example.com/b/ss/rsid/1?pageName=Home&events=event1"
    observed = build_observed_tracking(beacons=[page_url])
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_WRONG_BEACON_TYPE


def test_compare_wrong_dl_event_fails():
    contract = _phone_contract()
    # Only automatic exit-link + wrong DL — heal custom link did not fire.
    exit_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_e&pev2=tel%3A%2B18005551212"
    )
    observed = build_observed_tracking(
        beacons=[exit_url],
        datalayer_pushes=[{"event": "pageLoad", "page": {"name": "Home"}}],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK
    assert result.matched is False


def test_compare_custom_link_beacon_passes_despite_gtm_noise():
    """Heal lnk_o proof wins even when GTM dataLayer noise is present."""
    contract = _phone_contract()
    link_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Call+Us&events=event10"
    )
    observed = build_observed_tracking(
        beacons=[link_url],
        datalayer_pushes=[{"event": "gtm.click"}, {"event": "gtm.js"}],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_exit_link_only_with_gtm_noise_is_mistracked():
    contract = _phone_contract()
    exit_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_e&pev2=tel%3A%2B18005551212"
    )
    observed = build_observed_tracking(
        beacons=[exit_url],
        datalayer_pushes=[{"event": "gtm.click"}, {"event": "gtm.js"}],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK
    assert result.matched is False


def test_compare_exit_link_only_with_matching_dl_is_mistracked_not_accurate():
    """Matching DL + exit-only beacon must not PASS as Accurate."""
    contract = _phone_contract()
    exit_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_e&pev2=tel%3A%2B18005551212"
    )
    observed = build_observed_tracking(
        beacons=[exit_url],
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Call Us",
                    "category": "Click to phone",
                },
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "WARN"
    assert result.gap_code == GAP_EXIT_LINK
    assert result.matched is False


def test_compare_exit_plus_custom_link_and_dl_is_accurate_not_duplicate():
    """AA auto exit-link alongside heal custom link must not WARN as duplicate."""
    contract = _phone_contract()
    exit_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_e&pev2=tel%3A%2B18005551212"
    )
    custom_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Call+Us&events=event10"
    )
    observed = build_observed_tracking(
        beacons=[exit_url, custom_url],
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Call Us",
                    "category": "Click to phone",
                },
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None


def test_compare_missing_required_field_fails():
    contract = _phone_contract()
    # No lnk_o heal proof — incomplete DL alone must fail missing_field.
    observed = build_observed_tracking(
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {"category": "Click to phone"},
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_FIELD


def test_compare_correct_link_beacon_and_dl_passes():
    contract = _phone_contract()
    link_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Call+Us&events=event10"
    )
    observed = build_observed_tracking(
        beacons=[link_url],
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Call Us",
                    "category": "Click to phone",
                },
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "PASS"
    assert result.gap_code is None
    assert result.matched is True


def test_compare_dl_only_without_beacon_fails():
    contract = _phone_contract()
    observed = build_observed_tracking(
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Call Us",
                    "category": "Click to phone",
                },
            }
        ],
    )
    result = compare(contract, observed)
    assert result.status == "FAIL"
    assert result.gap_code == GAP_MISSING_TRACKING
