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


def aep_post_data_is_link_click_evidence(post_data: str) -> bool:
    """True when an AEP POST body positively carries link-click XDM (not page-view-only).

    Used by the CTA probe so a navigation page-view flushed into the click window — the common
    Luma / alloy pattern when only ``web.webPageDetails.pageView`` fires — never reads as a
    tracked button click."""
    if not str(post_data or "").strip():
        return False
    return has_web_interaction_link_click(parse_aep_post_data(post_data))
