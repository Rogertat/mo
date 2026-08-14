"""Parse GA4 collect requests into normalized event dicts for prescriptive compare."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote

GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net", "google.com")
GA4_PATHS = ("/collect", "/g/collect", "/mp/collect")

# Auto-fired GA4 events that are not user click interactions.
GA4_BASELINE_EVENT_NAMES = frozenset(
    {
        "scroll",
        "page_view",
        "page_scroll",
        "user_engagement",
        "scroll_depth",
        "scrolldepth",
        "scroll depth",
        "percent_scrolled",
        "percentage_scrolled",
    }
)

# GTM audit: the nine click interaction categories selected in the UI.
GTM_CLICK_INTERACTION_FILTER_KEYS = frozenset(
    {
        "button_click",
        "text_link",
        "logo_home",
        "click_phone",
        "click_whatsapp",
        "click_to_top",
        "card_click",
        "image_click",
    }
)

# Authentication family: click-shaped heals (login submit, OTP verify, etc.).
GTM_AUTH_INTERACTION_FILTER_KEYS = frozenset(
    {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)

# Input Interactions: change-shaped heals (field name/id only — never values).
GTM_INPUT_INTERACTION_FILTER_KEYS = frozenset(
    {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
)

# Internal site search: submit / Enter → dataLayer search + search_term (not click/change).
GTM_SEARCH_INTERACTION_FILTER_KEYS = frozenset({"search"})

# Form start: first field focus/input → dataLayer formStart (not click on the form).
GTM_FORM_START_INTERACTION_FILTER_KEYS = frozenset({"form", "form_start"})

# Selection family: tabs/filters click inject; sort / multi-select change inject.
GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS = frozenset(
    {"tabs", "filters", "category_selection"}
)
GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS = frozenset(
    {"sort_selection", "multi_select_dropdown"}
)

# Navigation family: all click-shaped inject (menu / breadcrumb / pagination / …).
GTM_NAVIGATION_INTERACTION_FILTER_KEYS = frozenset(
    {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
)

# Popup & Overlay: click-shaped inject (tooltip / drawer / fullscreen surface).
GTM_POPUP_INTERACTION_FILTER_KEYS = frozenset(
    {"tooltip", "side_drawer", "fullscreen_overlay"}
)

# Hover family: real hover/mouseover inject, not click.
GTM_HOVER_INTERACTION_FILTER_KEYS = frozenset(
    {
        "hover",
        "hover_animation",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
    }
)

# Media family: click-shaped inject (carousel / video / zoom / lightbox / gallery).
GTM_MEDIA_INTERACTION_FILTER_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
)

# Feedback: toast / status surfaces are IMPRESSIONS (visibility inject);
# confirmation dialogs remain click-shaped.
GTM_FEEDBACK_IMPRESSION_FILTER_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
    }
)

GTM_FEEDBACK_CLICK_FILTER_KEYS = frozenset(
    {
        "confirmation_dialogs",
    }
)

# Feedback family (impression + click).
GTM_FEEDBACK_INTERACTION_FILTER_KEYS = (
    GTM_FEEDBACK_IMPRESSION_FILTER_KEYS | GTM_FEEDBACK_CLICK_FILTER_KEYS
)

# Gesture: real swipe/drag/pinch inject (touch/pointer), not carousel-arrow click.
GTM_GESTURE_INTERACTION_FILTER_KEYS = frozenset(
    {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)

GTM_INJECT_INTERACTION_FILTER_KEYS = (
    GTM_CLICK_INTERACTION_FILTER_KEYS
    | GTM_AUTH_INTERACTION_FILTER_KEYS
    | GTM_INPUT_INTERACTION_FILTER_KEYS
    | GTM_SEARCH_INTERACTION_FILTER_KEYS
    | GTM_FORM_START_INTERACTION_FILTER_KEYS
    | GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS
    | GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS
    | GTM_NAVIGATION_INTERACTION_FILTER_KEYS
    | GTM_POPUP_INTERACTION_FILTER_KEYS
    | GTM_HOVER_INTERACTION_FILTER_KEYS
    | GTM_MEDIA_INTERACTION_FILTER_KEYS
    | GTM_FEEDBACK_INTERACTION_FILTER_KEYS
    | GTM_GESTURE_INTERACTION_FILTER_KEYS
)

GA4_CTA_LINK_PROOF_EVENT_NAMES = frozenset(
    {
        "custom_link",
        "internal_link",
        "internal_campaign_click",
        "outbound_link",
        "nav_click",
        "navigation_click",
    }
)

# Automatic / outbound-style events — tracking fired but not intentional CTA naming.
# Parallel to Adobe AppMeasurement pe=lnk_e (exit link → Mis-Track).
GA4_OUTBOUND_EXIT_EVENT_NAMES = frozenset(
    {
        "outbound_link",
        "exit_link",
        "external_link",
        "outbound",
        "exit",
        # GA4 Enhanced Measurement auto outbound click (en=click + outbound params).
        "click",
    }
)


def normalize_ga4_event_name(raw: str) -> str:
    try:
        return re.sub(r"[\s\-_]+", "_", (raw or "").strip().lower())
    except Exception:
        return (raw or "").strip().lower()


def is_ga4_baseline_event_name(norm_name: str) -> bool:
    """True when a normalized GA4 event is ambient page noise, not a click."""
    if not norm_name:
        return False
    baseline = {normalize_ga4_event_name(n) for n in GA4_BASELINE_EVENT_NAMES}
    if norm_name in baseline:
        return True
    if norm_name.startswith("page_view") or norm_name.startswith("page_scroll"):
        return True
    if "scroll" in norm_name:
        return True
    if norm_name.startswith("user_engagement"):
        return True
    return False


def is_ga4_click_proof_event_name(norm_name: str) -> bool:
    """
    True when a GA4 ``en`` value proves a click interaction fired on g/collect.

    GTM click audits treat any non-baseline event name containing ``click`` as valid
    proof (e.g. internalcampaignClick, cta_click, banner_click).
    """
    if not norm_name or is_ga4_baseline_event_name(norm_name):
        return False
    if norm_name in ("file_download", "form_submit", "generate_lead"):
        return True
    if norm_name in GA4_CTA_LINK_PROOF_EVENT_NAMES:
        return True
    if norm_name.endswith("_link"):
        return True
    if "click" in norm_name or norm_name.endswith("_click"):
        return True
    return False


def ga4_event_name_from_push(push: Dict[str, Any]) -> str:
    if not isinstance(push, dict):
        return ""
    for key in ("event", "eventName", "en"):
        value = str(push.get(key) or "").strip()
        if value:
            return value
    return ""


def gtm_click_proof_event_names(pushes: List[Dict[str, Any]]) -> List[str]:
    """Distinct GA4 event names from pushes/beacons that qualify as click proof."""
    names: List[str] = []
    seen: set[str] = set()
    for push in pushes or []:
        raw = ga4_event_name_from_push(push)
        norm = normalize_ga4_event_name(raw)
        if not raw or not is_ga4_click_proof_event_name(norm):
            continue
        key = norm
        if key in seen:
            continue
        seen.add(key)
        names.append(raw)
    return names


def _truthy_ep_flag(value: Any) -> bool:
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y"}


def is_ga4_outbound_exit_style_event_name(norm_name: str) -> bool:
    """True for automatic outbound/exit-style GA4 names (Mis-Track, not Accurate)."""
    name = normalize_ga4_event_name(norm_name)
    if not name:
        return False
    if name in GA4_OUTBOUND_EXIT_EVENT_NAMES:
        return True
    if "outbound" in name or name.startswith("exit_") or name.endswith("_exit"):
        return True
    return False


def is_ga4_preferred_intentional_click_event_name(norm_name: str) -> bool:
    """Intentional CTA naming — Accurate. Excludes bare Enhanced Measurement ``click``."""
    name = normalize_ga4_event_name(norm_name)
    if not name or is_ga4_baseline_event_name(name):
        return False
    if name in ("file_download", "form_submit", "generate_lead"):
        return True
    if name == "click" or is_ga4_outbound_exit_style_event_name(name):
        return False
    return "click" in name or name.endswith("_click")


def is_ga4_outbound_exit_push(push: Dict[str, Any]) -> bool:
    """True when a GA4/DL push is automatic outbound/exit tracking."""
    if not isinstance(push, dict):
        return False
    norm = normalize_ga4_event_name(ga4_event_name_from_push(push))
    if not norm or not is_ga4_click_proof_event_name(norm):
        return False
    if is_ga4_preferred_intentional_click_event_name(norm):
        return False
    if is_ga4_outbound_exit_style_event_name(norm):
        return True
    # Enhanced Measurement sometimes stamps outbound on other names.
    if _truthy_ep_flag(push.get("ep.outbound")) or _truthy_ep_flag(push.get("outbound")):
        return True
    return False


def gtm_click_proofs_are_outbound_exit_only(pushes: List[Dict[str, Any]]) -> bool:
    """True when click proof exists and every proof hit is outbound/exit-style (no intentional CTA)."""
    proof_pushes = [
        push
        for push in (pushes or [])
        if isinstance(push, dict)
        and is_ga4_click_proof_event_name(
            normalize_ga4_event_name(ga4_event_name_from_push(push))
        )
    ]
    if not proof_pushes:
        return False
    if any(
        is_ga4_preferred_intentional_click_event_name(
            normalize_ga4_event_name(ga4_event_name_from_push(push))
        )
        for push in proof_pushes
    ):
        return False
    return all(is_ga4_outbound_exit_push(push) for push in proof_pushes)


def is_gtm_click_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_CLICK_INTERACTION_FILTER_KEYS


def is_gtm_auth_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_AUTH_INTERACTION_FILTER_KEYS


def is_gtm_input_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_INPUT_INTERACTION_FILTER_KEYS


def is_gtm_selection_click_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS


def is_gtm_selection_change_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS


def is_gtm_navigation_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_NAVIGATION_INTERACTION_FILTER_KEYS


def is_gtm_popup_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_POPUP_INTERACTION_FILTER_KEYS


def is_gtm_media_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_MEDIA_INTERACTION_FILTER_KEYS


def is_gtm_feedback_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_FEEDBACK_INTERACTION_FILTER_KEYS


def is_gtm_feedback_impression_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_FEEDBACK_IMPRESSION_FILTER_KEYS


def is_gtm_gesture_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_GESTURE_INTERACTION_FILTER_KEYS


def is_gtm_inject_interaction_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in GTM_INJECT_INTERACTION_FILTER_KEYS


def is_ga4_collect_url(url: str) -> bool:
    try:
        from urllib.parse import urlparse

        parsed = urlparse(url or "")
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").rstrip("/") or "/"
        if path in ("/ccm/collect",) or path.startswith("/ccm/"):
            return False
        if not any(host.endswith(suffix) for suffix in GA4_HOST_SUFFIXES):
            return False
        return any(path.endswith(path_suffix) or path == path_suffix for path_suffix in GA4_PATHS)
    except Exception:
        return False


def _merge_ga4_body(qs: Dict[str, List[str]], body: Dict[str, Any]) -> None:
    body_en = body.get("en")
    for key, value in body.items():
        if key == "en":
            continue
        if str(key).startswith("ep."):
            qs[key] = value if isinstance(value, list) else [value]
            continue
        if key not in qs:
            qs[key] = value if isinstance(value, list) else [value]
    if body_en is not None:
        qs["en"] = body_en if isinstance(body_en, list) else [body_en]


def parse_ga4_collect_events(*, url: str = "", query: str = "", post_data: str = "") -> List[Dict[str, Any]]:
    """Return normalized GA4 events as flat dicts with event + ep.* fields."""
    try:
        qs = parse_qs(query or "")
        if post_data and str(post_data).strip():
            body = str(post_data).strip()
            if body.startswith("{"):
                payload = json.loads(body)
                if isinstance(payload, dict) and isinstance(payload.get("events"), list):
                    events: List[Dict[str, Any]] = []
                    for ev in payload.get("events") or []:
                        if not isinstance(ev, dict):
                            continue
                        name = str(ev.get("name") or "").strip()
                        params = ev.get("params") if isinstance(ev.get("params"), dict) else {}
                        row: Dict[str, Any] = {"event": name or "unknown_event"}
                        for key, value in params.items():
                            if value is None:
                                continue
                            field = str(key)
                            if not field.startswith("ep."):
                                field = f"ep.{field}"
                            row[field] = str(value)
                        events.append(row)
                    return events
            else:
                body_qs = parse_qs(body)
                flat_body = {k: (v[0] if len(v) == 1 else v) for k, v in body_qs.items()}
                _merge_ga4_body(qs, flat_body)

        names = qs.get("en") or []
        if not names:
            return []
        events = []
        for name in names:
            event_name = unquote(str(name or "")).strip() or "unknown_event"
            row: Dict[str, Any] = {"event": event_name}
            for key, values in qs.items():
                if not str(key).startswith("ep."):
                    continue
                if not values:
                    continue
                row[str(key)] = unquote(str(values[0]))
            events.append(row)
        return events
    except Exception:
        return []


def ga4_events_from_beacon(url: str, post_data: str = "") -> List[Dict[str, Any]]:
    if not is_ga4_collect_url(url):
        return []
    try:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        return parse_ga4_collect_events(url=url, query=parsed.query or "", post_data=post_data or "")
    except Exception:
        return []
