"""Default heal interaction mapping rows (seed-only; runtime reads from DB)."""

from __future__ import annotations

from typing import Any, Dict, List

MAPPING_KIND_INTERACTION_TRIGGER = "interaction_trigger"
MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION = "issue_type_to_interaction"
MAPPING_KIND_FORM_PHASE_TRIGGER = "form_phase_trigger"
MAPPING_KIND_PATH_ROOT_TO_INTERACTION = "path_root_to_interaction"
MAPPING_KIND_SCENARIO_ISSUE_TYPE = "scenario_issue_type"
MAPPING_KIND_INFRASTRUCTURE_SCENARIO = "infrastructure_scenario"
MAPPING_KIND_INTERACTION_REQUIRES_RULES = "interaction_requires_rules"
MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER = "interaction_requires_data_layer"


def default_heal_interaction_mapping_rows() -> List[Dict[str, Any]]:
    """Return seed rows for heal_interaction_mappings (idempotent insert)."""
    rows: List[Dict[str, Any]] = []

    def add(kind: str, source: str, *, target: str | None = None, trigger: str | None = None) -> None:
        rows.append(
            {
                "mapping_kind": kind,
                "source_key": source,
                "target_key": target,
                "canonical_trigger": trigger,
                "is_active": True,
            }
        )

    for interaction, triggers in {
        "Form": ["focus", "submit", "click", "blur", "change", "interaction"],
        "Click": ["click", "interaction"],
        "Scroll": ["scroll", "pageload", "interaction"],
        "Search": ["click", "submit", "pageload", "interaction"],
        "Video": ["click", "pageload", "interaction"],
        "Hover": ["click", "mouseover", "interaction"],
        "Page Load": ["pageload"],
    }.items():
        for trigger in triggers:
            add(MAPPING_KIND_INTERACTION_TRIGGER, interaction, trigger=trigger)

    for issue_type, interaction in {
        "Form": "Form",
        "Button / CTA": "Click",
        "Scroll depth": "Scroll",
        "Internal search": "Search",
        "Hover": "Hover",
        "Error page": "Page Load",
        "Tag presence": "Page Load",
        "Library validation": "Page Load",
        "Tracking stability": "Page Load",
        "Tag firing behavior": "Page Load",
    }.items():
        add(MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION, issue_type, target=interaction)

    for phase_key, triggers in {
        "formstart": ["focus"],
        "formsubmit": ["submit"],
        "fielderror": ["click", "change"],
        "formload": ["pageload", "click"],
        "formabandon": ["click", "blur"],
    }.items():
        for trigger in triggers:
            add(MAPPING_KIND_FORM_PHASE_TRIGGER, phase_key, trigger=trigger)

    for path_root, interaction in {
        "internalcampaign": "Click",
        "form": "Form",
        "searches": "Search",
        "search": "Search",
        "scroll": "Scroll",
        "video": "Video",
        "page": "Page Load",
        "interaction": "Hover",
    }.items():
        add(MAPPING_KIND_PATH_ROOT_TO_INTERACTION, path_root, target=interaction)

    for scenario_id, issue_types in {
        "adobe_launch": ["Tag presence"],
        "aep_alloy_launch": ["Tag presence"],
        "adobe_analytics_beacons": ["Tag presence"],
        "adobe_analytics_js": ["Library validation"],
        "rsid_detection": ["Library validation"],
        "pagename_detection": ["Library validation"],
        "multiple_report_suite": ["Tag firing behavior"],
        "multiple_server_calls": ["Tag firing behavior"],
        "button_click_tracking": ["Button / CTA"],
        "button_tracking_summary": ["Button / CTA"],
        "aep_button_click_tracking": ["Button / CTA"],
        "click_to_phone_tracking": ["Button / CTA"],
        "click_to_whatsapp_tracking": ["Button / CTA"],
        "dropdown_menu_tracking": ["Button / CTA"],
        "location_interaction_tracking": ["Button / CTA"],
        "click_to_top_tracking": ["Button / CTA"],
        "scroll_depth_tracking": ["Scroll depth"],
        "aep_scroll_depth_tracking": ["Scroll depth"],
        "aep_scroll_depth": ["Scroll depth"],
        "internal_search_tracking": ["Internal search"],
        "aep_internal_search_classified": ["Internal search"],
        "gtm_hover_tracking": ["Hover"],
        "aep_hover_tracking": ["Hover"],
        "hover_interaction_tracking": ["Hover"],
        "hover_animation_tracking": ["Hover"],
        "hover_dropdown_tracking": ["Hover"],
        "hover_tooltip_tracking": ["Hover"],
        "hover_zoom_tracking": ["Hover"],
        "page404_error_tagging": ["Error page"],
        "gtm_tag_presence": ["Tag presence"],
        "gtm_library_validation": ["Library validation"],
        "gtm_error_detection": ["Error page"],
    }.items():
        for issue_type in issue_types:
            add(MAPPING_KIND_SCENARIO_ISSUE_TYPE, scenario_id, target=issue_type)

    for scenario_id in (
        "adobe_launch",
        "aep_alloy_launch",
        "adobe_analytics_beacons",
        "adobe_analytics_js",
        "rsid_detection",
        "pagename_detection",
        "multiple_report_suite",
        "multiple_server_calls",
        "aep_config_id",
        "aep_interact_ee",
        "aep_page_view",
        "gtm_tag_presence",
        "gtm_library_validation",
        "gtm_error_detection",
    ):
        add(MAPPING_KIND_INFRASTRUCTURE_SCENARIO, scenario_id)

    for interaction in ("Form", "Click", "Scroll", "Search", "Video", "Hover"):
        add(MAPPING_KIND_INTERACTION_REQUIRES_RULES, interaction)
        add(MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER, interaction)

    return rows
