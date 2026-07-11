"""Network pattern matching, DOM fallback, and result compilation."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from core.platform.aep_websdk.scan_detector import aep_websdk_present
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

logger = logging.getLogger(__name__)

JS_OBJECTS_EVAL = """
() => ({
    hasS: typeof window.s !== 'undefined',
    hasSatellite: typeof window._satellite !== 'undefined',
    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
    hasAlloy: typeof window.alloy !== 'undefined',
    hasAlloyNS: Array.isArray(window.__alloyNS) && window.__alloyNS.length > 0,
    hasUtag: typeof window.utag !== 'undefined',
    hasDataLayer: typeof window.dataLayer !== 'undefined',
    hasGoogleTagManager: typeof window.google_tag_manager !== 'undefined',
    hasGtag: typeof window.gtag !== 'undefined',
    sAccount: (typeof window.s_account !== 'undefined' && window.s_account)
        ? String(window.s_account)
        : (window.s && window.s.account ? String(window.s.account) : null),
    sVersion: window.s && window.s.version ? window.s.version : null,
    satelliteVersion: window._satellite && window._satellite.buildInfo
        ? window._satellite.buildInfo.buildDate : null,
    dataLayerLength: window.dataLayer ? window.dataLayer.length : 0,
    launchRsid: (() => {
        try {
            if (window._satellite && typeof window._satellite.getVar === 'function') {
                const names = [
                    'report suite id', 'rsid', 'reportSuiteID', 's_account',
                    'reportSuite', 'report suite', 'adobe report suite'
                ];
                for (const name of names) {
                    try {
                        const val = window._satellite.getVar(name);
                        if (val && typeof val === 'string' && val.trim()) return val.trim();
                    } catch (e) {}
                }
            }
        } catch (e) {}
        return null;
    })()
})
"""

JS_WAIT_FUNCTION = (
    "typeof window._satellite !== 'undefined' || typeof window.s !== 'undefined' || "
    "typeof window.AppMeasurement !== 'undefined' || typeof window.alloy !== 'undefined' || "
    "typeof window.dataLayer !== 'undefined' || typeof window.google_tag_manager !== 'undefined' || "
    "typeof window.gtag !== 'undefined'"
)

DOM_SCRIPT_SOURCES_EVAL = """
() => Array.from(document.querySelectorAll('script[src]'))
    .map((s) => s.getAttribute('src') || '')
    .filter(Boolean)
"""

# Reliable, early AEP Web SDK presence: alloy's base snippet sets window.__alloyNS (the instance-name
# registry) and window[instanceName] synchronously, so this is true even when the instance uses a
# custom name (i.e. window.alloy is absent). Used to wait briefly for the Web SDK to attach before the
# final JS snapshot, independent of the late /ee Edge call.
WEBSDK_PRESENT_JS = (
    "() => (typeof window.alloy !== 'undefined') || "
    "(Array.isArray(window.__alloyNS) && window.__alloyNS.length > 0)"
)


class AnalyticsDetectionState:
    """Captures network signals and exposes event-driven wait helpers."""

    def __init__(self) -> None:
        self.beacon_urls: List[str] = []
        self.launch_scripts: List[str] = []
        self.dtm_scripts: List[str] = []
        self.websdk_edge_requests: List[str] = []
        self.all_requests: List[Dict[str, str]] = []
        self.rsids_found: Set[str] = set()
        self.tealium_requests: List[str] = []
        self.tealium_seen: bool = False
        self.gtm_requests: List[str] = []
        self.gtm_seen: bool = False
        self.ga_requests: List[str] = []
        self.ga_seen: bool = False
        self._signal_event = asyncio.Event()

    def has_presence_signal(self) -> bool:
        """True when any analytics platform signal has been captured."""
        return (
            len(self.beacon_urls) > 0
            or len(self.launch_scripts) > 0
            or len(self.dtm_scripts) > 0
            or self.tealium_seen
            or self.gtm_seen
            or self.ga_seen
            or len(self.websdk_edge_requests) > 0
        )

    def has_beacon(self) -> bool:
        return len(self.beacon_urls) > 0

    async def wait_for_signal(self, timeout_s: float) -> bool:
        """Wait until a presence signal fires or timeout elapses."""
        if self.has_presence_signal():
            return True
        try:
            await asyncio.wait_for(self._signal_event.wait(), timeout=timeout_s)
            return True
        except asyncio.TimeoutError:
            return False

    def _notify_signal(self) -> None:
        if not self._signal_event.is_set():
            self._signal_event.set()

    def _extract_rsid(self, url_str: str) -> None:
        try:
            match = re.search(r"/b/ss/([^/]+)/", url_str)
            if match:
                rsid_list = [r.strip() for r in match.group(1).split(",")]
                self.rsids_found.update(rsid_list)
        except (AttributeError, IndexError, ValueError):
            pass

    def process_request_url(self, url_str: str, resource_type: str = "other") -> None:
        """Match a request URL against all detection patterns."""
        self.all_requests.append({"url": url_str, "type": resource_type})
        had_signal = self.has_presence_signal()

        if "/b/ss/" in url_str:
            self.beacon_urls.append(url_str)
            self._extract_rsid(url_str)

        if re.search(r"launch-[a-zA-Z0-9]+\.min\.js", url_str):
            self.launch_scripts.append(url_str)

        if re.search(r"satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js", url_str):
            self.dtm_scripts.append(url_str)

        if is_aep_tracking_url(url_str):
            if url_str not in self.websdk_edge_requests:
                self.websdk_edge_requests.append(url_str)

        if ("tags.tiqcdn.com" in url_str) or re.search(
            r"(^|/|\?)utag(\.sync)?\.js(\?|$)", url_str
        ):
            self.tealium_seen = True
            if url_str not in self.tealium_requests:
                self.tealium_requests.append(url_str)

        if ("googletagmanager.com" in url_str and "gtm.js" in url_str) or (
            "gtm.js" in url_str.lower()
        ):
            self.gtm_seen = True
            if url_str not in self.gtm_requests:
                self.gtm_requests.append(url_str)

        if "/gtag/js" in url_str and "?id=G-" in url_str:
            self.ga_seen = True
            if url_str not in self.ga_requests:
                self.ga_requests.append(url_str)

        if not had_signal and self.has_presence_signal():
            self._notify_signal()

    def make_request_handler(self):
        """Return an async Playwright request handler."""

        async def handle_request(request) -> None:
            self.process_request_url(request.url, request.resource_type)

        return handle_request

    def process_dom_script_src(self, src: str) -> None:
        """DOM fallback for Launch/DTM script tags."""
        if not isinstance(src, str):
            return
        src_lower = src.lower()
        if (
            re.search(r"launch-[a-zA-Z0-9]+\.min\.js", src)
            or (
                "assets.adobedtm.com" in src_lower
                and "launch-" in src_lower
                and ".js" in src_lower
            )
        ):
            if src not in self.launch_scripts:
                self.launch_scripts.append(src)
                self._notify_signal()
        if re.search(r"satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js", src):
            if src not in self.dtm_scripts:
                self.dtm_scripts.append(src)
                self._notify_signal()

    def second_pass_all_requests(self) -> None:
        """Re-scan captured requests for patterns missed in live handler."""
        for req in self.all_requests:
            req_url = req["url"]
            if "/b/ss/" in req_url and req_url not in self.beacon_urls:
                self.beacon_urls.append(req_url)
                self._extract_rsid(req_url)
            if is_aep_tracking_url(req_url):
                if req_url not in self.websdk_edge_requests:
                    self.websdk_edge_requests.append(req_url)
            if (
                ("googletagmanager.com" in req_url and "gtm.js" in req_url)
                or ("gtm.js" in req_url.lower())
            ) and req_url not in self.gtm_requests:
                self.gtm_requests.append(req_url)
                self.gtm_seen = True
            if (
                "/gtag/js" in req_url
                and "?id=G-" in req_url
                and req_url not in self.ga_requests
            ):
                self.ga_requests.append(req_url)
                self.ga_seen = True

    def analytics_already_detected(self, js_check: Optional[Dict[str, Any]] = None) -> bool:
        """Network/DOM evidence or key JS globals already present."""
        if (
            len(self.beacon_urls) > 0
            or len(self.launch_scripts) > 0
            or len(self.dtm_scripts) > 0
        ):
            return True
        if not js_check:
            return False
        return bool(
            js_check.get("hasS")
            or js_check.get("hasSatellite")
            or js_check.get("hasAppMeasurement")
            or js_check.get("hasAlloy")
            or js_check.get("hasUtag")
            or js_check.get("hasDataLayer")
            or js_check.get("hasGoogleTagManager")
            or js_check.get("hasGtag")
        )


def _merge_js_rsids(state: AnalyticsDetectionState, js_check: Dict[str, Any]) -> None:
    """Supplement beacon RSIDs with window.s_account, window.s.account, and Launch data elements."""
    for key in ("sAccount", "launchRsid"):
        raw = js_check.get(key)
        if not raw or not isinstance(raw, str):
            continue
        for rsid in (r.strip() for r in raw.split(",") if r.strip()):
            state.rsids_found.add(rsid)


def compile_results(
    state: AnalyticsDetectionState,
    url: str,
    js_check: Dict[str, Any],
) -> Dict[str, Any]:
    """Build the scan result dict from detection state and JS globals."""
    _merge_js_rsids(state, js_check)
    # window.alloy is the default instance; window.__alloyNS is alloy's instance-name registry (set by
    # the base snippet even for custom instance names) — either reliably proves the Web SDK is on the
    # page, independent of the late /ee Edge call.
    has_alloy = bool(js_check.get("hasAlloy", False)) or bool(js_check.get("hasAlloyNS", False))
    has_launch = len(state.launch_scripts) > 0 or bool(js_check.get("hasSatellite"))
    has_launch_or_alloy = has_launch or has_alloy  # retained for the log line below
    has_interact_ee = len(state.websdk_edge_requests) > 0
    # AEP Web SDK presence uses the single authoritative definition shared with the deep audit engine
    # (services.aep_presence.aep_websdk_present — Fix 3): the alloy global / __alloyNS registry alone
    # is enough (specific, reliable, attaches early), else a Launch context + a strict /ee Edge call.
    # Launch/_satellite alone is NOT enough (Launch commonly deploys classic Analytics).
    websdk_detected = aep_websdk_present(
        has_alloy=has_alloy, has_launch=has_launch, has_interact_ee=has_interact_ee
    )

    tealium_detected = bool(state.tealium_seen) or bool(js_check.get("hasUtag", False))
    gtm_detected = (
        bool(state.gtm_seen)
        or bool(js_check.get("hasDataLayer", False))
        or bool(js_check.get("hasGoogleTagManager", False))
    )
    ga_detected = bool(state.ga_seen) or bool(js_check.get("hasGtag", False))
    launch_detected = len(state.launch_scripts) > 0 or js_check.get("hasSatellite")

    logger.info(
        "AEP Web SDK scan result: launch_or_alloy=%s "
        "(Launch=%s, _satellite=%s, window.alloy=%s), "
        "interact_ee=%s (count=%s), websdk_detected=%s, "
        "GTM detected=%s, GA detected=%s, Tealium detected=%s",
        has_launch_or_alloy,
        len(state.launch_scripts),
        js_check.get("hasSatellite"),
        js_check.get("hasAlloy"),
        has_interact_ee,
        len(state.websdk_edge_requests),
        websdk_detected,
        gtm_detected,
        ga_detected,
        tealium_detected,
    )

    any_detected = any(
        [
            launch_detected,
            websdk_detected,
            tealium_detected,
            gtm_detected,
            ga_detected,
            len(state.beacon_urls) > 0,
        ]
    )
    if not any_detected:
        logger.info(
            "QUICK_SCAN_PRESENCE_NONE url=%s reasons=no_launch_scripts "
            "no_satellite=%s no_alloy=%s no_gtm_network=%s no_ga_network=%s "
            "no_datalayer=%s no_gtm_global=%s no_gtag=%s no_utag=%s "
            "beacon_count=%s edge_request_count=%s",
            url,
            not js_check.get("hasSatellite"),
            not js_check.get("hasAlloy", False),
            not state.gtm_seen,
            not state.ga_seen,
            not js_check.get("hasDataLayer", False),
            not js_check.get("hasGoogleTagManager", False),
            not js_check.get("hasGtag", False),
            not js_check.get("hasUtag", False),
            len(state.beacon_urls),
            len(state.websdk_edge_requests),
        )
    else:
        detected = [
            name
            for name, flag in (
                ("adobe_launch", launch_detected),
                ("aep_websdk", websdk_detected),
                ("tealium", tealium_detected),
                ("gtm", gtm_detected),
                ("ga", ga_detected),
                ("adobe_beacon", len(state.beacon_urls) > 0),
            )
            if flag
        ]
        logger.info("QUICK_SCAN_PRESENCE_DETECTED url=%s tools=%s", url, ",".join(detected))

    return {
        "success": True,
        "url": url,
        "adobe_beacons_detected": len(state.beacon_urls) > 0,
        "launch_container_detected": launch_detected,
        "rsids_found": list(state.rsids_found),
        "beacon_count": len(state.beacon_urls),
        "beacon_urls": state.beacon_urls,
        "launch_scripts": state.launch_scripts,
        "dtm_scripts": state.dtm_scripts,
        "websdk_detected": websdk_detected,
        "websdk_edge_requests": state.websdk_edge_requests,
        "tealium_detected": tealium_detected,
        "tealium_requests": state.tealium_requests,
        "gtm_detected": gtm_detected,
        "gtm_requests": state.gtm_requests,
        "ga_detected": ga_detected,
        "ga_requests": state.ga_requests,
        "js_objects": js_check,
        "scan_timestamp": datetime.now().isoformat(),
    }


def empty_failure_result(url: str) -> Dict[str, Any]:
    """Default empty result shape for error paths."""
    return {
        "adobe_beacons_detected": False,
        "launch_container_detected": False,
        "rsids_found": [],
        "beacon_count": 0,
        "websdk_detected": False,
        "websdk_edge_requests": [],
        "tealium_detected": False,
        "tealium_requests": [],
        "gtm_detected": False,
        "ga_detected": False,
        "page_blocked": False,
        "block_reason": None,
        "block_vendor": None,
        "block_status": None,
        "js_objects": {
            "hasS": False,
            "hasSatellite": False,
            "hasAppMeasurement": False,
            "hasAlloy": False,
            "hasUtag": False,
            "hasDataLayer": False,
            "hasGoogleTagManager": False,
            "hasGtag": False,
        },
    }
