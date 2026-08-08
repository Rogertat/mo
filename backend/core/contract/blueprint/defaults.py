"""Default tracking blueprint rows (seed-only; runtime reads from DB)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

PLATFORM_ADOBE_LAUNCH = "adobe_launch"
PLATFORM_GTM = "gtm"
PLATFORM_AEP_WEBSDK = "aep_websdk"

CLICK_ISSUE_TYPES = ["Button / CTA"]

# Align Adobe Launch click heals with xerabank js/analytics/core.js when the site
# pushes clickInteraction. Event names are NOT used as audit/heal fallback —
# prefer_site_contract requires a live site push for every interaction family.
CLICK_INTERACTION_EVENT = "clickInteraction"  # docs/seed template only
CLICK_INTERACTION_ROOT = "clickInteraction"
CLICK_INTERACTION_DIMENSIONS = [
    {"name": "CTA Text", "data_layer_path": "clickInteraction.label"},
    {"name": "Category", "data_layer_path": "clickInteraction.category"},
]

# Fallback when the crawled expected push has no category/subtype.
# Listen/inject scope prefers live site values from expected_datalayer_push first
# (see launch_rule_scope._expected_category_literals).
SITE_CLICK_CATEGORY_BY_FILTER_KEY = {
    "button_click": "Button click",
    "text_link": "Text link click",
    "logo_home": "Logo/Home click",
    "click_phone": "Click to phone",
    "click_whatsapp": "Click to WhatsApp",
    "cta": "CTA click",
    "click_to_top": "Click to top",
    "card_click": "Card click",
    "image_click": "Image click",
    "hero_banner": "CTA click",
    "popup": "CTA click",
    "dropdown": "Dropdown",
    "location": "Location",
    "login": "Authentication",
    "signup": "Authentication",
    "password_toggle": "Authentication",  # NOSONAR - interaction filter key, not a credential
    "otp_verification": "Authentication",
    "forgot_password": "Authentication",  # NOSONAR - interaction filter key, not a credential
    "social_login": "Authentication",
}

# Back-compat aliases used by older imports / docs.
INTERNAL_CAMPAIGN_DIMENSIONS = CLICK_INTERACTION_DIMENSIONS


def site_click_category_literal(
    interaction_filter_key: str,
    fallback: str = "",
) -> str:
    key = str(interaction_filter_key or "").strip().lower()
    if key in SITE_CLICK_CATEGORY_BY_FILTER_KEY:
        return SITE_CLICK_CATEGORY_BY_FILTER_KEY[key]
    return str(fallback or "").strip()


def _click_interaction_bindings(category_literal: str) -> Dict[str, str]:
    return {
        "label": "element.text",
        "category": f"literal:{category_literal}",
        "placement": "element.placement_id",
    }


def _internal_campaign_bindings(category_literal: str) -> Dict[str, str]:
    """Deprecated alias — Launch clicks use clickInteraction.label/category."""
    return _click_interaction_bindings(category_literal)


def _click_interaction_row(
    *,
    interaction_filter_key: str,
    label: str,
    category_literal: str,
    scenario_id: str,
    platform: str = PLATFORM_ADOBE_LAUNCH,
    sort_order: int = 0,
) -> Dict[str, Any]:
    category = site_click_category_literal(interaction_filter_key, category_literal)
    return {
        "interaction_filter_key": interaction_filter_key,
        "platform": platform,
        "label": label,
        "coarse_interaction": "Click",
        # Site-crawled event only — do not treat this as a runtime fallback.
        # "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_event_name": "",
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(CLICK_ISSUE_TYPES),
        "is_active": True,
        "sort_order": sort_order,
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
    """Back-compat name — emits clickInteraction contract (site-aligned)."""
    return _click_interaction_row(
        interaction_filter_key=interaction_filter_key,
        label=label,
        category_literal=category_literal,
        scenario_id=scenario_id,
        platform=platform,
        sort_order=sort_order,
    )


def default_tracking_blueprint_rows() -> List[Dict[str, Any]]:
    """Return seed rows for tracking_blueprint_registry (71 keys × 3 platforms)."""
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
            # "datalayer_event_name": "formStart",  # site must supply
            "datalayer_event_name": "",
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
            # "datalayer_event_name": "search",  # site must supply
            "datalayer_event_name": "",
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
            # Default event for Launch inject Auto Heal (listen still prefers site pushes).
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
            # "datalayer_event_name": "hover",  # site must supply
            "datalayer_event_name": "",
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
            # "datalayer_event_name": "pageLoad",  # site must supply
            "datalayer_event_name": "",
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
                {"name": "Page Name", "data_layer_path": "pageInfo.name"},
            ],
            "scenario_id": "pagename_detection",
            "issue_types": ["Tag presence"],
            "is_active": True,
            "sort_order": 14,
        },
    ]
    rows.extend(_gtm_tracking_blueprint_rows())
    rows.extend(_aep_tracking_blueprint_rows())
    from core.contract.blueprint.catalog import extended_tracking_blueprint_rows

    rows.extend(extended_tracking_blueprint_rows())
    return rows


def _gtm_flat_click_row(
    *,
    interaction_filter_key: str,
    label: str,
    scenario_id: str,
    sort_order: int,
    event_name: str = "",  # site must supply — was "cta_click"
    issue_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return {
        "interaction_filter_key": interaction_filter_key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": event_name,
        "datalayer_root": "",
        "event_trigger_type": "click",
        "beacon_type": None,
        "required_fields": ["link_text"],
        "optional_fields": ["link_url"],
        "field_bindings": {
            "link_text": "element.text",
            "link_url": "element.href",
        },
        "dimension_mappings": [
            {"name": "Link Text", "data_layer_path": "link_text"},
            {"name": "Link URL", "data_layer_path": "link_url"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types or CLICK_ISSUE_TYPES),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_tracking_blueprint_rows() -> List[Dict[str, Any]]:
    return [
        _gtm_flat_click_row(
            interaction_filter_key="button_click",
            label="Button click",
            scenario_id="gtm_cta_tracking",
            sort_order=0,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="text_link",
            label="Text Link Click",
            scenario_id="gtm_cta_tracking",
            sort_order=1,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="logo_home",
            label="Logo / Home Click",
            scenario_id="gtm_cta_tracking",
            sort_order=2,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="click_phone",
            label="Click to Phone",
            scenario_id="click_to_phone_tracking",
            sort_order=3,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="click_whatsapp",
            label="Click to WhatsApp",
            scenario_id="click_to_whatsapp_tracking",
            sort_order=4,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="click_to_top",
            label="Click to Top",
            scenario_id="click_to_top_tracking",
            sort_order=5,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="card_click",
            label="Card click",
            scenario_id="gtm_cta_tracking",
            sort_order=6,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="image_click",
            label="Image click",
            scenario_id="image_click_tracking",
            sort_order=7,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="dropdown",
            label="Dropdown Menu",
            scenario_id="dropdown_menu_tracking",
            sort_order=8,
        ),
        _gtm_flat_click_row(
            interaction_filter_key="location",
            label="Location Click",
            scenario_id="location_interaction_tracking",
            sort_order=9,
        ),
        {
            "interaction_filter_key": "form",
            "platform": PLATFORM_GTM,
            "label": "Form Interaction",
            "coarse_interaction": "Form",
            "datalayer_event_name": "",  # was form_start
            # "datalayer_event_name": "form_start",
            "datalayer_root": "",
            "event_trigger_type": "focus",
            "beacon_type": None,
            "required_fields": ["form_id"],
            "optional_fields": ["form_name"],
            "field_bindings": {
                "form_id": "literal:<Form Name>",
                "form_name": "literal:<Form Name>",
            },
            "dimension_mappings": [
                {"name": "Form ID", "data_layer_path": "form_id"},
                {"name": "Form Name", "data_layer_path": "form_name"},
            ],
            "scenario_id": "gtm_form_start",
            "issue_types": ["Form"],
            "is_active": True,
            "sort_order": 10,
        },
        {
            "interaction_filter_key": "search",
            "platform": PLATFORM_GTM,
            "label": "Site Search",
            "coarse_interaction": "Search",
            "datalayer_event_name": "",  # was search
            # "datalayer_event_name": "search",
            "datalayer_root": "",
            "event_trigger_type": "submit",
            "beacon_type": None,
            "required_fields": ["search_term"],
            "optional_fields": [],
            "field_bindings": {"search_term": "literal:<Search Keyword>"},
            "dimension_mappings": [
                {"name": "Search Term", "data_layer_path": "search_term"},
            ],
            "scenario_id": "internal_search_tracking",
            "issue_types": ["Internal search"],
            "is_active": True,
            "sort_order": 11,
        },
        {
            "interaction_filter_key": "scroll",
            "platform": PLATFORM_GTM,
            "label": "Scroll Depth",
            "coarse_interaction": "Scroll",
            "datalayer_event_name": "scroll",
            "datalayer_root": "",
            "event_trigger_type": "scroll",
            "beacon_type": None,
            "required_fields": ["percent_scrolled"],
            "optional_fields": [],
            "field_bindings": {"percent_scrolled": "literal:<Scroll Percent>"},
            "dimension_mappings": [
                {"name": "Scroll Percent", "data_layer_path": "percent_scrolled"},
            ],
            "scenario_id": "scroll_depth_tracking",
            "issue_types": ["Scroll depth"],
            "is_active": True,
            "sort_order": 12,
        },
        _gtm_flat_click_row(
            interaction_filter_key="hover",
            label="Hover",
            scenario_id="gtm_hover_tracking",
            sort_order=13,
            event_name="",  # site must supply — was "hover"
            issue_types=["Hover"],
        ),
        {
            "interaction_filter_key": "page_load",
            "platform": PLATFORM_GTM,
            "label": "Page Load",
            "coarse_interaction": "Page Load",
            "datalayer_event_name": "",  # was page_view
            # "datalayer_event_name": "page_view",
            "datalayer_root": "",
            "event_trigger_type": "pageload",
            "beacon_type": None,
            "required_fields": ["page_location"],
            "optional_fields": ["page_title"],
            "field_bindings": {
                "page_location": "literal:<Page URL>",
                "page_title": "literal:<Page Title>",
            },
            "dimension_mappings": [
                {"name": "Page Location", "data_layer_path": "page_location"},
                {"name": "Page Title", "data_layer_path": "page_title"},
            ],
            "scenario_id": "gtm_tag_presence",
            "issue_types": ["Tag presence"],
            "is_active": True,
            "sort_order": 14,
        },
    ]


def _aep_interaction_row(
    *,
    interaction_filter_key: str,
    label: str,
    scenario_id: str,
    sort_order: int,
    event_type: str,
    root: str,
    required_fields: List[str],
    field_bindings: Dict[str, str],
    dimension_mappings: List[Dict[str, Any]],
    coarse_interaction: str = "Click",
    event_trigger_type: str = "click",
    issue_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return {
        "interaction_filter_key": interaction_filter_key,
        "platform": PLATFORM_AEP_WEBSDK,
        "label": label,
        "coarse_interaction": coarse_interaction,
        "datalayer_event_name": event_type,
        "datalayer_root": root,
        "event_trigger_type": event_trigger_type,
        "beacon_type": None,
        "required_fields": required_fields,
        "optional_fields": [],
        "field_bindings": field_bindings,
        "dimension_mappings": dimension_mappings,
        "scenario_id": scenario_id,
        "issue_types": list(issue_types or CLICK_ISSUE_TYPES),
        "is_active": True,
        "sort_order": sort_order,
    }


def _aep_click_bindings() -> Dict[str, str]:
    return {
        "name": "element.text",
        "URL": "element.href",
        "type": "literal:other",
    }


def _aep_click_dimensions() -> List[Dict[str, Any]]:
    return [
        {"name": "Link Name", "data_layer_path": "web.webInteraction.name"},
        {"name": "Link URL", "data_layer_path": "web.webInteraction.URL"},
    ]


def _aep_tracking_blueprint_rows() -> List[Dict[str, Any]]:
    click_event = "web.webinteraction.linkClicks"
    click_root = "web.webInteraction"
    click_bindings = _aep_click_bindings()
    click_dims = _aep_click_dimensions()
    click_keys = [
        ("cta", "CTA Click", "button_click_tracking", 0),
        ("text_link", "Text Link Click", "button_click_tracking", 1),
        ("logo_home", "Logo / Home Click", "button_click_tracking", 2),
        ("click_phone", "Click to Phone", "click_to_phone_tracking", 3),
        ("click_whatsapp", "Click to WhatsApp", "click_to_whatsapp_tracking", 4),
        ("click_to_top", "Click to Top", "click_to_top_tracking", 5),
        ("hero_banner", "Hero Banner Click", "button_click_tracking", 6),
        ("popup", "Pop-up Open", "button_click_tracking", 7),
        ("dropdown", "Dropdown Menu", "dropdown_menu_tracking", 8),
        ("location", "Location Click", "location_interaction_tracking", 9),
    ]
    rows = [
        _aep_interaction_row(
            interaction_filter_key=key,
            label=label,
            scenario_id=scenario_id,
            sort_order=sort_order,
            event_type=click_event,
            root=click_root,
            required_fields=["name"],
            field_bindings=click_bindings,
            dimension_mappings=click_dims,
        )
        for key, label, scenario_id, sort_order in click_keys
    ]
    # Hover is NOT a click: the heal recipe deliberately sends its own eventType
    # (web.webinteraction.hover + type "other") so hovers never inflate click reporting, and a
    # linkClicks-shaped hover contract could only be satisfied by exactly that pollution
    # (proven live 2026-07-12: the deployed hover rule vs the old linkClicks contract).
    rows.append(
        _aep_interaction_row(
            interaction_filter_key="hover",
            label="Hover",
            scenario_id="hover_interaction_tracking",
            sort_order=13,
            event_type="web.webinteraction.hover",
            root=click_root,
            required_fields=["name"],
            field_bindings={"name": "literal:<Hover Element>", "type": "literal:other"},
            dimension_mappings=[
                {"name": "Hover Element", "data_layer_path": "web.webInteraction.name"},
            ],
            issue_types=["Hover"],
            event_trigger_type="mouseover",
            coarse_interaction="Hover",
        )
    )
    rows.extend(
        [
            # formStart never occurs in the wild (Phase-2 ground truth, incl. Luma) — the form
            # contract asserts the SUBMIT event the heal recipe actually deploys.
            _aep_interaction_row(
                interaction_filter_key="form",
                label="Form Interaction",
                scenario_id="form_tracking",
                sort_order=10,
                event_type="web.webinteraction.formSubmit",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings={"name": "literal:<Form Name>", "type": "literal:other"},
                dimension_mappings=[
                    {"name": "Form Name", "data_layer_path": "web.webInteraction.name"},
                ],
                coarse_interaction="Form",
                event_trigger_type="submit",
                issue_types=["Form"],
            ),
            # The old literal eventType "search" + required siteSearch.term was a shape no
            # deployable rule produces (siteSearch is a data type needing a schema field-group
            # mount; term capture needs a value data element — both deferred like the shipped
            # recipe defers them). Assert what the recipe sends: internalSearch + named control.
            _aep_interaction_row(
                interaction_filter_key="search",
                label="Site Search",
                scenario_id="internal_search_tracking",
                sort_order=11,
                event_type="web.webinteraction.internalSearch",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings={"name": "literal:<Search Term>", "type": "literal:other"},
                dimension_mappings=[
                    {"name": "Search Interaction", "data_layer_path": "web.webInteraction.name"},
                ],
                coarse_interaction="Search",
                event_trigger_type="submit",
                issue_types=["Internal search"],
            ),
            _aep_interaction_row(
                interaction_filter_key="scroll",
                label="Scroll Depth",
                scenario_id="scroll_depth_tracking",
                sort_order=12,
                event_type="web.webinteraction.scroll",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings={"name": "literal:<Scroll Percent>", "type": "literal:other"},
                dimension_mappings=[
                    {"name": "Scroll Milestone", "data_layer_path": "web.webInteraction.name"},
                ],
                coarse_interaction="Scroll",
                event_trigger_type="scroll",
                issue_types=["Scroll depth"],
            ),
            _aep_interaction_row(
                interaction_filter_key="page_load",
                label="Page Load",
                scenario_id="aep_page_view",
                sort_order=14,
                event_type="web.webpagedetails.pageViews",
                root="web.webPageDetails",
                required_fields=["pageViews"],
                field_bindings={"pageViews": "literal:1"},
                dimension_mappings=[
                    {"name": "Page Views", "data_layer_path": "web.webPageDetails.pageViews.value"},
                ],
                coarse_interaction="Page Load",
                event_trigger_type="pageload",
                issue_types=["Tag presence"],
            ),
        ]
    )
    return rows
