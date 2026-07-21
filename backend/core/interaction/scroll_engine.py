import asyncio
import json
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)
from playwright.async_api import async_playwright
from .cta_engine import handle_cookie_consent

# Constants
ADOBE_ANALYTICS_TYPE = "Adobe Analytics"
WEBSDK_TYPE = "WebSDK"
GA4_TYPE = "GA4"
HTTPS_PROTOCOL = "https://"
HTTP_PROTOCOL = "http://"


def _is_websdk_scroll_url(u: str) -> bool:
    """AEP Web SDK Edge call classifier for the scroll analyzer.

    Structured Edge path match ONLY (``/ee/.../vN/(interact|collect)``) — host-agnostic so
    first-party CNAMEs count. Do NOT use loose 'interact|collect|edge' + adobe-host substring
    matching: that can count non-data-collection Adobe traffic and inflate scroll PASS.
    """
    from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

    return is_aep_tracking_url(u or "")


def _websdk_payload_is_scroll_tracking(
    post_data: str = "",
    expanded: Optional[Dict[str, Any]] = None,
) -> bool:
    """True when an Edge POST body / expanded XDM looks like scroll tracking — not page-view.

    Accurate for AEP vertical scroll requires ``web.webinteraction.scroll`` (or scroll-named
    interaction), not merely any /ee call that happened while the page was scrolling.
    """
    try:
        from util.aep_xdm_utils import parse_aep_post_data
    except Exception:
        parse_aep_post_data = None  # type: ignore[assignment]

    if parse_aep_post_data is not None:
        for push in parse_aep_post_data(post_data or "") or []:
            et = str(push.get("event") or "").strip().lower()
            if et == "web.webinteraction.scroll" or (
                "scroll" in et and "pageview" not in et.replace(" ", "")
            ):
                return True
            web = push.get("web")
            if isinstance(web, dict):
                wi = web.get("webInteraction")
                if isinstance(wi, dict) and "scroll" in str(wi.get("name") or "").lower():
                    return True

    if isinstance(expanded, dict):
        xdm = expanded.get("xdm") if isinstance(expanded.get("xdm"), dict) else {}
        et = str(xdm.get("eventType") or "").strip().lower()
        if et == "web.webinteraction.scroll" or ("scroll" in et and "pageview" not in et):
            return True
        wi_name = str(xdm.get("webInteractionName") or "").lower()
        if "scroll" in wi_name:
            return True
    return False


# GTM audits: extra time after scripted scroll for delayed GA4 hits (e.g. en=scroll_100 batched late).
DEFAULT_GTM_POST_SCROLL_OBSERVE_S = 12.0
_POST_SCROLL_POLL_S = 2.5

# --- GA4 helpers ---
def _is_ga4_collect_url(u: str) -> bool:
    """Return True if the URL looks like a GA4 Measurement Protocol collect beacon."""
    if not u:
        return False
    u_low = u.lower()
    # Common GA4 endpoints:
    # - https://www.google-analytics.com/g/collect?v=2&tid=G-...&en=...
    # - https://www.google-analytics.com/collect?v=2&tid=G-...&en=...
    return (
        ("google-analytics.com" in u_low or "analytics.google.com" in u_low) and
        ("/g/collect" in u_low or "/collect" in u_low)
    )

def _first(qs: dict, key: str):
    values = qs.get(key)
    return values[0] if values else None


def _all_qs_values(qs: dict, key: str) -> list:
    """All values for a query key (parse_qs stores lists; tolerate str)."""
    values = qs.get(key)
    if not values:
        return []
    if isinstance(values, list):
        return values
    return [values]


# GA4 event names that count as scroll-depth for audit PASS (any batched `en` may match).
# Keep a small allowlist but include common GTM template variants.
GA4_SCROLL_EVENT_NAMES = frozenset(
    {
        "scroll",
        "scroll depth",
        "scroll_depth",
        "page_scroll",
        "page scroll",
        "page_scroll_depth",
        "scrolldepth",
        "scrolldepth",
    }
)

# GTM custom events that encode depth in the event name, e.g. en=scroll_25&en=scroll_50 in one collect.
_GA4_EN_SCROLL_MILESTONE_RE = re.compile(r"^scroll_(\d{1,3})$", re.IGNORECASE)


def _percent_int_from_ga4_en_event_name(en: str):
    """Return 0-100 when en is like scroll_25 / scroll_50; else None."""
    if en is None:
        return None
    m = _GA4_EN_SCROLL_MILESTONE_RE.match(str(en).strip())
    if not m:
        return None
    try:
        v = int(m.group(1))
    except ValueError:
        return None
    return v if 0 <= v <= 100 else None


def _ga4_en_name_implies_scroll_depth(en: str) -> bool:
    """True if this GA4 event name is a known scroll-depth variant (allowlist or scroll_<pct>)."""
    n = str(en or "").strip().lower()
    if n in GA4_SCROLL_EVENT_NAMES:
        return True
    return _percent_int_from_ga4_en_event_name(n) is not None


def _extract_percent(value: str):
    """Extract numeric scroll percent from a free-form label/value."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # Handles values like 25, 25%, "Scrolled 50%".
    m = re.search(r"(\d{1,3})(?:\.\d+)?\s*%?", text)
    if not m:
        return None
    return m.group(1)


def _parse_percent_int(value):
    """Parse a percent-like value into an int 0-100 when possible."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = int(value)
        return v if 0 <= v <= 100 else None
    text = str(value).strip()
    if not text:
        return None
    m = re.search(r"(\d{1,3})(?:\.\d+)?\s*%?", text)
    if not m:
        return None
    v = int(m.group(1))
    return v if 0 <= v <= 100 else None


def _aa_beacon_pev2(req_url: str, post_data: str = None) -> str:
    """Read pev2 from Adobe Analytics /b/ss/ query string or POST body (urlencoded)."""
    try:
        qs = parse_qs(urlparse(req_url or "").query)
        v = _first(qs, "pev2")
        if v:
            return str(v).strip()
    except Exception:
        pass
    if post_data and isinstance(post_data, str) and "pev2" in post_data:
        try:
            qs2 = parse_qs(post_data)
            v = _first(qs2, "pev2")
            if v:
                return str(v).strip()
        except Exception:
            pass
    return ""


def _aa_pev2_indicates_scroll(pev2: str) -> bool:
    """True when pev2 matches Launch/AppMeasurement scroll link hits (e.g. scroll 75)."""
    if not pev2 or not str(pev2).strip():
        return False
    s = str(pev2).strip().lower()
    return bool(re.search(r"\bscroll\b", s))


def _parse_aa_pev2_scroll_depth(pev2: str):
    """Return 0-100 depth from pev2 when it looks like 'scroll 75'; else None."""
    if not pev2 or not _aa_pev2_indicates_scroll(pev2):
        return None
    m = re.search(r"\bscroll\D{0,12}(\d{1,3})\b", str(pev2).strip().lower())
    if not m:
        return None
    try:
        v = int(m.group(1))
        return v if 0 <= v <= 100 else None
    except ValueError:
        return None


def _compute_adobe_aa_pev2_milestones(scroll_events: list):
    """25/50/75/100 coverage from classic AA pev2 scroll hits (aligned with GA4 milestone shape)."""
    percents = []
    for e in scroll_events or []:
        if e.get("type") != ADOBE_ANALYTICS_TYPE or not e.get("is_aa_scroll_beacon"):
            continue
        p = _parse_aa_pev2_scroll_depth(e.get("aa_pev2") or "")
        if p is not None:
            percents.append(p)
    m25 = any(p >= 25 for p in percents)
    m50 = any(p >= 50 for p in percents)
    m75 = any(p >= 75 for p in percents)
    m100 = any(p >= 100 for p in percents)
    milestones = {"25": m25, "50": m50, "75": m75, "100": m100}
    met_count = sum(1 for v in milestones.values() if v)
    yn = lambda ok: "yes" if ok else "no"
    summary = f"25%={yn(m25)}, 50%={yn(m50)}, 75%={yn(m75)}, 100%={yn(m100)}"
    return {
        "adobe_aa_scroll_milestones": milestones,
        "adobe_aa_scroll_milestones_met_count": met_count,
        "adobe_aa_scroll_milestones_all_met": met_count == 4,
        "adobe_aa_scroll_milestones_summary": summary,
        "adobe_aa_scroll_percents": sorted(set(percents)),
    }


def _compute_scroll_depth_milestones_from_percents(
    percents: list,
    *,
    prefix: str,
) -> dict:
    """Shared 25/50/75/100 milestone shape for GA4, datalayer, and AA percent lists."""
    ints: list[int] = []
    for p in percents or []:
        try:
            ints.append(int(p))
        except (TypeError, ValueError):
            continue
    m25 = any(p >= 25 for p in ints)
    m50 = any(p >= 50 for p in ints)
    m75 = any(p >= 75 for p in ints)
    m100 = any(p >= 100 for p in ints)
    milestones = {"25": m25, "50": m50, "75": m75, "100": m100}
    met_count = sum(1 for v in milestones.values() if v)
    yn = lambda ok: "yes" if ok else "no"
    summary = f"25%={yn(m25)}, 50%={yn(m50)}, 75%={yn(m75)}, 100%={yn(m100)}"
    return {
        f"{prefix}_milestones": milestones,
        f"{prefix}_milestones_met_count": met_count,
        f"{prefix}_milestones_all_met": met_count == 4,
        f"{prefix}_milestones_summary": summary,
        f"{prefix}_percents": sorted(set(ints)),
    }


def _parse_datalayer_scroll_percent(push: dict) -> Optional[int]:
    """Extract 0-100 scroll depth from a data-layer push (Launch or GTM shapes)."""
    if not isinstance(push, dict):
        return None

    def _coerce(value) -> Optional[int]:
        if value is None:
            return None
        try:
            p = int(str(value).strip().rstrip("%"))
            return p if 0 <= p <= 100 else None
        except (TypeError, ValueError):
            return None

    scroll = push.get("scroll")
    if isinstance(scroll, dict):
        for key in ("percent", "depth", "scrollPercent", "scroll_depth", "percentage"):
            p = _coerce(scroll.get(key))
            if p is not None:
                return p
    for key in ("percent_scrolled", "scroll_percent", "scrollDepth", "percent"):
        p = _coerce(push.get(key))
        if p is not None:
            return p
    return None


def _is_scroll_family_datalayer_push(push: dict) -> bool:
    if not isinstance(push, dict):
        return False
    event_name = str(
        push.get("event") or push.get("eventName") or push.get("eventKey") or ""
    ).strip().lower()
    if "scroll" in event_name:
        return True
    return isinstance(push.get("scroll"), dict)


def compute_datalayer_scroll_milestones(
    datalayer_pushes: Optional[list],
) -> dict:
    """25/50/75/100 coverage from scroll-shaped data-layer pushes on the page."""
    percents: list[int] = []
    for push in datalayer_pushes or []:
        if not _is_scroll_family_datalayer_push(push):
            continue
        pct = _parse_datalayer_scroll_percent(push)
        if pct is not None:
            percents.append(pct)
    return _compute_scroll_depth_milestones_from_percents(
        percents, prefix="datalayer_scroll"
    )


def merge_scroll_datalayer_milestones(
    scroll_results: Optional[dict],
    datalayer_pushes: Optional[list],
) -> Optional[dict]:
    """Attach data-layer scroll depth milestones to scroll depth analyzer output."""
    if not isinstance(scroll_results, dict):
        return scroll_results
    merged = dict(scroll_results)
    merged.update(compute_datalayer_scroll_milestones(datalayer_pushes))
    return merged


def _bucket_scroll_percent(pct):
    """Bucket percent into 25/50/75/100 using thresholds."""
    if pct is None:
        return None
    try:
        pct = int(pct)
    except Exception:
        return None
    if pct >= 100:
        return 100
    if pct >= 75:
        return 75
    if pct >= 50:
        return 50
    if pct >= 25:
        return 25
    return None


def _compute_websdk_scroll_milestones(websdk_percents, websdk_buckets):
    """
    Infer whether 25%, 50%, 75%, and 100% scroll depth was reflected in Web SDK payloads.
    Uses parsed percents (>= threshold) and/or bucket values from _bucket_scroll_percent.
    """
    percents = []
    for p in websdk_percents or []:
        try:
            percents.append(int(p))
        except (TypeError, ValueError):
            continue
    buckets = set()
    for b in websdk_buckets or []:
        try:
            buckets.add(int(b))
        except (TypeError, ValueError):
            continue

    m25 = any(p >= 25 for p in percents) or bool(buckets & {25, 50, 75, 100})
    m50 = any(p >= 50 for p in percents) or bool(buckets & {50, 75, 100})
    m75 = any(p >= 75 for p in percents) or bool(buckets & {75, 100})
    m100 = any(p >= 100 for p in percents) or (100 in buckets)

    milestones = {"25": m25, "50": m50, "75": m75, "100": m100}
    met_count = sum(1 for v in milestones.values() if v)
    yn = lambda ok: "yes" if ok else "no"
    summary = f"25%={yn(m25)}, 50%={yn(m50)}, 75%={yn(m75)}, 100%={yn(m100)}"

    return {
        "websdk_scroll_milestones": milestones,
        "websdk_scroll_milestones_met_count": met_count,
        "websdk_scroll_milestones_all_met": met_count == 4,
        "websdk_scroll_milestones_summary": summary,
    }


def _compute_ga4_scroll_milestones(ga4_percents):
    """
    Infer whether 25%, 50%, 75%, and 100% scroll depth was reflected in GA4 payloads.
    Uses parsed percent values (>= threshold).
    """
    meta = _compute_scroll_depth_milestones_from_percents(
        ga4_percents or [], prefix="ga4_scroll"
    )
    return {
        "ga4_scroll_milestones": meta["ga4_scroll_milestones"],
        "ga4_scroll_milestones_met_count": meta["ga4_scroll_milestones_met_count"],
        "ga4_scroll_milestones_all_met": meta["ga4_scroll_milestones_all_met"],
        "ga4_scroll_milestones_summary": meta["ga4_scroll_milestones_summary"],
    }


def _deep_find_first_key_value(root, keys=("eVar171", "prop71"), max_nodes=20000):
    """
    Deep-scan dict/list JSON for the first occurrence of any key in `keys`.
    Returns (value, path).
    """
    seen = 0
    stack = [(root, "$")]
    while stack and seen < max_nodes:
        cur, path = stack.pop()
        seen += 1
        if isinstance(cur, dict):
            for k, v in cur.items():
                p = f"{path}.{k}"
                if k in keys:
                    return v, p
                if isinstance(v, (dict, list)):
                    stack.append((v, p))
        elif isinstance(cur, list):
            for i, v in enumerate(cur):
                p = f"{path}[{i}]"
                if isinstance(v, (dict, list)):
                    stack.append((v, p))
    return None, None


def _extract_websdk_scroll_percent_from_request(req_url: str, post_data: str = None):
    """
    Best-effort: parse WebSDK (/interact|/ee) request JSON and extract scroll percent.
    Returns dict with percent/bucket/found_at and a compact expanded snippet when available.
    """
    if not isinstance(post_data, str) or not post_data.strip():
        return {"scroll_percent": None, "scroll_bucket": None, "scroll_found_at": None, "expanded": None}
    try:
        payload = json.loads(post_data)
    except Exception:
        return {"scroll_percent": None, "scroll_bucket": None, "scroll_found_at": None, "expanded": None}
    if not isinstance(payload, dict):
        return {"scroll_percent": None, "scroll_bucket": None, "scroll_found_at": None, "expanded": None}

    # Pass 1 (preferred): exact scroll-percent keys
    val, found_at = _deep_find_first_key_value(payload, keys=("prop71", "eVar171"))
    pct = _parse_percent_int(val)

    # Pass 2 (fallback): sometimes templates mirror percent into eVar27
    if pct is None:
        val2, found_at2 = _deep_find_first_key_value(payload, keys=("eVar27",))
        pct2 = _parse_percent_int(val2)
        if pct2 is not None:
            pct = pct2
            found_at = found_at2

    # Pass 3: XDM custom fields (e.g. scrollInfo.scrollDepthPercentage under vendor namespaces like _azekco)
    if pct is None:
        for sk in (
            "scrollDepthPercentage",
            "scrollPercentage",
            "percentScrolled",
            "scroll_percent",
        ):
            val3, found_at3 = _deep_find_first_key_value(payload, keys=(sk,))
            pct3 = _parse_percent_int(val3)
            if pct3 is not None:
                pct = pct3
                found_at = found_at3
                break

    # Pass 4: healed AEP scroll rules stamp the milestone on web.webInteraction.name
    # (e.g. "25%", "50%", "75%", "100%") — contract Scroll Milestone path.
    if pct is None:
        def _dig_name(root, path):
            cur = root
            for k in path:
                if isinstance(k, int):
                    if not isinstance(cur, list) or k < 0 or k >= len(cur):
                        return None
                    cur = cur[k]
                    continue
                if not isinstance(cur, dict):
                    return None
                cur = cur.get(k)
            return cur

        for path in (
            ["events", 0, "xdm", "web", "webInteraction", "name"],
            ["xdm", "web", "webInteraction", "name"],
            ["web", "webInteraction", "name"],
        ):
            val4 = _dig_name(payload, path)
            raw = str(val4).strip() if val4 is not None else ""
            if not raw:
                continue
            if re.fullmatch(r"\d{1,3}\s*%?", raw) or re.search(
                r"\b(25|50|75|100)\s*%", raw, re.I
            ):
                pct4 = _parse_percent_int(raw)
                if pct4 is not None:
                    pct = pct4
                    found_at = "$." + ".".join(str(p) for p in path)
                    break

    bucket = _bucket_scroll_percent(pct)

    def _dig_any(root, path):
        cur = root
        for k in path:
            if isinstance(k, int):
                if not isinstance(cur, list) or k < 0 or k >= len(cur):
                    return None
                cur = cur[k]
                continue
            if not isinstance(cur, dict):
                return None
            cur = cur.get(k)
        return cur

    expanded = {
        "xdm": {
            "eventType": _dig_any(payload, ["events", 0, "xdm", "eventType"]),
            "webInteractionName": _dig_any(payload, ["events", 0, "xdm", "web", "webInteraction", "name"]),
            "webPageURL": _dig_any(payload, ["events", 0, "xdm", "web", "webPageDetails", "URL"]),
        },
        "_experience": {
            "eVars": {
                "eVar169": _dig_any(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar169"]),
                "eVar170": _dig_any(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar170"]),
                "eVar171": _dig_any(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar171"]),
                "eVar27": _dig_any(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar27"]),
            },
            "props": {
                "prop69": _dig_any(payload, ["_experience", "analytics", "customDimensions", "props", "prop69"]),
                "prop70": _dig_any(payload, ["_experience", "analytics", "customDimensions", "props", "prop70"]),
                "prop71": _dig_any(payload, ["_experience", "analytics", "customDimensions", "props", "prop71"]),
            },
        },
        "deep_found": {
            "scroll_percent": pct,
            "found_at": found_at,
        },
    }

    return {"scroll_percent": pct, "scroll_bucket": bucket, "scroll_found_at": found_at, "expanded": expanded}

def _merge_qs_from_url_and_post_data(u: str, post_data: str = None) -> dict:
    """Merge GA4 query params with form-encoded POST payload when available."""
    parsed = urlparse(u)
    merged = parse_qs(parsed.query or "")
    if isinstance(post_data, str) and post_data.strip():
        body_qs = parse_qs(post_data.strip())
        for k, vals in body_qs.items():
            merged.setdefault(k, []).extend(vals if isinstance(vals, list) else [vals])
    return merged


# Ordered keys for batched GTM/GA4 scroll depth (repeat params share one POST body).
_GA4_SCROLL_DEPTH_PERCENT_KEYS = (
    "ep.event_label",
    "ep.label",
    "epn.percent_scrolled",
    "ep.percent_scrolled",
    "epn.scroll_percent",
    "ep.scroll_percent",
    "ep.scroll_depth",
    "ep.scrollDepth",
    "ep.percent",
    "ep.scroll_percentage",
    "ep.scrollPercentage",
)
_GA4_SCROLL_DEPTH_PERCENT_KEY_SET = frozenset(_GA4_SCROLL_DEPTH_PERCENT_KEYS)


def _append_unique_percent(ordered: list, seen: set, cand) -> None:
    """Append parsed 0-100 percent if new; cand is string digits from _extract_percent."""
    if cand is None:
        return
    try:
        n = int(str(cand).strip())
    except (TypeError, ValueError):
        return
    if n < 0 or n > 100:
        return
    if n in seen:
        return
    seen.add(n)
    ordered.append(n)


def _collect_ga4_scroll_depth_percents_from_qs(qs: dict) -> list:
    """Distinct scroll-depth percents from one collect URL/body (batched events may repeat ep.*)."""
    ordered = []
    seen = set()
    try:
        for en in _all_qs_values(qs, "en"):
            p = _percent_int_from_ga4_en_event_name(en)
            if p is not None:
                _append_unique_percent(ordered, seen, str(p))
        for key in _GA4_SCROLL_DEPTH_PERCENT_KEYS:
            for v in _all_qs_values(qs, key):
                _append_unique_percent(ordered, seen, _extract_percent(v))
        for k, vals in (qs or {}).items():
            sk = str(k)
            if sk in _GA4_SCROLL_DEPTH_PERCENT_KEY_SET:
                continue
            if not (sk.startswith("ep.") or sk.startswith("epn.")):
                continue
            for v in vals if isinstance(vals, list) else [vals]:
                _append_unique_percent(ordered, seen, _extract_percent(v))
    except Exception as ex:
        logger.info("collect_ga4_scroll_depth_percents_from_qs failed: %s", ex)
    return ordered


def _ga4_qs_contains_scroll_event(qs: dict) -> bool:
    """True when merged query dict includes at least one GA4 scroll-depth style event."""
    try:
        for en in _all_qs_values(qs, "en"):
            if _ga4_en_name_implies_scroll_depth(en):
                return True
        for epn in _all_qs_values(qs, "ep.event_name"):
            if _ga4_en_name_implies_scroll_depth(epn):
                return True
        # ep.event_* (Launch/GTM templates) and ep.category / ep.action (common in GA4 debug)
        cat_vals = list(_all_qs_values(qs, "ep.event_category")) + list(_all_qs_values(qs, "ep.category"))
        act_vals = list(_all_qs_values(qs, "ep.event_action")) + list(_all_qs_values(qs, "ep.action"))
        for cat in cat_vals:
            cl = str(cat or "").lower()
            if "scroll" not in cl:
                continue
            for act in act_vals:
                if "scroll" in str(act or "").lower():
                    return True
    except Exception as ex:
        logger.info("ga4_qs_contains_scroll_event failed: %s", ex)
    return False


def _parse_ga4_event_from_request(u: str, post_data: str = None) -> dict:
    """Best-effort parse of GA4 event details from URL query and POST data."""
    try:
        qs = _merge_qs_from_url_and_post_data(u, post_data)

        # GA4 generally uses `en=<event_name>` for v=2 beacons
        event_name = _first(qs, "en") or _first(qs, "t")
        tracking_id = _first(qs, "tid")
        category = (
            _first(qs, "ep.category")
            or _first(qs, "ep.event_category")
            or _first(qs, "category")
        )
        action = (
            _first(qs, "ep.action")
            or _first(qs, "ep.event_action")
            or _first(qs, "action")
        )
        label = _first(qs, "ep.label") or _first(qs, "ep.event_label")

        # Common ways scroll depth may be encoded by implementations/templates
        raw_percent = (
            _first(qs, "epn.percent_scrolled")
            or _first(qs, "ep.percent_scrolled")
            or _first(qs, "epn.scroll_percent")
            or _first(qs, "ep.scroll_percent")
            or _first(qs, "ep.scroll_depth")
            or _first(qs, "ep.scrollDepth")
            or _first(qs, "ep.percent")
            or _first(qs, "ep.scroll_percentage")
            or _first(qs, "ep.scrollPercentage")
            or label
        )
        percent = _extract_percent(raw_percent) if raw_percent else None

        # Fallback: scan ep.* values for a percent-like token when scroll is implied.
        if percent is None:
            implied_scroll = False
            en_low = str(event_name or "").strip().lower()
            if en_low and ("scroll" in en_low):
                implied_scroll = True
            if (not implied_scroll) and (("scroll" in str(category or "").lower()) or ("scroll" in str(action or "").lower())):
                implied_scroll = True
            if implied_scroll:
                for k, vals in (qs or {}).items():
                    if not str(k).startswith("ep."):
                        continue
                    for v in (vals if isinstance(vals, list) else [vals]):
                        cand = _extract_percent(v)
                        if cand is not None:
                            percent = cand
                            break
                    if percent is not None:
                        break

        percents = []
        if _ga4_qs_contains_scroll_event(qs):
            percents = _collect_ga4_scroll_depth_percents_from_qs(qs)
            if percent is not None:
                try:
                    p_int = int(str(percent).strip())
                    if p_int not in percents:
                        percents.append(p_int)
                except (TypeError, ValueError):
                    pass
            elif percents:
                percent = str(percents[0])
            percents = sorted(percents)

        return {
            "event_name": event_name,
            "tracking_id": tracking_id,
            "category": category,
            "action": action,
            "label": label,
            "percent": percent,
            "percents": percents,
        }
    except Exception as ex:
        logger.info("parse_ga4_event_from_request failed: %s", ex)
        return {
            "event_name": None,
            "tracking_id": None,
            "category": None,
            "action": None,
            "label": None,
            "percent": None,
            "percents": [],
        }


def _ga4_request_contains_scroll_event(u: str, post_data: str = None) -> bool:
    """
    True if this GA4 collect/g/collect request includes at least one scroll-depth event.

    GA4 often batches multiple events in one POST; only inspecting the first `en` misses
    later `en=scroll` entries. We scan every `en` value and apply a small raw-body fallback.
    """
    try:
        qs = _merge_qs_from_url_and_post_data(u, post_data)
        if _ga4_qs_contains_scroll_event(qs):
            return True
    except Exception as ex:
        logger.info("ga4_request_contains_scroll_event merge failed: %s", ex)
    try:
        raw = f"{u or ''}&{post_data or ''}".lower()
        if re.search(r"(?:^|[&?])en=scroll(?:%20|\\+| )depth(?:&|$)", raw):
            return True
        if re.search(r"(?:^|[&?])en=page_scroll(?:&|$)", raw):
            return True
        if re.search(r"(?:^|[&?])en=scroll_\d{1,3}(?:&|$)", raw):
            return True
        if re.search(r"(?:^|[&?])en=scroll(?:&|$)", raw):
            return True
    except Exception as ex:
        logger.info("ga4_request_contains_scroll_event raw fallback failed: %s", ex)
    return False


def _is_ga4_scroll_event(event: dict) -> bool:
    """Return True when GA4 payload semantics indicate a scroll event."""
    name = str(event.get("event_name") or "").strip().lower()
    category = str(event.get("category") or "").strip().lower()
    action = str(event.get("action") or "").strip().lower()
    if _ga4_en_name_implies_scroll_depth(name):
        return True
    return "scroll" in category and "scroll" in action


def _is_ga4_scroll_hit(u: str, post_data: str = None, parsed: dict = None) -> bool:
    """Scroll if batched request contains scroll, or parsed first-event heuristics match."""
    if _ga4_request_contains_scroll_event(u, post_data):
        return True
    if parsed and _is_ga4_scroll_event(parsed):
        return True
    return False


def ga4_normalized_hit_to_merged_qs(hit: Optional[Dict[str, Any]]) -> dict:
    """Combine engine-normalized GA4 hit dict into a parse_qs-shaped map for scroll heuristics."""
    merged: dict = {}
    if not hit or not isinstance(hit, dict):
        return merged
    en = hit.get("eventName")
    if en is not None and str(en).strip():
        merged.setdefault("en", []).append(str(en).strip())
    params = hit.get("parameters") or {}
    if not isinstance(params, dict):
        return merged
    for k, v in params.items():
        key = str(k)
        if not key:
            continue
        if isinstance(v, (list, tuple)):
            for x in v:
                merged.setdefault(key, []).append(str(x))
        else:
            merged.setdefault(key, []).append(str(v))
    return merged


def session_scroll_evidence_from_ga4_hits(
    hits: Optional[List[Dict[str, Any]]],
    *,
    normalized_target: str,
    normalize_url: Callable[[str], str],
) -> Dict[str, Any]:
    """
    Summarize GA4 scroll-style hits already captured for this audit URL (GTM session).

    Used to upgrade scroll-depth FAIL -> WARN when dedicated scroll automation missed beacons
    but scroll events fired during load / forms / CTA phases for the same page.
    """
    out: Dict[str, Any] = {
        "scroll_hit_count": 0,
        "sample_event_names": [],
        "ga4_session_scroll_percents": [],
    }
    out.update(_compute_ga4_scroll_milestones([]))
    nt = (normalized_target or "").strip()
    if not hits or not nt:
        return out

    all_percents: List[int] = []
    samples: List[str] = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        page = str(hit.get("pageUrl") or "").strip()
        if not page:
            continue
        if normalize_url(page) != nt:
            continue
        merged = ga4_normalized_hit_to_merged_qs(hit)
        if not _ga4_qs_contains_scroll_event(merged):
            continue
        out["scroll_hit_count"] = int(out["scroll_hit_count"]) + 1
        plist = _collect_ga4_scroll_depth_percents_from_qs(merged)
        for p in plist or []:
            try:
                all_percents.append(int(p))
            except (TypeError, ValueError):
                continue
        name = str(hit.get("eventName") or "").strip()
        if name and len(samples) < 5 and name not in samples:
            samples.append(name)

    out["sample_event_names"] = samples
    uniq = sorted(set(all_percents))
    out["ga4_session_scroll_percents"] = [str(x) for x in uniq]
    out.update(_compute_ga4_scroll_milestones(uniq))
    return out


class ScrollDepthAnalyzer:
    def __init__(self, url):
        self.url = url
        self.page_load_events = []
        self.scroll_events = []
        self.page_loaded = False
        
    async def capture_network(self, route, request):
        """Capture network requests for Adobe Analytics, WebSDK, and GA4"""
        url = request.url
        
        # Adobe Analytics detection
        if any(x in url for x in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net']):
            event_data = {
                'type': ADOBE_ANALYTICS_TYPE,
                'url': url,
                'during_scroll': not self.page_loaded
            }
            
            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)
        
        # WebSDK detection
        elif any(x in url for x in ['interact', 'collect', 'edge']) and \
             any(x in url for x in ['adobe.com', 'adobedc.net', 'adobedtm.com', 'experiencecloud.adobe.com']):
            event_data = {
                'type': WEBSDK_TYPE,
                'url': url,
                'during_scroll': not self.page_loaded
            }
            
            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)

        # GA4 detection (NEW)
        elif _is_ga4_collect_url(url):
            pd = getattr(request, "post_data", None)
            ga4 = _parse_ga4_event_from_request(url, pd)
            event_data = {
                'type': GA4_TYPE,
                'url': url,
                'event_name': ga4.get('event_name'),
                'tracking_id': ga4.get('tracking_id'),
                'category': ga4.get('category'),
                'action': ga4.get('action'),
                'label': ga4.get('label'),
                'percent': ga4.get('percent'),
                'percents': ga4.get('percents') or [],
                'is_scroll_event': _is_ga4_scroll_hit(url, pd, ga4),
                'during_scroll': not self.page_loaded
            }

            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)
        
        await route.continue_()
    
    async def analyze_scroll(self):
        """Main analysis function"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            page = await context.new_page()
            
            # Setup network interception
            await page.route('**/*', self.capture_network)
            
            print(f"Loading URL: {self.url}")
            await page.goto(self.url, wait_until='networkidle')
            await asyncio.sleep(3)
            
            # Mark page as loaded
            self.page_loaded = True
            
            print("Scrolling page...")
            await _perform_scroll_sequence(page)
            
            await browser.close()
            
            # Analyze results
            self._analyze_results()
    
    def _analyze_results(self):
        """Analyze captured events and determine PASS/FAIL"""
        print("\n" + "="*50)
        
        page_load_captured = len(self.page_load_events) > 0
        scroll_events_captured = len(self.scroll_events) > 0
        
        # Determine result
        if page_load_captured:
            # Page load was captured, check if scroll events exist
            result = "PASS" if scroll_events_captured else "FAIL"
        else:
            # No page load captured, any events during scroll count
            result = "PASS" if scroll_events_captured else "FAIL"
        
        # Output
        print(f"Scroll tracking: {result}")
        print("="*50)
        
        if result == "PASS":
            print(f"✓ Events captured during scroll: {len(self.scroll_events)}")
            adobe_analytics = sum(1 for e in self.scroll_events if e['type'] == ADOBE_ANALYTICS_TYPE)
            websdk = sum(1 for e in self.scroll_events if e['type'] == WEBSDK_TYPE)
            if adobe_analytics > 0:
                print(f"  - Adobe Analytics: {adobe_analytics} event(s)")
            if websdk > 0:
                print(f"  - Adobe WebSDK: {websdk} event(s)")
        else:
            print("✗ No Adobe Scroll events captured during scroll")

async def main():
    url = input("Enter URL to analyze: ").strip()
    
    if not url.startswith('http'):
        url = HTTPS_PROTOCOL + url
    
    analyzer = ScrollDepthAnalyzer(url)
    await analyzer.analyze_scroll()

if __name__ == "__main__":
    asyncio.run(main())

# Helper functions to reduce cognitive complexity
def _normalize_url(url: str) -> str:
    """Normalize URL by adding protocol if missing"""
    if not url.startswith((HTTP_PROTOCOL, HTTPS_PROTOCOL)):
        return HTTPS_PROTOCOL + url
    return url

def _strip_protocol(url: str) -> str:
    """Remove protocol from URL for comparison"""
    return url.replace(HTTPS_PROTOCOL, '').replace(HTTP_PROTOCOL, '').rstrip('/')

async def _ensure_navigation(page, url: str, *, force_reload: bool = False) -> None:
    """Ensure page is navigated to the target URL.

    ``force_reload=True`` always re-navigates even when already on the same URL. Required for
    AEP (and similar one-shot scroll tags): CTA/form probes scroll the tab first and fire
    milestone beacons; without a fresh load the dedicated scroll stage sees WebSDK=0.
    """
    try:
        current_url = page.url
    except Exception:
        current_url = ''
    
    normalized_current = _strip_protocol(current_url)
    normalized_target = _strip_protocol(url)
    
    needs_nav = force_reload or (
        normalized_current != normalized_target
        and not normalized_current.startswith(normalized_target)
    )
    if needs_nav:
        # Some sites never reach "networkidle" quickly due to long-polling/background requests.
        # Navigate on domcontentloaded, then best-effort wait for networkidle.
        await page.goto(url, wait_until="domcontentloaded", timeout=120000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
    else:
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass

_SCROLL_MILESTONE_RATIOS = (0.25, 0.50, 0.75, 0.90, 1.0)


async def disable_css_smooth_scroll(page) -> None:
    """Neutralize ``scroll-behavior: smooth`` before programmatic scrolling.

    Sites with ``html { scroll-behavior: smooth }`` animate every scriptable
    scrollTo over several hundred ms; back-to-back milestone jumps cancel each
    other's animation, so the page never actually travels past ~25% depth and
    on-site scroll listeners (dataLayer scroll pushes) never fire. Real users
    are unaffected — only the probe's rapid programmatic scrolling breaks.
    """
    try:
        await page.evaluate(
            """() => {
            try { document.documentElement.style.scrollBehavior = 'auto'; } catch (e) {}
            try { if (document.body) document.body.style.scrollBehavior = 'auto'; } catch (e) {}
        }"""
        )
    except Exception as ex:
        logger.info("disable_css_smooth_scroll failed: %s", ex)


async def _scroll_to_ratio_and_settle(page, ratio: float) -> None:
    """Jump instantly to a depth ratio and wait until scrollY really lands there."""
    await page.evaluate(
        """async (ratio) => {
        const doc = document.documentElement;
        const height = Math.max(
            document.body ? document.body.scrollHeight : 0,
            doc ? doc.scrollHeight : 0
        );
        const maxTop = Math.max(0, height - (window.innerHeight || 0));
        const target = Math.min(maxTop, Math.round(height * ratio));
        window.scrollTo({ top: target, left: 0, behavior: 'instant' });
        // Re-assert until scrollY settles: a still-running smooth animation (or a
        // site script) can move the viewport away before depth listeners run.
        const deadline = Date.now() + 1500;
        while (Date.now() < deadline && Math.abs((window.scrollY || 0) - target) > 2) {
            window.scrollTo({ top: target, left: 0, behavior: 'instant' });
            await new Promise((r) => setTimeout(r, 100));
        }
    }""",
        ratio,
    )


async def _perform_scroll_sequence(page) -> None:
    """Step through depth milestones so scroll-depth listeners genuinely fire."""
    await disable_css_smooth_scroll(page)
    for ratio in _SCROLL_MILESTONE_RATIOS:
        await _scroll_to_ratio_and_settle(page, ratio)
        await asyncio.sleep(2)


def _ga4_scroll_events_include_depth_at_least(scroll_events: list, minimum: int) -> bool:
    """True if any GA4 scroll hit reports depth >= minimum (used to spot 100% milestones)."""
    for e in scroll_events or []:
        if e.get("type") != GA4_TYPE or not e.get("is_scroll_event"):
            continue
        plist = e.get("percents")
        if isinstance(plist, list):
            for p in plist:
                try:
                    if int(p) >= minimum:
                        return True
                except (TypeError, ValueError):
                    continue
        p1 = e.get("percent")
        if p1 is not None:
            try:
                if int(str(p1).strip()) >= minimum:
                    return True
            except (TypeError, ValueError):
                continue
    return False


async def _scroll_page_to_bottom_instant(page) -> None:
    """Scroll to max height (auto) so late scroll listeners can fire."""
    await page.evaluate(
        """() => {
        const h = Math.max(
            document.body ? document.body.scrollHeight : 0,
            document.documentElement ? document.documentElement.scrollHeight : 0
        );
        window.scrollTo({ top: h, left: 0, behavior: 'auto' });
    }"""
    )


async def _post_scroll_observe_late_ga4_collects(
    page,
    scroll_events: list,
    *,
    max_wait_s: float,
    log=None,
) -> None:
    """Poll after scripted scroll so delayed /g/collect scroll beacons (e.g. scroll_100) can be seen."""
    if max_wait_s <= 0:
        return
    deadline = time.monotonic() + max_wait_s
    poll = min(_POST_SCROLL_POLL_S, max_wait_s)
    if log:
        log.info(
            f"[ScrollDepth] post_scroll_observe max_wait_s={max_wait_s} poll_s={poll}"
        )
    try:
        if _ga4_scroll_events_include_depth_at_least(scroll_events, 100):
            if log:
                log.info("[ScrollDepth] GA4 depth >=100 already present; skipping observe window")
            return
        try:
            await _scroll_page_to_bottom_instant(page)
        except Exception as ex:
            if log:
                log.info(f"[ScrollDepth] initial post_scroll bottom nudge failed: {ex}")
        while time.monotonic() < deadline:
            if _ga4_scroll_events_include_depth_at_least(scroll_events, 100):
                if log:
                    log.info("[ScrollDepth] GA4 depth >=100 captured during post_scroll_observe")
                return
            await asyncio.sleep(poll)
            try:
                await _scroll_page_to_bottom_instant(page)
            except Exception as ex:
                if log:
                    log.info(f"[ScrollDepth] post_scroll bottom nudge failed: {ex}")
        if log:
            log.info(
                f"[ScrollDepth] post_scroll_observe finished without GA4 depth 100 (max_wait_s={max_wait_s})"
            )
    except Exception as ex:
        logger.info("post_scroll_observe_late_ga4_collects failed: %s", ex)


def _build_analysis_result(page_load_events: list, scroll_events: list, audit_mode: str = "adobe") -> dict:
    """Build analysis result dictionary.

    audit_mode:
      - "gtm": GA4 milestones 25/50/75/100 -> PASS all met, WARN partial, FAIL none
      - "adobe": evaluate scroll depth using Adobe Analytics (/b/ss/) beacons during scroll
      - "adobe_launch": /b/ss/ during scroll with pev2 indicating scroll (Launch/AppMeasurement)
      - "aep_websdk" / "aep": PASS when Web SDK Edge (/interact|/ee) or classic AA fires during scroll
    """
    audit_mode = (audit_mode or "adobe").strip().lower()

    # Adobe Analytics scroll signal: classic collection calls (/b/ss/)
    adobe_scroll = sum(
        1
        for e in scroll_events
        if e.get("type") == ADOBE_ANALYTICS_TYPE and "/b/ss/" in (e.get("url") or "")
    )
    adobe_scroll_pev2 = sum(
        1
        for e in scroll_events
        if e.get("type") == ADOBE_ANALYTICS_TYPE
        and "/b/ss/" in (e.get("url") or "")
        and e.get("is_aa_scroll_beacon")
    )
    websdk_edge_calls = sum(1 for e in scroll_events if e.get("type") == WEBSDK_TYPE)
    # AEP Accurate requires scroll-shaped Edge XDM, not any /ee that happened during scrolling.
    websdk_scroll = sum(
        1
        for e in scroll_events
        if e.get("type") == WEBSDK_TYPE and e.get("is_scroll_event")
    )
    ga4_scroll = sum(1 for e in scroll_events if e.get('type') == GA4_TYPE and e.get('is_scroll_event'))

    ga4_percents = []
    for e in scroll_events:
        if e.get('type') != GA4_TYPE or not e.get('is_scroll_event'):
            continue
        plist = e.get("percents")
        if isinstance(plist, list) and plist:
            for p in plist:
                ga4_percents.append(str(p))
        elif e.get("percent"):
            ga4_percents.append(str(e.get("percent")))

    websdk_percents = []
    websdk_buckets = []
    websdk_scroll_event_samples = []
    for e in scroll_events:
        if e.get("type") != WEBSDK_TYPE or not e.get("is_scroll_event"):
            continue
        if e.get('scroll_percent') is not None:
            websdk_percents.append(int(e.get('scroll_percent')))
        if e.get('scroll_bucket') is not None:
            websdk_buckets.append(int(e.get('scroll_bucket')))

        expanded = e.get("expanded") or {}
        xdm = expanded.get("xdm") if isinstance(expanded, dict) else {}
        wi_name = ""
        if isinstance(xdm, dict):
            wi_name = str(xdm.get("webInteractionName") or "")
        is_scroll_by_name = "scroll" in wi_name.lower()

        if (
            e.get("expanded")
            and (is_scroll_by_name or e.get("scroll_percent") is not None or e.get("scroll_bucket") is not None)
            and len(websdk_scroll_event_samples) < 10
        ):
            websdk_scroll_event_samples.append(
                {
                    "url": e.get("url"),
                    "scroll_percent": e.get("scroll_percent"),
                    "scroll_bucket": e.get("scroll_bucket"),
                    "scroll_found_at": e.get("scroll_found_at"),
                    "expanded": e.get("expanded"),
                }
            )

    websdk_pct_sorted = sorted(set(websdk_percents))
    websdk_bkt_sorted = sorted(set(websdk_buckets))
    milestone_meta = _compute_websdk_scroll_milestones(websdk_pct_sorted, websdk_bkt_sorted)
    adobe_aa_milestone_meta = _compute_adobe_aa_pev2_milestones(scroll_events)

    # GA4 milestone computation (GTM audit mode expects 25/50/75/100)
    ga4_pct_ints = []
    for p in ga4_percents:
        try:
            ga4_pct_ints.append(int(str(p).strip()))
        except Exception:
            continue
    ga4_milestone_meta = _compute_ga4_scroll_milestones(sorted(set(ga4_pct_ints)))

    if audit_mode == "gtm":
        # GTM: PASS=all four milestones; WARN=some or scroll seen without usable depth; FAIL=no scroll signals.
        ga4_met = int(ga4_milestone_meta.get("ga4_scroll_milestones_met_count") or 0)
        all_ga4_ms = bool(ga4_milestone_meta.get("ga4_scroll_milestones_all_met"))
        if all_ga4_ms:
            result = "PASS"
        elif ga4_met > 0:
            result = "WARN"
        elif ga4_scroll > 0:
            result = "WARN"
        else:
            result = "FAIL"
        logger.info(
            "scroll_depth gtm_mode result=%s ga4_scroll_hits=%s milestones_met=%s all_met=%s",
            result,
            ga4_scroll,
            ga4_met,
            all_ga4_ms,
        )
    elif audit_mode in ("aep_websdk", "aep"):
        # AEP: Accurate only when an /ee or /interact call carries scroll XDM during scroll.
        result = "PASS" if websdk_scroll > 0 else "FAIL"
    elif audit_mode == "adobe_launch":
        # Adobe Launch: require /b/ss/ pev2 scroll hits AND 25/50/75/100 depth coverage.
        # GA4 is never a Launch signal — absence of Adobe tracking is Not Present (INFO),
        # not a GA4-informed failure.
        aa_met = int(adobe_aa_milestone_meta.get("adobe_aa_scroll_milestones_met_count") or 0)
        all_aa_ms = bool(adobe_aa_milestone_meta.get("adobe_aa_scroll_milestones_all_met"))
        if adobe_scroll_pev2 > 0 and all_aa_ms:
            result = "PASS"
        elif adobe_scroll_pev2 > 0 or aa_met > 0:
            result = "WARN"
        elif adobe_scroll > 0:
            # /b/ss/ fired without scroll pev2 — mistracked Launch beacon, not absent.
            result = "FAIL"
        else:
            result = "INFO"
        if adobe_scroll > 0 and adobe_scroll_pev2 == 0:
            logger.info(
                "scroll_depth adobe_launch: %s /b/ss/ during scroll without pev2 scroll",
                adobe_scroll,
            )
        elif adobe_scroll_pev2 > 0 and not all_aa_ms:
            logger.info(
                "scroll_depth adobe_launch: pev2 scroll hits=%s milestones_met=%s all_met=%s",
                adobe_scroll_pev2,
                aa_met,
                all_aa_ms,
            )
    else:
        # Adobe mode: PASS only when Adobe Analytics beacon fires during scroll
        result = "PASS" if adobe_scroll > 0 else "FAIL"

    return {
        'result': result,
        'audit_mode': audit_mode,
        'page_load_events': page_load_events,
        'scroll_events': scroll_events,
        'scroll_events_count': len(scroll_events),
        'adobe_analytics_scroll_count': adobe_scroll,
        'adobe_analytics_scroll_pev2_count': adobe_scroll_pev2,
        'websdk_edge_call_count': websdk_edge_calls,
        'websdk_scroll_count': websdk_scroll,
        'websdk_scroll_percents': websdk_pct_sorted,
        'websdk_scroll_buckets': websdk_bkt_sorted,
        'websdk_scroll_event_samples': websdk_scroll_event_samples,
        **milestone_meta,
        **adobe_aa_milestone_meta,
        'ga4_scroll_count': ga4_scroll,
        'ga4_scroll_percents': sorted(set(ga4_percents)),
        **ga4_milestone_meta,
    }

# New reusable function for integration with existing Playwright Page
async def run_scroll_depth_analysis(
    page,
    url,
    logger=None,
    audit_mode: str = "adobe",
    post_scroll_observe_max_seconds: float | None = None,
):
    """Run scroll depth analysis on an existing Playwright Page.

    Returns a dict shaped similarly to the standalone output logic so it can
    be evaluated as PASS when scroll events are captured after initial load.
    Use audit_mode="aep_websdk" for AEP Edge-only sites (no /b/ss/ during scroll).
    """
    page_load_events = []
    scroll_events = []
    page_loaded = False

    def _is_adobe_analytics(u: str) -> bool:
        # Strict Adobe Analytics beacon detection:
        # only treat classic collection calls as Adobe Analytics for scroll PASS.
        return "/b/ss/" in (u or "")

    def _is_websdk(u: str) -> bool:
        return _is_websdk_scroll_url(u)

    def _is_ga4(u: str) -> bool:
        return _is_ga4_collect_url(u)

    # Adobe Launch / classic Adobe audits must not capture or validate GA4.
    capture_ga4 = (audit_mode or "").strip().lower() in {"gtm", "ga4"}

    async def _on_request(request):
        nonlocal page_loaded
        req_url = request.url
        if _is_adobe_analytics(req_url):
            pd = getattr(request, "post_data", None)
            pev2 = _aa_beacon_pev2(req_url, pd)
            event = {
                'type': ADOBE_ANALYTICS_TYPE,
                'url': req_url,
                'post_data': pd or "",
                'aa_pev2': pev2,
                'is_aa_scroll_beacon': _aa_pev2_indicates_scroll(pev2),
            }
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)
        elif _is_websdk(req_url):
            pd = getattr(request, "post_data", None)
            scroll_meta = _extract_websdk_scroll_percent_from_request(req_url, pd)
            expanded = scroll_meta.get("expanded")
            is_scroll = _websdk_payload_is_scroll_tracking(pd or "", expanded)
            event = {
                'type': WEBSDK_TYPE,
                'url': req_url,
                'post_data': pd or "",
                'scroll_percent': scroll_meta.get("scroll_percent"),
                'scroll_bucket': scroll_meta.get("scroll_bucket"),
                'scroll_found_at': scroll_meta.get("scroll_found_at"),
                'expanded': expanded,
                'is_scroll_event': is_scroll,
            }
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)
        elif capture_ga4 and _is_ga4(req_url):
            pd = getattr(request, "post_data", None)
            ga4 = _parse_ga4_event_from_request(req_url, pd)
            event = {
                'type': GA4_TYPE,
                'url': req_url,
                'post_data': pd or "",
                'event_name': ga4.get('event_name'),
                'tracking_id': ga4.get('tracking_id'),
                'category': ga4.get('category'),
                'action': ga4.get('action'),
                'label': ga4.get('label'),
                'percent': ga4.get('percent'),
                'percents': ga4.get('percents') or [],
                'is_scroll_event': _is_ga4_scroll_hit(req_url, pd, ga4),
            }
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)

    # Attach request listener
    page.on("request", _on_request)
    try:
        # Ensure proper URL
        url = _normalize_url(url)

        if logger:
            logger.info(f"[ScrollDepth] Navigating to: {url}")

        # AEP: always reload so one-shot scroll milestones can fire after CTA/form scrolled the tab.
        force_reload = (audit_mode or "").strip().lower() == "aep_websdk"
        if force_reload and logger:
            logger.info("[ScrollDepth] Forcing fresh navigation before AEP scroll capture")
        await _ensure_navigation(page, url, force_reload=force_reload)

        # attempt cookie consent before scroll so analytics can fire
        try:
            if logger:
                logger.info("[ScrollDepth] Attempting cookie consent")
            await handle_cookie_consent(page)
        except Exception:
            pass

        # small buffer before starting scroll
        await asyncio.sleep(3)
        page_loaded = True

        # Perform scroll sequence
        await _perform_scroll_sequence(page)

        observe_s = post_scroll_observe_max_seconds
        if observe_s is None:
            observe_s = (
                DEFAULT_GTM_POST_SCROLL_OBSERVE_S
                if (audit_mode or "").strip().lower() == "gtm"
                else 0.0
            )
        await _post_scroll_observe_late_ga4_collects(
            page, scroll_events, max_wait_s=float(observe_s), log=logger
        )

        # Build and return result
        result_dict = _build_analysis_result(page_load_events, scroll_events, audit_mode=audit_mode)

        if logger:
            try:
                from core.interaction.crawl_logging import log_scroll_depth_crawl
                from core.interaction.detection_logger import log_interaction_attempt

                log_scroll_depth_crawl(
                    logger,
                    url=url,
                    scroll_result=result_dict,
                )
                status = str(result_dict.get("result") or "").upper()
                mode = str(result_dict.get("audit_mode") or audit_mode or "").strip().lower()
                if mode in {"adobe_launch", "adobe", "launch"}:
                    tracking_summary = (
                        f"AA={result_dict.get('adobe_analytics_scroll_count', 0)}, "
                        f"pev2={result_dict.get('adobe_analytics_scroll_pev2_count', 0)}, "
                        f"milestones={result_dict.get('adobe_aa_scroll_milestones_summary', 'n/a')}, "
                        f"events={result_dict.get('scroll_events_count', 0)}, "
                        f"verdict={status or 'N/A'}"
                    )
                else:
                    tracking_summary = (
                        f"AA={result_dict.get('adobe_analytics_scroll_count', 0)}, "
                        f"pev2={result_dict.get('adobe_analytics_scroll_pev2_count', 0)}, "
                        f"milestones={result_dict.get('adobe_aa_scroll_milestones_summary', 'n/a')}, "
                        f"WebSDK={result_dict.get('websdk_scroll_count', 0)}, "
                        f"GA4={result_dict.get('ga4_scroll_count', 0)}, "
                        f"events={result_dict.get('scroll_events_count', 0)}, "
                        f"verdict={status or 'N/A'}"
                    )
                log_interaction_attempt(
                    logger,
                    url=url,
                    stage="scroll_depth",
                    action="scroll",
                    label="Scroll depth",
                    outcome=(
                        "ok"
                        if status == "PASS"
                        else "warn"
                        if status == "WARN"
                        else "info"
                        if status == "INFO"
                        else "failed"
                    ),
                    tracking=tracking_summary,
                    interaction_type="scroll",
                )
            except Exception:
                pass
            logger.info(
                f"[ScrollDepth] Result={result_dict['result']}, scroll_events={result_dict['scroll_events_count']}, "
                f"AA={result_dict['adobe_analytics_scroll_count']}, "
                f"AA_pev2_scroll={result_dict.get('adobe_analytics_scroll_pev2_count', 0)}, "
                f"WebSDK={result_dict['websdk_scroll_count']}"
            )

        return result_dict
    finally:
        # Detach listener to avoid leaks for future analyses
        try:
            page.off("request", _on_request)
        except Exception:
            pass