"""Parse GA4 collect requests into normalized event dicts for prescriptive compare."""

from __future__ import annotations

import json
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote

GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net", "google.com")
GA4_PATHS = ("/collect", "/g/collect", "/mp/collect")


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
