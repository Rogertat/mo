"""Extended tracking blueprint rows for all registry interaction_filter_keys."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    _aep_click_bindings,
    _aep_click_dimensions,
    _aep_interaction_row,
    _gtm_flat_click_row,
    _internal_campaign_row,
    site_click_category_literal,
)

# (interaction_filter_key, scenario_id, issue_types)
_HOVER_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("hover_animation", "hover_animation_tracking", ["Hover"]),
    ("hover_tooltip", "hover_tooltip_tracking", ["Hover"]),
    ("hover_dropdown", "hover_dropdown_tracking", ["Hover"]),
    ("hover_zoom", "hover_zoom_tracking", ["Hover"]),
)

_SCROLL_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("horizontal_scroll", "horizontal_scroll_tracking", ["Scroll depth"]),
    ("infinite_scroll", "infinite_scroll_tracking", ["Scroll depth"]),
    ("sticky_scroll", "sticky_scroll_tracking", ["Scroll depth"]),
    ("scroll_reveal_animation", "scroll_reveal_animation_tracking", ["Scroll depth"]),
    ("parallax_scroll", "parallax_scroll_tracking", ["Scroll depth"]),
)

_CLICK_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("button_click", "button_click_tracking", ["Button / CTA"]),
    ("card_click", "button_click_tracking", ["Button / CTA"]),
    ("image_click", "image_click_tracking", ["Button / CTA"]),
    ("menu_navigation", "menu_navigation_tracking", ["Navigation"]),
    ("hamburger_menu", "hamburger_menu_tracking", ["Navigation"]),
    ("breadcrumb_navigation", "breadcrumb_navigation_tracking", ["Navigation"]),
    ("pagination", "pagination_tracking", ["Navigation"]),
    ("sidebar_navigation", "sidebar_navigation_tracking", ["Navigation"]),
    ("anchor_link_navigation", "anchor_link_navigation_tracking", ["Navigation"]),
    ("multi_select_dropdown", "selection_tracking", ["Selection"]),
    ("tabs", "selection_tracking", ["Selection"]),
    ("filters", "selection_tracking", ["Selection"]),
    ("sort_selection", "selection_tracking", ["Selection"]),
    ("category_selection", "selection_tracking", ["Selection"]),
    ("modal_interaction", "popup_overlay_tracking", ["Popup"]),
    ("alert_popup", "popup_overlay_tracking", ["Popup"]),
    ("tooltip", "popup_overlay_tracking", ["Popup"]),
    ("side_drawer", "popup_overlay_tracking", ["Popup"]),
    ("fullscreen_overlay", "popup_overlay_tracking", ["Popup"]),
    ("carousel_slider", "hero_media_tracking", ["Media"]),
    ("video_play_pause", "hero_media_tracking", ["Media"]),
    ("image_zoom", "hero_media_tracking", ["Media"]),
    ("lightbox_interaction", "hero_media_tracking", ["Media"]),
    ("gallery_interaction", "hero_media_tracking", ["Media"]),
    ("swipe", "gesture_tracking", ["Gesture"]),
    ("drag_and_drop", "gesture_tracking", ["Gesture"]),
    ("pinch_zoom", "gesture_tracking", ["Gesture"]),
    ("pull_to_refresh", "gesture_tracking", ["Gesture"]),
    ("long_press", "gesture_tracking", ["Gesture"]),
    ("loading_indicators", "feedback_tracking", ["Feedback"]),
    ("progress_bars", "feedback_tracking", ["Feedback"]),
    ("success_messages", "feedback_tracking", ["Feedback"]),
    ("error_messages", "feedback_tracking", ["Feedback"]),
    ("toast_notifications", "feedback_tracking", ["Feedback"]),
    ("confirmation_dialogs", "feedback_tracking", ["Feedback"]),
)

_FORM_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("text_input", "input_tracking", ["Form"]),
    ("checkbox_selection", "input_tracking", ["Form"]),
    ("radio_button_selection", "input_tracking", ["Form"]),
    ("date_picker", "input_tracking", ["Form"]),
    ("file_upload", "input_tracking", ["Form"]),
    ("otp_input", "input_tracking", ["Form"]),
    ("login", "auth_tracking", ["Authentication"]),
    ("signup", "auth_tracking", ["Authentication"]),
    ("password_toggle", "auth_tracking", ["Authentication"]),
    ("otp_verification", "auth_tracking", ["Authentication"]),
    ("forgot_password", "auth_tracking", ["Authentication"]),
    ("social_login", "auth_tracking", ["Authentication"]),
)


def _label_from_key(key: str) -> str:
    return key.replace("_", " ").strip().title()


def _launch_hover_row(key: str, label: str, scenario_id: str, issue_types: List[str], sort_order: int) -> Dict[str, Any]:
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Hover",
        "datalayer_event_name": "",  # site must supply
        # "datalayer_event_name": "hover",
        "datalayer_root": "hover",
        "event_trigger_type": "mouseover",
        "beacon_type": "link",
        "required_fields": ["element"],
        "optional_fields": [],
        "field_bindings": {"element": "element.text"},
        "dimension_mappings": [{"name": "Hover Element", "data_layer_path": "hover.element"}],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_scroll_row(key: str, label: str, scenario_id: str, issue_types: List[str], sort_order: int) -> Dict[str, Any]:
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Scroll",
        "datalayer_event_name": "",  # site must supply
        # "datalayer_event_name": "scrollDepth",
        "datalayer_root": "scroll",
        "event_trigger_type": "scroll",
        "beacon_type": "link",
        "required_fields": ["percent"],
        "optional_fields": [],
        "field_bindings": {"percent": "literal:<Scroll Percent>"},
        "dimension_mappings": [{"name": "Scroll Percent", "data_layer_path": "scroll.percent"}],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_form_row(key: str, label: str, scenario_id: str, issue_types: List[str], sort_order: int) -> Dict[str, Any]:
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": "",  # site must supply
        # "datalayer_event_name": "formStart",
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
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_scroll_row(key: str, label: str, scenario_id: str, issue_types: List[str], sort_order: int) -> Dict[str, Any]:
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Scroll",
        "datalayer_event_name": "",  # site must supply
        # "datalayer_event_name": "scroll",
        "datalayer_root": "",
        "event_trigger_type": "scroll",
        "beacon_type": None,
        "required_fields": ["percent_scrolled"],
        "optional_fields": [],
        "field_bindings": {"percent_scrolled": "literal:<Scroll Percent>"},
        "dimension_mappings": [{"name": "Scroll Percent", "data_layer_path": "percent_scrolled"}],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_form_row(key: str, label: str, scenario_id: str, issue_types: List[str], sort_order: int) -> Dict[str, Any]:
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": "",  # site must supply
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
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _rows_for_subtype(
    key: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
    *,
    template: str,
) -> List[Dict[str, Any]]:
    label = _label_from_key(key)
    if template == "hover":
        return [
            _launch_hover_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name="",  # site must supply — was "hover"
                issue_types=issue_types,
            ),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                coarse_interaction="Hover",
                event_trigger_type="mouseover",
                issue_types=issue_types,
            ),
        ]
    if template == "scroll":
        return [
            _launch_scroll_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_scroll_row(key, label, scenario_id, issue_types, sort_order),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.scroll",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings={"name": "literal:<Scroll Percent>", "type": "literal:other"},
                dimension_mappings=[
                    {"name": "Scroll Milestone", "data_layer_path": "web.webInteraction.name"},
                ],
                coarse_interaction="Scroll",
                event_trigger_type="scroll",
                issue_types=issue_types,
            ),
        ]
    if template == "form":
        return [
            _launch_form_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_form_row(key, label, scenario_id, issue_types, sort_order),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.formStart",
                root="web.webInteraction",
                required_fields=["name"],
                field_bindings={"name": "literal:<Form Name>", "type": "literal:other"},
                dimension_mappings=[
                    {"name": "Form Name", "data_layer_path": "web.webInteraction.name"},
                ],
                coarse_interaction="Form",
                event_trigger_type="focus",
                issue_types=issue_types,
            ),
        ]
    # click / interaction default — category literals match site CLICK_SUBTYPES
    category = site_click_category_literal(key, label)
    return [
        _internal_campaign_row(
            interaction_filter_key=key,
            label=label,
            category_literal=category,
            scenario_id=scenario_id,
            sort_order=sort_order,
        ),
        _gtm_flat_click_row(
            interaction_filter_key=key,
            label=label,
            scenario_id=scenario_id,
            sort_order=sort_order,
            issue_types=issue_types,
        ),
        _aep_interaction_row(
            interaction_filter_key=key,
            label=label,
            scenario_id=scenario_id,
            sort_order=sort_order,
            event_type="web.webinteraction.linkClicks",
            root="web.webInteraction",
            required_fields=["name"],
            field_bindings=_aep_click_bindings(),
            dimension_mappings=_aep_click_dimensions(),
            issue_types=issue_types,
        ),
    ]


def extended_tracking_blueprint_rows() -> List[Dict[str, Any]]:
    """Blueprint rows for the 56 registry keys not covered by the core 15-key seed."""
    rows: List[Dict[str, Any]] = []
    sort_order = 100

    def extend_group(specs: Tuple[Tuple[str, str, List[str]], ...], template: str) -> None:
        nonlocal sort_order
        for key, scenario_id, issue_types in specs:
            rows.extend(
                _rows_for_subtype(
                    key,
                    scenario_id,
                    issue_types,
                    sort_order,
                    template=template,
                )
            )
            sort_order += 1

    extend_group(_HOVER_SUBTYPES, "hover")
    extend_group(_SCROLL_SUBTYPES, "scroll")
    extend_group(_FORM_SUBTYPES, "form")
    extend_group(_CLICK_SUBTYPES, "click")
    return rows


def extended_interaction_filter_keys() -> List[str]:
    keys: List[str] = []
    for group in (_HOVER_SUBTYPES, _SCROLL_SUBTYPES, _FORM_SUBTYPES, _CLICK_SUBTYPES):
        keys.extend(item[0] for item in group)
    return keys
