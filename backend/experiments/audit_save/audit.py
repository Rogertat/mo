import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.audit.manual_presence_run import insert_running_presence_audit
from database import get_db_session
from experiments.queue_insert import enqueue_message
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

request = {
  "project_id": 849,
  "url": "https://citibank.com.sg/",
  "enable_proxy_rotation": True,
  "max_concurrent": 3,
  "audit_depth": "single",
  "interaction_scope": [
    "button_click",
    "dropdown",
    "hero_banner",
    "hover",
    "loading_indicators",
    "login",
    "menu_navigation",
    "page_load",
    "popup",
    "swipe",
    "text_input",
    "scroll",
    "carousel_slider",
    "drag_and_drop",
    "hamburger_menu",
    "horizontal_scroll",
    "hover_animation",
    "multi_select_dropdown",
    "progress_bars",
    "search",
    "signup",
    "text_link",
    "breadcrumb_navigation",
    "form",
    "hover_tooltip",
    "infinite_scroll",
    "logo_home",
    "password_toggle",
    "pinch_zoom",
    "success_messages",
    "tabs",
    "video_play_pause",
    "checkbox_selection",
    "click_phone",
    "error_messages",
    "filters",
    "hover_dropdown",
    "image_zoom",
    "otp_verification",
    "pagination",
    "pull_to_refresh",
    "sticky_scroll",
    "tooltip",
    "click_whatsapp",
    "forgot_password",
    "hover_zoom",
    "lightbox_interaction",
    "long_press",
    "radio_button_selection",
    "scroll_reveal_animation",
    "side_drawer",
    "sidebar_navigation",
    "sort_selection",
    "toast_notifications",
    "anchor_link_navigation",
    "click_to_top",
    "confirmation_dialogs",
    "date_picker",
    "fullscreen_overlay",
    "gallery_interaction",
    "parallax_scroll",
    "social_login",
    "card_click",
    "file_upload",
    "location",
    "image_click",
    "otp_input"
  ],
  "show_infrastructure_issues": True,
  "discovery_mode": "prescriptive",
  "scan_type": "page_scan",
  "audit_types": [
    "aep_websdk"
  ],
  "audit_type": "aep_websdk"
}


def insert_audit(req):
    audit_request = AnalyticsPresenceAuditRequest(**req)
    audit_session_id = f"audit_{uuid.uuid4()}"
    with get_db_session() as db:
        record = insert_running_presence_audit(
            db,
            request=audit_request,
            platform=req["audit_types"][0],
            audit_session_id=audit_session_id,
            primary_url=req["url"],
            audit_group_id=None,
            audit_types_requested=None,
        )
        audit_id = int(record.id)
    enqueue_message(
        json.dumps(
            {
                "request": req,
                "audit_id": audit_id,
                "audit_session_id": audit_session_id,
            }
        )
    )


if __name__ == "__main__":
    insert_audit(request)
