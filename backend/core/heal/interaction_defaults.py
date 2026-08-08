"""Default heal interaction mapping rows (seed-only; runtime reads from DB)."""

from __future__ import annotations

from typing import Any, Dict, List

from core.constants.heal import (
    MAPPING_KIND_FORM_PHASE_TRIGGER,
    MAPPING_KIND_INFRASTRUCTURE_SCENARIO,
    MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER,
    MAPPING_KIND_INTERACTION_REQUIRES_RULES,
    MAPPING_KIND_INTERACTION_TRIGGER,
    MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION,
    MAPPING_KIND_PATH_ROOT_TO_INTERACTION,
    MAPPING_KIND_SCENARIO_ISSUE_TYPE,
)



LABEL_PAGE_LOAD = "Page Load"
LABEL_BUTTON_CTA = "Button / CTA"
LABEL_SCROLL_DEPTH = "Scroll depth"
LABEL_INTERNAL_SEARCH = "Internal search"
MSG_ERROR_PAGE = "Error page"
LABEL_TAG_PRESENCE = "Tag presence"
LABEL_LIBRARY_VALIDATION = "Library validation"
LABEL_TAG_FIRING_BEHAVIOR = "Tag firing behavior"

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
        LABEL_PAGE_LOAD: ["pageload"],
    }.items():
        for trigger in triggers:
            add(MAPPING_KIND_INTERACTION_TRIGGER, interaction, trigger=trigger)

    for issue_type, interaction in {
        "Form": "Form",
        LABEL_BUTTON_CTA: "Click",
        LABEL_SCROLL_DEPTH: "Scroll",
        LABEL_INTERNAL_SEARCH: "Search",
        "Hover": "Hover",
        MSG_ERROR_PAGE: LABEL_PAGE_LOAD,
        LABEL_TAG_PRESENCE: LABEL_PAGE_LOAD,
        LABEL_LIBRARY_VALIDATION: LABEL_PAGE_LOAD,
        "Tracking stability": LABEL_PAGE_LOAD,
        LABEL_TAG_FIRING_BEHAVIOR: LABEL_PAGE_LOAD,
        "Navigation": "Click",
        "Overlay": "Click",
        "Input": "Form",
        "Selection": "Click",
        "Media": "Video",
        "Feedback": "Click",
        "Authentication": "Form",
        "Gesture": "Hover",
    }.items():
        add(MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION, issue_type, target=interaction)

    for phase_key, triggers in {
        "formstart": ["focus"],
        "formsubmit": ["submit"],
        "fielderror": ["submit", "click", "change"],
        "formload": ["pageload", "click"],
        "formabandon": ["click", "blur"],
    }.items():
        for trigger in triggers:
            add(MAPPING_KIND_FORM_PHASE_TRIGGER, phase_key, trigger=trigger)

    for path_root, interaction in {
        "internalcampaign": "Click",
        "clickinteraction": "Click",
        "form": "Form",
        "form_id": "Form",
        "form_name": "Form",
        "formid": "Form",
        "formname": "Form",
        "searches": "Search",
        "search": "Search",
        "scroll": "Scroll",
        "video": "Video",
        "page": LABEL_PAGE_LOAD,
        "interaction": "Hover",
    }.items():
        add(MAPPING_KIND_PATH_ROOT_TO_INTERACTION, path_root, target=interaction)

    for scenario_id, issue_types in {
        "adobe_page_view": [LABEL_TAG_PRESENCE],
        "adobe_launch": [LABEL_TAG_PRESENCE],
        "aep_alloy_launch": [LABEL_TAG_PRESENCE],
        "adobe_analytics_beacons": [LABEL_TAG_PRESENCE],
        "adobe_analytics_js": [LABEL_LIBRARY_VALIDATION],
        "rsid_detection": [LABEL_LIBRARY_VALIDATION],
        "pagename_detection": [LABEL_LIBRARY_VALIDATION],
        "multiple_report_suite": [LABEL_TAG_FIRING_BEHAVIOR],
        "multiple_server_calls": [LABEL_TAG_FIRING_BEHAVIOR],
        "button_click_tracking": [LABEL_BUTTON_CTA],
        "button_tracking_summary": [LABEL_BUTTON_CTA],
        "aep_button_click_tracking": [LABEL_BUTTON_CTA],
        "click_to_phone_tracking": [LABEL_BUTTON_CTA],
        "click_to_whatsapp_tracking": [LABEL_BUTTON_CTA],
        "dropdown_menu_tracking": [LABEL_BUTTON_CTA],
        "location_interaction_tracking": [LABEL_BUTTON_CTA],
        "click_to_top_tracking": [LABEL_BUTTON_CTA],
        "scroll_depth_tracking": [LABEL_SCROLL_DEPTH],
        "aep_scroll_depth_tracking": [LABEL_SCROLL_DEPTH],
        "aep_scroll_depth": [LABEL_SCROLL_DEPTH],
        "horizontal_scroll_tracking": [LABEL_SCROLL_DEPTH],
        "infinite_scroll_tracking": [LABEL_SCROLL_DEPTH],
        "sticky_scroll_tracking": [LABEL_SCROLL_DEPTH],
        "scroll_reveal_animation_tracking": [LABEL_SCROLL_DEPTH],
        "parallax_scroll_tracking": [LABEL_SCROLL_DEPTH],
        "cdp_launch_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_aep_websdk_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_gtm_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_launch_horizontal_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_launch_infinite_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_launch_sticky_scroll": [LABEL_SCROLL_DEPTH],
        "cdp_launch_scroll_reveal_animation": [LABEL_SCROLL_DEPTH],
        "cdp_launch_parallax_scroll": [LABEL_SCROLL_DEPTH],
        "internal_search_tracking": [LABEL_INTERNAL_SEARCH],
        "aep_internal_search_classified": [LABEL_INTERNAL_SEARCH],
        "aep_form_submit_classified": ["Form"],
        "aep_form_start_tracking": ["Form"],
        "gtm_hover_tracking": ["Hover"],
        "aep_hover_tracking": ["Hover"],
        "hover_interaction_tracking": ["Hover"],
        "hover_animation_tracking": ["Hover"],
        "hover_dropdown_tracking": ["Hover"],
        "hover_tooltip_tracking": ["Hover"],
        "hover_zoom_tracking": ["Hover"],
        "page404_error_tagging": [MSG_ERROR_PAGE],
        "gtm_tag_presence": [LABEL_TAG_PRESENCE],
        "gtm_library_validation": [LABEL_LIBRARY_VALIDATION],
        "gtm_error_detection": [MSG_ERROR_PAGE],
        "menu_navigation_tracking": ["Navigation"],
        "hamburger_menu_tracking": ["Navigation"],
        "breadcrumb_navigation_tracking": ["Navigation"],
        "pagination_tracking": ["Navigation"],
        "sidebar_navigation_tracking": ["Navigation"],
        "anchor_link_navigation_tracking": ["Navigation"],
        "text_input_tracking": ["Input"],
        "checkbox_selection_tracking": ["Input"],
        "radio_button_selection_tracking": ["Input"],
        "date_picker_tracking": ["Input"],
        "file_upload_tracking": ["Input"],
        "otp_input_tracking": ["Input"],
        "multi_select_dropdown_tracking": ["Selection"],
        "tabs_tracking": ["Selection"],
        "filters_tracking": ["Selection"],
        "sort_selection_tracking": ["Selection"],
        "category_selection_tracking": ["Selection"],
        "modal_interaction_tracking": ["Overlay"],
        "popup_tracking": ["Overlay"],
        "alert_popup_tracking": ["Overlay"],
        "tooltip_tracking": ["Overlay"],
        "side_drawer_tracking": ["Overlay"],
        "fullscreen_overlay_tracking": ["Overlay"],
        "carousel_slider_tracking": [LABEL_BUTTON_CTA],
        "video_play_pause_tracking": ["Media"],
        "image_zoom_tracking": ["Media"],
        "lightbox_interaction_tracking": ["Media"],
        "gallery_interaction_tracking": ["Media"],
        "loading_indicators_tracking": ["Feedback"],
        "progress_bars_tracking": ["Feedback"],
        "success_messages_tracking": ["Feedback"],
        "error_messages_tracking": ["Feedback"],
        "toast_notifications_tracking": ["Feedback"],
        "confirmation_dialogs_tracking": ["Feedback"],
        "login_tracking": ["Authentication"],
        "signup_tracking": ["Authentication"],
        "password_toggle_tracking": ["Authentication"],
        "otp_verification_tracking": ["Authentication"],
        "forgot_password_tracking": ["Authentication"],
        "social_login_tracking": ["Authentication"],
        "swipe_tracking": ["Gesture"],
        "drag_and_drop_tracking": ["Gesture"],
        "pinch_zoom_tracking": ["Gesture"],
        "pull_to_refresh_tracking": ["Gesture"],
        "long_press_tracking": ["Gesture"],
    }.items():
        for issue_type in issue_types:
            add(MAPPING_KIND_SCENARIO_ISSUE_TYPE, scenario_id, target=issue_type)

    for scenario_id in (
        "adobe_page_view",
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
