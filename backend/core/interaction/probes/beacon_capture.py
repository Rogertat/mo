"""Capture analytics requests during a Playwright interaction."""

from __future__ import annotations

import asyncio
import json
import re
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net", "google.com")
GA4_PATHS = ("/collect", "/g/collect", "/mp/collect")


def is_tracking_request(url: str) -> bool:
    if "/b/ss/" in url:
        return True
    # AEP Edge: structured /ee/.../vN/(interact|collect) match (see services.aep_xdm_utils) — host
    # agnostic (first-party CNAMEs) but precise enough to exclude Google Ads / CloudFront / Glassbox.
    if is_aep_tracking_url(url):
        return True
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        if any(host.endswith(suffix) for suffix in GA4_HOST_SUFFIXES):
            if any(path.endswith(path_suffix) or path == path_suffix for path_suffix in GA4_PATHS):
                return True
    except Exception:
        return False
    return False


# AEP /ee interact payloads carry an XDM ``eventType``. Several are auto-fired and are NOT user
# interactions, so they must NOT count as proof that a CLICK / scroll / form / hover is tracked:
#   * the page-view event — flushed (incl. via sendBeacon) on navigation. Real Adobe Web SDK sites
#     spell it several ways: Adobe's canonical PLURAL ``web.webpagedetails.pageViews`` (e.g. coca-cola,
#     qualcomm, usbank), the singular ``pageView``, and custom ``page-view`` / ``page_view`` (e.g. mlb).
#     It is matched on a separator-stripped form (``_AEP_PAGE_VIEW_EVENT_TYPES`` /
#     ``aep_event_type_is_interaction``) so every spelling is excluded — matching only the literal
#     singular string silently failed on the plural spelling Adobe actually emits, re-opening the
#     navigation false-pass on real sites.
#   * ``decisioning.propositionDisplay`` / ``decisioning.propositionFetch`` — Target/AJO offer
#     renders that fire on page load, so they'd false-pass a click that lands on a personalized page.
# (eventTypes arrive lowercased from ``aep_event_types``.)
AEP_NON_INTERACTION_EVENT_TYPES = {
    "web.webpagedetails.pageview",
    "web.webpagedetails.pageviews",
    "decisioning.propositiondisplay",
    "decisioning.propositionfetch",
}

# Page-view eventType spellings, normalised to lowercase alphanumerics only (drops ``.`` / ``-`` /
# ``_``), so ``web.webpagedetails.pageViews``, ``page-view`` and ``page_view`` all collapse to a known
# form and are recognised as page views regardless of punctuation/plurality.
_AEP_PAGE_VIEW_EVENT_TYPES = {
    "webwebpagedetailspageview",
    "webwebpagedetailspageviews",
    "pageview",
    "pageviews",
}


def _normalize_event_type(event_type: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(event_type or "").lower())


def aep_event_type_is_interaction(event_type: str) -> bool:
    """True unless the AEP XDM ``eventType`` is a page view or a Target/AJO decisioning offer.

    Page views are matched on a separator-stripped form so the plural ``pageViews`` (Adobe's canonical
    spelling) and custom ``page-view`` / ``page_view`` variants are all excluded, not just the literal
    lowercase singular. Missing/empty eventType is NOT an interaction — alloy identity/consent calls
    and page-view-only payloads without eventType must not false-pass click probes.
    """
    et = str(event_type or "").strip().lower()
    if not et:
        return False
    if et in AEP_NON_INTERACTION_EVENT_TYPES:
        return False
    return _normalize_event_type(et) not in _AEP_PAGE_VIEW_EVENT_TYPES


def _is_aep_beacon(url: str) -> bool:
    return is_aep_tracking_url(url)


def aep_event_types(post_data: str) -> List[str]:
    """Lowercased XDM eventType(s) from an AEP /ee interact POST body. ``[]`` if unparseable.

    An interact request may carry multiple events; we return them all so the caller can decide
    whether ANY of them is a real interaction (vs all being page views).
    """
    try:
        body = json.loads(post_data or "")
    except Exception:
        return []
    if not isinstance(body, dict):
        return []
    types: List[str] = []
    for event in body.get("events") or []:
        if not isinstance(event, dict):
            continue
        xdm = event.get("xdm") or {}
        if not isinstance(xdm, dict):
            continue
        event_type = str(xdm.get("eventType") or "").strip().lower()
        if event_type:
            types.append(event_type)
    return types


# Google Analytics events that are NOT user interactions. GA4 sends the event name in the ``en``
# param (query for GET, or the request body for batched POSTs); UA used ``t=pageview``. These are
# auto-fired by gtag — crucially ``user_engagement`` fires on visibilitychange/pagehide, i.e. exactly
# when a probed click navigates away, so it must be excluded or it re-creates the navigation false
# pass. (``scroll`` and named click events are NOT excluded — those are real interactions.)
GA4_NON_INTERACTION_EVENTS = {"page_view", "user_engagement", "session_start", "first_visit"}


def _is_ga4_beacon(url: str) -> bool:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
    except Exception:
        return False
    if not any(host.endswith(suffix) for suffix in GA4_HOST_SUFFIXES):
        return False
    return any(path.endswith(p) or path == p for p in GA4_PATHS)


def _adobe_analytics_is_interaction(url: str, post_data: str) -> bool:
    """Adobe Analytics: ``s.tl()`` link/custom events carry ``pe=`` (e.g. ``lnk_o``) or ``pev2``;
    an ``s.t()`` page view carries neither. Params are normally in the query, but AA POSTs when the
    request is long, so the body is checked too."""
    try:
        qs = parse_qs(urlparse(url).query or "")
    except Exception:
        qs = {}
    if "pe" in qs or "pev2" in qs:
        return True
    body = post_data or ""
    return bool(body and re.search(r"(?:^|[&\r\n])pe(?:v2)?=", body))


def _ga4_is_interaction(url: str, post_data: str) -> bool:
    """GA4: an interaction iff a readable event name (``en=``) other than ``page_view`` is present
    (query or batched POST body). Like AEP, this is positive identification — a page-view, or an
    opaque background ping we cannot read an ``en`` from, does NOT count (prevents a stray GA4
    beacon firing during a click/hover window from false-passing the probe)."""
    names: List[str] = []
    try:
        qs = parse_qs(urlparse(url).query or "")
    except Exception:
        qs = {}
    names.extend(str(e).lower() for e in qs.get("en", []))
    t = str((qs.get("t") or [""])[0]).lower()
    body = post_data or ""
    if body:
        names.extend(m.lower() for m in re.findall(r"(?:^|[?&\r\n])en=([^&\r\n]+)", body))
    if names:
        return any(n not in GA4_NON_INTERACTION_EVENTS for n in names)
    if t:
        return t != "pageview"
    return False


def beacon_is_interaction(beacon: "CapturedBeacon") -> bool:
    """True if a captured beacon represents a real interaction, not a page view or housekeeping call.

    Every supported stack uses **positive identification** — count the beacon only when we can read
    a real, non-page-view event from it — so a navigation page-view or a background ping that fires
    during a click/scroll/hover capture window can never false-pass the probe:

    * **AEP** (``/ee``): an XDM event whose ``eventType`` is a real event — not a page view (any
      spelling; see ``aep_event_type_is_interaction``) or a Target/AJO decisioning offer. alloy also
      fires identity/consent/collect calls with no ``events`` array — those never count.
    * **Adobe Analytics** (``/b/ss/``): an ``s.tl()`` link/custom event (``pe=`` / ``pev2``).
    * **GA4** (``google-analytics.com`` collect): an ``en=`` event not in ``GA4_NON_INTERACTION_EVENTS``
      (excludes page_view + auto-fired user_engagement/session_start/first_visit).
    """
    url = beacon.url
    if _is_aep_beacon(url):
        return any(aep_event_type_is_interaction(t) for t in aep_event_types(beacon.post_data))
    if "/b/ss/" in url:
        return _adobe_analytics_is_interaction(url, beacon.post_data)
    if _is_ga4_beacon(url):
        return _ga4_is_interaction(url, beacon.post_data)
    return True


@asynccontextmanager
async def capture_tracking_requests(page):
    calls: List[str] = []

    def on_request(request) -> None:
        url = str(getattr(request, "url", "") or "")
        if is_tracking_request(url):
            calls.append(url)

    page.on("request", on_request)
    try:
        yield calls
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass


@dataclass
class CapturedBeacon:
    url: str
    post_data: str = ""
    # HTTP status of the Edge/collect response for this beacon's URL, when one was observed inside
    # the capture window. None = no readable receipt (e.g. fire-and-forget sendBeacon, or the
    # response arrived after the window) — NEVER treated as a failure ('unreadable != failure').
    # When several responses were seen for the same URL, this is the BEST (lowest) status, so a
    # beacon only reads as rejected when every observed receipt was a rejection.
    response_status: "Optional[int]" = None


def beacon_positively_rejected(beacon: "CapturedBeacon") -> bool:
    """True when this AEP beacon's every observed Edge receipt was a rejection (HTTP >= 400).

    Mirrors services.aep_edge_response's non-degrading rule for the audit probes: only a receipt we
    positively read as a rejection can disqualify a beacon — an absent/unreadable receipt never
    does. Gated by AEP_HEAL_EDGE_VALIDATION (default ON) so request-only semantics remain one env
    var away. Scoped to AEP beacons: the Launch (/b/ss/) and GA4 paths are unchanged.
    """
    if beacon.response_status is None or beacon.response_status < 400:
        return False
    if not _is_aep_beacon(beacon.url):
        return False
    try:
        from env_defaults import env_aep_edge_validation_enabled

        return env_aep_edge_validation_enabled()
    except Exception:
        return False


@dataclass
class CaptureResult:
    beacons: List[CapturedBeacon] = field(default_factory=list)
    datalayer_pushes: List[Dict[str, Any]] = field(default_factory=list)
    datalayer_candidates: List[Dict[str, Any]] = field(default_factory=list)
    alloy_calls: List[Dict[str, Any]] = field(default_factory=list)
    tracking_capture: Dict[str, Any] = field(default_factory=dict)
    dom_events: List[Dict[str, Any]] = field(default_factory=list)
    event_capture: Dict[str, Any] = field(default_factory=dict)
    correlation: Dict[str, Any] = field(default_factory=dict)
    capture_window: Dict[str, Any] = field(default_factory=dict)

    @property
    def tracking_count(self) -> int:
        return len(self.beacons)

    @property
    def interaction_count(self) -> int:
        """Beacons representing a real interaction — excludes AEP page-view-only beacons and AEP
        beacons whose every observed Edge receipt was a rejection (HTTP >= 400).

        Use this (not ``tracking_count``) to decide PASS/FAIL for a CLICK/scroll/form/hover probe,
        so a navigation page-view — or a beacon Adobe positively refused (bad datastream, consent
        block, malformed XDM) — can't be mistaken for working interaction tracking.
        """
        return sum(
            1
            for b in self.beacons
            if beacon_is_interaction(b) and not beacon_positively_rejected(b)
        )

    @property
    def alloy_call_count(self) -> int:
        return len(self.alloy_calls)

    @property
    def dom_event_count(self) -> int:
        return len(self.dom_events)


async def _read_datalayer_pushes(page) -> List[Dict[str, Any]]:
    try:
        await page.evaluate(
            "() => window.__healProofResyncLayers && window.__healProofResyncLayers()"
        )
        pushes = await page.evaluate("() => window.__healProofPushes || []")
    except Exception:
        return []
    if not isinstance(pushes, list):
        return []
    return [push for push in pushes if isinstance(push, dict)]


async def _read_datalayer_candidates(page) -> List[Dict[str, Any]]:
    try:
        entries = await page.evaluate("() => window.__healProofCaptureEntries || []")
    except Exception:
        return []
    if not isinstance(entries, list):
        return []
    return [
        dict(entry)
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("payload"), dict)
    ]


async def _read_page_monotonic_ms(page) -> float:
    try:
        value = await page.evaluate(
            "() => window.performance && typeof window.performance.now === 'function' "
            "? window.performance.now() : 0"
        )
        return float(value or 0)
    except Exception:
        return 0.0


async def _read_capture_sequence(page) -> int:
    try:
        value = await page.evaluate("() => Number(window.__healProofCaptureSequence || 0)")
        return int(value or 0)
    except Exception:
        return 0


async def _read_sendbeacon_count(page) -> int:
    """Current length of the in-page sendBeacon capture array (0 if the hook isn't installed)."""
    try:
        n = await page.evaluate(
            "() => (window.__aepSendBeaconCapture && window.__aepSendBeaconCapture.length) || 0"
        )
    except Exception:
        return 0
    return int(n) if isinstance(n, (int, float)) else 0


async def _read_sendbeacon_beacons(page, since: int) -> List[CapturedBeacon]:
    """Beacons sent via ``navigator.sendBeacon`` since ``since`` (recovered by the in-page hook).

    Chromium hides a Blob sendBeacon body from Playwright (both ``post_data`` and ``post_data_buffer``
    are ``None``), so alloy's ``/ee/.../collect`` link-click payloads are invisible to the network
    listener above. ``services.audit_sendbeacon_hook`` captures them in-page; here we read the new
    entries and feed each readable, tracking-request body through the normal classifier. Returns ``[]``
    when the hook isn't installed (non-audit pages) — so behaviour is unchanged there.
    """
    try:
        entries = await page.evaluate(
            "(n) => (window.__aepSendBeaconCapture || []).slice(n)", since
        )
    except Exception:
        return []
    out: List[CapturedBeacon] = []
    if not isinstance(entries, list):
        return out
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "")
        body = entry.get("body") or ""
        if url and body and is_tracking_request(url):
            out.append(CapturedBeacon(url=url, post_data=str(body)))
    return out


async def quiesce_tracking_traffic(
    page,
    *,
    idle_seconds: float = 1.0,
    timeout_seconds: float = 4.0,
) -> int:
    """Wait until no tracking request has fired for ``idle_seconds`` (capped by ``timeout_seconds``).

    Why: a beacon does not necessarily leave the browser inside the window of the interaction that
    caused it. On a cold page alloy queues the first events behind its identity/consent round trip,
    so a link click's ``linkClicks`` beacon can land 2-3.5s later — AFTER its own probe's settle
    window closed and INSIDE the NEXT probe's window (live-observed on the interactions bench,
    2026-07-12: a hamburger-button probe PASSed on the beacon of an anchor clicked by the previous
    probe — a false positive, while the anchor's own probe had already been scored).

    Draining in-flight traffic before opening a capture window makes each probe's evidence its own.
    Returns the number of tracking requests observed while draining (they are deliberately discarded).
    """
    drained = 0
    last_seen = time.monotonic()

    def on_request(request) -> None:
        nonlocal drained, last_seen
        if is_tracking_request(str(getattr(request, "url", "") or "")):
            drained += 1
            last_seen = time.monotonic()

    page.on("request", on_request)
    try:
        deadline = time.monotonic() + max(0.0, timeout_seconds)
        while time.monotonic() < deadline:
            if time.monotonic() - last_seen >= idle_seconds:
                break
            await asyncio.sleep(0.1)
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass
    return drained


async def capture_tracking_during(
    page,
    action: Callable,
    *,
    settle_seconds: float = 1.5,
    quiesce: bool = False,
) -> CaptureResult:
    """Capture tracking beacons (incl. sendBeacon) and new data layer pushes during an interaction.

    ``quiesce`` drains beacons still in flight from a PREVIOUS interaction before opening this
    window, so they cannot be misattributed to this one (see :func:`quiesce_tracking_traffic`).
    """
    from core.audit.collectors.event_collector import EventCollector
    from core.audit.collectors.tracking_collector import TrackingCollector

    if quiesce:
        await quiesce_tracking_traffic(page)
    tracking_mark = await TrackingCollector.mark_window_start(page)
    event_mark = await EventCollector.mark_window_start(page)
    before_pushes = await _read_datalayer_pushes(page)
    before_count = len(before_pushes)
    candidate_before_count = tracking_mark.capture_sequence
    start_monotonic_ms = await _read_page_monotonic_ms(page)
    sendbeacon_before = await _read_sendbeacon_count(page)
    beacons: List[CapturedBeacon] = []
    # Best (lowest) observed HTTP status per beacon URL — the Edge 'delivery receipt'. Only used to
    # positively disqualify AEP beacons whose every receipt was a rejection (beacon_positively_rejected).
    response_status_by_url: Dict[str, int] = {}

    def on_request(request) -> None:
        url = str(getattr(request, "url", "") or "")
        if not is_tracking_request(url):
            return
        post_data = ""
        try:
            if request.method and request.method.upper() == "POST":
                post_data = request.post_data or ""
        except Exception:
            post_data = ""
        beacons.append(CapturedBeacon(url=url, post_data=post_data))

    def on_response(response) -> None:
        try:
            url = str(getattr(response, "url", "") or "")
            if not url or not is_tracking_request(url):
                return
            status = int(getattr(response, "status", None) or 0)
        except Exception:
            return
        if status <= 0:
            return
        prev = response_status_by_url.get(url)
        if prev is None or status < prev:
            response_status_by_url[url] = status

    last_tracking_seen = time.monotonic()
    _orig_on_request = on_request

    def on_request(request) -> None:  # noqa: F811 — wraps the collector to timestamp arrivals
        nonlocal last_tracking_seen
        _orig_on_request(request)
        try:
            if is_tracking_request(str(getattr(request, "url", "") or "")):
                last_tracking_seen = time.monotonic()
        except Exception:
            pass

    page.on("request", on_request)
    try:
        page.on("response", on_response)
    except Exception:
        pass
    try:
        await action()
        await asyncio.sleep(settle_seconds)
        if quiesce:
            # Adaptive drain (AEP): alloy QUEUES events behind its in-flight identity/consent
            # request, so under back-to-back probes a click's beacon can flush AFTER a fixed
            # settle — its own window reads empty (false FAIL) and the beacon surfaces in the
            # next probe's window (blocked there by name attribution). Keep this window open
            # until Edge traffic has been idle for 1s, capped at +6s (live-observed on the
            # interactions bench, 2026-07-12).
            drain_deadline = time.monotonic() + 6.0
            while time.monotonic() < drain_deadline:
                if time.monotonic() - last_tracking_seen >= 1.0:
                    break
                await asyncio.sleep(0.2)
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass
        try:
            page.remove_listener("response", on_response)
        except Exception:
            pass

    # Merge sendBeacon payloads the network listener can't read (alloy /collect Blob bodies). The
    # network request for the same call is also captured above with an empty body (reads as a
    # non-interaction); this adds the readable copy so the interaction is counted.
    beacons.extend(await _read_sendbeacon_beacons(page, sendbeacon_before))

    # Annotate delivery receipts AFTER the sendBeacon merge, so a recovered /collect copy shares the
    # network response status observed for the same URL (no receipt observed -> stays None).
    for beacon in beacons:
        status = response_status_by_url.get(beacon.url)
        if status is not None:
            beacon.response_status = status

    tracking = await TrackingCollector.drain(page, tracking_mark)
    events = await EventCollector.drain(page, event_mark, action_succeeded=True)
    after_pushes = await _read_datalayer_pushes(page)
    new_pushes = after_pushes[before_count:] if len(after_pushes) > before_count else []
    # Prefer TrackingCollector windowing when available; fall back to legacy slice.
    if tracking.pushes or tracking.satellite_tracks:
        new_candidates = list(tracking.pushes) + list(tracking.satellite_tracks)
        # Keep payload-only list aligned with prior consumers.
        new_pushes = [
            dict(entry.get("payload") or {})
            for entry in new_candidates
            if isinstance(entry.get("payload"), dict)
        ] or new_pushes
    else:
        after_candidates = await _read_datalayer_candidates(page)
        candidate_after_count = await _read_capture_sequence(page)
        new_candidates = [
            entry
            for entry in after_candidates
            if int(entry.get("index", -1)) >= candidate_before_count
            and int(entry.get("index", -1)) < candidate_after_count
            and entry.get("capture_kind") != "existing"
        ]
    end_monotonic_ms = await _read_page_monotonic_ms(page)
    try:
        from core.audit.collectors.evidence_correlate import correlate_collectors

        correlation = correlate_collectors(
            events=events.to_evidence_dict(),
            tracking=tracking.to_evidence_dict(),
            network_matched=any(
                beacon_is_interaction(b) and not beacon_positively_rejected(b)
                for b in beacons
            ),
            network_beacon_count=len(beacons),
            best_beacon_url=next(
                (
                    b.url
                    for b in beacons
                    if beacon_is_interaction(b) and not beacon_positively_rejected(b)
                ),
                (beacons[0].url if beacons else ""),
            ),
        )
    except Exception:
        correlation = {}
    return CaptureResult(
        beacons=beacons,
        datalayer_pushes=new_pushes,
        datalayer_candidates=new_candidates,
        alloy_calls=list(tracking.alloy_calls),
        tracking_capture=tracking.to_evidence_dict(),
        dom_events=list(events.events),
        event_capture=events.to_evidence_dict(),
        correlation=correlation,
        capture_window={
            "before_count": candidate_before_count,
            "after_count": tracking.end_capture_sequence or candidate_before_count,
            "start_monotonic_ms": start_monotonic_ms,
            "end_monotonic_ms": end_monotonic_ms,
            "alloy_before_count": tracking_mark.alloy_sequence,
            "alloy_after_count": tracking.end_alloy_sequence,
            "event_before_count": event_mark.event_sequence,
            "event_after_count": events.end_event_sequence,
        },
    )


async def count_tracking_during(page, action: Callable, *, settle_seconds: float = 1.5) -> int:
    result = await capture_tracking_during(page, action, settle_seconds=settle_seconds)
    return result.tracking_count
