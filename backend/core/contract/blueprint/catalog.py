"""Extended tracking blueprint rows for all registry interaction_filter_keys."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from core.contract.blueprint.defaults import (
    CLICK_INTERACTION_DIMENSIONS,
    CLICK_INTERACTION_EVENT,
    CLICK_INTERACTION_ROOT,
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    _aep_click_bindings,
    _aep_click_dimensions,
    _aep_interaction_row,
    _click_interaction_bindings,
    _gtm_flat_click_row,
    _internal_campaign_row,
    site_click_category_literal,
)


KEY_ELEMENT_NAME = "element.name"
LABEL_FORM_ID = "Form ID"
LABEL_FORM_NAME = "Form Name"
LITERAL_OTHER = "literal:other"
KEY_WEB_WEB_INTERACTION_NAME = "web.webInteraction.name"
LABEL_SCROLL_DEPTH = "Scroll depth"
LABEL_BUTTON_CTA = "Button / CTA"
LITERAL_SCROLL_PERCENT = "literal:<Scroll Percent>"
LITERAL_FORM_NAME = "literal:<Form Name>"
KEY_WEB_WEB_INTERACTION = "web.webInteraction"

# (interaction_filter_key, scenario_id, issue_types)
_HOVER_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("hover_animation", "hover_animation_tracking", ["Hover"]),
    ("hover_tooltip", "hover_tooltip_tracking", ["Hover"]),
    ("hover_dropdown", "hover_dropdown_tracking", ["Hover"]),
    ("hover_zoom", "hover_zoom_tracking", ["Hover"]),
)

_SCROLL_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("horizontal_scroll", "horizontal_scroll_tracking", [LABEL_SCROLL_DEPTH]),
    ("infinite_scroll", "infinite_scroll_tracking", [LABEL_SCROLL_DEPTH]),
    ("sticky_scroll", "sticky_scroll_tracking", [LABEL_SCROLL_DEPTH]),
    ("scroll_reveal_animation", "scroll_reveal_animation_tracking", [LABEL_SCROLL_DEPTH]),
    ("parallax_scroll", "parallax_scroll_tracking", [LABEL_SCROLL_DEPTH]),
)

_CLICK_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("button_click", "button_click_tracking", [LABEL_BUTTON_CTA]),
    ("card_click", "button_click_tracking", [LABEL_BUTTON_CTA]),
    ("image_click", "image_click_tracking", [LABEL_BUTTON_CTA]),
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

# Input Interactions field subtypes (change inject) — scenario IDs match input_probe.
_INPUT_FIELD_FILTER_KEYS = frozenset(
    {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
)

# Selection family: tabs/filters click inject; sort / multi-select change inject.
_SELECTION_CLICK_FILTER_KEYS = frozenset({"tabs", "filters", "category_selection"})
_SELECTION_CHANGE_FILTER_KEYS = frozenset({"sort_selection", "multi_select_dropdown"})
_SELECTION_FILTER_KEYS = _SELECTION_CLICK_FILTER_KEYS | _SELECTION_CHANGE_FILTER_KEYS
_NAVIGATION_CLICK_FILTER_KEYS = frozenset(
    {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
)
_POPUP_CLICK_FILTER_KEYS = frozenset({"tooltip", "side_drawer", "fullscreen_overlay"})
_MEDIA_CLICK_FILTER_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
)
_FEEDBACK_CLICK_FILTER_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
    }
)
_GESTURE_CLICK_FILTER_KEYS = frozenset(
    {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)
# AEP gesture recipes use isolated eventTypes (not linkClicks).
_GESTURE_AEP_EVENT_BY_KEY = {
    "swipe": ("web.gesture.swipe", "Swipe"),
    "drag_and_drop": ("web.gesture.dragDrop", "Drag and drop"),
    "pinch_zoom": ("web.gesture.pinchZoom", "Pinch zoom"),
    "pull_to_refresh": ("web.gesture.pullToRefresh", "Pull to refresh"),
    "long_press": ("web.gesture.longPress", "Long press"),
}

_FORM_SUBTYPES: Tuple[Tuple[str, str, List[str]], ...] = (
    ("text_input", "text_input_tracking", ["Input"]),
    ("checkbox_selection", "checkbox_selection_tracking", ["Input"]),
    ("radio_button_selection", "radio_button_selection_tracking", ["Input"]),
    ("date_picker", "date_picker_tracking", ["Input"]),
    ("file_upload", "file_upload_tracking", ["Input"]),
    ("otp_input", "otp_input_tracking", ["Input"]),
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
        # Default event for Launch inject Auto Heal (listen still prefers site pushes).
        "datalayer_event_name": "scrollDepth",
        "datalayer_root": "scroll",
        "event_trigger_type": "scroll",
        "beacon_type": "link",
        "required_fields": ["percent"],
        "optional_fields": [],
        "field_bindings": {"percent": LITERAL_SCROLL_PERCENT},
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
            "name": LITERAL_FORM_NAME,
            "category": "literal:<Form Category>",
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_NAME, "data_layer_path": "form.name"},
            {"name": "Form Category", "data_layer_path": "form.category"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_input_change_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch input-field heals: Core Change inject → fieldChange / form.name (never value)."""
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": "fieldChange",
        "datalayer_root": "form",
        "event_trigger_type": "change",
        "beacon_type": "link",
        "required_fields": ["name"],
        "optional_fields": ["category"],
        "field_bindings": {
            "name": KEY_ELEMENT_NAME,
            "category": "literal:Input",
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_NAME, "data_layer_path": "form.name"},
            {"name": "Form Category", "data_layer_path": "form.category"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_auth_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch auth heals are Core Click inject (login submit, OTP verify, etc.)."""
    category = site_click_category_literal(key, "Authentication")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_selection_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch selection click heals: Core Click inject (tabs / filters)."""
    category = site_click_category_literal(key, "Selection")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_navigation_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch navigation click heals: Core Click inject (menu / breadcrumb / …)."""
    category = site_click_category_literal(key, "Navigation")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_popup_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch popup/overlay click heals: Core Click inject (tooltip / drawer / overlay)."""
    category = site_click_category_literal(key, "Popup")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_media_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch media click heals: Core Click inject (carousel / zoom / lightbox / video)."""
    category = site_click_category_literal(key, "Media")
    coarse = "Video" if key == "video_play_pause" else "Click"
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": coarse,
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_feedback_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch feedback click heals: Core Click inject on toast / dialog / status CSS."""
    category = site_click_category_literal(key, "Feedback")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_gesture_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch gesture heals: Core Click inject on gesture surfaces (AEP uses custom-code)."""
    category = site_click_category_literal(key, "Gesture")
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Click",
        "datalayer_event_name": CLICK_INTERACTION_EVENT,
        "datalayer_root": CLICK_INTERACTION_ROOT,
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["label", "category"],
        "optional_fields": ["placement"],
        "field_bindings": _click_interaction_bindings(category),
        "dimension_mappings": list(CLICK_INTERACTION_DIMENSIONS),
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _launch_selection_change_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """Launch selection change heals: Core Change → fieldChange (never option value)."""
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": "fieldChange",
        "datalayer_root": "form",
        "event_trigger_type": "change",
        "beacon_type": "link",
        "required_fields": ["name"],
        "optional_fields": ["category"],
        "field_bindings": {
            "name": KEY_ELEMENT_NAME,
            "category": "literal:Selection",
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_NAME, "data_layer_path": "form.name"},
            {"name": "Form Category", "data_layer_path": "form.category"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_selection_change_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """GTM selection change heals: change listener inject (field name/id only)."""
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": key,
        "datalayer_root": "",
        "event_trigger_type": "change",
        "beacon_type": None,
        "required_fields": ["form_id"],
        "optional_fields": ["form_name", "field_name"],
        "field_bindings": {
            "form_id": KEY_ELEMENT_NAME,
            "form_name": KEY_ELEMENT_NAME,
            "field_name": KEY_ELEMENT_NAME,
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_ID, "data_layer_path": "form_id"},
            {"name": LABEL_FORM_NAME, "data_layer_path": "form_name"},
            {"name": "Field Name", "data_layer_path": "field_name"},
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
        "datalayer_event_name": "scroll",
        "datalayer_root": "",
        "event_trigger_type": "scroll",
        "beacon_type": None,
        "required_fields": ["percent_scrolled"],
        "optional_fields": [],
        "field_bindings": {"percent_scrolled": LITERAL_SCROLL_PERCENT},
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
            "form_id": LITERAL_FORM_NAME,
            "form_name": LITERAL_FORM_NAME,
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_ID, "data_layer_path": "form_id"},
            {"name": LABEL_FORM_NAME, "data_layer_path": "form_name"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_input_change_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """GTM input-field heals: change listener inject (field name/id only — never value)."""
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": key,
        "datalayer_root": "",
        "event_trigger_type": "change",
        "beacon_type": None,
        "required_fields": ["form_id"],
        "optional_fields": ["form_name", "field_name"],
        "field_bindings": {
            "form_id": KEY_ELEMENT_NAME,
            "form_name": KEY_ELEMENT_NAME,
            "field_name": KEY_ELEMENT_NAME,
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_ID, "data_layer_path": "form_id"},
            {"name": LABEL_FORM_NAME, "data_layer_path": "form_name"},
            {"name": "Field Name", "data_layer_path": "field_name"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


def _gtm_auth_click_row(
    key: str,
    label: str,
    scenario_id: str,
    issue_types: List[str],
    sort_order: int,
) -> Dict[str, Any]:
    """GTM auth heals are click-shaped inject (login submit, OTP verify, etc.)."""
    return {
        "interaction_filter_key": key,
        "platform": PLATFORM_GTM,
        "label": label,
        "coarse_interaction": "Form",
        "datalayer_event_name": key,
        "datalayer_root": "",
        "event_trigger_type": "click",
        "beacon_type": None,
        "required_fields": ["form_id"],
        "optional_fields": ["form_name", "link_text"],
        "field_bindings": {
            "form_id": LITERAL_FORM_NAME,
            "form_name": LITERAL_FORM_NAME,
            "link_text": "element.text",
        },
        "dimension_mappings": [
            {"name": LABEL_FORM_ID, "data_layer_path": "form_id"},
            {"name": LABEL_FORM_NAME, "data_layer_path": "form_name"},
            {"name": "Link Text", "data_layer_path": "link_text"},
        ],
        "scenario_id": scenario_id,
        "issue_types": list(issue_types),
        "is_active": True,
        "sort_order": sort_order,
    }


# Ground truth 2026-07-12 (docs/aep-interaction-call-log/): real auth tracking arrives as
# web.webinteraction.linkClicks on the submit/toggle CLICK (Luma login: name='SIGN IN',
# linkClicks.value=1); web.webinteraction.formStart never occurs in the wild, so a formStart
# contract can never PASS. These form-template keys therefore get the click-shaped AEP row.
_AEP_CLICK_CONTRACT_FORM_KEYS = frozenset(
    {"login", "signup", "password_toggle", "otp_verification", "forgot_password", "social_login"}
)

# Observe-only feedback probes never click (scroll-into-view + wait), so a click contract can
# only false-FAIL them. With no AEP blueprint row the prescriptive probe falls back to the
# legacy observed-tracking verdict (prescriptive_probe.py AEP no-blueprint special case),
# which asserts exactly the honest semantic: was any interaction XDM observed?
_AEP_NO_CONTRACT_KEYS = frozenset(
    {"loading_indicators", "progress_bars", "success_messages", "error_messages"}
)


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
            # Same re-shape as the base hover key (defaults.py): the hover recipe sends its
            # own eventType so hovers never count as clicks — a linkClicks hover contract can
            # only be satisfied by that pollution (proven live 2026-07-12).
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.hover",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings={"name": "literal:<Hover Element>", "type": LITERAL_OTHER},
                dimension_mappings=[
                    {"name": "Hover Element", "data_layer_path": KEY_WEB_WEB_INTERACTION_NAME},
                ],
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
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings={"name": LITERAL_SCROLL_PERCENT, "type": LITERAL_OTHER},
                dimension_mappings=[
                    {"name": "Scroll Milestone", "data_layer_path": KEY_WEB_WEB_INTERACTION_NAME},
                ],
                coarse_interaction="Scroll",
                event_trigger_type="scroll",
                issue_types=issue_types,
            ),
        ]
    if template == "form":
        if key in _AEP_CLICK_CONTRACT_FORM_KEYS:
            aep_row = _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                coarse_interaction="Form",
                event_trigger_type="click",
                issue_types=issue_types,
            )
        else:
            # Input-family re-shape (2026-07-12): formStart never occurs in the wild (Phase-2
            # ground truth), so these contracts assert the honest field-interaction eventTypes
            # the WBS 9.3/9.5 recipes deploy — fieldChange for value changes, fileUpload for
            # file inputs. Native `change` is the trigger for both.
            event_type = (
                "web.webinteraction.fileUpload"
                if key == "file_upload"
                else "web.webinteraction.fieldChange"
            )
            aep_row = _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type=event_type,
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings={"name": "literal:<Field Name>", "type": LITERAL_OTHER},
                dimension_mappings=[
                    {"name": "Field Name", "data_layer_path": KEY_WEB_WEB_INTERACTION_NAME},
                ],
                coarse_interaction="Form",
                event_trigger_type="change",
                issue_types=issue_types,
            )
        if key in _AEP_CLICK_CONTRACT_FORM_KEYS:
            launch_row = _launch_auth_click_row(key, label, scenario_id, issue_types, sort_order)
            gtm_row = _gtm_auth_click_row(key, label, scenario_id, issue_types, sort_order)
        elif key in _INPUT_FIELD_FILTER_KEYS:
            launch_row = _launch_input_change_row(
                key, label, scenario_id, issue_types, sort_order
            )
            gtm_row = _gtm_input_change_row(key, label, scenario_id, issue_types, sort_order)
        else:
            launch_row = _launch_form_row(key, label, scenario_id, issue_types, sort_order)
            gtm_row = _gtm_form_row(key, label, scenario_id, issue_types, sort_order)
        return [launch_row, gtm_row, aep_row]
    # click / interaction default — category literals match site CLICK_SUBTYPES
    # Selection change keys: Core Change inject (sort / multi-select), not clickInteraction.
    if key in _SELECTION_CHANGE_FILTER_KEYS:
        rows = [
            _launch_selection_change_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_selection_change_row(key, label, scenario_id, issue_types, sort_order),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                issue_types=issue_types,
            ),
        ]
        return rows

    category = site_click_category_literal(key, label)
    if key in _SELECTION_CLICK_FILTER_KEYS:
        rows = [
            _launch_selection_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                issue_types=issue_types,
            ),
        ]
        return rows

    if key in _NAVIGATION_CLICK_FILTER_KEYS:
        rows = [
            _launch_navigation_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                issue_types=issue_types,
            ),
        ]
        return rows

    if key in _POPUP_CLICK_FILTER_KEYS:
        rows = [
            _launch_popup_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
        ]
        if key == "fullscreen_overlay":
            # AEP keeps viewport impression; Launch/GTM use click inject on overlay CSS.
            rows.append(
                _aep_interaction_row(
                    interaction_filter_key=key,
                    label=label,
                    scenario_id=scenario_id,
                    sort_order=sort_order,
                    event_type="web.overlay.impression",
                    root=KEY_WEB_WEB_INTERACTION,
                    required_fields=["name"],
                    field_bindings={"name": "literal:<Overlay>", "type": LITERAL_OTHER},
                    dimension_mappings=[
                        {"name": "Overlay", "data_layer_path": KEY_WEB_WEB_INTERACTION_NAME},
                    ],
                    coarse_interaction="Popup",
                    event_trigger_type="viewport",
                    issue_types=issue_types,
                )
            )
        else:
            rows.append(
                _aep_interaction_row(
                    interaction_filter_key=key,
                    label=label,
                    scenario_id=scenario_id,
                    sort_order=sort_order,
                    event_type="web.webinteraction.linkClicks",
                    root=KEY_WEB_WEB_INTERACTION,
                    required_fields=["name"],
                    field_bindings=_aep_click_bindings(),
                    dimension_mappings=_aep_click_dimensions(),
                    issue_types=issue_types,
                )
            )
        return rows

    if key in _MEDIA_CLICK_FILTER_KEYS:
        rows = [
            _launch_media_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                issue_types=issue_types,
            ),
        ]
        return rows

    if key in _FEEDBACK_CLICK_FILTER_KEYS:
        # Launch/GTM: click inject on AEP feedback CSS. AEP observe-only keys stay
        # without a click contract (legacy observed-tracking verdict).
        rows = [
            _launch_feedback_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
        ]
        if key not in _AEP_NO_CONTRACT_KEYS:
            rows.append(
                _aep_interaction_row(
                    interaction_filter_key=key,
                    label=label,
                    scenario_id=scenario_id,
                    sort_order=sort_order,
                    event_type="web.webinteraction.linkClicks",
                    root=KEY_WEB_WEB_INTERACTION,
                    required_fields=["name"],
                    field_bindings=_aep_click_bindings(),
                    dimension_mappings=_aep_click_dimensions(),
                    issue_types=issue_types,
                )
            )
        return rows

    if key in _GESTURE_CLICK_FILTER_KEYS:
        # Launch/GTM: click inject on gesture CSS (proof uses click). AEP keeps
        # isolated web.gesture.* eventTypes so they cannot false-PASS linkClicks.
        event_type, gesture_name = _GESTURE_AEP_EVENT_BY_KEY[key]
        rows = [
            _launch_gesture_click_row(key, label, scenario_id, issue_types, sort_order),
            _gtm_flat_click_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_name=key,
                issue_types=issue_types,
            ),
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type=event_type,
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings={
                    "name": f"literal:{gesture_name}",
                    "type": LITERAL_OTHER,
                },
                dimension_mappings=[
                    {
                        "name": "Gesture",
                        "data_layer_path": KEY_WEB_WEB_INTERACTION_NAME,
                    },
                ],
                coarse_interaction="Gesture",
                event_trigger_type="custom",
                issue_types=issue_types,
            ),
        ]
        return rows

    rows = [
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
    ]
    if key not in _AEP_NO_CONTRACT_KEYS:
        rows.append(
            _aep_interaction_row(
                interaction_filter_key=key,
                label=label,
                scenario_id=scenario_id,
                sort_order=sort_order,
                event_type="web.webinteraction.linkClicks",
                root=KEY_WEB_WEB_INTERACTION,
                required_fields=["name"],
                field_bindings=_aep_click_bindings(),
                dimension_mappings=_aep_click_dimensions(),
                issue_types=issue_types,
            )
        )
    return rows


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
