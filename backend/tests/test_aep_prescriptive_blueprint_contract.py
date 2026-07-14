"""AEP blueprint-contract exception to the develop-side "site event only" rule (2026-07-13).

The develop refactor removed the blueprint fallback: a prescriptive row with no site-crawled
datalayer event hard-fails GAP_MISSING_DATALAYER before any beacon is compared. That rule
encodes the Launch/GTM worldview (tracking = the site pushes a datalayer event). On the AEP
Web SDK path the Edge XDM beacon IS the tracking — live bite: the backlog-13 input_fields
closure cycle deployed fieldChange rules that demonstrably FIRED (2 captured calls per row),
yet every row failed missing_datalayer with the beacons never judged.

The fix is platform-guarded at every prefer_site_contract site in prescriptive_probe.py:
aep_websdk keeps the BLUEPRINT contract when no site event exists (pre-merge AEP behavior,
source labelled ``aep_blueprint_contract``); adobe_launch / gtm keep the site-event-only
rule byte-for-byte.
"""
from core.interaction.probes.prescriptive_probe import (
    enrich_form_scenario_prescriptive,
    enrich_scroll_scenario_prescriptive,
)


def _scroll_scenario():
    return {
        "scenario_id": "scroll_depth_tracking",
        "scenario_title": "Scroll Depth Tracking",
        "status": "FAIL",
        "evidence": [],
    }


def _form_scenario():
    return {
        "scenario_id": "form_tracking_0",
        "scenario_title": "Form Tracking",
        "status": "FAIL",
        "evidence": [],
    }


def test_aep_scroll_row_without_site_event_judges_the_blueprint_contract():
    scenario = enrich_scroll_scenario_prescriptive(
        _scroll_scenario(), scroll_events=[], platform="aep_websdk"
    )
    # The site-event wall no longer swallows the row: the blueprint contract was used.
    assert scenario.get("expected_event_source") == "aep_blueprint_contract"
    assert scenario.get("expected_event_name")  # the blueprint's eventType, never ""
    # An empty capture may honestly FAIL — but on a CONTRACT gap, not the wall's gap
    # (missing_datalayer with an empty expected event was the wall's signature).
    assert not (
        scenario.get("gap_code") == "missing_datalayer"
        and not scenario.get("expected_event_name")
    )


def test_gtm_scroll_row_keeps_the_site_event_only_rule():
    scenario = enrich_scroll_scenario_prescriptive(
        _scroll_scenario(), scroll_events=[], platform="gtm"
    )
    assert scenario.get("expected_event_source") == "no_site_event"
    assert scenario.get("expected_event_name") == ""
    assert scenario.get("gap_code") == "missing_datalayer"


def test_aep_form_row_without_site_event_judges_the_blueprint_contract():
    scenario = enrich_form_scenario_prescriptive(
        _form_scenario(), form_index=0, hits=[], platform="aep_websdk"
    )
    assert scenario.get("expected_event_source") == "aep_blueprint_contract"
    assert scenario.get("expected_event_name")


def test_launch_form_row_keeps_the_site_event_only_rule():
    scenario = enrich_form_scenario_prescriptive(
        _form_scenario(), form_index=0, hits=[], platform="adobe_launch"
    )
    assert scenario.get("expected_event_source") == "no_site_event"
    assert scenario.get("gap_code") == "missing_datalayer"
