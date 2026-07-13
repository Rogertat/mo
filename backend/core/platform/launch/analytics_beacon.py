"""Adobe Analytics /b/ss/ beacon parsing and s.t vs s.tl classification (instance-agnostic).

Classification uses the AppMeasurement ``pe`` query parameter — no URL regex heuristics:
  - absent / empty ``pe`` → page view beacon (``s.t()``)
  - present ``pe`` (typically ``lnk_o``, ``lnk_d``, ``lnk_e``, …) → link beacon (``s.tl()``)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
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


def is_exit_link_tracking(link_type_or_label: Optional[str]) -> bool:
    """True for AppMeasurement automatic exit-link hits (pe=lnk_e / linkType=e).

    Exit-link beacons are tracking noise for intentional CTA/click audits — they
    should surface as Mistracked (WARN), not Accurate (PASS).
    """
    text = str(link_type_or_label or "").strip().lower()
    if not text:
        return False
    if "lnk_e" in text or "exit link" in text or "exit_link" in text:
        return True
    return text in {LINK_TYPE_EXIT, "exit"}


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


def extract_rsid_from_ss_url(url: str) -> List[str]:
    """Parse report suite id(s) from an Adobe Analytics /b/ss/ beacon URL path."""
    parsed = urlparse(str(url or ""))
    match = re.search(r"/b/ss/([^/]+)/", parsed.path or str(url or ""))
    if not match:
        return []
    return [part.strip() for part in match.group(1).split(",") if part.strip()]


def _variable_map_from_params(
    params: Dict[str, str],
    prefix: str,
) -> Dict[str, str]:
    """Collect v1/c1-style query parameters into a normalized map."""
    prefix_lower = prefix.lower()
    out: Dict[str, str] = {}
    for key, value in params.items():
        key_text = str(key)
        if len(key_text) < 2 or key_text[0].lower() != prefix_lower:
            continue
        suffix = key_text[1:]
        if not suffix.isdigit():
            continue
        out[f"{prefix_lower}{suffix}"] = _decode_param(str(value or ""))
    return out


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

    evars = _variable_map_from_params(params, "v")
    props = _variable_map_from_params(params, "c")
    rsids = extract_rsid_from_ss_url(request_url)

    return {
        "events": _decode_param(_first_param(params, "events")),
        "pe": pe,
        "pev2": _decode_param(_first_param(params, "pev2")),
        "pageName": pagename,
        "g": _decode_param(_first_param(params, "g")),
        "products": _decode_param(_first_param(params, "products")),
        "campaign": _decode_param(_first_param(params, "campaign")),
        "ch": _decode_param(_first_param(params, "ch")),
        "reportSuite": rsids[0] if len(rsids) == 1 else ",".join(rsids),
        "reportSuites": rsids,
        "evars": evars,
        "props": props,
        "raw_params": params,
    }


def build_structured_beacon_record(
    request_url: str,
    post_data: Optional[str] = None,
    *,
    captured_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse and classify a /b/ss/ hit into a canonical audit/heal record."""
    parsed = parse_ss_beacon(request_url, post_data)
    classification = classify_ss_beacon(request_url, post_data)
    record: Dict[str, Any] = {
        "raw_url": str(request_url or ""),
        "reportSuite": parsed.get("reportSuite") or "",
        "reportSuites": list(parsed.get("reportSuites") or []),
        "pageName": parsed.get("pageName") or "",
        "events": parsed.get("events") or "",
        "eVars": dict(parsed.get("evars") or {}),
        "props": dict(parsed.get("props") or {}),
        "pe": parsed.get("pe") or "",
        "pev2": parsed.get("pev2") or "",
        "g": parsed.get("g") or "",
        "products": parsed.get("products") or "",
        "campaign": parsed.get("campaign") or "",
        "ch": parsed.get("ch") or "",
        "kind": classification.get("kind"),
        "method": classification.get("method"),
        "link_type": classification.get("link_type"),
        "interaction": classification.get("interaction") or "",
    }
    if captured_at:
        record["captured_at"] = captured_at
    return record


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


def ss_beacons_are_exit_link_only(beacons: List[Any]) -> bool:
    """True when Adobe /b/ss/ interaction beacons exist and all are exit links (lnk_e).

    Used to mark Automatic Exit Link proof as Mistracked (WARN) instead of Accurate (PASS).
    """
    exit_count = 0
    other_count = 0
    for beacon in beacons or []:
        if hasattr(beacon, "url"):
            url = str(getattr(beacon, "url", "") or "")
            post_data = str(getattr(beacon, "post_data", "") or "")
        elif isinstance(beacon, dict):
            url = str(beacon.get("url") or "")
            post_data = str(beacon.get("post_data") or "")
        else:
            continue
        if not is_ss_beacon_url(url):
            continue
        classification = classify_ss_beacon(url, post_data)
        if classification.get("kind") != BEACON_KIND_INTERACTION:
            continue
        pe = str(classification.get("pe") or "")
        link_type = classification.get("link_type")
        label = LINK_PE_LABELS.get(pe.lower(), pe)
        if (
            is_exit_link_tracking(link_type)
            or is_exit_link_tracking(pe)
            or is_exit_link_tracking(label)
        ):
            exit_count += 1
        else:
            other_count += 1
    return exit_count > 0 and other_count == 0
