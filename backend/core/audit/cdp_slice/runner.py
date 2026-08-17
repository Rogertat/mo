"""CDP/nodriver interaction slice.

- Launch: 67 catalog-driven interaction_filter_keys
- GTM: 67 catalog-driven interaction_filter_keys
- AEP: 67 catalog-driven interaction_filter_keys

Discrete controls use discover-all / execute-once multi-mapping: every catalog key
that matches a physical control is recorded, the control is exercised once under the
highest-priority mapped key, and each mapped key receives its own scored scenario.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.shared_tag import (
    assign_probe_roles,
    inherited_info_details,
    inherited_metadata,
    inherited_pass_details,
    probe_family_cap,
    share_family,
    unprobed_details,
)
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


LABEL_GENERIC_PLACEHOLDER = "generic placeholder"
LABEL_CLICK_INTERACTIONS = "Click Interactions"
LABEL_PAGE_LIFECYCLE = "Page Lifecycle"

logger = logging.getLogger(__name__)


def _trace_cdp_interaction_detail(
    audit_logger: Any,
    *,
    url: str,
    filter_key: str,
    stage: str,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    """Mirror structured interaction payload into detail + crawl logs."""
    if audit_logger is None:
        return
    try:
        from core.interaction.detection_logger import log_interaction_detail

        log_interaction_detail(
            audit_logger,
            url=url,
            filter_key=filter_key,
            stage=stage,
            payload=payload,
        )
    except Exception:
        pass


def _meta_for_interaction_log(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Trim control metadata for log payloads."""
    if not isinstance(meta, dict):
        return {}
    keep = (
        "selector",
        "control_label",
        "heading",
        "tag",
        "href",
        "audit_uid",
        "mapped_interaction_keys",
        "executed_as_filter_key",
        "shared_execution",
        "safety_allowed",
        "safety_reason",
        "runtime_classification",
        "runtime_detected_key",
    )
    out: Dict[str, Any] = {}
    for key in keep:
        if key in meta and meta.get(key) not in (None, "", [], {}):
            out[key] = meta.get(key)
    return out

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
    platform_id: str = "",
) -> None:
    if sink is None:
        return
    meta = dict(metadata or {})
    if platform_id:
        from core.interaction.metadata_log import stamp_canonical_element_metadata

        meta = stamp_canonical_element_metadata(
            meta,
            filter_key=filter_key,
            category=category,
            platform_id=platform_id,
            control_present=True,
            action=action,
        )
    item = build_cdp_inventory_item(
        page_url=page_url,
        interaction_filter_key=filter_key,
        category=category,
        action=action,
        discovery_source=discovery_source,
        control=control,
        metadata=meta,
        title=title,
    )
    item_id = str(item.get("discovery_id") or "").strip()
    if seen_ids is not None and item_id:
        if item_id in seen_ids:
            return
        seen_ids.add(item_id)
    sink.append(item)


def _emit_interaction_progress(
    on_progress: Optional[Any],
    *,
    total: int,
    completed: int,
    activity: str = "",
) -> None:
    if on_progress is None:
        return
    try:
        on_progress(
            {
                "current_page_total_interactions": max(0, int(total)),
                "current_page_completed_interactions": max(0, int(completed)),
                "current_activity": activity,
            }
        )
    except Exception:
        logger.debug("cdp interaction progress callback failed", exc_info=True)


def _discover_cap() -> int:
    """Optional discover cap. Default 0 = unlimited (return every matching control).

    Set ``AUDIT_CDP_MAX_PER_KEY`` only when intentionally capping for debugging.
    ``AUDIT_CDP_MAX_BUTTONS`` is accepted as a legacy alias for the same cap.
    """
    raw = os.getenv("AUDIT_CDP_MAX_PER_KEY")
    if raw is None or not str(raw).strip():
        raw = os.getenv("AUDIT_CDP_MAX_BUTTONS")
    try:
        current = max(0, int(raw)) if raw is not None and str(raw).strip() else 0
    except ValueError:
        current = 0
    try:
        from core.audit.cdp_slice.fast_probes import effective_discover_cap

        return effective_discover_cap(current)
    except Exception:
        return current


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
    filter_key: str = "",
    control_label: str = "",
    action: str = "",
    selector: str = "",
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
    window = bucket[since:]
    try:
        from core.audit.detection_trace import (
            log_beacon_wait_result,
            summarize_beacon_entries,
        )

        log_beacon_wait_result(
            kind_expected=kind,
            matched=matched is not None,
            other_kinds=summarize_observed_kinds(window, platform),
            platform_id=platform,
            timeout_s=_beacon_wait_s(),
            filter_key=filter_key,
            control_label=control_label,
            action=action,
            selector=selector,
            since_index=since,
            window_beacon_count=len(window),
            beacons=window,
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


def _maybe_reconcile_page_load(
    scenarios: List[Dict[str, Any]],
    bucket: List[Dict[str, Any]],
    platform: str,
) -> List[Dict[str, Any]]:
    """No-op unless AUDIT_PAGE_LOAD_RECONCILE is on. Isolated Phase 1 hook."""
    try:
        from env_defaults import env_audit_page_load_reconcile

        if not env_audit_page_load_reconcile():
            return scenarios
        from core.audit.cdp_slice.page_load_reconcile import reconcile_page_load_scenarios

        return reconcile_page_load_scenarios(
            scenarios, bucket=bucket, platform=platform
        )
    except Exception:
        return scenarios


def _maybe_apply_strict_kind(
    scenarios: List[Dict[str, Any]],
    bucket: List[Dict[str, Any]],
    platform: str,
) -> List[Dict[str, Any]]:
    """No-op unless AUDIT_STRICT_INTERACTION_KIND is on. Isolated Phase 2 hook."""
    try:
        from env_defaults import env_audit_strict_interaction_kind

        if not env_audit_strict_interaction_kind():
            return scenarios
        from core.audit.cdp_slice.strict_kind_gate import apply_strict_interaction_kind

        return apply_strict_interaction_kind(
            scenarios, bucket=bucket, platform=platform
        )
    except Exception:
        return scenarios


def _maybe_postprocess_scenarios(
    scenarios: List[Dict[str, Any]],
    bucket: List[Dict[str, Any]],
    platform: str,
) -> List[Dict[str, Any]]:
    """Phase 1 then Phase 2. Each hook is a no-op when its flag is off."""
    scenarios = _maybe_reconcile_page_load(scenarios, bucket, platform)
    return _maybe_apply_strict_kind(scenarios, bucket, platform)


def _skip_fast_sibling_rows() -> bool:
    """Skip inherit/unprobed writes when every CTA was clicked."""
    try:
        from core.audit.cdp_slice.fast_probes import (
            skip_inherited_sibling_rows,
            skip_sibling_rows,
        )

        return bool(skip_inherited_sibling_rows() or skip_sibling_rows())
    except Exception:
        return False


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
    return _control_soft_identity(control)


def _control_soft_identity(control: Dict[str, Any]) -> str:
    """Stamp-independent identity so the same DOM node unifies across catalog keys."""
    text = _norm_text(control.get("text") or control.get("aria_label"))
    parts = [
        _norm_text(control.get("tag")),
        text,
        _norm_text(control.get("href")),
        _stable_class_tokens(control),
        _norm_text(control.get("aria_label")),
    ]
    return "|".join(parts)


def _control_multi_map_identity(control: Dict[str, Any]) -> str:
    """Registry key for discover-all / execute-once multi-mapping.

    Prefer audit_uid when CDP stamped the same node under multiple catalog prefixes.
    Fall back to soft identity (ignores volatile stamp selectors / state classes).
    """
    uid = _norm_text(control.get("audit_uid"))
    if uid:
        return f"uid:{uid}"
    soft = _control_soft_identity(control)
    if soft.strip("|"):
        return f"soft:{soft}"
    selector = _norm_text(control.get("selector"))
    if selector:
        return f"sel:{selector}"
    return f"anon:{id(control)}"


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


def _primary_key_sort_rank(key: str) -> Tuple[int, int, str]:
    """Lower rank = preferred executor when one control maps to many keys."""
    k = str(key or "").strip().lower()
    if k in _CLAIM_PRIORITY_KEYS:
        return (0, _CLAIM_PRIORITY_KEYS.index(k), k)
    if k in _BROAD_CLAIM_LAST_KEYS:
        return (2, _BROAD_CLAIM_LAST_KEYS.index(k), k)
    return (1, 0, k)


def _pick_primary_filter_key(mapped_keys: Set[str]) -> str:
    keys = [
        str(k or "").strip().lower()
        for k in (mapped_keys or set())
        if str(k or "").strip()
    ]
    if not keys:
        return ""
    return sorted(keys, key=_primary_key_sort_rank)[0]


def _merge_control_dict(
    existing: Optional[Dict[str, Any]],
    incoming: Dict[str, Any],
) -> Dict[str, Any]:
    """Merge rediscovered control facts; keep first non-empty field values."""
    out = dict(existing or {})
    for key, value in (incoming or {}).items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        cur = out.get(key)
        if cur is None or cur == "" or cur == [] or cur == {}:
            out[key] = value
    return out


def _register_mapped_control(
    registry: Dict[str, Dict[str, Any]],
    *,
    control: Dict[str, Any],
    discovering_key: str,
    scoped_keys: Set[str],
) -> None:
    """Record every catalog key that matched this control (multi-map)."""
    key = str(discovering_key or "").strip().lower()
    if not key or not isinstance(control, dict):
        return
    identity = _control_multi_map_identity(control)
    mapped: Set[str] = {key}
    # Classifier may add a more specific owner without dropping the discovering key.
    if key in CANONICAL_CONTROL_KEYS:
        canonical = str(
            _canonical_filter_key_for_control(key, control) or ""
        ).strip().lower()
        if canonical and canonical in scoped_keys:
            mapped.add(canonical)
    entry = registry.get(identity)
    if entry is None:
        registry[identity] = {
            "identity": identity,
            "control": dict(control),
            "mapped_keys": set(mapped),
        }
        return
    entry["mapped_keys"].update(mapped)
    entry["control"] = _merge_control_dict(entry.get("control"), control)


def _dedupe_controls(controls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for control in controls:
        fingerprint = _control_fingerprint(control)
        soft = _control_multi_map_identity(control)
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


def _finalize_cdp_element_metadata(
    metadata: Optional[Dict[str, Any]],
    *,
    filter_key: str = "",
    category: str = "",
    platform_id: str = "",
    status: str = "",
    gap_code: str = "",
    action: str = "",
) -> Dict[str, Any]:
    """Merge CDP element metadata and stamp heal-ready + canonical log fields."""
    from core.interaction.metadata_log import stamp_canonical_element_metadata

    meta = dict(metadata or {})
    element = {"engine": "nodriver_cdp", **meta}
    selector = str(element.get("selector") or "").strip()
    if selector:
        if element.get("selector_unique") is None:
            element["selector_unique"] = True
        element.setdefault("selector_source", "cdp_stamp")
    has_surface = bool(
        selector
        or str(element.get("href") or "").strip()
        or str(element.get("control_label") or element.get("text") or "").strip()
        or str(element.get("id") or "").strip()
        or str(element.get("audit_uid") or "").strip()
    )
    status_u = str(status or "").strip().upper()
    gap = str(gap_code or "").strip().lower()
    if status_u in {"PASS", "FAIL", "WARN", "ERROR"}:
        control_present = True
    elif gap == "discovered_not_audited":
        control_present = True
    elif gap in {"interaction_not_on_page", "not_on_page"} or status_u == "INFO":
        control_present = has_surface
    else:
        control_present = has_surface
    return stamp_canonical_element_metadata(
        element,
        filter_key=filter_key,
        category=category,
        platform_id=platform_id,
        control_present=control_present,
        action=action,
    )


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
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    if meta.get("shared_tag_inherited") is True or meta.get("heal_eligible") is False:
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
        if LABEL_GENERIC_PLACEHOLDER in details or "cta-level" in details:
            return "generic_interaction_identity"
        return "missing_datalayer"
    if key in _CLICK_LIKE_FILTER_KEYS or trigger in {"click", "mouseover", "focus"}:
        details = str(row.get("details") or "").lower()
        if LABEL_GENERIC_PLACEHOLDER in details or "cta-level" in details:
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
    meta = metadata if isinstance(metadata, dict) else {}
    if meta.get("shared_tag_inherited") is True or meta.get("heal_eligible") is False:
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
    explicit_gap = str(gap_code or "").strip()
    # Provisional finalize so runtime override keys are visible; re-stamp after gap known.
    resolved_meta = _finalize_cdp_element_metadata(
        metadata,
        filter_key=filter_key,
        category=category,
        platform_id=platform_id,
        status=status,
        gap_code=explicit_gap,
    )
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
                        and LABEL_GENERIC_PLACEHOLDER in str(details or "").lower()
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
    elif status == "WARN" and LABEL_GENERIC_PLACEHOLDER in str(details or "").lower():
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
    # Phase 3: attach E+T+N correlation to evidence_window + soft ui_details suffix.
    # Does not change status / gap_code used for heal.
    try:
        window = row.get("evidence_window")
        if isinstance(window, dict) and window:
            from core.audit.collectors.evidence_correlate import (
                append_collector_ui_suffix,
                attach_correlation_to_window,
            )

            attach_correlation_to_window(
                window,
                filter_key=str(final_filter_key or filter_key or ""),
            )
            corr = window.get("correlation") if isinstance(window.get("correlation"), dict) else {}
            if corr:
                row["collector_correlation"] = corr
                soft_hints = [str(h) for h in (corr.get("hints") or []) if str(h).strip()]
                if soft_hints:
                    row["collector_gap_hints"] = soft_hints
                row["ui_details"] = append_collector_ui_suffix(
                    str(row.get("ui_details") or row.get("details") or ""),
                    corr,
                )
                # Keep details aligned for log readers that prefer that field.
                if row.get("details") and "collectors:" not in str(row.get("details") or "").lower():
                    row["details"] = append_collector_ui_suffix(
                        str(row.get("details") or ""),
                        corr,
                    )
                logger.debug(
                    "CDP scenario collectors attached key=%s summary=%s",
                    final_filter_key or filter_key,
                    corr.get("summary"),
                )
    except Exception:
        pass
    # Re-stamp after gap_code / contracts settle so INFO vs exercised present= is accurate.
    row["element_metadata"] = _finalize_cdp_element_metadata(
        row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else resolved_meta,
        filter_key=str(final_filter_key or filter_key or ""),
        category=category,
        platform_id=platform_id,
        status=status,
        gap_code=str(row.get("gap_code") or ""),
        action=str((row.get("element_metadata") or {}).get("action") or ""),
    )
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
    audit_logger: Any = None,
) -> Dict[str, Any]:
    import time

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
    started_at = time.monotonic()
    try:
        from core.audit.detection_trace import log_interaction_started

        log_interaction_started(
            url=url,
            filter_key=str(spec.key or ""),
            platform_id=platform,
            action=str(spec.action or "scroll"),
            control_label=name,
            selector=selector,
            since_index=before,
            metadata=_meta_for_interaction_log(
                _cdp_control_metadata(control, name=name, heading=heading)
            ),
            audit_logger=audit_logger,
        )
    except Exception:
        pass
    ok = await _perform_action(tab, spec.action, selector, url)
    if ok:
        await _wait_for_interaction_beacon(
            bucket,
            platform,
            kind="scroll",
            since=before,
            audit_logger=audit_logger,
            filter_key=str(spec.key or ""),
            control_label=name,
            action=str(spec.action or "scroll"),
            selector=selector,
        )
        await cdp_runtime.drain_hooks(tab, bucket)
    if not ok:
        scenario = _build_scenario(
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
        try:
            from core.audit.detection_trace import log_interaction_completed
            from core.interaction.detection_logger import log_interaction_attempt

            duration_s = time.monotonic() - started_at
            log_interaction_completed(
                url=url,
                filter_key=str(spec.key or ""),
                platform_id=platform,
                action=str(spec.action or "scroll"),
                control_label=name,
                selector=selector,
                status="FAIL",
                detail=str(scenario.get("details") or ""),
                duration_s=duration_s,
                metadata=_meta_for_interaction_log(dict(scenario.get("metadata") or {})),
                evidence_window=scenario.get("evidence_window")
                if isinstance(scenario.get("evidence_window"), dict)
                else None,
                beacons=bucket[before:],
                audit_logger=audit_logger,
            )
            log_interaction_attempt(
                audit_logger,
                url=url,
                stage="cdp_slice",
                action=str(spec.action or "scroll"),
                label=name,
                outcome="fail",
                duration_s=duration_s,
                selector=selector,
                note=str(scenario.get("details") or "")[:300],
                interaction_type=str(spec.key or ""),
            )
        except Exception:
            pass
        return scenario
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
    scenario = _build_scenario(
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
    try:
        from core.audit.detection_trace import (
            log_interaction_completed,
            summarize_beacon_entries,
        )
        from core.interaction.detection_logger import log_interaction_attempt

        duration_s = time.monotonic() - started_at
        log_interaction_completed(
            url=url,
            filter_key=str(spec.key or ""),
            platform_id=platform,
            action=str(spec.action or "scroll"),
            control_label=name,
            selector=selector,
            status=str(scenario.get("status") or ""),
            detail=str(scenario.get("details") or ""),
            duration_s=duration_s,
            metadata=_meta_for_interaction_log(dict(scenario.get("metadata") or {})),
            evidence_window=scenario.get("evidence_window")
            if isinstance(scenario.get("evidence_window"), dict)
            else None,
            beacons=bucket[before:],
            audit_logger=audit_logger,
        )
        tracking_note = ", ".join(str(x) for x in (scenario.get("evidence") or [])[:4])
        log_interaction_attempt(
            audit_logger,
            url=url,
            stage="cdp_slice",
            action=str(spec.action or "scroll"),
            label=name,
            outcome=str(scenario.get("status") or "").lower(),
            duration_s=duration_s,
            selector=selector,
            tracking=tracking_note or None,
            note=str(scenario.get("details") or "")[:300],
            interaction_type=str(spec.key or ""),
        )
        _trace_cdp_interaction_detail(
            audit_logger,
            url=url,
            filter_key=str(spec.key or ""),
            stage="completed",
            payload={
                "status": scenario.get("status"),
                "detail": scenario.get("details"),
                "metadata": _meta_for_interaction_log(dict(scenario.get("metadata") or {})),
                "evidence_window": scenario.get("evidence_window"),
                "beacons": summarize_beacon_entries(bucket[before:]),
            },
        )
    except Exception:
        pass
    return scenario


async def _exercise_mapped_control_once(
    tab: Any,
    bucket: List[Dict[str, Any]],
    url: str,
    *,
    platform: str,
    label: str,
    entry: Dict[str, Any],
    specs_by_key: Dict[str, Any],
    inventory_sink: Optional[List[Dict[str, Any]]],
    inventory_seen: Optional[Set[str]],
    audit_logger: Any = None,
) -> List[Dict[str, Any]]:
    """Execute one physical control once; emit a scored scenario for every mapped key."""
    control = dict(entry.get("control") or {})
    mapped_keys = {
        str(k or "").strip().lower()
        for k in (entry.get("mapped_keys") or set())
        if str(k or "").strip()
    }
    primary = _pick_primary_filter_key(mapped_keys)
    primary_spec = specs_by_key.get(primary)
    if not primary or primary_spec is None:
        return []

    selector = str(control.get("selector") or "")
    name = str(control.get("text") or primary_spec.label)
    heading = str(control.get("heading") or "")
    mapped_sorted = sorted(mapped_keys)
    base_meta = _cdp_control_metadata(control, name=name, heading=heading)
    base_meta["mapped_interaction_keys"] = mapped_sorted
    base_meta["executed_as_filter_key"] = primary
    started_at = time.monotonic()

    try:
        from core.audit.detection_trace import log_interaction_started
        from core.interaction.detection_logger import log_interaction_attempt

        log_interaction_started(
            url=url,
            filter_key=primary,
            platform_id=platform,
            action=str(primary_spec.action or ""),
            control_label=name,
            selector=selector,
            mapped_keys=mapped_sorted,
            metadata=_meta_for_interaction_log(base_meta),
            since_index=len(bucket),
            audit_logger=audit_logger,
        )
        _trace_cdp_interaction_detail(
            audit_logger,
            url=url,
            filter_key=primary,
            stage="started",
            payload={
                "platform": platform,
                "action": str(primary_spec.action or ""),
                "control_label": name,
                "selector": selector,
                "mapped_keys": mapped_sorted,
                "metadata": _meta_for_interaction_log(base_meta),
            },
        )
        log_interaction_attempt(
            audit_logger,
            url=url,
            stage="cdp_slice",
            action=str(primary_spec.action or "click"),
            label=name,
            index=int(control.get("index") or 0) or None,
            outcome="started",
            selector=selector,
            interaction_type=primary,
        )
    except Exception:
        pass

    safety = classify_cdp_interaction_safety(
        filter_key=primary,
        action=primary_spec.action,
        control=control,
    )
    before = len(bucket)
    rows: List[Dict[str, Any]] = []
    tracking_mark = None
    tracking_evidence: Dict[str, Any] = {}
    event_mark = None
    event_evidence: Dict[str, Any] = {}
    try:
        from core.audit.collectors.tracking_collector import TrackingCollector

        tracking_mark = await TrackingCollector.mark_window_start_cdp(tab)
    except Exception:
        tracking_mark = None
    try:
        from core.audit.collectors.event_collector import EventCollector

        event_mark = await EventCollector.mark_window_start_cdp(tab)
    except Exception:
        event_mark = None

    for map_key in mapped_sorted:
        map_spec = specs_by_key.get(map_key) or primary_spec
        _append_inventory_item(
            inventory_sink,
            inventory_seen,
            page_url=url,
            filter_key=map_key,
            category=str(getattr(map_spec, "category", "") or primary_spec.category),
            action=str(getattr(map_spec, "action", "") or primary_spec.action),
            discovery_source=(
                "cdp_catalog"
                if map_key == primary
                else "cdp_catalog_shared_map"
            ),
            control=control,
            metadata={
                **base_meta,
                "shared_execution": map_key != primary,
            },
            title=str(getattr(map_spec, "label", "") or map_key),
            platform_id=platform,
        )

    if not safety.allowed:
        for map_key in mapped_sorted:
            map_spec = specs_by_key.get(map_key) or primary_spec
            meta = dict(base_meta)
            meta.update(safety.to_metadata())
            meta["shared_execution"] = map_key != primary
            rows.append(
                _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key=map_key,
                    title=f"{map_spec.label} - {name}",
                    category=map_spec.category,
                    status="INFO",
                    details=f"Skipped by CDP safety policy: {safety.reason}.",
                    evidence=[],
                    metadata=meta,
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
        try:
            from core.audit.detection_trace import log_interaction_completed
            from core.interaction.detection_logger import log_interaction_attempt

            duration_s = time.monotonic() - started_at
            for row in rows:
                fk = str(row.get("interaction_filter_key") or primary)
                log_interaction_completed(
                    url=url,
                    filter_key=fk,
                    platform_id=platform,
                    action=str(primary_spec.action or ""),
                    control_label=name,
                    selector=selector,
                    status=str(row.get("status") or "INFO"),
                    detail=str(row.get("details") or ""),
                    duration_s=duration_s,
                    metadata=_meta_for_interaction_log(dict(row.get("metadata") or {})),
                    evidence_window=row.get("evidence_window")
                    if isinstance(row.get("evidence_window"), dict)
                    else None,
                    beacons=bucket[before:],
                    audit_logger=audit_logger,
                )
                log_interaction_attempt(
                    audit_logger,
                    url=url,
                    stage="cdp_slice",
                    action=str(primary_spec.action or "click"),
                    label=name,
                    index=int(control.get("index") or 0) or None,
                    outcome="skipped",
                    duration_s=duration_s,
                    selector=selector,
                    note=str(safety.reason or ""),
                    interaction_type=fk,
                )
        except Exception:
            pass
        return rows

    ok = await _perform_action(tab, primary_spec.action, selector, url)
    if ok:
        await _wait_for_interaction_beacon(
            bucket,
            platform,
            kind=_expected_beacon_kind_for_action(primary_spec.action),
            since=before,
            audit_logger=audit_logger,
            filter_key=primary,
            control_label=name,
            action=str(primary_spec.action or ""),
            selector=selector,
        )
        await cdp_runtime.drain_hooks(tab, bucket)
        if tracking_mark is not None:
            try:
                tracking_evidence = await cdp_runtime.drain_tracking_capture(
                    tab, tracking_mark
                )
            except Exception:
                tracking_evidence = {}
        if event_mark is not None:
            try:
                uid = str(
                    control.get("audit_uid")
                    or (control.get("attrs") or {}).get("data-cdp-audit-uid")
                    or ""
                )
                event_evidence = await cdp_runtime.drain_event_capture(
                    tab,
                    event_mark,
                    filter_key=primary,
                    category=str(getattr(primary_spec, "category", "") or ""),
                    target_audit_uid=uid,
                    action_succeeded=True,
                )
            except Exception:
                event_evidence = {}

    if not ok:
        for map_key in mapped_sorted:
            map_spec = specs_by_key.get(map_key) or primary_spec
            meta = dict(base_meta)
            meta["shared_execution"] = map_key != primary
            detail = f"Could not exercise control '{name}'."
            if map_key != primary:
                detail = (
                    f"{detail} (shared execution via {primary}; "
                    f"mapped keys: {', '.join(mapped_sorted)})."
                )
            rows.append(
                _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key=map_key,
                    title=f"{map_spec.label} - {name}",
                    category=map_spec.category,
                    status="FAIL",
                    details=detail,
                    evidence=[],
                    metadata=meta,
                    evidence_window=build_evidence_window(
                        bucket,
                        platform_id=platform,
                        since=before,
                        prefer="any",
                        control_label=name,
                        tracking=tracking_evidence or None,
                        events=event_evidence or None,
                    ),
                    index=int(control.get("index") or 0),
                )
            )
        await cdp_runtime.restore_url_if_needed(tab, url)
        try:
            from core.audit.detection_trace import log_interaction_completed
            from core.interaction.detection_logger import log_interaction_attempt

            duration_s = time.monotonic() - started_at
            for row in rows:
                fk = str(row.get("interaction_filter_key") or primary)
                log_interaction_completed(
                    url=url,
                    filter_key=fk,
                    platform_id=platform,
                    action=str(primary_spec.action or ""),
                    control_label=name,
                    selector=selector,
                    status=str(row.get("status") or "FAIL"),
                    detail=str(row.get("details") or ""),
                    duration_s=duration_s,
                    metadata=_meta_for_interaction_log(dict(row.get("metadata") or {})),
                    evidence_window=row.get("evidence_window")
                    if isinstance(row.get("evidence_window"), dict)
                    else None,
                    beacons=bucket[before:],
                    audit_logger=audit_logger,
                )
                log_interaction_attempt(
                    audit_logger,
                    url=url,
                    stage="cdp_slice",
                    action=str(primary_spec.action or "click"),
                    label=name,
                    index=int(control.get("index") or 0) or None,
                    outcome="fail",
                    duration_s=duration_s,
                    selector=selector,
                    note=str(row.get("details") or ""),
                    interaction_type=fk,
                )
        except Exception:
            pass
        return rows

    window_slice = bucket[before:]
    for map_key in mapped_sorted:
        map_spec = specs_by_key.get(map_key) or primary_spec
        meta = dict(base_meta)
        meta["shared_execution"] = map_key != primary
        if primary_spec.action == "observe":
            best = pick_evidence_beacon(window_slice, platform)
            status = "PASS" if best else "INFO"
            detail = (
                f"Control present; {label} beacon observed."
                if best
                else (
                    f"Control present on page (observe-only); "
                    f"no {label} beacon required in window."
                )
            )
            prefer = "any"
        else:
            prefer = _prefer_for_action(primary_spec.action)
            if platform == PLATFORM_AEP_WEBSDK:
                status, detail, best = aep_verdict_for_window(
                    map_key, window_slice, control_label=name
                )
            else:
                status, detail, best = _generic_platform_verdict(
                    platform,
                    window_slice,
                    prefer=prefer,
                    control_label=name,
                )
            meta = _metadata_with_runtime_classification(
                meta,
                detected_key=map_key,
                platform_id=platform,
                prefer=prefer,
                beacon=best,
                status=status,
            )
        if map_key != primary:
            detail = (
                f"{detail} (shared execution via {primary}; "
                f"mapped keys: {', '.join(mapped_sorted)})."
            )
        # Per-key annotation for Event Collector expected types (shared timeline).
        per_key_events = event_evidence or None
        if event_evidence and map_key != primary:
            try:
                from core.audit.collectors.event_collector import (
                    EventCapture,
                    annotate_event_capture,
                )

                cap = EventCapture(
                    events=list(event_evidence.get("events") or []),
                    end_event_sequence=int(
                        event_evidence.get("end_event_sequence") or 0
                    ),
                )
                annotate_event_capture(
                    cap,
                    filter_key=map_key,
                    category=str(getattr(map_spec, "category", "") or ""),
                    action_succeeded=True,
                )
                per_key_events = cap.to_evidence_dict()
            except Exception:
                per_key_events = event_evidence
        rows.append(
            _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key=map_key,
                title=f"{map_spec.label} - {name}",
                category=map_spec.category,
                status=status,
                details=detail,
                evidence=_payload_evidence(best),
                metadata=meta,
                evidence_window=build_evidence_window(
                    bucket,
                    platform_id=platform,
                    since=before,
                    prefer=prefer,
                    control_label=name,
                    tracking=tracking_evidence or None,
                    events=per_key_events,
                ),
                index=int(control.get("index") or 0),
            )
        )
    await cdp_runtime.restore_url_if_needed(tab, url)
    try:
        from core.audit.detection_trace import log_interaction_completed
        from core.interaction.detection_logger import log_interaction_attempt

        duration_s = time.monotonic() - started_at
        for row in rows:
            fk = str(row.get("interaction_filter_key") or primary)
            ev_window = row.get("evidence_window")
            log_interaction_completed(
                url=url,
                filter_key=fk,
                platform_id=platform,
                action=str(primary_spec.action or ""),
                control_label=name,
                selector=selector,
                status=str(row.get("status") or ""),
                detail=str(row.get("details") or ""),
                duration_s=duration_s,
                metadata=_meta_for_interaction_log(dict(row.get("metadata") or {})),
                evidence_window=ev_window if isinstance(ev_window, dict) else None,
                beacons=window_slice,
                audit_logger=audit_logger,
            )
            tracking_note = ", ".join(str(x) for x in (row.get("evidence") or [])[:4])
            log_interaction_attempt(
                audit_logger,
                url=url,
                stage="cdp_slice",
                action=str(primary_spec.action or "click"),
                label=name,
                index=int(control.get("index") or 0) or None,
                outcome=str(row.get("status") or "").lower(),
                duration_s=duration_s,
                selector=selector,
                tracking=tracking_note or None,
                note=str(row.get("details") or "")[:300],
                interaction_type=fk,
            )
            _trace_cdp_interaction_detail(
                audit_logger,
                url=url,
                filter_key=fk,
                stage="completed",
                payload={
                    "status": row.get("status"),
                    "detail": row.get("details"),
                    "metadata": _meta_for_interaction_log(dict(row.get("metadata") or {})),
                    "evidence": row.get("evidence"),
                    "evidence_window": ev_window,
                    "beacons": window_slice,
                },
            )
    except Exception:
        pass
    return rows


def _inherited_scenarios_from_probe(
    entry: Dict[str, Any],
    probe_rows: List[Dict[str, Any]],
    *,
    platform: str,
    page_url: str,
    specs_by_key: Dict[str, Any],
    inventory_sink: Optional[List[Dict[str, Any]]],
    inventory_seen: Optional[Set[str]],
) -> List[Dict[str, Any]]:
    """Emit reporting rows for siblings that share the probed control's tag.

    PASS/INFO only — never FAIL/WARN — so Auto Heal does not attach contracts.
    """
    control = dict(entry.get("control") or {})
    mapped_keys = {
        str(k or "").strip().lower()
        for k in (entry.get("mapped_keys") or set())
        if str(k or "").strip()
    }
    family = str(entry.get("shared_tag_family") or share_family(control))
    name = str(control.get("text") or control.get("aria_label") or "Control")
    heading = str(control.get("heading") or "")
    probe_by_key = {
        str(row.get("interaction_filter_key") or "").strip().lower(): row
        for row in probe_rows
        if str(row.get("interaction_filter_key") or "").strip()
    }
    probe_label = ""
    for row in probe_rows:
        meta = (
            row.get("element_metadata")
            if isinstance(row.get("element_metadata"), dict)
            else {}
        )
        probe_label = str(meta.get("control_label") or meta.get("text") or probe_label)
        if probe_label:
            break
    sibling_labels = [name]
    rows: List[Dict[str, Any]] = []
    for map_key in sorted(mapped_keys):
        spec = specs_by_key.get(map_key)
        if spec is None:
            continue
        src = probe_by_key.get(map_key)
        src_status = str((src or {}).get("status") or "").upper()
        if src_status == "PASS":
            status = "PASS"
            details = inherited_pass_details(
                key_label=str(spec.label or map_key),
                probed_label=probe_label or "representative control",
                family=family,
                count=max(2, len(sibling_labels) + 1),
            )
            evidence = list(src.get("evidence") or []) if isinstance(src, dict) else []
        else:
            status = "INFO"
            details = inherited_info_details(
                probed_label=probe_label or "representative control",
                family=family,
                probe_status=src_status or "not probed for this key",
            )
            evidence = []
        base_meta = _cdp_control_metadata(control, name=name, heading=heading)
        meta = inherited_metadata(
            base_meta,
            family=family,
            probed_label=probe_label or name,
            sibling_labels=sibling_labels,
            sibling_count=max(2, len(sibling_labels) + 1),
        )
        _append_inventory_item(
            inventory_sink,
            inventory_seen,
            page_url=page_url,
            filter_key=map_key,
            category=str(spec.category or ""),
            action=str(spec.action or ""),
            discovery_source="cdp_catalog_shared_tag",
            control=control,
            metadata=meta,
            title=str(spec.label or map_key),
            platform_id=platform,
        )
        rows.append(
            _build_scenario(
                platform_id=platform,
                page_url=page_url,
                filter_key=map_key,
                title=f"{spec.label} - {name}",
                category=spec.category,
                status=status,
                details=details,
                evidence=evidence,
                metadata=meta,
                index=int(control.get("index") or 0),
                gap_code="discovered_not_audited" if status == "INFO" else None,
            )
        )
    return rows


def _unprobed_family_scenarios(
    entry: Dict[str, Any],
    *,
    platform: str,
    page_url: str,
    specs_by_key: Dict[str, Any],
    inventory_sink: Optional[List[Dict[str, Any]]],
    inventory_seen: Optional[Set[str]],
) -> List[Dict[str, Any]]:
    control = dict(entry.get("control") or {})
    mapped_keys = {
        str(k or "").strip().lower()
        for k in (entry.get("mapped_keys") or set())
        if str(k or "").strip()
    }
    family = str(entry.get("shared_tag_family") or share_family(control))
    name = str(control.get("text") or control.get("aria_label") or "Control")
    heading = str(control.get("heading") or "")
    rows: List[Dict[str, Any]] = []
    for map_key in sorted(mapped_keys):
        spec = specs_by_key.get(map_key)
        if spec is None:
            continue
        base_meta = _cdp_control_metadata(control, name=name, heading=heading)
        meta = inherited_metadata(
            base_meta,
            family=family,
            probed_label="",
            sibling_labels=[name],
            sibling_count=1,
        )
        meta["shared_tag_inherited"] = False
        _append_inventory_item(
            inventory_sink,
            inventory_seen,
            page_url=page_url,
            filter_key=map_key,
            category=str(spec.category or ""),
            action=str(spec.action or ""),
            discovery_source="cdp_catalog_shared_tag_unprobed",
            control=control,
            metadata=meta,
            title=str(spec.label or map_key),
            platform_id=platform,
        )
        rows.append(
            _build_scenario(
                platform_id=platform,
                page_url=page_url,
                filter_key=map_key,
                title=f"{spec.label} - {name}",
                category=spec.category,
                status="INFO",
                details=unprobed_details(family=family),
                evidence=[],
                metadata=meta,
                index=int(control.get("index") or 0),
                gap_code="discovered_not_audited",
            )
        )
    return rows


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
    audit_logger: Any = None,
    on_progress: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    from core.audit.site_chrome_scope import (
        filter_controls_for_site_chrome,
        should_include_site_chrome,
        should_skip_filter_key_for_site_chrome,
    )

    scenarios: List[Dict[str, Any]] = []
    specs = _catalog_specs_for_platform(platform, keys)
    specs_by_key = {str(s.key): s for s in specs}
    label = PLATFORM_LABELS.get(platform, platform)
    # Discover-all / execute-once: one physical control → many mapped keys.
    mapped_registry: Dict[str, Dict[str, Any]] = {}
    covered_keys: Set[str] = set()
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
                category=LABEL_PAGE_LIFECYCLE,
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
        covered_keys.add("page_load")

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
                platform_id=platform,
            )
            before = len(bucket)
            await cdp_runtime.bounded_scroll(tab)
            await _wait_for_interaction_beacon(
                bucket,
                platform,
                kind="scroll",
                since=before,
                audit_logger=audit_logger,
                filter_key=spec.key,
                control_label=str(spec.label or ""),
                action=str(spec.action or "scroll"),
                selector="body",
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
            covered_keys.add(spec.key)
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
                platform_id=platform,
            )
            scenarios.append(
                await _run_single_horizontal_scroll_scenario(
                    tab,
                    bucket,
                    url,
                    platform=platform,
                    spec=spec,
                    audit_logger=audit_logger,
                )
            )
            covered_keys.add(spec.key)
            await cdp_runtime.restore_url_if_needed(tab, url)
            continue

        # Discrete controls: discover + register mappings only (execute once later).
        await cdp_runtime.prepare_discovery_for_key(tab, spec.key)
        controls = await cdp_runtime.discover_by_selector(
            tab,
            css_selector=spec.selector,
            prefix=spec.key,
            max_items=_discover_cap(),
            require_visible=True,
        )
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
        for control in controls:
            _register_mapped_control(
                mapped_registry,
                control=control,
                discovering_key=spec.key,
                scoped_keys=keys,
            )

    collected = max(len(mapped_registry), len(inventory_sink or []), len(scenarios))
    planned_total = max(collected, len(scenarios), 1)
    _emit_interaction_progress(
        on_progress,
        total=planned_total,
        completed=len(scenarios),
        activity=f"Collected {collected} interactions",
    )

    # Inventory every match; exercise one representative per component family.
    # Siblings inherit PASS when the representative proves the shared tag.
    assign_probe_roles(
        list(mapped_registry.values()),
        ordered_keys=[str(spec.key) for spec in specs if spec.key != "page_load"],
        probe_cap=probe_family_cap(),
    )
    probe_rows_by_identity: Dict[str, List[Dict[str, Any]]] = {}
    for entry in list(mapped_registry.values()):
        if str(entry.get("shared_tag_role") or "") != "probe":
            continue
        rows = await _exercise_mapped_control_once(
            tab,
            bucket,
            url,
            platform=platform,
            label=label,
            entry=entry,
            specs_by_key=specs_by_key,
            inventory_sink=inventory_sink,
            inventory_seen=inventory_seen,
            audit_logger=audit_logger,
        )
        scenarios.extend(rows)
        probe_rows_by_identity[str(entry.get("identity") or "")] = rows
        for map_key in entry.get("mapped_keys") or set():
            covered_keys.add(str(map_key or "").strip().lower())
        planned_total = max(planned_total, len(scenarios), collected)
        _emit_interaction_progress(
            on_progress,
            total=planned_total,
            completed=len(scenarios),
            activity=f"Checking interactions {len(scenarios)}/{planned_total}",
        )

    for entry in list(mapped_registry.values()):
        role = str(entry.get("shared_tag_role") or "")
        if role == "inherit":
            if _skip_fast_sibling_rows():
                continue
            rows = _inherited_scenarios_from_probe(
                entry,
                probe_rows_by_identity.get(str(entry.get("shared_tag_probe_identity") or ""))
                or [],
                platform=platform,
                page_url=url,
                specs_by_key=specs_by_key,
                inventory_sink=inventory_sink,
                inventory_seen=inventory_seen,
            )
            scenarios.extend(rows)
            for map_key in entry.get("mapped_keys") or set():
                covered_keys.add(str(map_key or "").strip().lower())
            continue
        if role == "unprobed":
            if _skip_fast_sibling_rows():
                continue
            rows = _unprobed_family_scenarios(
                entry,
                platform=platform,
                page_url=url,
                specs_by_key=specs_by_key,
                inventory_sink=inventory_sink,
                inventory_seen=inventory_seen,
            )
            scenarios.extend(rows)
            for map_key in entry.get("mapped_keys") or set():
                covered_keys.add(str(map_key or "").strip().lower())

    # Catalog keys with no discovered control → coverage INFO (not present).
    for spec in specs:
        if spec.key == "page_load":
            continue
        if spec.key not in keys:
            continue
        if should_skip_filter_key_for_site_chrome(
            spec.key, include_site_chrome=chrome_ok
        ):
            continue
        if spec.key in covered_keys:
            continue
        if spec.action in ("scroll",) or spec.key == "horizontal_scroll":
            continue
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

    planned_total = max(planned_total, len(scenarios), collected)
    _emit_interaction_progress(
        on_progress,
        total=planned_total,
        completed=len(scenarios),
        activity=f"Checking interactions {len(scenarios)}/{planned_total}",
    )
    return _maybe_postprocess_scenarios(scenarios, bucket, platform)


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
    audit_logger: Any = None,
    on_progress: Optional[Any] = None,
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
                category=LABEL_PAGE_LIFECYCLE,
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
        from types import SimpleNamespace

        button_spec = SimpleNamespace(
            key="button_click",
            label="Button Click",
            category=LABEL_CLICK_INTERACTIONS,
            action="click",
        )
        specs_by_key = {"button_click": button_spec}
        mapped_entries: List[Dict[str, Any]] = []
        for idx, button in enumerate(buttons):
            identity = str(button.get("audit_uid") or button.get("selector") or idx)
            mapped_entries.append(
                {
                    "identity": identity,
                    "control": dict(button),
                    "mapped_keys": {"button_click"},
                }
            )
        assign_probe_roles(
            mapped_entries,
            ordered_keys=["button_click"],
            probe_cap=probe_family_cap(),
        )
        planned_total = max(len(mapped_entries) + len(scenarios), 1)
        _emit_interaction_progress(
            on_progress,
            total=planned_total,
            completed=len(scenarios),
            activity=f"Collected {len(mapped_entries)} interactions",
        )
        probe_rows_by_identity: Dict[str, List[Dict[str, Any]]] = {}
        for entry in mapped_entries:
            button = dict(entry.get("control") or {})
            role = str(entry.get("shared_tag_role") or "")
            if role != "probe":
                continue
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
                category=LABEL_CLICK_INTERACTIONS,
                action="click",
                discovery_source="cdp_base_slice",
                control=button,
                metadata=metadata,
                title="Button Click",
                platform_id=platform,
            )
            before = len(bucket)
            if not safety.allowed:
                row = _build_scenario(
                    platform_id=platform,
                    page_url=url,
                    filter_key="button_click",
                    title=f"Button Click - {name}",
                    category=LABEL_CLICK_INTERACTIONS,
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
                scenarios.append(row)
                probe_rows_by_identity[str(entry.get("identity") or "")] = [row]
                continue
            selector = str(button.get("selector") or "")
            clicked = await cdp_runtime.click_selector(tab, selector)
            name = str(button.get("text") or selector)
            if clicked:
                await _wait_for_interaction_beacon(
                    bucket,
                    platform,
                    kind="click",
                    since=before,
                    audit_logger=audit_logger,
                    filter_key="button_click",
                    control_label=name,
                    action="click",
                    selector=selector,
                )
                await cdp_runtime.drain_hooks(tab, bucket)
            beacon = None
            if clicked:
                beacon = pick_evidence_beacon(bucket[before:], platform, prefer="click")
            status = "PASS" if beacon else "FAIL"
            kinds = summarize_observed_kinds(bucket[before:], platform)
            row = _build_scenario(
                platform_id=platform,
                page_url=url,
                filter_key="button_click",
                title=f"Button Click - {name}",
                category=LABEL_CLICK_INTERACTIONS,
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
            scenarios.append(row)
            probe_rows_by_identity[str(entry.get("identity") or "")] = [row]
            await cdp_runtime.restore_url_if_needed(tab, url)
            planned_total = max(planned_total, len(scenarios))
            _emit_interaction_progress(
                on_progress,
                total=planned_total,
                completed=len(scenarios),
                activity=f"Checking interactions {len(scenarios)}/{planned_total}",
            )
        for entry in mapped_entries:
            role = str(entry.get("shared_tag_role") or "")
            if _skip_fast_sibling_rows() and role in {"inherit", "unprobed"}:
                continue
            if role == "inherit":
                scenarios.extend(
                    _inherited_scenarios_from_probe(
                        entry,
                        probe_rows_by_identity.get(
                            str(entry.get("shared_tag_probe_identity") or "")
                        )
                        or [],
                        platform=platform,
                        page_url=url,
                        specs_by_key=specs_by_key,
                        inventory_sink=inventory_sink,
                        inventory_seen=inventory_seen,
                    )
                )
            elif role == "unprobed":
                scenarios.extend(
                    _unprobed_family_scenarios(
                        entry,
                        platform=platform,
                        page_url=url,
                        specs_by_key=specs_by_key,
                        inventory_sink=inventory_sink,
                        inventory_seen=inventory_seen,
                    )
                )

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
            platform_id=platform,
        )
        before = len(bucket)
        await cdp_runtime.bounded_scroll(tab)
        await _wait_for_interaction_beacon(
            bucket,
            platform,
            kind="scroll",
            since=before,
            audit_logger=audit_logger,
            filter_key="scroll",
            control_label="Scroll",
            action="scroll",
            selector="body",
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
    planned_total = max(len(scenarios), len(inventory_sink or []), 1)
    _emit_interaction_progress(
        on_progress,
        total=planned_total,
        completed=len(scenarios),
        activity=f"Checking interactions {len(scenarios)}/{planned_total}",
    )
    return _maybe_postprocess_scenarios(scenarios, bucket, platform)


async def run_cdp_interaction_slice(
    url: str,
    platform_id: str,
    *,
    interaction_scope: Optional[List[str]] = None,
    audit_logger: Any = None,
    inventory_sink: Optional[List[Dict[str, Any]]] = None,
    entry_url: Optional[str] = None,
    include_site_chrome: Optional[bool] = None,
    on_progress: Optional[Any] = None,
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
                    audit_logger=audit_logger,
                    on_progress=on_progress,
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
                    audit_logger=audit_logger,
                    on_progress=on_progress,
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
            return _maybe_postprocess_scenarios(scenarios, bucket, platform)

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
                category=LABEL_PAGE_LIFECYCLE,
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
