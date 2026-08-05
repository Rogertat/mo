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
        "page": "Page Load",
        "interaction": "Hover",
    }.items():
        add(MAPPING_KIND_PATH_ROOT_TO_INTERACTION, path_root, target=interaction)

    for scenario_id, issue_types in {
        "adobe_page_view": ["Tag presence"],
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
        "horizontal_scroll_tracking": ["Scroll depth"],
        "infinite_scroll_tracking": ["Scroll depth"],
        "sticky_scroll_tracking": ["Scroll depth"],
        "scroll_reveal_animation_tracking": ["Scroll depth"],
        "parallax_scroll_tracking": ["Scroll depth"],
        "cdp_launch_scroll": ["Scroll depth"],
        "cdp_aep_websdk_scroll": ["Scroll depth"],
        "cdp_gtm_scroll": ["Scroll depth"],
        "cdp_launch_horizontal_scroll": ["Scroll depth"],
        "cdp_launch_infinite_scroll": ["Scroll depth"],
        "cdp_launch_sticky_scroll": ["Scroll depth"],
        "cdp_launch_scroll_reveal_animation": ["Scroll depth"],
        "cdp_launch_parallax_scroll": ["Scroll depth"],
        "internal_search_tracking": ["Internal search"],
        "aep_internal_search_classified": ["Internal search"],
        "aep_form_submit_classified": ["Form"],
        "aep_form_start_tracking": ["Form"],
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
        "carousel_slider_tracking": ["Button / CTA"],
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
