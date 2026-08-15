"""Beacon classification for CDP audit slices (Adobe / GTM / AEP)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH

_AEP_EDGE_PATH_RE = re.compile(r"/ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$)")


def is_aep_tracking_url(url: str) -> bool:
    try:
        path = (urlparse(str(url or "")).path or "").lower()
    except Exception:
        return False
    return bool(_AEP_EDGE_PATH_RE.search(path))


def _is_ga4_collect_shape(url: str) -> bool:
    """True when path is /g/collect or /mp/collect and tid/en params look like GA4."""
    try:
        parsed = urlparse(str(url or ""))
    except Exception:
        return False
    lower_path = (parsed.path or "").lower().rstrip("/")
    if not (lower_path.endswith("/g/collect") or lower_path.endswith("/mp/collect")):
        return False
    params = parse_qs(parsed.query)
    tid = (params.get("tid") or [""])[0]
    en = (params.get("en") or [""])[0]
    return tid.upper().startswith("G-") or bool(en)


def classify_platform(url: str) -> str:
    lower = str(url or "").lower()
    if "/b/ss/" in lower:
        return PLATFORM_LAUNCH
    # Fast path: known GA hosts / GTM tokens
    if "g/collect" in lower or "/collect?" in lower or lower.endswith("/collect"):
        if "google" in lower or "analytics" in lower or "gtm" in lower or "g/collect" in lower:
            return PLATFORM_GTM
    if "google-analytics.com" in lower or "googletagmanager.com" in lower:
        if "collect" in lower:
            return PLATFORM_GTM
    # First-party / proxy: path + param shape (tid=G- / en=) regardless of host
    if _is_ga4_collect_shape(url):
        return PLATFORM_GTM
    if is_aep_tracking_url(url):
        return PLATFORM_AEP_WEBSDK
    return ""


def extract_beacon_params(platform: str, url: str, body: str) -> Dict[str, List[str]]:
    """Merge URL query params with POST body params (AppMeasurement posts
    a form-encoded query string as the body). Body values win on conflict."""
    params = parse_qs(urlparse(str(url or "")).query)
    if body and platform == PLATFORM_LAUNCH:
        # AppMeasurement POST bodies are usually x-www-form-urlencoded, but
        # other platforms or transports may supply non-query bodies.
        try:
            body_params = parse_qs(str(body).strip())
            if body_params and any(body_params.values()):
                params = {**params, **body_params}
        except Exception:
            # If body is not parseable, fall back to URL query params only.
            pass
    return params


def extract_payload_summary(platform: str, url: str, body: str) -> Dict[str, Any]:
    detail: Dict[str, Any] = {"platform": platform}
    params = extract_beacon_params(platform, url, body)
    if platform == PLATFORM_GTM:
        for key, out_key in (("en", "event"), ("tid", "measurement_id"), ("dl", "page_url"), ("dt", "page_title")):
            value = (params.get(key) or [""])[0]
            if value:
                detail[out_key] = value
        # GA4 event params commonly used for click identity
        for key, out_key in (
            ("ep.link_text", "link_text"),
            ("ep.link_url", "link_url"),
            ("ep.link_classes", "link_classes"),
            ("ep.link_id", "link_id"),
            ("ep.button_text", "button_text"),
            ("ep.cta_text", "cta_text"),
            ("ep.n", "param_n"),
            ("ep.event_label", "event_label"),
            ("el", "event_label"),  # UA-style event label sometimes still present
        ):
            value = (params.get(key) or [""])[0]
            if value and out_key not in detail:
                detail[out_key] = value
        return detail
    if platform == PLATFORM_LAUNCH:
        page_name = (params.get("pageName") or [""])[0]
        pev2 = (params.get("pev2") or [""])[0]
        events = (params.get("events") or [""])[0]
        pe = (params.get("pe") or [""])[0]
        if page_name:
            detail["page_name"] = page_name
        if pev2:
            detail["link_name"] = pev2
        if events:
            detail["events"] = events
        if pe:
            detail["pe"] = pe
        return detail
    if platform == PLATFORM_AEP_WEBSDK:
        detail["endpoint"] = url.split("?")[0]
        if not body:
            return detail
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            return detail
        if not isinstance(parsed, dict):
            return detail
        events = parsed.get("events")
        xdm: Any = None
        if isinstance(events, list) and events and isinstance(events[0], dict):
            xdm = events[0].get("xdm")
        elif isinstance(parsed.get("xdm"), dict):
            xdm = parsed.get("xdm")
        if not isinstance(xdm, dict):
            return detail
        event_type = str(xdm.get("eventType") or "").strip()
        if event_type:
            detail["event_type"] = event_type
        web = xdm.get("web") if isinstance(xdm.get("web"), dict) else {}
        page = web.get("webPageDetails") if isinstance(web.get("webPageDetails"), dict) else {}
        interaction = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else {}
        if page.get("URL"):
            detail["page_url"] = page.get("URL")
        if page.get("name"):
            detail["page_name"] = page.get("name")
        page_views = page.get("pageViews")
        if isinstance(page_views, dict) and page_views.get("value") is not None:
            detail["page_views"] = page_views.get("value")
        if interaction.get("name"):
            detail["interaction_name"] = interaction.get("name")
        return detail
    return detail


def is_page_view_beacon(platform: str, url: str, body: str) -> bool:
    params = extract_beacon_params(platform, url, body)
    if platform == PLATFORM_GTM:
        return (params.get("en") or [""])[0].lower() in ("page_view", "pageview")
    if platform == PLATFORM_LAUNCH:
        pe = (params.get("pe") or [""])[0].lower()
        if pe.startswith("lnk_"):
            return False  # definitively a link/click beacon
        if params.get("pageName") or params.get("g"):
            return True  # page view markers present
        return False  # unknown → not a confirmed page view
    if platform == PLATFORM_AEP_WEBSDK:
        blob = f"{url} {body}".lower()
        if "webpagedetails.pageviews" in blob.replace("_", "").replace("-", ""):
            return True
        if "pageviews" in blob and "/ee/" in blob:
            return True
        summary = extract_payload_summary(platform, url, body)
        if summary.get("page_views") in (1, "1"):
            return True
        et = str(summary.get("event_type") or "").lower()
        return "pageview" in et.replace(".", "").replace("_", "")
    return False


def is_scroll_beacon(platform: str, url: str, body: str) -> bool:
    params = extract_beacon_params(platform, url, body)
    if platform == PLATFORM_GTM:
        return (params.get("en") or [""])[0].lower() == "scroll"
    if platform == PLATFORM_LAUNCH:
        events = (params.get("events") or [""])[0].lower()
        pev2 = (params.get("pev2") or [""])[0].lower()
        return "scroll" in events or "scroll" in pev2
    if platform == PLATFORM_AEP_WEBSDK:
        blob = f"{url} {body}".lower()
        if "web.webinteraction.scroll" in blob or "webinteraction.scroll" in blob:
            return True
        summary = extract_payload_summary(platform, url, body)
        et = str(summary.get("event_type") or "").lower()
        return "scroll" in et
    return False


def _aep_link_clicks_value(body: str) -> Optional[float]:
    """Return webInteraction.linkClicks.value when present on any XDM event."""
    text = str(body or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    xdms: List[Any] = []
    events = parsed.get("events")
    if isinstance(events, list):
        for ev in events:
            if isinstance(ev, dict) and isinstance(ev.get("xdm"), dict):
                xdms.append(ev.get("xdm"))
    if isinstance(parsed.get("xdm"), dict):
        xdms.append(parsed.get("xdm"))
    for xdm in xdms:
        web = xdm.get("web") if isinstance(xdm, dict) else None
        if not isinstance(web, dict):
            continue
        interaction = web.get("webInteraction")
        if not isinstance(interaction, dict):
            continue
        metric = interaction.get("linkClicks")
        if isinstance(metric, dict) and metric.get("value") is not None:
            try:
                return float(metric.get("value"))
            except (TypeError, ValueError):
                return None
    return None


def is_click_beacon(platform: str, url: str, body: str) -> bool:
    params = extract_beacon_params(platform, url, body)
    if platform == PLATFORM_GTM:
        en = (params.get("en") or [""])[0].lower()
        return en in ("click", "select_content", "link_click", "cta_click") or en.endswith("click")
    if platform == PLATFORM_LAUNCH:
        pe = (params.get("pe") or [""])[0].lower()
        return pe.startswith("lnk_")
    if platform == PLATFORM_AEP_WEBSDK:
        # Require a real click metric / eventType. Do not treat every
        # web.webinteraction.* (scroll, hover, form) or a linkClicks mixin
        # with value 0 as a click.
        summary = extract_payload_summary(platform, url, body)
        et = str(summary.get("event_type") or "").lower()
        et_norm = et.replace(".", "").replace("_", "").replace("-", "")
        if "scroll" in et or "pageview" in et_norm:
            return False
        if "linkclick" in et_norm:
            value = _aep_link_clicks_value(body)
            if value is not None and value < 1:
                return False
            return True
        value = _aep_link_clicks_value(body)
        return value is not None and value >= 1
    return False


def filter_platform_beacons(
    beacons: List[Dict[str, Any]],
    platform_id: str,
    *,
    since: int = 0,
) -> List[Dict[str, Any]]:
    matched: List[Dict[str, Any]] = []
    for item in beacons[since:]:
        if item.get("is_duplicate"):
            continue
        if str(item.get("platform") or "") == platform_id:
            matched.append(item)
    return matched


def is_aep_identity_or_consent_beacon(url: str, body: str) -> bool:
    """True for AEP Edge calls that are identity/consent/config — not interaction evidence.

    An empty POST body is **not** identity. Chrome often omits Blob/fetch bodies from
    CDP; those hits stay ``other`` until a hook or getRequestPostData fills the XDM.
    """
    if not str(body or "").strip():
        return False
    summary = extract_payload_summary(PLATFORM_AEP_WEBSDK, url, body)
    et = str(summary.get("event_type") or "").strip().lower()
    if not et:
        return False
    if et in {"identity", "consent"}:
        return True
    # Tolerate dotted / namespaced variants.
    if et.endswith(".identity") or et.endswith(".consent"):
        return True
    if "consent" in et and "interaction" not in et:
        return True
    return False


def is_form_or_search_beacon(platform: str, url: str, body: str) -> bool:
    """Submit / search XDM or a click on the submit control — not destination page view."""
    if is_click_beacon(platform, url, body):
        return True
    params = extract_beacon_params(platform, url, body)
    if platform == PLATFORM_GTM:
        en = (params.get("en") or [""])[0].lower()
        return en in {
            "form_submit",
            "form_start",
            "generate_lead",
            "search",
            "view_search_results",
        } or "form" in en or "search" in en
    if platform == PLATFORM_LAUNCH:
        events = (params.get("events") or [""])[0].lower()
        pev2 = (params.get("pev2") or [""])[0].lower()
        return "form" in events or "search" in events or "form" in pev2 or "search" in pev2
    if platform == PLATFORM_AEP_WEBSDK:
        summary = extract_payload_summary(platform, url, body)
        et = str(summary.get("event_type") or "").lower()
        return any(
            token in et
            for token in ("form", "search", "fieldchange", "fileupload")
        )
    return False


def is_interaction_beacon(platform: str, url: str, body: str) -> bool:
    """True for interaction-shaped traffic (click / scroll / hover / form), not page view."""
    if is_page_view_beacon(platform, url, body):
        return False
    if platform == PLATFORM_AEP_WEBSDK and is_aep_identity_or_consent_beacon(url, body):
        return False
    if is_click_beacon(platform, url, body) or is_scroll_beacon(platform, url, body):
        return True
    if is_form_or_search_beacon(platform, url, body):
        return True
    if platform == PLATFORM_GTM:
        en = (extract_beacon_params(platform, url, body).get("en") or [""])[0].lower()
        return bool(en) and en not in ("page_view", "pageview")
    if platform == PLATFORM_LAUNCH:
        pe = (extract_beacon_params(platform, url, body).get("pe") or [""])[0].lower()
        return pe.startswith("lnk_")
    if platform == PLATFORM_AEP_WEBSDK:
        if not str(body or "").strip():
            return False
        summary = extract_payload_summary(platform, url, body)
        if summary.get("event_type") or summary.get("interaction_name"):
            return True
        blob = str(body).lower().replace("_", "").replace("-", "")
        return "webinteraction" in blob
    return False


def classify_beacon_kind(platform: str, url: str, body: str) -> str:
    """Kind order for AEP: real identity → page_view → scroll → click → other.

    Empty-body Edge URLs stay ``other`` (not identity) until a body is merged.
    """
    if platform == PLATFORM_AEP_WEBSDK and is_aep_identity_or_consent_beacon(url, body):
        return "identity"
    if is_page_view_beacon(platform, url, body):
        return "page_view"
    if is_scroll_beacon(platform, url, body):
        return "scroll"
    if is_click_beacon(platform, url, body):
        return "click"
    return "other"


def summarize_observed_kinds(
    beacons: List[Dict[str, Any]],
    platform_id: str,
    *,
    since: int = 0,
) -> str:
    """Compact label for verdict text, e.g. ``page_view×2, identity×1``."""
    counts: Dict[str, int] = {}
    for item in filter_platform_beacons(beacons, platform_id, since=since):
        kind = classify_beacon_kind(
            platform_id,
            str(item.get("url") or ""),
            str(item.get("body") or ""),
        )
        counts[kind] = counts.get(kind, 0) + 1
    if not counts:
        return "none"
    return ", ".join(f"{k}×{counts[k]}" for k in sorted(counts.keys()))


def pick_evidence_beacon(
    beacons: List[Dict[str, Any]],
    platform_id: str,
    *,
    prefer: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """prefer: page_view | click | scroll | any

    When prefer is a specific kind and none match, returns None (never falls back
    to an unrelated beacon). AEP identity/consent calls are excluded from selection.
    """
    candidates = filter_platform_beacons(beacons, platform_id)
    if platform_id == PLATFORM_AEP_WEBSDK:
        candidates = [
            item
            for item in candidates
            if not is_aep_identity_or_consent_beacon(
                str(item.get("url") or ""),
                str(item.get("body") or ""),
            )
        ]
    if not candidates:
        return None

    want = (prefer or "any").strip().lower() or "any"
    if want == "any":
        return candidates[0]

    for item in candidates:
        url = str(item.get("url") or "")
        body = str(item.get("body") or "")
        if want == "page_view" and is_page_view_beacon(platform_id, url, body):
            return item
        if want == "scroll" and is_scroll_beacon(platform_id, url, body):
            return item
        if want == "click" and is_click_beacon(platform_id, url, body):
            return item
    return None


def aep_verdict_for_window(
    filter_key: str,
    beacons: List[Dict[str, Any]],
    *,
    control_label: str = "",
) -> tuple[str, str, Optional[Dict[str, Any]]]:
    """Return (status, detail, best_beacon) for an AEP interaction window."""
    from core.interaction.probes.beacon_capture import CapturedBeacon, CaptureResult
    from core.interaction.probes.expected_signals import aep_signal_verdict
    from util.aep_xdm_utils import parse_aep_post_data, push_is_xdm_interaction

    aep_beacons = filter_platform_beacons(beacons, PLATFORM_AEP_WEBSDK)
    prefer = "any"
    key = str(filter_key or "").lower()
    if "scroll" in key:
        prefer = "scroll"
    elif key == "page_load" or key.endswith("_page_view") or key == "page_view":
        prefer = "page_view"
    elif any(
        token in key
        for token in (
            "click",
            "button",
            "link",
            "cta",
            "logo",
            "card",
            "tab",
            "modal",
            "drawer",
            "filter",
            "popup",
            "hero",
            "image",
            "phone",
            "whatsapp",
            "dropdown",
        )
    ):
        prefer = "click"

    best = pick_evidence_beacon(beacons, PLATFORM_AEP_WEBSDK, prefer=prefer)
    if best is None and prefer != "any":
        # Prefer-specific miss: still allow interaction-shaped traffic for verdict
        # scoring, but do not present identity as evidence.
        best = pick_evidence_beacon(beacons, PLATFORM_AEP_WEBSDK, prefer="any")

    if not aep_beacons:
        return ("FAIL", "No AEP Edge beacon observed after interaction.", None)

    captured = [
        CapturedBeacon(
            url=str(item.get("url") or ""),
            post_data=str(item.get("body") or ""),
        )
        for item in aep_beacons
    ]
    capture = CaptureResult(beacons=captured)
    # Ensure interaction_count sees interaction-shaped XDM when possible
    has_interaction = False
    for item in aep_beacons:
        for push in parse_aep_post_data(str(item.get("body") or "")):
            if push_is_xdm_interaction(push):
                has_interaction = True
                break
        if has_interaction:
            break
    if not has_interaction and capture.interaction_count <= 0:
        # Still have AEP edge calls — treat as interaction for unconstrained keys
        pass

    other_kinds = summarize_observed_kinds(beacons, PLATFORM_AEP_WEBSDK)
    verdict = aep_signal_verdict(filter_key, capture, control_label=control_label)
    if verdict is None:
        from core.interaction.probes.expected_signals import (
            expected_signal_for,
            identity_finding_for_names,
            interaction_identity_names_from_beacon,
        )

        # Real interaction XDM present (unconstrained keys, or unreadable constrained path).
        if capture.interaction_count > 0 or has_interaction:
            # Option C for hover / media / etc.: still surface generic identity findings.
            if control_label and best is not None:
                names = interaction_identity_names_from_beacon(
                    PLATFORM_AEP_WEBSDK,
                    str(best.get("url") or ""),
                    str(best.get("body") or ""),
                )
                # Also collect names from all beacons in the window.
                for item in aep_beacons:
                    for n in interaction_identity_names_from_beacon(
                        PLATFORM_AEP_WEBSDK,
                        str(item.get("url") or ""),
                        str(item.get("body") or ""),
                    ):
                        if n not in names:
                            names.append(n)
                finding = identity_finding_for_names(
                    names,
                    control_label,
                    interaction_filter_key=filter_key,
                    platform_label="AEP Web SDK",
                    require_name=False,
                )
                if finding is not None:
                    status, detail = finding
                    return (str(status), str(detail), best)
            return (
                "PASS",
                "AEP interaction beacon observed.",
                best,
            )
        expected = expected_signal_for(filter_key)
        if expected:
            # Constrained key (e.g. logo_home): destination page-view after redirect is Dark Data,
            # not Accurate — the control itself was not tracked with the expected signal.
            return (
                "FAIL",
                "No expected AEP interaction signal after action "
                f"(expected {expected}; destination page view alone is not proof"
                f"; other kinds seen: {other_kinds}).",
                best,
            )
        # Unconstrained key with only page-view / empty Edge traffic → Dark Data.
        return (
            "FAIL",
            f"No AEP interaction XDM observed after action; other kinds seen: {other_kinds}.",
            best,
        )
    status, detail = verdict
    return (str(status), str(detail), best)
