"""CDP/nodriver interaction slice.

- Launch: 67 catalog-driven interaction_filter_keys
- GTM: 67 catalog-driven interaction_filter_keys
- AEP: 67 catalog-driven interaction_filter_keys
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.cdp_slice.aep_catalog import (
    aep_slice_keys,
    aep_specs_for_keys,
    launch_slice_keys,
    launch_specs_for_keys,
)
from core.audit.cdp_slice.beacon import (
    aep_verdict_for_window,
    extract_payload_summary,
    pick_evidence_beacon,
    summarize_observed_kinds,
)
from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
from core.browser.cdp_collector import CdpEvidenceCollector
from core.interaction.cdp.evidence_window import build_evidence_window
from core.interaction.cdp.inventory import build_cdp_inventory_item
from core.interaction.cdp.safety_policy import classify_cdp_interaction_safety
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)

logger = logging.getLogger(__name__)

BASE_SLICE_KEYS: Set[str] = {"page_load", "button_click", "scroll"}
AEP_SLICE_KEYS: Set[str] = set(aep_slice_keys())
LAUNCH_SLICE_KEYS: Set[str] = set(launch_slice_keys())
GTM_SLICE_KEYS: Set[str] = set(launch_slice_keys())
CDP_SLICE_KEYS: Set[str] = set(LAUNCH_SLICE_KEYS)

CANONICAL_CONTROL_KEYS: Set[str] = {
    "button_click",
    "text_link",
    "logo_home",
    "click_phone",
    "click_whatsapp",
    "click_to_top",
    "card_click",
    "image_click",
    "hero_banner",
    "dropdown",
    "hover_dropdown",
    "tabs",
    "filters",
    "popup",
    "modal_interaction",
    "side_drawer",
    "fullscreen_overlay",
    "category_selection",
    "search",
    "hamburger_menu",
    "menu_navigation",
    "carousel_slider",
    "checkbox_selection",
    "text_input",
    "toast_notifications",
}

# Specific keys must claim before broad button_click / hover nets.
_CLAIM_PRIORITY_KEYS: Tuple[str, ...] = (
    "page_load",
    "click_to_top",
    "logo_home",
    "click_phone",
    "click_whatsapp",
    "hero_banner",
    "card_click",
    "image_click",
    "text_link",
    "search",
    "hamburger_menu",
    "menu_navigation",
    "side_drawer",
    "fullscreen_overlay",
    "popup",
    "modal_interaction",
    "carousel_slider",
    "checkbox_selection",
    "hover_dropdown",
    "dropdown",
)

_BROAD_CLAIM_LAST_KEYS: Tuple[str, ...] = (
    "button_click",
    "hover",
    "hover_animation",
    "hover_zoom",
    "hover_tooltip",
)

# Discrete on-page controls (not page-level body scroll / page_load).
_DISCRETE_CONTROL_ACTIONS: Set[str] = {
    "click",
    "click_nav",
    "click_to_top",
    "hover",
    "fill",
    "fill_submit",
    "form",
    "file",
    "observe",
    "video",
    "gesture_swipe",
    "gesture_pinch",
    "gesture_pull",
    "gesture_longpress",
}

PLATFORM_LABELS = {
    PLATFORM_LAUNCH: "Adobe Analytics",
    PLATFORM_GTM: "GTM/GA4",
    PLATFORM_AEP_WEBSDK: "AEP Web SDK",
}


def _append_inventory_item(
    sink: Optional[List[Dict[str, Any]]],
    seen_ids: Optional[Set[str]],
    *,
    page_url: str,
    filter_key: str,
    category: str,
    action: str,
    discovery_source: str,
    control: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    title: str = "",
) -> None:
    if sink is None:
        return
    item = build_cdp_inventory_item(
        page_url=page_url,
        interaction_filter_key=filter_key,
        category=category,
        action=action,
        discovery_source=discovery_source,
        control=control,
        metadata=metadata,
        title=title,
    )
    item_id = str(item.get("discovery_id") or "").strip()
    if seen_ids is not None and item_id:
        if item_id in seen_ids:
            return
        seen_ids.add(item_id)
    sink.append(item)


def _discover_cap() -> int:
    """Optional discover cap. Default 0 = unlimited (return every matching control).

    Set ``AUDIT_CDP_MAX_PER_KEY`` only when intentionally capping for debugging.
    ``AUDIT_CDP_MAX_BUTTONS`` is accepted as a legacy alias for the same cap.
    """
    raw = os.getenv("AUDIT_CDP_MAX_PER_KEY")
    if raw is None or not str(raw).strip():
        raw = os.getenv("AUDIT_CDP_MAX_BUTTONS")
    if raw is None or not str(raw).strip():
        return 0
    try:
        return max(0, int(raw))
    except ValueError:
        return 0


def _beacon_wait_s() -> float:
    try:
        from env_defaults import env_audit_cdp_beacon_wait_seconds

        return float(env_audit_cdp_beacon_wait_seconds())
    except Exception:
        try:
            return max(0.5, float(os.getenv("AUDIT_CDP_BEACON_WAIT_SECONDS", "4")))
        except ValueError:
            return 4.0


def _beacon_grace_s() -> float:
    try:
        from env_defaults import env_audit_cdp_beacon_grace_seconds

        return float(env_audit_cdp_beacon_grace_seconds())
    except Exception:
        try:
            return max(0.0, float(os.getenv("AUDIT_CDP_BEACON_GRACE_SECONDS", "0.75")))
        except ValueError:
            return 0.75


def _consent_recollect_enabled() -> bool:
    try:
        from env_defaults import env_audit_consent_recollect

        return bool(env_audit_consent_recollect())
    except Exception:
        raw = str(os.getenv("AUDIT_CONSENT_RECOLLECT", "1") or "1").strip().lower()
        return raw not in {"0", "false", "no", "off"}


def _page_readiness_max_s() -> float:
    try:
        from env_defaults import env_audit_page_readiness_max_s

        return float(env_audit_page_readiness_max_s())
    except Exception:
        return 5.0


def _consent_dismiss_timeout_s() -> float:
    try:
        from env_defaults import env_audit_consent_dismiss_timeout_s

        return float(env_audit_consent_dismiss_timeout_s())
    except Exception:
        return 3.0


def _page_load_verdict_with_consent(
    *,
    label: str,
    page_beacon: Optional[Dict[str, Any]],
    consent: Optional[Dict[str, Any]],
) -> tuple[str, str, Optional[str]]:
    """Return (status, details, blocked_reason) for page_load under consent state."""
    if page_beacon:
        return (
            "PASS",
            f"{label} page view beacon observed.",
            None,
        )
    consent = consent or {}
    if consent.get("cmp_detected") and not consent.get("accepted"):
        vendor = str(consent.get("vendor") or "unknown CMP")
        return (
            "WARN",
            (
                f"Consent blocked analytics ({vendor}); "
                f"expected {label} page view not observed."
            ),
            "consent",
        )
    if consent.get("accepted"):
        return (
            "FAIL",
            f"No {label} page view within beacon wait (delayed miss).",
            "delayed_miss",
        )
    return (
        "FAIL",
        f"No {label} page view beacon observed after load.",
        None,
    )


def _expected_beacon_kind_for_action(action: str) -> str:
    act = str(action or "").strip().lower()
    if act in ("click", "click_nav", "click_to_top"):
        return "click"
    if act in ("scroll", "scroll_h"):
        return "scroll"
    return "any"


async def _wait_for_interaction_beacon(
    bucket: List[Dict[str, Any]],
    platform: str,
    *,
    kind: str,
    since: int,
    audit_logger: Any = None,
) -> Optional[Dict[str, Any]]:
    """Kind-aware wait for interaction probes (page-load keeps platform wait)."""
    matched = await cdp_runtime.wait_for_expected_beacon(
        bucket,
        platform,
        _beacon_wait_s(),
        kind=kind,
        since=since,
        grace_after_match_s=_beacon_grace_s(),
    )
    try:
        from core.audit.cdp_slice.beacon import summarize_observed_kinds
        from core.audit.detection_trace import log_beacon_wait_result

        log_beacon_wait_result(
            kind_expected=kind,
            matched=matched is not None,
            other_kinds=summarize_observed_kinds(bucket[since:], platform),
            platform_id=platform,
            timeout_s=_beacon_wait_s(),
            audit_logger=audit_logger,
        )
    except Exception:
        pass
    return matched


def _prefer_for_action(action: str) -> str:
    return _expected_beacon_kind_for_action(action)


def scoped_cdp_keys(
    interaction_scope: Optional[List[str]],
    *,
    platform_id: str = PLATFORM_LAUNCH,
) -> Set[str]:
    platform = normalize_platform_id(platform_id)
    if platform == PLATFORM_AEP_WEBSDK:
        universe = AEP_SLICE_KEYS
    elif platform == PLATFORM_LAUNCH:
        universe = LAUNCH_SLICE_KEYS
    elif platform == PLATFORM_GTM:
        universe = GTM_SLICE_KEYS
    else:
        universe = BASE_SLICE_KEYS
    if not interaction_scope:
        return set(universe)
    wanted = {str(k).strip().lower() for k in interaction_scope if str(k).strip()}
    return wanted.intersection(universe)


def _payload_evidence(beacon: Optional[Dict[str, Any]]) -> List[str]:
    if not beacon:
        return []
    summary = extract_payload_summary(
        str(beacon.get("platform") or ""),
        str(beacon.get("url") or ""),
        str(beacon.get("body") or ""),
    )
    lines = [f"{k}={v}" for k, v in summary.items() if v not in ("", None)]
    url = str(beacon.get("url") or "")
    if url:
        lines.insert(0, f"url={url[:240]}")
    return lines[:8]


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


_STATE_CLASS_TOKENS = {
    "visible",
    "active",
    "show",
    "shown",
    "hide",
    "hidden",
    "open",
    "opened",
    "closed",
    "is-visible",
    "is-active",
    "is-open",
    "is-hidden",
}


def _stable_class_tokens(control: Dict[str, Any]) -> str:
    classes = _norm_text(control.get("class_name"))
    tokens = {
        tok
        for tok in classes.replace(",", " ").split()
        if tok and tok not in _STATE_CLASS_TOKENS
    }
    return " ".join(sorted(tokens))


def _control_fingerprint(control: Dict[str, Any]) -> str:
    """Stable identity for a DOM control across rediscovers / restamps."""
    uid = _norm_text(control.get("audit_uid"))
    if uid:
        return f"uid:{uid}"
    text = _norm_text(control.get("text") or control.get("aria_label"))
    parts = [
        _norm_text(control.get("tag")),
        text,
        _norm_text(control.get("href")),
        _stable_class_tokens(control),
        _norm_text(control.get("aria_label")),
    ]
    return "|".join(parts)


def _control_claim_key(filter_key: str, control: Dict[str, Any]) -> str:
    """Per-interaction soft identity used when audit_uid is unavailable (unit tests)."""
    uid = _norm_text(control.get("audit_uid"))
    if uid:
        return f"{_norm_text(filter_key)}|uid:{uid}"
    text = _norm_text(control.get("text") or control.get("aria_label"))
    return "|".join(
        [
            _norm_text(filter_key),
            _norm_text(control.get("tag")),
            text,
            _norm_text(control.get("href")),
            _stable_class_tokens(control),
        ]
    )


def _already_claimed(claimed: Dict[str, str], *keys: str) -> bool:
    return any(bool(key) and key in claimed for key in keys)


def _mark_claimed(claimed: Dict[str, str], owner_key: str, *keys: str) -> None:
    for key in keys:
        if key:
            claimed[key] = owner_key


def _dedupe_controls(controls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for control in controls:
        fingerprint = _control_fingerprint(control)
        soft = _control_claim_key("", control)
        token = fingerprint or soft
        if token and token in seen:
            continue
        if token:
            seen.add(token)
            if soft and soft != token:
                seen.add(soft)
        out.append(control)
    return out


def _canonical_filter_key_for_control(spec_key: str, control: Dict[str, Any]) -> str:
    key = str(spec_key or "").strip().lower()
    if key not in CANONICAL_CONTROL_KEYS:
        return key
    try:
        from core.interaction.discovery.classifier import classify_interaction

        classified, confidence, signals = classify_interaction(control)
    except Exception:
        classified = None
        confidence = 0.0
        signals = {}
    resolved = str(classified or "").strip().lower()
    if isinstance(control, dict):
        control["classification_signals"] = dict(signals or {})
        control["classification_confidence"] = float(confidence or 0.0)
        control["classification_key"] = resolved or key
    click_specs = {
        "button_click",
        "card_click",
        "text_link",
        "image_click",
        "cta",
    }
    non_click = resolved and resolved not in click_specs and resolved not in {
        "click_phone",
        "click_whatsapp",
        "click_to_top",
    }
    # Weak heuristic flips must not override an explicit click spec key.
    if key in click_specs and non_click and float(confidence or 0.0) < 0.8:
        if isinstance(control, dict):
            control["classification_override_ignored"] = resolved
        return key
    return resolved or key


def _tmp_upload_file() -> str:
    path = Path(tempfile.gettempdir()) / "cdp_audit_upload.txt"
    if not path.exists():
        path.write_text("cdp audit upload\n", encoding="utf-8")
    return str(path)


def _blueprint_platform_id(platform_id: str) -> str:
    """Map canonical audit platform ids to tracking-blueprint platform keys."""
    pid = normalize_platform_id(platform_id, default="")
    if pid == PLATFORM_LAUNCH:
        return "adobe_launch"
    if pid == PLATFORM_GTM:
        return "gtm"
    if pid == PLATFORM_AEP_WEBSDK:
        return "aep_websdk"
    raw = str(platform_id or "").strip().lower()
    if raw in {"adobe_launch", "gtm", "aep_websdk"}:
        return raw
    return "adobe_launch"


def _element_context_for_contract(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    meta = metadata or {}
    label = str(
        meta.get("control_label")
        or meta.get("text")
        or meta.get("aria_label")
        or ""
    ).strip()
    heading = str(
        meta.get("section_heading")
        or meta.get("nearest_heading")
        or meta.get("heading")
        or ""
    ).strip()
    selector = str(meta.get("selector") or "").strip()
    ctx = {
        "text": label,
        "control_label": label,
        "aria_label": str(meta.get("aria_label") or label).strip(),
        "href": str(meta.get("href") or "").strip(),
        "nearest_heading": heading,
        "placement_id": str(meta.get("placement_id") or "").strip(),
        "tag": str(meta.get("tag") or "").strip(),
        "class_name": str(meta.get("class_name") or "").strip(),
    }
    if selector:
        ctx["selector"] = selector
    return ctx


_CLICK_LIKE_FILTER_KEYS = frozenset(
    {
        "button_click",
        "card_click",
        "text_link",
        "cta",
        "click_to_top",
        "click_phone",
        "click_whatsapp",
        "logo_home",
        "image_click",
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)

_SCROLL_LIKE_FILTER_KEYS = frozenset(
    {
        "scroll",
        "scroll_depth",
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
    }
)


def _cdp_control_metadata(
    control: Dict[str, Any],
    *,
    name: str = "",
    heading: str = "",
) -> Dict[str, Any]:
    """Build element_metadata for CDP scenarios, including heal-ready CSS selector."""
    label = name or str(control.get("text") or control.get("aria_label") or "").strip()
    section_heading = (
        heading
        or str(control.get("heading") or "").strip()
        or str(control.get("section_heading") or "").strip()
        or str(control.get("nearest_heading") or "").strip()
        or str(control.get("card_context") or "").strip()
    )
    selector = str(control.get("selector") or "").strip()
    meta: Dict[str, Any] = {
        "control_label": label,
        "text": label,
        "section_heading": section_heading,
        "tag": str(control.get("tag") or ""),
        "href": str(control.get("href") or ""),
    }
    for key in ("id", "name", "title", "placeholder", "aria_label", "class_name"):
        value = str(control.get(key) or "").strip()
        if value:
            meta[key] = value
    input_type = str(control.get("input_type") or "").strip()
    if input_type:
        meta["input_type"] = input_type
    card_context = str(control.get("card_context") or "").strip()
    if card_context and card_context != section_heading:
        meta["card_context"] = card_context
    nearest = str(control.get("nearest_heading") or "").strip()
    if nearest and nearest != section_heading:
        meta["nearest_heading"] = nearest
    placement_id = str(control.get("placement_id") or "").strip()
    if placement_id:
        meta["placement_id"] = placement_id
    if selector:
        meta["selector"] = selector
        meta["selector_unique"] = True
        meta["selector_source"] = "cdp_stamp"
    signals = control.get("classification_signals")
    if isinstance(signals, dict) and signals:
        meta["classification_signals"] = dict(signals)
    if control.get("classification_confidence") is not None:
        try:
            meta["classification_confidence"] = float(control.get("classification_confidence"))
        except (TypeError, ValueError):
            pass
    if control.get("classification_key"):
        meta["classification_key"] = str(control.get("classification_key") or "")
    return meta


def _finalize_cdp_element_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge CDP element metadata and stamp heal-ready selector fields."""
    meta = dict(metadata or {})
    element = {"engine": "nodriver_cdp", **meta}
    selector = str(element.get("selector") or "").strip()
    if selector:
        if element.get("selector_unique") is None:
            element["selector_unique"] = True
        element.setdefault("selector_source", "cdp_stamp")
    return element


def _runtime_override_filter_key(
    detected_key: str,
    *,
    platform_id: str,
    prefer: str,
    beacon: Optional[Dict[str, Any]],
    metadata: Optional[Dict[str, Any]] = None,
    status: str = "",
) -> Optional[str]:
    """Promote heuristic classifications when runtime tracking proves a better type."""
    from core.interaction.probes.expected_signals import (
        SIGNAL_LINK_CLICK,
        SIGNAL_SCROLL,
        SIGNAL_SEARCH,
        expected_signal_for,
    )

    if beacon is None:
        return None
    key = str(detected_key or "").strip().lower()
    if not key:
        return None
    if str(status or "").strip().upper() not in {"PASS", "WARN"}:
        return None
    meta = metadata or {}
    platform = normalize_platform_id(platform_id)
    summary = extract_payload_summary(
        platform,
        str(beacon.get("url") or ""),
        str(beacon.get("body") or ""),
    )
    expected = expected_signal_for(key)

    from core.audit.cdp_slice.beacon import (
        is_click_beacon,
        is_page_view_beacon,
        is_scroll_beacon,
    )

    event_name = str(
        summary.get("event")
        or summary.get("event_type")
        or summary.get("link_name")
        or summary.get("interaction_name")
        or ""
    ).strip().lower()

    runtime_signal: Optional[str] = None
    if is_scroll_beacon(platform, str(beacon.get("url") or ""), str(beacon.get("body") or "")):
        runtime_signal = SIGNAL_SCROLL
    elif "search" in event_name:
        runtime_signal = SIGNAL_SEARCH
    elif is_click_beacon(platform, str(beacon.get("url") or ""), str(beacon.get("body") or "")):
        runtime_signal = SIGNAL_LINK_CLICK
    elif is_page_view_beacon(platform, str(beacon.get("url") or ""), str(beacon.get("body") or "")):
        runtime_signal = "page_view"

    if not runtime_signal:
        return None
    if expected == runtime_signal:
        return None

    # Never turn a failed interaction row into page_load because of a redirect side effect.
    if runtime_signal == "page_view":
        return "page_load" if key == "page_load" else None

    if runtime_signal == SIGNAL_SEARCH:
        return "search"

    if runtime_signal == SIGNAL_SCROLL:
        if expected == SIGNAL_SCROLL:
            return None
        if key == "horizontal_scroll" or prefer == "scroll_h":
            return "horizontal_scroll"
        return "scroll"

    if runtime_signal != SIGNAL_LINK_CLICK:
        return None

    if expected == SIGNAL_LINK_CLICK:
        return None

    tag = str(meta.get("tag") or "").strip().lower()
    href = str(meta.get("href") or "").strip().lower()
    label = _norm_text(meta.get("control_label") or meta.get("text") or "")
    selector = _norm_text(meta.get("selector"))
    input_type = _norm_text(meta.get("input_type"))
    name = _norm_text(meta.get("name"))
    el_id = _norm_text(meta.get("id"))
    placeholder = _norm_text(meta.get("placeholder"))

    def _token_is_search(value: str) -> bool:
        parts = [p for p in re.split(r"[\s\"'./_-]+", str(value or "").lower()) if p]
        return "search" in parts or str(value or "").strip().lower() == "search"

    if (
        input_type == "search"
        or _token_is_search(name)
        or _token_is_search(el_id)
        or _token_is_search(placeholder)
    ):
        return "search"
    if href.startswith("tel:"):
        return "click_phone"
    if "wa.me" in href or "whatsapp" in href:
        return "click_whatsapp"
    if key == "logo_home":
        return "logo_home"
    if key in {"dropdown", "multi_select_dropdown", "tabs", "filters", "sort_selection", "category_selection", "location"}:
        return key
    if key in {
        "popup",
        "modal_interaction",
        "alert_popup",
        "side_drawer",
        "fullscreen_overlay",
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
        "carousel_slider",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
        "hero_banner",
        "toast_notifications",
        "confirmation_dialogs",
        "login",
        "signup",
        "password_toggle",
        "forgot_password",
        "social_login",
    }:
        return key
    if "logo" in label and (href == "/" or href.endswith("/home")):
        return "logo_home"
    if "top" in label:
        return "click_to_top"
    if tag == "img":
        return "image_click"
    if tag == "a":
        return "text_link"
    if tag in {"select", "option"}:
        return "dropdown"
    if tag in {"input", "textarea"} and input_type in {"search", "text", "email", "tel", "password"}:
        return "form"
    return "button_click"


def _metadata_with_runtime_classification(
    metadata: Optional[Dict[str, Any]],
    *,
    detected_key: str,
    platform_id: str,
    prefer: str,
    beacon: Optional[Dict[str, Any]],
    status: str = "",
) -> Dict[str, Any]:
    meta = dict(metadata or {})
    detected = str(detected_key or "").strip().lower()
    if detected:
        meta.setdefault("detected_interaction_filter_key", detected)
    runtime_key = _runtime_override_filter_key(
        detected,
        platform_id=platform_id,
        prefer=prefer,
        beacon=beacon,
        metadata=meta,
        status=status,
    )
    if runtime_key:
        meta["runtime_interaction_filter_key"] = runtime_key
        meta["final_interaction_filter_key"] = runtime_key
        meta["classification_source"] = "runtime_beacon_override"
    elif detected:
        meta.setdefault("final_interaction_filter_key", detected)
        meta.setdefault("classification_source", "discovery")
    return meta


def _default_cdp_heal_gap_code(
    status: str,
    filter_key: str,
    row: Dict[str, Any],
) -> Optional[str]:
    """Default inject-oriented gap_code for healable CDP FAIL/WARN rows."""
    status_u = str(status or "").strip().upper()
    if status_u not in {"FAIL", "WARN"}:
        return None
    key = str(filter_key or "").strip().lower()
    if key == "exit_link":
        return "exit_link"
    contract = row.get("expected_contract")
    contract = contract if isinstance(contract, dict) else {}
    trigger = str(contract.get("event_trigger_type") or "").strip().lower()
    has_dl_event = bool(str(contract.get("datalayer_event_name") or "").strip())
    scroll_like = key in _SCROLL_LIKE_FILTER_KEYS or "scroll" in key or trigger == "scroll"
    if has_dl_event and (
        key in _CLICK_LIKE_FILTER_KEYS or trigger == "click" or scroll_like
    ):
        # Prefer a more specific identity finding when the row already says so.
        details = str(row.get("details") or "").lower()
        if "generic placeholder" in details or "cta-level" in details:
            return "generic_interaction_identity"
        return "missing_datalayer"
    if key in _CLICK_LIKE_FILTER_KEYS or trigger in {"click", "mouseover", "focus"}:
        details = str(row.get("details") or "").lower()
        if "generic placeholder" in details or "cta-level" in details:
            return "generic_interaction_identity"
        return "missing_tracking"
    if scroll_like:
        return "missing_tracking"
    return None


def _attach_expected_contract(
    row: Dict[str, Any],
    *,
    platform_id: str,
    filter_key: str,
    status: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Attach blueprint expected_contract for Dark Data / Mistracked Technical Fix.

    Applies to all interaction keys (including page_load and scroll).
    """
    status_u = str(status or "").strip().upper()
    if status_u not in {"FAIL", "WARN"}:
        return
    key = str(filter_key or "").strip().lower()
    if not key:
        return
    if isinstance(row.get("expected_contract"), dict):
        return
    try:
        from core.contract.generator import generate_contract

        contract = generate_contract(
            key,
            _blueprint_platform_id(platform_id),
            _element_context_for_contract(metadata),
        )
    except Exception:
        logger.debug(
            "CDP expected_contract lookup failed for %s/%s",
            platform_id,
            key,
            exc_info=True,
        )
        return
    if contract is None:
        return
    try:
        payload = contract.to_api_dict()
    except Exception:
        return
    scenario_id = str(row.get("scenario_id") or "").strip()
    if scenario_id:
        payload["scenario_id"] = scenario_id
    row["expected_contract"] = payload
    row["prescriptive_mode"] = True
    if not str(row.get("expected_event_name") or "").strip():
        event_name = str(payload.get("datalayer_event_name") or "").strip()
        if event_name:
            row["expected_event_name"] = event_name


def _build_scenario(
    *,
    platform_id: str,
    page_url: str,
    filter_key: str,
    title: str,
    category: str,
    status: str,
    details: str,
    evidence: List[str],
    metadata: Optional[Dict[str, Any]] = None,
    evidence_window: Optional[Dict[str, Any]] = None,
    index: int = 0,
    blocked_reason: Optional[str] = None,
    consent_state: Optional[Dict[str, Any]] = None,
    route_changes: Optional[List[Dict[str, Any]]] = None,
    gap_code: Optional[str] = None,
) -> Dict[str, Any]:
    label = PLATFORM_LABELS.get(platform_id, platform_id)
    resolved_meta = _finalize_cdp_element_metadata(metadata)
    final_filter_key = str(
        resolved_meta.get("final_interaction_filter_key")
        or resolved_meta.get("runtime_interaction_filter_key")
        or filter_key
        or ""
    ).strip()
    if str(final_filter_key or filter_key or "").strip().lower() == "search":
        from core.interaction.probes.internal_search_probe import enrich_search_metadata_for_heal

        resolved_meta = enrich_search_metadata_for_heal(resolved_meta)
    sid = f"cdp_{platform_id}_{filter_key}"
    if index:
        sid = f"{sid}_{index}"
    explicit_gap = str(gap_code or "").strip()
    row: Dict[str, Any] = {
        "scenario_id": sid,
        "scenario_title": title if title.startswith(label) else f"{label} {title}",
        "status": status,
        "interaction_filter_key": final_filter_key or filter_key,
        "category": category,
        "source_url": page_url,
        "evidence": evidence,
        "details": details,
        "ui_details": details,
        "recommendation": (
            "Tracking looks correct."
            if status == "PASS"
            else (
                (
                    "Control was present but audited under another interaction key; "
                    "confirm subtype mapping if this key should own the control."
                    if explicit_gap == "discovered_not_audited"
                    else "No matching control on this page."
                )
                if status == "INFO"
                else (
                    "Accept or configure consent so analytics tags can load, then re-audit."
                    if blocked_reason == "consent"
                    else (
                    "Raise AUDIT_CDP_BEACON_WAIT_SECONDS for delayed CMS tags, then re-audit."
                    if blocked_reason == "delayed_miss"
                    else (
                    "Finding for client: interactions are tracked with a generic event name "
                    "(e.g. adobeEvent / pev2 catch-all / GTM en=click). Map AEP "
                    "webInteraction.name, Launch pev2, or GTM link_text/event name to "
                    "each interaction so reports can tell them apart."
                    if (
                        status == "WARN"
                        and "generic placeholder" in str(details or "").lower()
                    )
                    else f"Ensure {label} fires the expected signal for this interaction."
                    )
                    )
                )
            )
        ),
        "element_metadata": resolved_meta,
    }
    if evidence_window:
        row["evidence_window"] = dict(evidence_window)
    if blocked_reason:
        row["blocked_reason"] = str(blocked_reason)
    if consent_state:
        row["consent_state"] = dict(consent_state)
    if route_changes:
        row["route_changes"] = list(route_changes)
    if status == "INFO":
        row["gap_code"] = explicit_gap or "interaction_not_on_page"
        row["status_label"] = "N/A"
        row["validation_layer"] = "coverage"
    elif status == "PASS":
        row["status_label"] = "PASS"
        row["validation_layer"] = (
            "presence" if str(filter_key or "").strip().lower() == "page_load" else "accuracy"
        )
    elif blocked_reason == "consent":
        row["gap_code"] = "consent_blocked"
        row["status_label"] = "WARN"
        row["validation_layer"] = "presence"
        row["finding_type"] = "consent_blocked"
    elif blocked_reason == "delayed_miss":
        row["gap_code"] = "delayed_miss"
        row["status_label"] = "FAIL"
        row["validation_layer"] = "presence"
        row["finding_type"] = "delayed_miss"
    elif status == "WARN" and "generic placeholder" in str(details or "").lower():
        row["gap_code"] = "generic_interaction_identity"
        row["status_label"] = "WARN"
        row["validation_layer"] = "accuracy"
        row["finding_type"] = "generic_interaction_identity"
    elif status == "WARN":
        row["status_label"] = "WARN"
        row["validation_layer"] = "accuracy"
    else:
        row["status_label"] = str(status or "FAIL")
        row["validation_layer"] = "accuracy"
    _attach_expected_contract(
        row,
        platform_id=platform_id,
        filter_key=filter_key,
        status=status,
        metadata=metadata,
    )
    if not str(row.get("gap_code") or "").strip():
        gap_code = _default_cdp_heal_gap_code(status, filter_key, row)
        if gap_code:
            row["gap_code"] = gap_code
    return row


async def _perform_action(
    tab: Any,
    action: str,
    selector: str,
    page_url: str,
    *,
    control: Optional[Dict[str, Any]] = None,
    action_id: str = "",
) -> bool:
    """Execute via CDP action engine (Phase 5 / E5-S3); keep bool for callers."""
    from core.interaction.cdp.action_engine import build_action_plan, execute_cdp_action

    ctrl = dict(control or {})
    if selector and not ctrl.get("selector"):
        ctrl["selector"] = selector
    plan = build_action_plan(ctrl, action=action)
    if action_id:
        plan["action_id"] = action_id
    # Catalog path already checked visibility; avoid double-probe flakiness.
    result = await execute_cdp_action(
        tab,
        plan,
        page_url=page_url,
        skip_actionability_probe=True,
    )
    return bool(result.get("ok"))


def _order_catalog_specs(specs: List[Any]) -> List[Any]:
    """Run specific claim keys before broad button_click / hover selectors."""
    priority = {key: index for index, key in enumerate(_CLAIM_PRIORITY_KEYS)}
    last = {key: index for index, key in enumerate(_BROAD_CLAIM_LAST_KEYS)}
    catalog_index = {str(getattr(spec, "key", "") or ""): index for index, spec in enumerate(specs)}

    def sort_key(spec: Any) -> Tuple[int, int, int]:
        key = str(getattr(spec, "key", "") or "")
        if key in last:
            return (2, last[key], catalog_index.get(key, 0))
        if key in priority:
            return (0, priority[key], catalog_index.get(key, 0))
        return (1, catalog_index.get(key, 0), 0)

    return sorted(list(specs or []), key=sort_key)


def _catalog_specs_for_platform(
    platform: str,
    keys: Set[str],
):
    if platform == PLATFORM_AEP_WEBSDK:
        specs = aep_specs_for_keys(sorted(keys))
    elif platform in {PLATFORM_LAUNCH, PLATFORM_GTM}:
        specs = launch_specs_for_keys(sorted(keys))
    else:
        return []
    return _order_catalog_specs(specs)


def _generic_platform_verdict(
    platform: str,
    window: List[Dict[str, Any]],
    *,
    prefer: str = "any",
    control_label: str = "",
) -> tuple[str, str, Optional[Dict[str, Any]]]:
    """Presence-based verdict for Launch/GTM CDP rows.

    Accurate when the preferred interaction beacon is present.
    Mistracked only when the *same* preferred interaction beacon duplicates.
    Dark Data when the preferred interaction is missing — destination page-view /
    auto-scroll side effects after redirect do not count as mistracked tagging.
    """
    from core.audit.cdp_slice.beacon import (
        filter_platform_beacons,
        is_click_beacon,
        is_page_view_beacon,
        is_scroll_beacon,
    )

    label = PLATFORM_LABELS.get(platform, platform)
    target = f" '{control_label}'" if control_label else ""
    candidates = filter_platform_beacons(window, platform)
    if not candidates:
        return ("FAIL", f"No {label} beacon observed after{target or ' interaction'}.", None)

    def _url_body(item: Dict[str, Any]) -> tuple[str, str]:
        return str(item.get("url") or ""), str(item.get("body") or "")

    preferred: List[Dict[str, Any]] = []
    if prefer == "click":
        preferred = [
            item
            for item in candidates
            if is_click_beacon(platform, *_url_body(item))
        ]
    elif prefer == "scroll":
        preferred = [
            item
            for item in candidates
            if is_scroll_beacon(platform, *_url_body(item))
        ]
    elif prefer == "page_view":
        preferred = [
            item
            for item in candidates
            if is_page_view_beacon(platform, *_url_body(item))
        ]
    else:
        preferred = list(candidates)

    if preferred:
        best = preferred[0]
        if prefer in {"click", "scroll", "page_view"} and len(preferred) > 1:
            return (
                "WARN",
                f"Multiple {label} {prefer.replace('_', ' ')} beacons observed after"
                f"{target or ' interaction'} (duplicate tracking).",
                best,
            )
        # Option C: Launch / GTM identity for every interaction type (click, scroll, …).
        if control_label and prefer != "page_view":
            from core.interaction.probes.expected_signals import (
                identity_finding_for_names,
                interaction_identity_names_from_beacon,
            )

            names = interaction_identity_names_from_beacon(
                platform,
                str(best.get("url") or ""),
                str(best.get("body") or ""),
            )
            finding = identity_finding_for_names(
                names,
                control_label,
                platform_label=label,
                # Clicks need a name; scroll/other may omit name but still WARN on generics.
                require_name=(prefer == "click"),
            )
            if finding is not None:
                status, detail = finding
                return (status, detail, best)
        return (
            "PASS",
            f"{label} beacon observed after{target or ' interaction'}.",
            best,
        )

    # Preferred interaction missing. Side-effect traffic (page view / other) → Dark Data.
    kinds = summarize_observed_kinds(window, platform)
    kind_label = prefer.replace("_", " ") if prefer != "any" else "interaction"
    return (
        "FAIL",
        f"No {label} {kind_label} beacon observed after{target or ' interaction'}"
        f"; other kinds seen: {kinds}.",
        None,
    )


async def _run_single_horizontal_scroll_scenario(
    tab: Any,
    bucket: List[Dict[str, Any]],
    url: str,
    *,
    platform: str,
    spec: Any,
) -> Dict[str, Any]:
    controls = await cdp_runtime.discover_by_selector(
        tab,
        css_selector=spec.selector,
        prefix=spec.key,
        max_items=1,
    )
    if not controls:
        return _build_scenario(
            platform_id=platform,
            page_url=url,
            filter_key=spec.key,
            title=f"{spec.label} Tracking",
            category=spec.category,
            status="INFO",
            details=f"No {spec.label.lower()} control found on this page.",
            evidence=[],
        )

    control = controls[0]
    before = len(bucket)
    selector = str(control.get("selector") or "")
    name = str(control.get("text") or spec.label)
    heading = str(control.get("heading") or "")
    ok = await _perform_action(tab, spec.action, selector, url)
    if ok:
        await _wait_for_interaction_beacon(
            bucket, platform, kind="scroll", since=before
        )
        await cdp_runtime.drain_hooks(tab, bucket)
    if not ok:
        return _build_scenario(
            platform_id=platform,
            page_url=url,
            filter_key=spec.key,
            title=spec.label,
            category=spec.category,
            status="FAIL",
            details=f"Could not exercise control '{name}'.",
            evidence=[],
            metadata=_cdp_control_metadata(control, name=name, heading=heading),
            evidence_window=build_evidence_window(
                bucket,
                platform_id=platform,
                since=before,
                prefer="scroll",
                control_label=name,
            ),
        )
    if platform == PLATFORM_AEP_WEBSDK:
        status, detail, best = aep_verdict_for_window(
            spec.key, bucket[before:], control_label=name
        )
    else:
        status, detail, best = _generic_platform_verdict(
            platform,
            bucket[before:],
            prefer="scroll",
            control_label=name,
        )
    metadata = _metadata_with_runtime_classification(
        _cdp_control_metadata(control, name=name, heading=heading),
        detected_key=spec.key,
        platform_id=platform,
        prefer="scroll",
        beacon=best,
        status=status,
    )
    return _build_scenario(
        platform_id=platform,
        page_url=url,
        filter_key=spec.key,
        title=spec.label,
        category=spec.category,
        status=status,
        details=detail,
        evidence=_payload_evidence(best),
        metadata=metadata,
        evidence_window=build_evidence_window(
            bucket,
            platform_id=platform,
            since=before,
            prefer="scroll",
            control_label=name,
        ),
    )


async def _run_catalog_slice(
    tab: Any,
    bucket: List[Dict[str, Any]],
    url: str,
    keys: Set[str],
    *,
    platform: str,
    inventory_sink: Optional[List[Dict[str, Any]]] = None,
    inventory_seen: Optional[Set[str]] = None,
    consent_state: Optional[Dict[str, Any]] = None,
    route_changes: Optional[List[Dict[str, Any]]] = None,
    include_site_chrome: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    from core.audit.site_chrome_scope import (
        filter_controls_for_site_chrome,
        should_include_site_chrome,
        should_skip_filter_key_for_site_chrome,
    )

    scenarios: List[Dict[str, Any]] = []
    specs = _catalog_specs_for_platform(platform, keys)
    label = PLATFORM_LABELS.get(platform, platform)
    claimed_controls: Dict[str, str] = {}
    # Controls found under a broad selector but classified as a different key
    # (e.g. button.back-to-top under button_click → click_to_top).
    deferred_controls: Dict[str, List[Dict[str, Any]]] = {}
    chrome_ok = (
        bool(include_site_chrome)
        if include_site_chrome is not None
        else should_include_site_chrome(url)
    )

    # Reveal lazy / sticky / floating widgets once so later discovers don't miss them.
    await cdp_runtime.warm_page_for_catalog(tab)

    # page_load first from current bucket
    if "page_load" in keys:
        page_beacon = pick_evidence_beacon(bucket, platform, prefer="page_view")
        if page_beacon is None:
            page_beacon = pick_evidence_beacon(bucket, platform, prefer="any")
        status, details, blocked = _page_load_verdict_with_consent(
            label=label,
            page_beacon=page_beacon,
            consent=consent_state,
        )
        scenarios.append(
            _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key="page_load",
                title="Page View",
                category="Page Lifecycle",
                status=status,
                details=details,
                evidence=_payload_evidence(page_beacon),
                evidence_window=build_evidence_window(
                    bucket,
                    platform_id=platform,
                    since=0,
                    prefer="page_view",
                ),
                blocked_reason=blocked,
                consent_state=consent_state,
                route_changes=route_changes,
            )
        )

    for spec in specs:
        if spec.key == "page_load":
            continue
        if spec.key not in keys:
            continue
        if should_skip_filter_key_for_site_chrome(
            spec.key, include_site_chrome=chrome_ok
        ):
            continue

        # Page-level scroll actions (no per-control needed beyond optional marker)
        if spec.action in ("scroll",) and spec.key != "horizontal_scroll":
            _append_inventory_item(
                inventory_sink,
                inventory_seen,
                page_url=url,
                filter_key=spec.key,
                category=spec.category,
                action=spec.action,
                discovery_source="cdp_catalog_scroll",
                control={"tag": "body", "selector": "body", "text": spec.label},
                metadata={"control_label": spec.label, "selector": "body"},
                title=spec.label,
            )
            before = len(bucket)
            if spec.key == "scroll_reveal_animation":
                await cdp_runtime.discover_by_selector(
                    tab, css_selector=spec.selector, prefix=spec.key, max_items=1
                )
            await cdp_runtime.bounded_scroll(tab)
            await _wait_for_interaction_beacon(
                bucket, platform, kind="scroll", since=before
            )
            await cdp_runtime.drain_hooks(tab, bucket)
            if platform == PLATFORM_AEP_WEBSDK:
                status, detail, best = aep_verdict_for_window(
                    spec.key, bucket[before:], control_label=""
                )
            else:
                status, detail, best = _generic_platform_verdict(
                    platform, bucket[before:], prefer="scroll"
                )
            scenarios.append(
                _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key=spec.key,
                    title=spec.label,
                    category=spec.category,
                    status=status,
                    details=detail,
                    evidence=_payload_evidence(best),
                )
            )
            continue

        if spec.key == "horizontal_scroll":
            _append_inventory_item(
                inventory_sink,
                inventory_seen,
                page_url=url,
                filter_key=spec.key,
                category=spec.category,
                action=spec.action,
                discovery_source="cdp_catalog_scroll_h",
                control={
                    "tag": "body",
                    "selector": str(spec.selector or "body"),
                    "text": spec.label,
                },
                metadata={
                    "control_label": spec.label,
                    "selector": str(spec.selector or "body"),
                },
                title=spec.label,
            )
            scenarios.append(
                await _run_single_horizontal_scroll_scenario(
                    tab,
                    bucket,
                    url,
                    platform=platform,
                    spec=spec,
                )
            )
            await cdp_runtime.restore_url_if_needed(tab, url)
            continue

        await cdp_runtime.prepare_discovery_for_key(tab, spec.key)
        controls = await cdp_runtime.discover_by_selector(
            tab,
            css_selector=spec.selector,
            prefix=spec.key,
            max_items=_discover_cap(),
            require_visible=True,
        )
        # Include controls previously found under another selector but classified as this key.
        if deferred_controls.get(spec.key):
            controls = list(controls) + list(deferred_controls.pop(spec.key) or [])
        # Hidden-in-DOM fallback for discrete controls (sticky CTAs, drawers, tabs, etc.).
        if (
            not controls
            and spec.action in _DISCRETE_CONTROL_ACTIONS
            and str(spec.selector or "").strip().lower() not in {"body", "html"}
        ):
            controls = await cdp_runtime.discover_by_selector(
                tab,
                css_selector=spec.selector,
                prefix=spec.key,
                max_items=_discover_cap(),
                require_visible=False,
            )
        controls = _dedupe_controls(controls)
        controls = filter_controls_for_site_chrome(
            controls, include_site_chrome=chrome_ok
        )
        if not controls:
            scenarios.append(
                _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key=spec.key,
                    title=f"{spec.label} Tracking",
                    category=spec.category,
                    status="INFO",
                    details=f"No {spec.label.lower()} control found on this page.",
                    evidence=[],
                )
            )
            continue

        exercised = 0
        deferred_to: Dict[str, int] = {}
        claimed_elsewhere = 0
        dropped_unmapped = 0
        for control in controls:
            fingerprint = _control_fingerprint(control)
            claim_key = _control_claim_key(spec.key, control)
            canonical_key = _canonical_filter_key_for_control(spec.key, control)
            if canonical_key != spec.key:
                # Hand off to the owning interaction key when that key is in scope.
                if canonical_key in keys:
                    owner_claim = _control_claim_key(canonical_key, control)
                    if not _already_claimed(
                        claimed_controls, fingerprint, claim_key, owner_claim
                    ):
                        deferred_controls.setdefault(canonical_key, []).append(control)
                    deferred_to[canonical_key] = deferred_to.get(canonical_key, 0) + 1
                else:
                    dropped_unmapped += 1
                continue
            if _already_claimed(claimed_controls, fingerprint, claim_key):
                claimed_elsewhere += 1
                continue
            _mark_claimed(claimed_controls, spec.key, fingerprint, claim_key)
            exercised += 1
            before = len(bucket)
            selector = str(control.get("selector") or "")
            name = str(control.get("text") or spec.label)
            heading = str(control.get("heading") or "")
            metadata = _cdp_control_metadata(control, name=name, heading=heading)
            safety = classify_cdp_interaction_safety(
                filter_key=spec.key,
                action=spec.action,
                control=control,
            )
            metadata.update(safety.to_metadata())
            _append_inventory_item(
                inventory_sink,
                inventory_seen,
                page_url=url,
                filter_key=spec.key,
                category=spec.category,
                action=spec.action,
                discovery_source="cdp_catalog",
                control=control,
                metadata=metadata,
                title=spec.label,
            )
            if not safety.allowed:
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=spec.key,
                        title=f"{spec.label} - {name}",
                        category=spec.category,
                        status="INFO",
                        details=f"Skipped by CDP safety policy: {safety.reason}.",
                        evidence=[],
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer="any",
                            control_label=name,
                        ),
                        index=int(control.get("index") or 0),
                    )
                )
                continue
            ok = await _perform_action(tab, spec.action, selector, url)
            if ok:
                await _wait_for_interaction_beacon(
                    bucket,
                    platform,
                    kind=_expected_beacon_kind_for_action(spec.action),
                    since=before,
                )
                await cdp_runtime.drain_hooks(tab, bucket)
            if not ok:
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=spec.key,
                        title=f"{spec.label} - {name}",
                        category=spec.category,
                        status="FAIL",
                        details=f"Could not exercise control '{name}'.",
                        evidence=[],
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer="any",
                            control_label=name,
                        ),
                        index=int(control.get("index") or 0),
                    )
                )
                continue

            # Observe-only feedback: presence is enough for INFO/PASS soft
            if spec.action == "observe":
                best = pick_evidence_beacon(bucket[before:], platform)
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=spec.key,
                        title=f"{spec.label} - {name}",
                        category=spec.category,
                        status="PASS" if best else "INFO",
                        details=(
                            f"Control present; {label} beacon observed."
                            if best
                            else f"Control present on page (observe-only); no {label} beacon required in window."
                        ),
                        evidence=_payload_evidence(best),
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer="any",
                            control_label=name,
                        ),
                        index=int(control.get("index") or 0),
                    )
                )
            else:
                # Prefer must be set for all platforms — evidence_window always
                # consumes it. AEP uses aep_verdict_for_window for status, but
                # still needs prefer for the evidence envelope (was UnboundLocalError).
                prefer = _prefer_for_action(spec.action)
                if platform == PLATFORM_AEP_WEBSDK:
                    status, detail, best = aep_verdict_for_window(
                        spec.key, bucket[before:], control_label=name
                    )
                else:
                    status, detail, best = _generic_platform_verdict(
                        platform,
                        bucket[before:],
                        prefer=prefer,
                        control_label=name,
                    )
                metadata = _metadata_with_runtime_classification(
                    metadata,
                    detected_key=spec.key,
                    platform_id=platform,
                    prefer=prefer,
                    beacon=best,
                    status=status,
                )
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=spec.key,
                        title=f"{spec.label} - {name}",
                        category=spec.category,
                        status=status,
                        details=detail,
                        evidence=_payload_evidence(best),
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer=prefer,
                            control_label=name,
                        ),
                        index=int(control.get("index") or 0),
                    )
                )
            await cdp_runtime.restore_url_if_needed(tab, url)

        # Controls were found but every match was deferred/claimed/dropped — never
        # leave the key with zero scenarios (silent presence loss).
        if exercised == 0:
            handoff_bits: List[str] = []
            if deferred_to:
                handoff_bits.append(
                    "deferred to "
                    + ", ".join(
                        f"{key}×{count}" for key, count in sorted(deferred_to.items())
                    )
                )
            if claimed_elsewhere:
                handoff_bits.append(
                    f"{claimed_elsewhere} control(s) already claimed by another interaction"
                )
            if dropped_unmapped:
                handoff_bits.append(
                    f"{dropped_unmapped} control(s) reclassified outside scoped handoff"
                )
            if handoff_bits:
                sample = controls[0] if controls else {}
                sample_name = str(
                    (sample or {}).get("text") or spec.label
                )
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=spec.key,
                        title=f"{spec.label} Tracking",
                        category=spec.category,
                        status="INFO",
                        details=(
                            f"{spec.label} control(s) present on page but not exercised "
                            f"under this key ({'; '.join(handoff_bits)})."
                        ),
                        evidence=[f"sample={sample_name}"] if sample_name else [],
                        metadata=_cdp_control_metadata(
                            sample if isinstance(sample, dict) else {},
                            name=sample_name,
                            heading=str((sample or {}).get("heading") or ""),
                        ),
                        gap_code="discovered_not_audited",
                    )
                )

    # Second pass: exercise controls found under a broad selector but owned by another key
    # whose own discover pass already finished (or missed them).
    if deferred_controls:
        specs_by_key = {s.key: s for s in specs}
        for filter_key, pending in list(deferred_controls.items()):
            if should_skip_filter_key_for_site_chrome(
                filter_key, include_site_chrome=chrome_ok
            ):
                continue
            spec = specs_by_key.get(filter_key)
            if not spec or not pending:
                continue
            pending = filter_controls_for_site_chrome(
                pending, include_site_chrome=chrome_ok
            )
            if not pending:
                continue
            # Drop false "Not Present" / handoff rows if we now have a real control for this key.
            scenarios = [
                row
                for row in scenarios
                if not (
                    str(row.get("interaction_filter_key") or "") == filter_key
                    and str(row.get("status") or "").upper() == "INFO"
                    and str(row.get("gap_code") or "")
                    in {"interaction_not_on_page", "discovered_not_audited"}
                )
            ]
            for control in _dedupe_controls(pending):
                fingerprint = _control_fingerprint(control)
                claim_key = _control_claim_key(filter_key, control)
                if _already_claimed(claimed_controls, fingerprint, claim_key):
                    continue
                _mark_claimed(claimed_controls, filter_key, fingerprint, claim_key)
                before = len(bucket)
                selector = str(control.get("selector") or "")
                name = str(control.get("text") or spec.label)
                heading = str(control.get("heading") or "")
                metadata = _cdp_control_metadata(control, name=name, heading=heading)
                safety = classify_cdp_interaction_safety(
                    filter_key=filter_key,
                    action=spec.action,
                    control=control,
                )
                metadata.update(safety.to_metadata())
                _append_inventory_item(
                    inventory_sink,
                    inventory_seen,
                    page_url=url,
                    filter_key=filter_key,
                    category=spec.category,
                    action=spec.action,
                    discovery_source="cdp_catalog_deferred",
                    control=control,
                    metadata=metadata,
                    title=spec.label,
                )
                if not safety.allowed:
                    scenarios.append(
                        _build_scenario(
                            platform_id=platform,
                            page_url=url,
                            filter_key=filter_key,
                            title=f"{spec.label} - {name}",
                            category=spec.category,
                            status="INFO",
                            details=f"Skipped by CDP safety policy: {safety.reason}.",
                            evidence=[],
                            metadata=metadata,
                            evidence_window=build_evidence_window(
                                bucket,
                                platform_id=platform,
                                since=before,
                                prefer="any",
                                control_label=name,
                            ),
                            index=int(control.get("index") or 0),
                        )
                    )
                    continue
                ok = await _perform_action(tab, spec.action, selector, url)
                if ok:
                    await _wait_for_interaction_beacon(
                        bucket,
                        platform,
                        kind=_expected_beacon_kind_for_action(spec.action),
                        since=before,
                    )
                    await cdp_runtime.drain_hooks(tab, bucket)
                if not ok:
                    scenarios.append(
                        _build_scenario(
                            platform_id=platform,
                            page_url=url,
                            filter_key=filter_key,
                            title=f"{spec.label} - {name}",
                            category=spec.category,
                            status="FAIL",
                            details=f"Could not exercise control '{name}'.",
                            evidence=[],
                            metadata=metadata,
                            evidence_window=build_evidence_window(
                                bucket,
                                platform_id=platform,
                                since=before,
                                prefer="any",
                                control_label=name,
                            ),
                            index=int(control.get("index") or 0),
                        )
                    )
                    continue
                prefer = _prefer_for_action(spec.action)
                if platform == PLATFORM_AEP_WEBSDK:
                    status, detail, best = aep_verdict_for_window(
                        filter_key, bucket[before:], control_label=name
                    )
                else:
                    status, detail, best = _generic_platform_verdict(
                        platform,
                        bucket[before:],
                        prefer=prefer,
                        control_label=name,
                    )
                metadata = _metadata_with_runtime_classification(
                    metadata,
                    detected_key=filter_key,
                    platform_id=platform,
                    prefer=prefer,
                    beacon=best,
                    status=status,
                )
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key=filter_key,
                        title=f"{spec.label} - {name}",
                        category=spec.category,
                        status=status,
                        details=detail,
                        evidence=_payload_evidence(best),
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer=prefer,
                            control_label=name,
                        ),
                        index=int(control.get("index") or 0),
                    )
                )
                await cdp_runtime.restore_url_if_needed(tab, url)
        deferred_controls.clear()

    return scenarios


async def _run_base_slice(
    tab: Any,
    bucket: List[Dict[str, Any]],
    url: str,
    platform: str,
    keys: Set[str],
    *,
    inventory_sink: Optional[List[Dict[str, Any]]] = None,
    inventory_seen: Optional[Set[str]] = None,
    consent_state: Optional[Dict[str, Any]] = None,
    route_changes: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    label = PLATFORM_LABELS.get(platform, platform)

    if "page_load" in keys:
        page_beacon = pick_evidence_beacon(bucket, platform, prefer="page_view")
        if page_beacon is None:
            page_beacon = pick_evidence_beacon(bucket, platform, prefer="any")
        status, details, blocked = _page_load_verdict_with_consent(
            label=label,
            page_beacon=page_beacon,
            consent=consent_state,
        )
        scenarios.append(
            _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key="page_load",
                title="Page View",
                category="Page Lifecycle",
                status=status,
                details=details,
                evidence=_payload_evidence(page_beacon),
                evidence_window=build_evidence_window(
                    bucket,
                    platform_id=platform,
                    since=0,
                    prefer="page_view",
                ),
                blocked_reason=blocked,
                consent_state=consent_state,
                route_changes=route_changes,
            )
        )

    if "button_click" in keys:
        buttons = await cdp_runtime.discover_buttons(tab)
        cap = _discover_cap()
        if cap > 0:
            buttons = buttons[:cap]
        for button in buttons:
            name = str(button.get("text") or "Button")
            heading = str(button.get("heading") or "")
            metadata = _cdp_control_metadata(button, name=name, heading=heading)
            safety = classify_cdp_interaction_safety(
                filter_key="button_click",
                action="click",
                control=button,
            )
            metadata.update(safety.to_metadata())
            _append_inventory_item(
                inventory_sink,
                inventory_seen,
                page_url=url,
                filter_key="button_click",
                category="Click Interactions",
                action="click",
                discovery_source="cdp_base_slice",
                control=button,
                metadata=metadata,
                title="Button Click",
            )
            if not safety.allowed:
                scenarios.append(
                    _build_scenario(
                        platform_id=platform,
                        page_url=url,
                        filter_key="button_click",
                        title=f"Button Click - {name}",
                        category="Click Interactions",
                        status="INFO",
                        details=f"Skipped by CDP safety policy: {safety.reason}.",
                        evidence=[],
                        metadata=metadata,
                        evidence_window=build_evidence_window(
                            bucket,
                            platform_id=platform,
                            since=before,
                            prefer="click",
                            control_label=name,
                        ),
                        index=int(button.get("index") or 0),
                    )
                )
                continue
            before = len(bucket)
            selector = str(button.get("selector") or "")
            clicked = await cdp_runtime.click_selector(tab, selector)
            name = str(button.get("text") or selector)
            if clicked:
                await _wait_for_interaction_beacon(
                    bucket, platform, kind="click", since=before
                )
                await cdp_runtime.drain_hooks(tab, bucket)
            beacon = None
            if clicked:
                beacon = pick_evidence_beacon(bucket[before:], platform, prefer="click")
            status = "PASS" if beacon else "FAIL"
            kinds = summarize_observed_kinds(bucket[before:], platform)
            scenarios.append(
                _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key="button_click",
                    title=f"Button Click - {name}",
                    category="Click Interactions",
                    status=status,
                    details=(
                        f"{label} beacon observed after clicking '{name}'."
                        if beacon
                        else (
                            f"Could not click '{name}'."
                            if not clicked
                            else (
                                f"No {label} click beacon after clicking '{name}'"
                                f"; other kinds seen: {kinds}."
                            )
                        )
                    ),
                    evidence=_payload_evidence(beacon),
                    metadata=metadata,
                    evidence_window=build_evidence_window(
                        bucket,
                        platform_id=platform,
                        since=before,
                        prefer="click",
                        control_label=name,
                    ),
                    index=int(button.get("index") or 0),
                )
            )
            await cdp_runtime.restore_url_if_needed(tab, url)

    if "scroll" in keys:
        _append_inventory_item(
            inventory_sink,
            inventory_seen,
            page_url=url,
            filter_key="scroll",
            category="Scroll Interactions",
            action="scroll",
            discovery_source="cdp_base_slice",
            control={"tag": "body", "selector": "body", "text": "Scroll"},
            metadata={"control_label": "Scroll", "selector": "body"},
            title="Scroll Depth Tracking",
        )
        before = len(bucket)
        await cdp_runtime.bounded_scroll(tab)
        await _wait_for_interaction_beacon(
            bucket, platform, kind="scroll", since=before
        )
        await cdp_runtime.drain_hooks(tab, bucket)
        beacon = pick_evidence_beacon(bucket[before:], platform, prefer="scroll")
        kinds = summarize_observed_kinds(bucket[before:], platform)
        scenarios.append(
            _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key="scroll",
                title="Scroll Depth Tracking",
                category="Scroll Interactions",
                status="PASS" if beacon else "FAIL",
                details=(
                    f"{label} scroll beacon observed."
                    if beacon
                    else f"No {label} scroll beacon while scrolling; other kinds seen: {kinds}."
                ),
                evidence=_payload_evidence(beacon),
                evidence_window=build_evidence_window(
                    bucket,
                    platform_id=platform,
                    since=before,
                    prefer="scroll",
                ),
            )
        )
    return scenarios


async def run_cdp_interaction_slice(
    url: str,
    platform_id: str,
    *,
    interaction_scope: Optional[List[str]] = None,
    audit_logger: Any = None,
    inventory_sink: Optional[List[Dict[str, Any]]] = None,
    entry_url: Optional[str] = None,
    include_site_chrome: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    from core.audit.cdp_slice.waits import (
        PageBudgetExceeded,
        page_budget_exceeded_scenarios,
        run_with_page_budget,
    )
    from core.audit.site_chrome_scope import should_include_site_chrome

    platform = normalize_platform_id(platform_id)
    keys = scoped_cdp_keys(interaction_scope, platform_id=platform)
    if not keys:
        return []

    chrome_ok = (
        bool(include_site_chrome)
        if include_site_chrome is not None
        else should_include_site_chrome(url, entry_url=entry_url)
    )

    supervisor = CdpBrowserSupervisor()
    lease = await supervisor.checkout()
    tab = None
    try:
        async def _execute_page() -> List[Dict[str, Any]]:
            nonlocal tab
            tab = await supervisor.open_tab(lease, "about:blank")
            collector = CdpEvidenceCollector(page_id=url, scan_type="tag_scan")
            bucket = collector.bucket
            try:
                await collector.attach(tab)
                # Collector hooks cover beacons; history hook is shared with runtime.
                try:
                    await tab.evaluate(cdp_runtime.HISTORY_HOOK)
                except Exception:
                    pass
            except Exception:
                # Fall back to legacy runtime helpers if collector attach fails.
                await cdp_runtime.attach_network(tab, bucket)
                await cdp_runtime.install_hooks(tab)
            await tab.get(url)
            await cdp_runtime.wait_for_page_readiness(
                tab,
                max_s=_page_readiness_max_s(),
                fallback_sleep_s=1.5,
            )

            pre_consent_len = len(bucket)
            await cdp_runtime.wait_for_platform_beacon(
                bucket, platform, _beacon_wait_s(), since=pre_consent_len
            )
            consent_state = await cdp_runtime.apply_consent(
                tab,
                dismiss_timeout_s=_consent_dismiss_timeout_s(),
            )
            try:
                from core.audit.detection_trace import log_consent_state

                log_consent_state(
                    vendor=str(consent_state.get("vendor") or ""),
                    accepted=bool(consent_state.get("accepted")),
                    recollected=False,
                    cmp_detected=bool(consent_state.get("cmp_detected")),
                    reloaded=False,
                    audit_logger=audit_logger,
                )
            except Exception:
                pass
            if (
                consent_state.get("accepted")
                and _consent_recollect_enabled()
            ):
                post_since = len(bucket)
                got = await cdp_runtime.wait_for_platform_beacon(
                    bucket, platform, _beacon_wait_s(), since=post_since
                )
                consent_state["recollected"] = True
                if not got:
                    # Library may load only after a post-consent navigation/reload.
                    try:
                        await tab.reload()
                        await cdp_runtime.wait_for_page_readiness(
                            tab,
                            max_s=_page_readiness_max_s(),
                            fallback_sleep_s=1.0,
                        )
                        reload_since = len(bucket)
                        await cdp_runtime.wait_for_platform_beacon(
                            bucket, platform, _beacon_wait_s(), since=reload_since
                        )
                        consent_state["reloaded"] = True
                    except Exception:
                        consent_state["reloaded"] = False
                try:
                    from core.audit.detection_trace import log_consent_state

                    log_consent_state(
                        vendor=str(consent_state.get("vendor") or ""),
                        accepted=bool(consent_state.get("accepted")),
                        recollected=bool(consent_state.get("recollected")),
                        cmp_detected=bool(consent_state.get("cmp_detected")),
                        reloaded=bool(consent_state.get("reloaded")),
                        audit_logger=audit_logger,
                    )
                except Exception:
                    pass
            try:
                await collector.drain(tab)
            except Exception:
                await cdp_runtime.drain_hooks(tab, bucket)
            try:
                route_changes = await cdp_runtime.drain_route_changes(tab)
            except Exception:
                route_changes = []
            inventory_seen: Set[str] = set()

            if platform in {PLATFORM_AEP_WEBSDK, PLATFORM_LAUNCH, PLATFORM_GTM}:
                scenarios = await _run_catalog_slice(
                    tab,
                    bucket,
                    url,
                    keys,
                    platform=platform,
                    inventory_sink=inventory_sink,
                    inventory_seen=inventory_seen,
                    consent_state=consent_state,
                    route_changes=route_changes,
                    include_site_chrome=chrome_ok,
                )
            else:
                scenarios = await _run_base_slice(
                    tab,
                    bucket,
                    url,
                    platform,
                    keys,
                    inventory_sink=inventory_sink,
                    inventory_seen=inventory_seen,
                    consent_state=consent_state,
                    route_changes=route_changes,
                )

            if audit_logger is not None:
                passed = len([s for s in scenarios if s.get("status") == "PASS"])
                failed = len([s for s in scenarios if s.get("status") == "FAIL"])
                info = len([s for s in scenarios if s.get("status") == "INFO"])
                audit_logger.info(
                    f"CDP/nodriver slice ({platform}) on {url}: "
                    f"{len(scenarios)} scenarios ({passed} pass / {failed} fail / {info} info); "
                    f"site_chrome={'include' if chrome_ok else 'exclude'}"
                )
            if platform == PLATFORM_AEP_WEBSDK:
                from core.heal.aep.plan import stamp_heal_supported

                scenarios = stamp_heal_supported(scenarios)
            return scenarios

        return await run_with_page_budget(_execute_page(), url=url)
    except PageBudgetExceeded as budget_exc:
        logger.warning(
            "CDP interaction slice hit page budget for %s (%s): %s",
            url,
            platform,
            budget_exc,
        )
        if audit_logger is not None:
            audit_logger.warning(
                f"Page budget exceeded for {url}: {budget_exc} — continuing audit"
            )
        return page_budget_exceeded_scenarios(
            url,
            timeout_s=budget_exc.timeout_s,
            platform_id=platform,
        )
    except Exception as exc:
        logger.exception("CDP interaction slice failed for %s (%s): %s", url, platform, exc)
        if audit_logger is not None:
            audit_logger.warning(f"CDP/nodriver slice failed for {url}: {exc}")
        return [
            _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key="page_load",
                title="Interaction scan error",
                category="Page Lifecycle",
                status="FAIL",
                details=f"Interaction scan failed: {exc}",
                evidence=[str(exc)],
            )
        ]
    finally:
        if tab is not None:
            await asyncio.gather(tab.close(), return_exceptions=True)
        if lease is not None:
            await supervisor.checkin(lease)


def merge_cdp_slice_scenarios(
    existing: List[Dict[str, Any]],
    cdp_scenarios: List[Dict[str, Any]],
    *,
    replace_keys: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    keys = replace_keys or set(CDP_SLICE_KEYS)
    kept = [
        row
        for row in existing
        if str(row.get("interaction_filter_key") or "").strip().lower() not in keys
    ]
    return kept + list(cdp_scenarios or [])
