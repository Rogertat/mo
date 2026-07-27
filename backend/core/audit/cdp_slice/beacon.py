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


def classify_platform(url: str) -> str:
    lower = str(url or "").lower()
    if "/b/ss/" in lower:
        return PLATFORM_LAUNCH
    if "g/collect" in lower or "/collect?" in lower or lower.endswith("/collect"):
        if "google" in lower or "analytics" in lower or "gtm" in lower or "g/collect" in lower:
            return PLATFORM_GTM
    if is_aep_tracking_url(url):
        return PLATFORM_AEP_WEBSDK
    if "google-analytics.com" in lower or "googletagmanager.com" in lower:
        if "collect" in lower:
            return PLATFORM_GTM
    return ""


def extract_payload_summary(platform: str, url: str, body: str) -> Dict[str, Any]:
    detail: Dict[str, Any] = {"platform": platform}
    params = parse_qs(urlparse(url).query)
    if platform == PLATFORM_GTM:
        for key, out_key in (("en", "event"), ("tid", "measurement_id"), ("dl", "page_url"), ("dt", "page_title")):
            value = (params.get(key) or [""])[0]
            if value:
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
    params = parse_qs(urlparse(url).query)
    if platform == PLATFORM_GTM:
        return (params.get("en") or [""])[0].lower() in ("page_view", "pageview")
    if platform == PLATFORM_LAUNCH:
        pe = (params.get("pe") or [""])[0].lower()
        return not pe.startswith("lnk_")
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
    params = parse_qs(urlparse(url).query)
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


def is_click_beacon(platform: str, url: str, body: str) -> bool:
    params = parse_qs(urlparse(url).query)
    if platform == PLATFORM_GTM:
        en = (params.get("en") or [""])[0].lower()
        return en in ("click", "select_content", "link_click", "cta_click") or en.endswith("click")
    if platform == PLATFORM_LAUNCH:
        pe = (params.get("pe") or [""])[0].lower()
        return pe.startswith("lnk_")
    if platform == PLATFORM_AEP_WEBSDK:
        blob = f"{url} {body}".lower()
        if "linkclicks" in blob.replace("_", "").replace(".", "") or "link_clicks" in blob:
            return True
        summary = extract_payload_summary(platform, url, body)
        et = str(summary.get("event_type") or "").lower()
        return "linkclick" in et.replace(".", "").replace("_", "") or "webinteraction" in et
    return False


def filter_platform_beacons(
    beacons: List[Dict[str, Any]],
    platform_id: str,
    *,
    since: int = 0,
) -> List[Dict[str, Any]]:
    matched: List[Dict[str, Any]] = []
    for item in beacons[since:]:
        if str(item.get("platform") or "") == platform_id:
            matched.append(item)
    return matched


def pick_evidence_beacon(
    beacons: List[Dict[str, Any]],
    platform_id: str,
    *,
    prefer: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """prefer: page_view | click | scroll | any"""
    candidates = filter_platform_beacons(beacons, platform_id)
    if not candidates:
        return None
    if prefer == "page_view":
        for item in candidates:
            if is_page_view_beacon(platform_id, str(item.get("url") or ""), str(item.get("body") or "")):
                return item
    if prefer == "scroll":
        for item in candidates:
            if is_scroll_beacon(platform_id, str(item.get("url") or ""), str(item.get("body") or "")):
                return item
    if prefer == "click":
        for item in candidates:
            if is_click_beacon(platform_id, str(item.get("url") or ""), str(item.get("body") or "")):
                return item
        return candidates[0] if candidates else None
    return candidates[0]
