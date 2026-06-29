"""Parse AEP Web SDK /interact and /ee payloads into normalized observed pushes."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

AEP_TRACKING_PATH_MARKERS = ("/interact", "/ee/", "/ee")


def is_aep_tracking_url(url: str) -> bool:
    path = str(url or "")
    return any(marker in path for marker in AEP_TRACKING_PATH_MARKERS)


def _normalize_event_type(value: Any) -> str:
    return str(value or "").strip().lower()


def _xdm_to_push(xdm: Dict[str, Any]) -> Dict[str, Any]:
    push: Dict[str, Any] = {"event": _normalize_event_type(xdm.get("eventType"))}
    web = xdm.get("web")
    if isinstance(web, dict):
        push["web"] = dict(web)
    site_search = xdm.get("siteSearch")
    if isinstance(site_search, dict):
        push["siteSearch"] = dict(site_search)
    return push


def parse_aep_post_data(post_data: str) -> List[Dict[str, Any]]:
    """Extract normalized event pushes from an AEP Edge POST body."""
    if not post_data or not str(post_data).strip():
        return []
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(payload, dict):
        return []

    pushes: List[Dict[str, Any]] = []
    events = payload.get("events")
    if isinstance(events, list):
        for ev in events:
            if not isinstance(ev, dict):
                continue
            xdm = ev.get("xdm")
            if isinstance(xdm, dict):
                pushes.append(_xdm_to_push(xdm))
    xdm = payload.get("xdm")
    if isinstance(xdm, dict):
        pushes.append(_xdm_to_push(xdm))
    return pushes


def aep_events_from_beacon(url: str, post_data: str = "") -> List[Dict[str, Any]]:
    if not is_aep_tracking_url(url):
        return []
    return parse_aep_post_data(post_data or "")


def has_web_interaction_link_click(pushes: List[Dict[str, Any]]) -> bool:
    for push in pushes or []:
        event = _normalize_event_type(push.get("event"))
        if event == "web.webinteraction.linkclicks":
            return True
        web = push.get("web")
        if isinstance(web, dict) and isinstance(web.get("webInteraction"), dict):
            return True
    return False
