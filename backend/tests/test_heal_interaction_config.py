from services.heal_interaction_defaults import default_heal_interaction_mapping_rows
from services.heal_interaction_mappings import HealInteractionMappings


class _Row:
    def __init__(self, data: dict):
        self.mapping_kind = data["mapping_kind"]
        self.source_key = data["source_key"]
        self.target_key = data.get("target_key")
        self.canonical_trigger = data.get("canonical_trigger")
        self.is_active = data.get("is_active", True)


def test_default_seed_builds_interaction_trigger_types():
    rows = [_Row(row) for row in default_heal_interaction_mapping_rows()]
    mappings = HealInteractionMappings.from_rows(rows)
    assert "click" in mappings.interaction_trigger_types["Click"]
    assert "interaction" in mappings.interaction_trigger_types["Click"]
    assert mappings.issue_type_to_interaction["Button / CTA"] == "Click"
    assert mappings.issue_type_to_interaction["Hover"] == "Hover"
    assert "adobe_analytics_beacons" in mappings.launch_infrastructure_scenario_ids
    assert "page404_error_tagging" not in mappings.launch_infrastructure_scenario_ids
    assert mappings.scenario_issue_types["internal_search_tracking"] == ["Internal search"]
    assert mappings.scenario_issue_types["gtm_hover_tracking"] == ["Hover"]


def test_mappings_round_trip_api_dict():
    rows = [_Row(row) for row in default_heal_interaction_mapping_rows()]
    original = HealInteractionMappings.from_rows(rows)
    restored = HealInteractionMappings.from_api_dict(original.to_api_dict())
    assert restored.interaction_trigger_types == original.interaction_trigger_types
    assert restored.scenario_issue_types == original.scenario_issue_types
