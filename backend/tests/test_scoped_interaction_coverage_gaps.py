"""Tests for scoped interaction coverage gap rows."""

from core.audit.interaction_scope import (
    GAP_CODE_DISCOVERED_NOT_AUDITED,
    GAP_CODE_INTERACTION_NOT_ON_PAGE,
    InteractionScopeRunner,
    _audited_interaction_filter_keys_from_scenarios,
    _covered_interaction_filter_keys_from_scenarios,
    emit_scoped_interaction_coverage_gaps,
    emit_scoped_missing_interaction_rows,
)
from core.interaction.probes.inventory_utils import (
    inventory_card_context,
    inventory_disambiguation_snippets,
)


def test_inventory_card_context_extracts_profile_name():
    item = {
        "element": {
            "text": "Priya Nair Chief Financial Officer VIEW PROFILE",
        },
        "element_metadata": {},
    }
    assert inventory_card_context(item) == "Priya Nair Chief Financial Officer"


def test_inventory_disambiguation_snippets_include_name():
    item = {
        "element": {
            "text": "Arun Mehta Managing Director & CEO VIEW PROFILE",
        },
        "element_metadata": {},
    }
    snippets = inventory_disambiguation_snippets(item)
    assert "Arun Mehta" in snippets


def test_emit_coverage_gap_info_when_type_not_discovered():
    runner = InteractionScopeRunner(["button_click", "click_phone"])
    scenarios = [
        {
            "scenario_id": "click_to_phone_tracking",
            "interaction_filter_key": "click_phone",
            "status": "FAIL",
        }
    ]
    gaps = emit_scoped_missing_interaction_rows(
        scenarios,
        runner,
        url="https://example.com/about.html",
    )
    assert len(gaps) == 1
    assert gaps[0]["interaction_filter_key"] == "button_click"
    assert gaps[0]["status"] == "INFO"
    assert gaps[0]["gap_code"] == GAP_CODE_INTERACTION_NOT_ON_PAGE
    assert gaps[0]["category"] == "Interaction Tracking Audit"


def test_emit_coverage_gap_info_when_discovered_but_not_audited():
    """Discovery inventory marks the row as discovered-not-audited, not absent."""
    runner = InteractionScopeRunner(["card_click", "click_phone"])
    scenarios = [
        {
            "scenario_id": "click_to_phone_tracking",
            "interaction_filter_key": "click_phone",
            "status": "FAIL",
        }
    ]
    gaps = emit_scoped_interaction_coverage_gaps(
        scenarios,
        runner,
        inventory=[
            {
                "discovery_id": "card-1",
                "interaction_filter_key": "card_click",
                "element": {"text": "Arun Mehta VIEW PROFILE"},
            }
        ],
        url="https://example.com/about.html",
    )
    assert len(gaps) == 1
    assert gaps[0]["interaction_filter_key"] == "card_click"
    assert gaps[0]["status"] == "INFO"
    assert gaps[0]["gap_code"] == GAP_CODE_DISCOVERED_NOT_AUDITED
    assert "discovered but not audited" in gaps[0]["scenario_title"].lower()
    assert "not found on page" not in gaps[0]["scenario_title"].lower()


def test_covered_keys_include_card_click_from_team_card_metadata():
    scenarios = [
        {
            "scenario_id": "gtm_cta_tracking",
            "interaction_filter_key": "button_click",
            "element_metadata": {"class": "team-card profile-card", "tag": "div"},
        }
    ]
    covered = _covered_interaction_filter_keys_from_scenarios(scenarios)
    assert "card_click" in covered
    assert "button_click" in covered


def test_audited_keys_ignore_metadata_heuristics_for_gap_detection():
    scenarios = [
        {
            "scenario_id": "gtm_cta_tracking",
            "interaction_filter_key": "button_click",
            "element_metadata": {"class": "team-card profile-card", "tag": "div"},
        }
    ]
    audited = _audited_interaction_filter_keys_from_scenarios(scenarios)
    assert audited == {"button_click"}
    assert "card_click" not in audited

    runner = InteractionScopeRunner(["button_click", "card_click"])
    gaps = emit_scoped_missing_interaction_rows(
        scenarios,
        runner,
        url="https://example.com/about.html",
    )
    assert len(gaps) == 1
    assert gaps[0]["interaction_filter_key"] == "card_click"


def test_cta_summary_probed_keys_suppress_false_not_present_gaps():
    """CTA summary-only path (no beacons) still covers matched subtypes."""
    runner = InteractionScopeRunner(
        ["button_click", "text_link", "logo_home", "card_click"]
    )
    scenarios = [
        {
            "scenario_id": "button_tracking_summary",
            "status": "FAIL",
            "interaction_filter_key": "button_click",
            "probed_interaction_keys": [
                "button_click",
                "text_link",
                "logo_home",
                "click_phone",
            ],
        }
    ]
    gaps = emit_scoped_missing_interaction_rows(
        scenarios,
        runner,
        url="http://localhost:9000/index.html",
    )
    assert [g["interaction_filter_key"] for g in gaps] == ["card_click"]
    assert gaps[0]["status"] == "INFO"
