"""Adobe Analytics /b/ss/ beacon parsing and s.t vs s.tl classification (instance-agnostic).

Classification uses the AppMeasurement ``pe`` query parameter — no URL regex heuristics:
  - absent / empty ``pe`` → page view beacon (``s.t()``)
  - present ``pe`` (typically ``lnk_o``, ``lnk_d``, ``lnk_e``, …) → link beacon (``s.tl()``)
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

SS_BEACON_PATH = "/b/ss/"

TRACKING_METHOD_PAGE = "s.t"
TRACKING_METHOD_LINK = "s.tl"

BEACON_KIND_PAGE_VIEW = "PAGE_VIEW"
BEACON_KIND_INTERACTION = "INTERACTION"

LINK_TYPE_CUSTOM = "o"
LINK_TYPE_DOWNLOAD = "d"
LINK_TYPE_EXIT = "e"

LINK_PE_LABELS: Dict[str, str] = {
    "lnk_o": "lnk_o (Custom Link)",
    "lnk_d": "lnk_d (Download Link)",
    "lnk_e": "lnk_e (Exit Link)",
}


def is_ss_beacon_url(url: str) -> bool:
    return SS_BEACON_PATH in str(url or "")


def _first_param(params: Dict[str, Any], key: str) -> str:
    values = params.get(key)
    if not values:
        return ""
    if isinstance(values, list):
        value = values[0] if values else ""
    else:
        value = values
    return str(value or "").strip()


def merge_ss_beacon_params(
    request_url: str,
    post_data: Optional[str] = None,
) -> Dict[str, str]:
    """Merge query-string and POST-body parameters for a /b/ss/ hit."""
    merged: Dict[str, str] = {}

    parsed = urlparse(str(request_url or ""))
    for key, values in parse_qs(parsed.query, keep_blank_values=True).items():
        if not values:
            continue
        merged[key] = values[0] if len(values) == 1 else str(values[0])

    if post_data and isinstance(post_data, str) and post_data.strip():
        for key, values in parse_qs(post_data, keep_blank_values=True).items():
            if not values or key in merged:
                continue
            merged[key] = values[0] if len(values) == 1 else str(values[0])

    return merged


def _decode_param(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return unquote(text)
    except Exception:
        return text


def _link_type_from_pe(pe: str) -> Optional[str]:
    pe_lower = str(pe or "").strip().lower()
    if not pe_lower.startswith("lnk_") or len(pe_lower) < 5:
        return None
    link_type = pe_lower[4]
    if link_type in {LINK_TYPE_CUSTOM, LINK_TYPE_DOWNLOAD, LINK_TYPE_EXIT}:
        return link_type
    return None


def parse_ss_beacon(
    request_url: str,
    post_data: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse Adobe Analytics beacon parameters from URL and optional POST body."""
    params = merge_ss_beacon_params(request_url, post_data)
    pe = _first_param(params, "pe")
    pagename = _decode_param(_first_param(params, "pageName") or _first_param(params, "gn"))

    evars: Dict[str, str] = {}
    for key, value in params.items():
        key_text = str(key)
        if len(key_text) >= 2 and key_text[0].lower() == "v" and key_text[1:].isdigit():
            evars[key_text.lower()] = _decode_param(str(value or ""))

    return {
        "events": _decode_param(_first_param(params, "events")),
        "pe": pe,
        "pev2": _decode_param(_first_param(params, "pev2")),
        "pageName": pagename,
        "evars": evars,
        "raw_params": params,
    }


def classify_ss_beacon(
    request_url: str,
    post_data: Optional[str] = None,
) -> Dict[str, Any]:
    """Classify a /b/ss/ hit as page view (s.t) or interaction (s.tl)."""
    parsed = parse_ss_beacon(request_url, post_data)
    pe = str(parsed.get("pe") or "").strip()

    if pe:
        pe_lower = pe.lower()
        link_type = _link_type_from_pe(pe_lower)
        return {
            "kind": BEACON_KIND_INTERACTION,
            "method": TRACKING_METHOD_LINK,
            "type": BEACON_KIND_INTERACTION,
            "pe": pe_lower,
            "link_type": link_type,
            "interaction": _decode_param(str(parsed.get("pev2") or "")),
            "link_name": _decode_param(str(parsed.get("pev2") or "")),
            "events": parsed.get("events") or "",
            "pageName": parsed.get("pageName") or "",
            "evars": parsed.get("evars") or {},
        }

    return {
        "kind": BEACON_KIND_PAGE_VIEW,
        "method": TRACKING_METHOD_PAGE,
        "type": BEACON_KIND_PAGE_VIEW,
        "pe": "",
        "link_type": None,
        "interaction": "",
        "link_name": "",
        "events": parsed.get("events") or "",
        "pageName": parsed.get("pageName") or "",
        "evars": parsed.get("evars") or {},
    }


def is_page_view_beacon(request_url: str, post_data: Optional[str] = None) -> bool:
    return classify_ss_beacon(request_url, post_data)["kind"] == BEACON_KIND_PAGE_VIEW


def is_link_tracking_beacon(request_url: str, post_data: Optional[str] = None) -> bool:
    return classify_ss_beacon(request_url, post_data)["kind"] == BEACON_KIND_INTERACTION


def link_tracking_label(request_url: str, post_data: Optional[str] = None) -> Optional[str]:
    """Return a human-readable link-tracking label when the hit is s.tl()."""
    classification = classify_ss_beacon(request_url, post_data)
    if classification["kind"] != BEACON_KIND_INTERACTION:
        return None
    pe = str(classification.get("pe") or "")
    return LINK_PE_LABELS.get(pe, pe or "link")


def check_link_tracking_in_payload(
    request_url: str,
    post_data: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    """Return (True, label) when the beacon is an s.tl() link hit."""
    if not is_link_tracking_beacon(request_url, post_data):
        return False, None
    return True, link_tracking_label(request_url, post_data)
