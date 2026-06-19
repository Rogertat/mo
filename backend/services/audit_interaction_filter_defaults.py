"""Default interaction filter keys and resolver mappings (seed-only)."""

from __future__ import annotations

from typing import Any, Dict, List

MAPPING_KIND_SCENARIO_FILTER_KEY = "scenario_filter_key"
MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX = "scenario_filter_key_prefix"
MAPPING_KIND_LINK_KIND_FILTER_KEY = "link_kind_filter_key"
MAPPING_KIND_PLACEMENT_FILTER_KEY = "placement_filter_key"
MAPPING_KIND_INTERACTION_KIND_FILTER_KEY = "interaction_kind_filter_key"
MAPPING_KIND_LOGO_HOME_RULE = "logo_home_rule"
MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY = "default_click_filter_key"
MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE = "filter_key_to_issue_type"

DEFAULT_FILTER_KEYS: List[Dict[str, Any]] = [
    {"key": "page_load", "label": "Page Load / Page view", "engine_gate": "infrastructure_audit", "sort_order": 0},
    {"key": "popup", "label": "Pop-up interaction", "engine_gate": "cta_tracking", "sort_order": 1},
    {"key": "search", "label": "Search interaction", "engine_gate": "internal_search", "sort_order": 2},
    {"key": "click_phone", "label": "Click to phone", "engine_gate": "cta_tracking", "sort_order": 3},
    {"key": "dropdown", "label": "Dropdown menus", "engine_gate": "dropdown_probe", "sort_order": 4},
    {"key": "logo_home", "label": "Logo / Home interaction", "engine_gate": "cta_tracking", "sort_order": 5},
    {"key": "click_whatsapp", "label": "Click to WhatsApp", "engine_gate": "cta_tracking", "sort_order": 6},
    {"key": "form", "label": "Form interaction", "engine_gate": "form_tracking", "sort_order": 7},
    {"key": "text_link", "label": "Text link interaction", "engine_gate": "cta_tracking", "sort_order": 8},
    {"key": "hero_banner", "label": "Hero banner interaction", "engine_gate": "cta_tracking", "sort_order": 9},
    {"key": "hover", "label": "Hover", "engine_gate": "hover_probe", "sort_order": 10},
    {"key": "scroll", "label": "Scroll", "engine_gate": "scroll_depth", "sort_order": 11},
    {"key": "cta", "label": "CTA's", "engine_gate": "cta_tracking", "sort_order": 12},
    {"key": "location", "label": "Location interaction", "engine_gate": "location_probe", "sort_order": 13},
    {"key": "click_to_top", "label": "Click to top", "engine_gate": "click_to_top_probe", "sort_order": 14},
]


def default_audit_interaction_filter_mapping_rows() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    def add(
        kind: str,
        source: str,
        *,
        target: str | None = None,
        trigger: str | None = None,
        sort_order: int = 0,
    ) -> None:
        rows.append(
            {
                "mapping_kind": kind,
                "source_key": source,
                "target_key": target,
                "canonical_trigger": trigger,
                "is_active": True,
                "sort_order": sort_order,
            }
        )

    for scenario_id, key in {
        "scroll_depth_tracking": "scroll",
        "aep_scroll_depth_tracking": "scroll",
        "aep_internal_search_classified": "search",
        "internal_search_tracking": "search",
        "button_click_tracking": "cta",
        "aep_button_click_tracking": "cta",
        "gtm_hover_tracking": "hover",
        "aep_hover_tracking": "hover",
        "click_to_phone_tracking": "click_phone",
        "click_to_whatsapp_tracking": "click_whatsapp",
        "dropdown_menu_tracking": "dropdown",
        "location_interaction_tracking": "location",
        "click_to_top_tracking": "click_to_top",
        "adobe_launch": "page_load",
        "adobe_analytics_beacons": "page_load",
        "adobe_analytics_js": "page_load",
        "adobe_dtm": "page_load",
        "rsid_detection": "page_load",
        "pagename_detection": "page_load",
        "multiple_report_suite": "page_load",
        "multiple_server_calls": "page_load",
        "aep_alloy_launch": "page_load",
        "aep_config_id": "page_load",
        "aep_interact_ee": "page_load",
        "aep_page_view": "page_load",
        "gtm_tag_presence": "page_load",
        "gtm_library_validation": "page_load",
        "gtm_error_detection": "page_load",
        "page404_error_tagging": "page_load",
        "404_tracking": "page_load",
        "ga4_page_view_coverage": "page_load",
        "ga4_duplicate_events": "page_load",
        "ga4_business_events_presence": "page_load",
        "ga4_events_without_parameters": "page_load",
        "ga4_multiple_properties": "page_load",
    }.items():
        add(MAPPING_KIND_SCENARIO_FILTER_KEY, scenario_id, target=key)

    add(MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX, "form_tracking_", target="form")

    for link_kind, key in {
        "tel": "click_phone",
        "whatsapp": "click_whatsapp",
        "text_link": "text_link",
        "internal_campaign": "text_link",
    }.items():
        add(MAPPING_KIND_LINK_KIND_FILTER_KEY, link_kind, target=key)

    for placement_id, key in {
        "hero_banner": "hero_banner",
        "carousel": "hero_banner",
    }.items():
        add(MAPPING_KIND_PLACEMENT_FILTER_KEY, placement_id, target=key)

    for interaction_kind, key in {
        "popup": "popup",
        "dropdown": "dropdown",
        "location": "location",
        "click_to_top": "click_to_top",
    }.items():
        add(MAPPING_KIND_INTERACTION_KIND_FILTER_KEY, interaction_kind, target=key)

    add(
        MAPPING_KIND_LOGO_HOME_RULE,
        "header_nav",
        target="logo_home",
        trigger="logo_home",
    )

    add(MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY, "_default", target="cta")

    for filter_key, issue_type in {
        "page_load": "Tag presence",
        "form": "Form",
        "scroll": "Scroll depth",
        "search": "Internal search",
        "cta": "Button / CTA",
        "text_link": "Button / CTA",
        "hero_banner": "Button / CTA",
        "popup": "Button / CTA",
        "hover": "Hover",
        "click_phone": "Button / CTA",
        "click_whatsapp": "Button / CTA",
        "dropdown": "Button / CTA",
        "logo_home": "Button / CTA",
        "location": "Button / CTA",
        "click_to_top": "Button / CTA",
    }.items():
        add(MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE, filter_key, target=issue_type)

    return rows
