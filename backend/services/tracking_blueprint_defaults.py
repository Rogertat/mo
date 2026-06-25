"""Default tracking blueprint rows (seed-only; runtime reads from DB)."""

from __future__ import annotations

from typing import Any, Dict, List

PLATFORM_ADOBE_LAUNCH = "adobe_launch"
PLATFORM_GTM = "gtm"
PLATFORM_AEP_WEBSDK = "aep_websdk"

CLICK_ISSUE_TYPES = ["Button / CTA"]
INTERNAL_CAMPAIGN_DIMENSIONS = [
    {"name": "CTA Text", "data_layer_path": "internalCampaign.ctatext"},
    {"name": "Category", "data_layer_path": "internalCampaign.category"},
]


def _internal_campaign_bindings(category_literal: str) -> Dict[str, str]:
    return {
        "ctatext": "element.text",
        "category": f"literal:{category_literal}",
        "title": "element.text",
        "slot": "element.placement_id",
    }


def _internal_campaign_row(
    *,
    interaction_filter_key: str,
    label: str,
    category_literal: str,
    scenario_id: str,
    platform: str = PLATFORM_ADOBE_LAUNCH,
    sort_order: int = 0,
) -> Dict[str, Any]:
    return {
        "interaction_filter_key": interaction_filter_key,
        "platform": platform,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": "internalcampaignClick",
        "datalayer_root": "internalCampaign",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["ctatext", "category"],
        "optional_fields": ["title", "slot"],
        "field_bindings": _internal_campaign_bindings(category_literal),
        "dimension_mappings": list(INTERNAL_CAMPAIGN_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(CLICK_ISSUE_TYPES),
        "is_active": True,
        "sort_order": sort_order,
    }


def default_tracking_blueprint_rows() -> List[Dict[str, Any]]:
    """Return seed rows for tracking_blueprint_registry (Adobe Launch — 15 subtypes)."""
    rows: List[Dict[str, Any]] = [
        _internal_campaign_row(
            interaction_filter_key="cta",
            label="CTA Click",
            category_literal="Internal Campaign",
            scenario_id="button_click_tracking",
            sort_order=0,
        ),
        _internal_campaign_row(
            interaction_filter_key="text_link",
            label="Text Link Click",
            category_literal="Text Link",
            scenario_id="button_click_tracking",
            sort_order=1,
        ),
        _internal_campaign_row(
            interaction_filter_key="logo_home",
            label="Logo / Home Click",
            category_literal="Logo / Home",
            scenario_id="button_click_tracking",
            sort_order=2,
        ),
        _internal_campaign_row(
            interaction_filter_key="click_phone",
            label="Click to Phone",
            category_literal="Phone Click",
            scenario_id="click_to_phone_tracking",
            sort_order=3,
        ),
        _internal_campaign_row(
            interaction_filter_key="click_whatsapp",
            label="Click to WhatsApp",
            category_literal="WhatsApp Click",
            scenario_id="click_to_whatsapp_tracking",
            sort_order=4,
        ),
        _internal_campaign_row(
            interaction_filter_key="click_to_top",
            label="Click to Top",
            category_literal="Back to Top",
            scenario_id="click_to_top_tracking",
            sort_order=5,
        ),
        _internal_campaign_row(
            interaction_filter_key="hero_banner",
            label="Hero Banner Click",
            category_literal="Hero Banner",
            scenario_id="button_click_tracking",
            sort_order=6,
        ),
        _internal_campaign_row(
            interaction_filter_key="popup",
            label="Pop-up Open",
            category_literal="Pop-up",
            scenario_id="button_click_tracking",
            sort_order=7,
        ),
        _internal_campaign_row(
            interaction_filter_key="dropdown",
            label="Dropdown Menu",
            category_literal="Dropdown",
            scenario_id="dropdown_menu_tracking",
            sort_order=8,
        ),
        _internal_campaign_row(
            interaction_filter_key="location",
            label="Location Click",
            category_literal="Location",
            scenario_id="location_interaction_tracking",
            sort_order=9,
        ),
        {
            "interaction_filter_key": "form",
            "platform": PLATFORM_ADOBE_LAUNCH,
            "label": "Form Interaction",
            "coarse_interaction": "Form",
            "datalayer_event_name": "formStart",
            "datalayer_root": "form",
            "event_trigger_type": "focus",
            "beacon_type": "link",
            "required_fields": ["name"],
            "optional_fields": ["category"],
            "field_bindings": {
                "name": "literal:<Form Name>",
                "category": "literal:<Form Category>",
            },
            "dimension_mappings": [
                {"name": "Form Name", "data_layer_path": "form.name"},
                {"name": "Form Category", "data_layer_path": "form.category"},
            ],
            "scenario_id": "form_tracking",
            "issue_types": ["Form"],
            "is_active": True,
            "sort_order": 10,
        },
        {
            "interaction_filter_key": "search",
            "platform": PLATFORM_ADOBE_LAUNCH,
            "label": "Site Search",
            "coarse_interaction": "Search",
            "datalayer_event_name": "search",
            "datalayer_root": "search",
            "event_trigger_type": "submit",
            "beacon_type": "link",
            "required_fields": ["keyword"],
            "optional_fields": [],
            "field_bindings": {
                "keyword": "literal:<Search Keyword>",
            },
            "dimension_mappings": [
                {"name": "Search Keyword", "data_layer_path": "search.keyword"},
            ],
            "scenario_id": "internal_search_tracking",
            "issue_types": ["Internal search"],
            "is_active": True,
            "sort_order": 11,
        },
        {
            "interaction_filter_key": "scroll",
            "platform": PLATFORM_ADOBE_LAUNCH,
            "label": "Scroll Depth",
            "coarse_interaction": "Scroll",
            "datalayer_event_name": "scrollDepth",
            "datalayer_root": "scroll",
            "event_trigger_type": "scroll",
            "beacon_type": "link",
            "required_fields": ["percent"],
            "optional_fields": [],
            "field_bindings": {
                "percent": "literal:<Scroll Percent>",
            },
            "dimension_mappings": [
                {"name": "Scroll Percent", "data_layer_path": "scroll.percent"},
            ],
            "scenario_id": "scroll_depth_tracking",
            "issue_types": ["Scroll depth"],
            "is_active": True,
            "sort_order": 12,
        },
        {
            "interaction_filter_key": "hover",
            "platform": PLATFORM_ADOBE_LAUNCH,
            "label": "Hover",
            "coarse_interaction": "Hover",
            "datalayer_event_name": "hover",
            "datalayer_root": "hover",
            "event_trigger_type": "mouseover",
            "beacon_type": "link",
            "required_fields": ["element"],
            "optional_fields": [],
            "field_bindings": {
                "element": "element.text",
            },
            "dimension_mappings": [
                {"name": "Hover Element", "data_layer_path": "hover.element"},
            ],
            "scenario_id": "hover_interaction_tracking",
            "issue_types": ["Hover"],
            "is_active": True,
            "sort_order": 13,
        },
        {
            "interaction_filter_key": "page_load",
            "platform": PLATFORM_ADOBE_LAUNCH,
            "label": "Page Load",
            "coarse_interaction": "Page Load",
            "datalayer_event_name": "pageLoad",
            "datalayer_root": "page",
            "event_trigger_type": "pageload",
            "beacon_type": "page",
            "required_fields": ["pageName"],
            "optional_fields": ["pageType"],
            "field_bindings": {
                "pageName": "literal:<Page Name>",
                "pageType": "literal:<Page Type>",
            },
            "dimension_mappings": [
                {"name": "Page Name", "data_layer_path": "page.pageName"},
            ],
            "scenario_id": "pagename_detection",
            "issue_types": ["Tag presence"],
            "is_active": True,
            "sort_order": 14,
        },
    ]
    return rows
