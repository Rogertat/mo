"""Parse AEP Web SDK /interact and /ee payloads into normalized observed pushes."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

# Adobe Experience Platform Edge Network data-collection endpoints have the path shape
#   /ee[/<region-or-config-segment>...]/v<N>/(interact|collect)
# e.g. /ee/v1/interact, /ee/ind1/v1/interact, /ee/t41/v1/collect, /ee/va6/v1/interact, /ee/v201/interact
# — including on FIRST-PARTY CNAME domains (smetrics.<brand>.com, analytics.<brand>.com), so we match on
# path STRUCTURE, not host (a host allow-list would miss first-party edges and re-create false negatives).
# This deliberately EXCLUDES traffic a naive substring match on ('/interact', '/ee/', '/ee') wrongly
# tagged as AEP:
#   * Google Ads  /pagead/interaction/         (matched the '/interact' substring)
#   * CloudFront  /ee17e6c0  (a JS chunk)       (matched the '/ee' substring)
#   * Glassbox    /reporting/ee71ecc9-.../cls   (matched '/ee' inside a UUID segment)
#   * Adobe housekeeping  /ee/v1/identity/*  and  /ee/v1/privacy/*  (not interaction data-collection)
_AEP_EDGE_PATH_RE = re.compile(r"/ee/(?:[^/]+/)*v\d+/(?:interact|collect)(?:/|$)")


def is_aep_tracking_url(url: str) -> bool:
    """True only for Adobe Edge interact/collect data-collection calls (host-agnostic path match)."""
    try:
        path = (urlparse(str(url or "")).path or "").lower()
    except Exception:
        return False
    return bool(_AEP_EDGE_PATH_RE.search(path))


def _normalize_event_type(value: Any) -> str:
    return str(value or "").strip().lower()


def _is_page_view_event_type(event_type: str) -> bool:
    """True for Adobe/custom page-view XDM eventType spellings (not link-click)."""
    et = re.sub(r"[^a-z0-9]", "", str(event_type or "").lower())
    return et in {
        "webwebpagedetailspageview",
        "webwebpagedetailspageviews",
        "pageview",
        "pageviews",
    }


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


def has_web_interaction_link_click(pushes: List[Dict[str, Any]]) -> bool:
    """True when a push positively represents a LINK CLICK.

    Match on the eventType, or — for sites that fire linkClicks payloads under a custom/absent
    eventType — on a webInteraction object that actually carries the ``linkClicks`` metric.
    A push whose eventType DECLARES a different web.webinteraction subtype (scroll / hover /
    formStart / ...) never counts: a scroll-depth beacon firing while a CTA scrolls into view
    used to satisfy the old any-webInteraction check and false-PASS the click contract
    (seen live on vasopotweb: 'W' click -> only web.webinteraction.scroll -> PASS).
    """
    for push in pushes or []:
        event = _normalize_event_type(push.get("event"))
        if _is_page_view_event_type(event):
            continue  # page-view XDM never counts as a button/link click
        if event == "web.webinteraction.linkclicks":
            return True
        if event.startswith("web.webinteraction.") and event != "web.webinteraction.linkclicks":
            continue  # positively a different interaction subtype
        web = push.get("web")
        if isinstance(web, dict):
            web_interaction = web.get("webInteraction")
            if isinstance(web_interaction, dict) and isinstance(
                web_interaction.get("linkClicks"), dict
            ):
                return True
    return False


def push_is_xdm_interaction(push: Dict[str, Any]) -> bool:
    """True when a push represents ANY interaction XDM event.

    Page-view spellings and ``decisioning.proposition*`` (auto-fired by Target/personalization
    without any user action) never count. Unlike :func:`has_web_interaction_link_click` this
    accepts every interaction subtype — scroll, formStart, custom eventTypes — so contracts
    that expect a non-click event can see their own payloads as activity (ground truth
    2026-07-12: a formStart/scroll contract could never PASS through the link-click-only gate).
    """
    event = _normalize_event_type(push.get("event"))
    if _is_page_view_event_type(event):
        return False
    if event.startswith("decisioning.proposition"):
        return False
    if event:
        return True
    web = push.get("web")
    if isinstance(web, dict) and isinstance(web.get("webInteraction"), dict):
        return True
    return isinstance(push.get("siteSearch"), dict)


def aep_events_from_beacon(url: str, post_data: str = "") -> List[Dict[str, Any]]:
    if not is_aep_tracking_url(url):
        return []
    return parse_aep_post_data(post_data or "")


def aep_hits_have_link_click_evidence(hits: List[Dict[str, Any]]) -> bool:
    """True when at least one captured AEP hit carries positive link-click XDM."""
    return any(
        aep_post_data_is_link_click_evidence(str(hit.get("post_data") or ""))
        for hit in (hits or [])
        if isinstance(hit, dict)
    )


def push_looks_like_search(push: Dict[str, Any]) -> bool:
    """True when a parsed XDM push represents internal/site search tracking."""
    if not isinstance(push, dict):
        return False
    event = _normalize_event_type(push.get("event"))
    if "search" in event and event.startswith("web.webinteraction."):
        return True
    if isinstance(push.get("siteSearch"), dict):
        return True
    web = push.get("web")
    if isinstance(web, dict):
        web_interaction = web.get("webInteraction")
        if isinstance(web_interaction, dict):
            name = str(web_interaction.get("name") or "").lower()
            url = str(
                web_interaction.get("URL") or web_interaction.get("url") or ""
            ).lower()
            if "search" in name or "search" in url or "q=" in url or "query=" in url:
                return True
    return False


def aep_post_data_is_search_evidence(post_data: str) -> bool:
    """True when an AEP POST body positively carries search-shaped XDM."""
    if not str(post_data or "").strip():
        return False
    return any(push_looks_like_search(push) for push in parse_aep_post_data(post_data))


def aep_hits_have_search_evidence(hits: List[Dict[str, Any]]) -> bool:
    """True when at least one captured AEP hit carries positive search XDM."""
    return any(
        aep_post_data_is_search_evidence(str(hit.get("post_data") or ""))
        for hit in (hits or [])
        if isinstance(hit, dict)
    )


def aep_post_data_is_link_click_evidence(post_data: str) -> bool:
    """True when an AEP POST body positively carries link-click XDM (not page-view-only).

    Used by the CTA probe so a navigation page-view flushed into the click window — the common
    Luma / alloy pattern when only ``web.webPageDetails.pageView`` fires — never reads as a
    tracked button click."""
    if not str(post_data or "").strip():
        return False
    return has_web_interaction_link_click(parse_aep_post_data(post_data))


def extract_link_click_fields_from_post_data(post_data: str) -> Dict[str, Any]:
    """Read link-click fields from the link-click push inside a batched Edge body.

    Batched interact payloads often lead with a page-view event; the verdict must use the
    link-click event's eventType / linkClicks.value, not the first event in the array."""
    for push in parse_aep_post_data(post_data):
        if not has_web_interaction_link_click([push]):
            continue
        web = push.get("web") if isinstance(push.get("web"), dict) else {}
        wi = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else {}
        lc = wi.get("linkClicks") if isinstance(wi.get("linkClicks"), dict) else {}
        event = str(push.get("event") or "").strip()
        lc_val = lc.get("value") if isinstance(lc.get("value"), (int, float)) else None
        name = wi.get("name") or wi.get("linkName")
        url = wi.get("URL") or wi.get("linkUrl")
        return {
            "event_type": event or None,
            "link_clicks_value": int(lc_val) if lc_val is not None else None,
            "link_name": str(name) if name else None,
            "link_url": str(url) if url else None,
            "link_type": str(wi.get("type") or "").strip().lower() or None,
            "has_web_interaction": bool(wi),
        }
    return {}


def web_interaction_type_from_push(push: Dict[str, Any]) -> str:
    """Return ``web.webInteraction.type`` (other|download|exit) when present."""
    if not isinstance(push, dict):
        return ""
    web = push.get("web") if isinstance(push.get("web"), dict) else {}
    wi = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else {}
    return str(wi.get("type") or "").strip().lower()


def aep_link_clicks_are_exit_only(pushes: List[Dict[str, Any]]) -> bool:
    """True when linkClicks evidence exists and only ``type=exit`` (no other/download).

    Parallel to Adobe AppMeasurement pe=lnk_e-only → Mis-Track (WARN).
    Missing type is treated as intentional/legacy Accurate (not exit-only).
    """
    link_pushes = [push for push in (pushes or []) if has_web_interaction_link_click([push])]
    if not link_pushes:
        return False
    types = [web_interaction_type_from_push(push) for push in link_pushes]
    if any(t in {"other", "download"} for t in types):
        return False
    return any(t == "exit" for t in types)


def observed_event_types_from_post_data(post_data: str) -> List[str]:
    return [
        str(push.get("event") or "").strip()
        for push in parse_aep_post_data(post_data)
        if str(push.get("event") or "").strip()
    ]


def describe_aep_cta_miss_reason(raw_hits: List[Dict[str, Any]]) -> str:
    """Explain why a CTA click window has no qualifying link-click XDM (Dark Data)."""
    if not raw_hits:
        return "No /interact or /ee Edge request in the click window."
    readable = [h for h in raw_hits if str(h.get("post_data") or "").strip()]
    if not readable:
        return (
            "Edge (/interact|/ee) request(s) fired but the payload had no readable XDM "
            "(query-string configId/requestId only) — not button-click tracking."
        )
    types: List[str] = []
    for hit in readable:
        types.extend(observed_event_types_from_post_data(str(hit.get("post_data") or "")))
    uniq = sorted({t for t in types if t})
    if uniq and all(_is_page_view_event_type(t) for t in uniq):
        return (
            f"Only page-view Edge XDM observed ({', '.join(uniq[:3])}); "
            "expected web.webinteraction.linkClicks with linkClicks.value in the payload."
        )
    if uniq:
        return (
            "Edge call(s) observed but no link-click XDM in the payload "
            f"(saw eventType(s): {', '.join(uniq[:5])})."
        )
    return "Edge call(s) observed but payload did not contain a link-click XDM event."


def enrich_aep_cta_hits_link_click_fields(hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Re-parse each hit's POST body for link-click-specific metadata (not first-event bias)."""
    enriched: List[Dict[str, Any]] = []
    for hit in hits or []:
        if not isinstance(hit, dict):
            continue
        row = dict(hit)
        fields = extract_link_click_fields_from_post_data(str(row.get("post_data") or ""))
        if fields.get("event_type"):
            row["event_type"] = fields["event_type"]
        for key in ("link_clicks_value", "link_name", "link_url", "link_type", "has_web_interaction"):
            if fields.get(key) is not None:
                row[key] = fields[key]
        enriched.append(row)
    return enriched


def dedupe_aep_hits_by_payload(hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop sendBeacon-hook copies when the same POST body was already network-captured.

    Two separate /ee|/interact requests with identical bodies are kept — that is duplicate
    mistracked firing. Only the network+sendBeacon double-capture of one request is removed."""
    network_posts = {
        str(hit.get("post_data") or "").strip()
        for hit in (hits or [])
        if isinstance(hit, dict)
        and not hit.get("via_sendbeacon")
        and str(hit.get("post_data") or "").strip()
    }
    out: List[Dict[str, Any]] = []
    for hit in hits or []:
        if not isinstance(hit, dict):
            continue
        post_data = str(hit.get("post_data") or "").strip()
        if hit.get("via_sendbeacon") and post_data and post_data in network_posts:
            continue
        out.append(hit)
    return out


def aep_hits_have_page_view_evidence(hits: List[Dict[str, Any]]) -> bool:
    """True when any captured hit carries page-view XDM (not link-click)."""
    for hit in hits or []:
        if not isinstance(hit, dict):
            continue
        types = observed_event_types_from_post_data(str(hit.get("post_data") or ""))
        if any(_is_page_view_event_type(t) for t in types):
            return True
    return False
