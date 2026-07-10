"""Tests for scoped interaction coverage gap rows."""

from services.audit_interaction_scope import (
    InteractionScopeRunner,
    _covered_interaction_filter_keys_from_scenarios,
    emit_scoped_interaction_coverage_gaps,
)
from services.interaction_probes.inventory_utils import (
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


def test_emit_coverage_gap_warn_when_type_not_discovered():
    runner = InteractionScopeRunner(["button_click", "click_phone"])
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
        inventory=[],
        url="https://example.com/about.html",
    )
    assert len(gaps) == 1
    assert gaps[0]["interaction_filter_key"] == "button_click"
    assert gaps[0]["status"] == "WARN"


def test_emit_coverage_gap_warn_when_discovered_but_not_audited():
    """Discovery inventory alone no longer emits a FAIL 'discovered but not audited' row."""
    runner = InteractionScopeRunner(["card_click", "click_phone"])
    scenarios = [
        {
            "scenario_id": "click_to_phone_tracking",
            "interaction_filter_key": "click_phone",
            "status": "FAIL",
        }
    ]
    inventory = [
        {
            "discovery_id": "card-1",
            "interaction_filter_key": "card_click",
            "element": {"text": "Arun Mehta VIEW PROFILE"},
        }
    ]
    gaps = emit_scoped_interaction_coverage_gaps(
        scenarios,
        runner,
        inventory=inventory,
        url="https://example.com/about.html",
    )
    assert len(gaps) == 1
    assert gaps[0]["interaction_filter_key"] == "card_click"
    assert gaps[0]["status"] == "WARN"
    assert "not found on page" in gaps[0]["scenario_title"].lower()
    assert "discovered but not audited" not in gaps[0]["scenario_title"].lower()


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
