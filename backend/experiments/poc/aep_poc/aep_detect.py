"""AEP Edge URL detection for the POC (mirrors backend util.aep_xdm_utils)."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse

# Path shape: /ee[/<segment>...]/v<N>/(interact|collect)
_AEP_EDGE_PATH_RE = re.compile(r"/ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$)")


def is_aep_tracking_url(url: str) -> bool:
    """True only for Adobe Edge interact/collect data-collection calls."""
    try:
        path = (urlparse(str(url or "")).path or "").lower()
    except Exception:
        return False
    return bool(_AEP_EDGE_PATH_RE.search(path))


def classify_aep_event(post_data: Optional[str]) -> Dict[str, Any]:
    """Best-effort XDM eventType / linkClicks / scroll extraction from POST body."""
    out: Dict[str, Any] = {
        "event_type": "",
        "has_link_clicks": False,
        "is_scroll": False,
        "web_interaction_name": "",
    }
    raw = str(post_data or "").strip()
    if not raw:
        return out
    try:
        import json

        payload = json.loads(raw)
    except Exception:
        return out

    events = payload.get("events") if isinstance(payload, dict) else None
    if isinstance(events, list) and events:
        first = events[0] if isinstance(events[0], dict) else {}
        xdm = first.get("xdm") if isinstance(first.get("xdm"), dict) else first
    elif isinstance(payload, dict) and isinstance(payload.get("xdm"), dict):
        xdm = payload["xdm"]
    else:
        xdm = payload if isinstance(payload, dict) else {}

    if not isinstance(xdm, dict):
        return out

    event_type = str(xdm.get("eventType") or "").strip()
    out["event_type"] = event_type
    et_norm = re.sub(r"[^a-z0-9]", "", event_type.lower())
    out["is_scroll"] = "scroll" in et_norm

    web = xdm.get("web") if isinstance(xdm.get("web"), dict) else {}
    wi = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else {}
    lc = wi.get("linkClicks")
    if isinstance(lc, dict) and int(lc.get("value") or 0) == 1:
        out["has_link_clicks"] = True
    elif lc == 1:
        out["has_link_clicks"] = True
    out["web_interaction_name"] = str(wi.get("name") or "").strip()
    # Some scroll recipes stamp percent into webInteraction.name (e.g. "25").
    if not out["is_scroll"] and out["web_interaction_name"].rstrip("%").isdigit():
        # Weak hint only — still require Edge URL match from caller.
        pass
    return out


def is_aep_scroll_evidence(item: Dict[str, Any]) -> bool:
    """True when network/hook evidence looks like an AEP scroll event."""
    meta = item.get("aep_meta") if isinstance(item.get("aep_meta"), dict) else {}
    if meta.get("is_scroll"):
        return True
    event_type = str(meta.get("event_type") or item.get("event_type") or "").lower()
    if "scroll" in re.sub(r"[^a-z0-9]", "", event_type):
        return True
    body = str(item.get("post_data") or item.get("body") or "").lower()
    if "web.webinteraction.scroll" in body or "webinteraction.scroll" in body:
        return True
    if "scroll" in body and "/ee/" in str(item.get("url") or "").lower():
        return True
    return False
