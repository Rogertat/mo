"""Discover deployed tagging artifacts from a target page URL."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import httpx

from core.audit.tag_scan.schemas import DiscoveredArtifact, DiscoveryResult
from core.platform.launch.library_registry import (
    LAUNCH_SCRIPT_RE,
    DTM_SCRIPT_RE,
    parse_dtm_library_url,
    parse_launch_library_url,
)

logger = logging.getLogger(__name__)

USER_AGENT = (
    "TrueMeasure-TagScan/1.0 (+configuration-assessment; not a crawler)"
)

GTM_CONTAINER_RE = re.compile(
    r"""(https?://[^\s"'<>]*gtm\.js\?id=(GTM-[A-Z0-9]+)(?:&[^"'<>]*)?)""",
    re.IGNORECASE,
)
GTM_REL_RE = re.compile(
    r"""["']([^"']*/gtm\.js\?id=(GTM-[A-Z0-9]+)(?:&[^"']*)?)["']""",
    re.IGNORECASE,
)
GTM_ID_INLINE_RE = re.compile(r"""['"](GTM-[A-Z0-9]+)['"]""", re.IGNORECASE)
GTM_LOADER_RE = re.compile(r"googletagmanager\.com|/gtm\.js", re.IGNORECASE)

ALLOY_SCRIPT_ABS_RE = re.compile(
    r"""(https?://[^\s"'<>]*alloy(?:\.min)?\.js(?:\?[^"'<>]*)?)""",
    re.IGNORECASE,
)
ALLOY_SCRIPT_REL_RE = re.compile(
    r"""["']([^"']*alloy(?:\.min)?\.js(?:\?[^"']*)?)["']""",
    re.IGNORECASE,
)
ADOBE_RESOURCES_RE = re.compile(r"adoberesources\.net|assets\.adobedtm\.com", re.IGNORECASE)

DATASTREAM_RE = re.compile(
    r"""(?:datastreamId|edgeConfigId)["']?\s*[:=]\s*["']?([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})""",
    re.IGNORECASE,
)
ORG_ID_RE = re.compile(
    r"""orgId["']?\s*[:=]\s*["']([A-Z0-9]{24}@AdobeOrg)""",
    re.IGNORECASE,
)
EDGE_DOMAIN_RE = re.compile(
    r"""edgeDomain["']?\s*[:=]\s*["']([^"']+)""",
    re.IGNORECASE,
)
ALLOY_GLOBAL_RE = re.compile(r"window\.alloy|__alloyNS|adobe-alloy", re.IGNORECASE)
SATELLITE_MARKER_RE = re.compile(r"_satellite|satelliteLib-", re.IGNORECASE)

LAUNCH_SRC_RE = re.compile(
    r"""(?:src|href)\s*=\s*["']([^"']*launch-[a-zA-Z0-9]+(?:-[a-zA-Z0-9_-]+)?\.min\.js)["']""",
    re.IGNORECASE,
)
DTM_SRC_RE = re.compile(
    r"""(?:src|href)\s*=\s*["']([^"']*satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js)["']""",
    re.IGNORECASE,
)
LAUNCH_ABS_RE = re.compile(
    r"""(https?://[^\s"'<>]*launch-[a-zA-Z0-9]+(?:-[a-zA-Z0-9_-]+)?\.min\.js)""",
    re.IGNORECASE,
)
DTM_ABS_RE = re.compile(
    r"""(https?://[^\s"'<>]*satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js)""",
    re.IGNORECASE,
)

PRIMARY_PLATFORMS = frozenset(
    {"adobe_launch", "adobe_dtm", "gtm", "aep_standalone", "aep_launch_hosted"}
)


def _absolute_url(raw: str, base_url: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith("//"):
        return "https:" + text
    return urljoin(base_url, text)


def _path_host(url: str) -> str:
    return (urlparse(url).netloc or "").lower()


def _launch_metadata(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "library_id": record.get("library_id"),
        "environment": record.get("environment"),
        "org_hint": record.get("org_hint"),
        "property_hint": record.get("property_hint"),
        "container_type": record.get("container_type"),
        "host": _path_host(str(record.get("url") or "")),
    }


def _discover_launch_artifacts(
    html: str,
    base_url: str,
    *,
    discovery_method: str,
) -> List[DiscoveredArtifact]:
    found: List[DiscoveredArtifact] = []
    seen: Set[str] = set()

    def _add(raw_url: str, container_type: str) -> None:
        absolute = _absolute_url(raw_url, base_url)
        if not absolute or absolute in seen:
            return
        if container_type == "launch":
            record = parse_launch_library_url(absolute)
            platform = "adobe_launch"
        else:
            record = parse_dtm_library_url(absolute)
            platform = "adobe_dtm"
        if record is None:
            return
        seen.add(absolute)
        found.append(
            DiscoveredArtifact(
                platform=platform,
                deployment_pattern="launch_hosted",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata=_launch_metadata(record),
            )
        )

    for pattern in (LAUNCH_SRC_RE, LAUNCH_ABS_RE):
        for match in pattern.finditer(html or ""):
            _add(match.group(1), "launch")
    for pattern in (DTM_SRC_RE, DTM_ABS_RE):
        for match in pattern.finditer(html or ""):
            _add(match.group(1), "dtm")

    for match in LAUNCH_SCRIPT_RE.finditer(html or ""):
        start = max(0, match.start() - 80)
        snippet = (html or "")[start : match.end() + 80]
        abs_match = re.search(r"https?://[^\s\"'<>]+", snippet, re.IGNORECASE)
        if abs_match:
            _add(abs_match.group(0), "launch")

    return found


def _discover_gtm_artifacts(
    html: str,
    base_url: str,
    *,
    discovery_method: str,
) -> List[DiscoveredArtifact]:
    found: List[DiscoveredArtifact] = []
    seen: Set[str] = set()

    def _add(raw_url: str, container_id: str) -> None:
        absolute = _absolute_url(raw_url, base_url)
        # Standard GTM bootstrap uses `'GTM-XXXX'` without a full gtm.js URL in HTML.
        # Build the container URL from the ID before rejecting empty raw URLs.
        if "gtm.js" not in (absolute or "").lower():
            if container_id:
                absolute = (
                    f"https://www.googletagmanager.com/gtm.js?id={container_id.upper()}"
                )
            else:
                return
        if not absolute or absolute in seen:
            return
        seen.add(absolute)
        found.append(
            DiscoveredArtifact(
                platform="gtm",
                deployment_pattern="gtm_container",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata={
                    "container_id": container_id or _extract_gtm_id(absolute),
                    "host": _path_host(absolute),
                },
            )
        )

    for match in GTM_CONTAINER_RE.finditer(html or ""):
        _add(match.group(1), match.group(2))
    for match in GTM_REL_RE.finditer(html or ""):
        _add(match.group(1), match.group(2))

    if GTM_LOADER_RE.search(html or ""):
        for match in GTM_ID_INLINE_RE.finditer(html or ""):
            _add("", match.group(1))

    return found


def _extract_gtm_id(url: str) -> Optional[str]:
    match = re.search(r"id=(GTM-[A-Z0-9]+)", url, re.IGNORECASE)
    return match.group(1).upper() if match else None


def _discover_alloy_artifacts(
    html: str,
    base_url: str,
    *,
    discovery_method: str,
) -> List[DiscoveredArtifact]:
    found: List[DiscoveredArtifact] = []
    seen: Set[str] = set()

    for pattern in (ALLOY_SCRIPT_ABS_RE, ALLOY_SCRIPT_REL_RE):
        for match in pattern.finditer(html or ""):
            absolute = _absolute_url(match.group(1), base_url)
            if not absolute or absolute in seen:
                continue
            seen.add(absolute)
            found.append(
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=absolute,
                    source_page_url=base_url,
                    discovery_method=discovery_method,
                    status="discovered",
                    metadata={
                        "host": _path_host(absolute),
                        "alloy_script": True,
                    },
                )
            )

    return found


def _collect_aep_config_signals(html: str) -> Dict[str, Any]:
    signals: Dict[str, Any] = {}
    datastream_match = DATASTREAM_RE.search(html or "")
    if datastream_match:
        signals["datastream_id"] = datastream_match.group(1)
    org_match = ORG_ID_RE.search(html or "")
    if org_match:
        signals["org_id"] = org_match.group(1)
    edge_match = EDGE_DOMAIN_RE.search(html or "")
    if edge_match:
        signals["edge_domain"] = edge_match.group(1)
    signals["alloy_global_marker"] = bool(ALLOY_GLOBAL_RE.search(html or ""))
    signals["satellite_marker"] = bool(SATELLITE_MARKER_RE.search(html or ""))
    signals["adobe_resources_marker"] = bool(ADOBE_RESOURCES_RE.search(html or ""))
    return signals


def _discover_aep_launch_hosted_signals(
    html: str,
    base_url: str,
    *,
    discovery_method: str,
    launch_present: bool,
    alloy_present: bool,
) -> List[DiscoveredArtifact]:
    signals = _collect_aep_config_signals(html)
    has_config = any(
        signals.get(key)
        for key in ("datastream_id", "org_id", "edge_domain", "alloy_global_marker")
    )
    if not launch_present and not alloy_present and not has_config:
        return []

    if launch_present and (alloy_present or has_config):
        deployment_pattern = "launch_hosted"
        if alloy_present and launch_present:
            deployment_pattern = "hybrid"
        return [
            DiscoveredArtifact(
                platform="aep_launch_hosted",
                deployment_pattern=deployment_pattern,
                artifact_url=base_url,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="signal_only" if not signals.get("datastream_id") else "discovered",
                metadata={**signals, "requires_launch_parser": True},
            )
        ]

    if has_config and not launch_present:
        return [
            DiscoveredArtifact(
                platform="aep_standalone",
                deployment_pattern="standalone",
                artifact_url=base_url,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="signal_only",
                metadata=signals,
            )
        ]

    return []


def _discover_from_html(
    html: str,
    base_url: str,
    *,
    discovery_method: str,
) -> Tuple[List[DiscoveredArtifact], Dict[str, Any]]:
    launch_artifacts = _discover_launch_artifacts(
        html, base_url, discovery_method=discovery_method
    )
    gtm_artifacts = _discover_gtm_artifacts(
        html, base_url, discovery_method=discovery_method
    )
    alloy_artifacts = _discover_alloy_artifacts(
        html, base_url, discovery_method=discovery_method
    )
    signals = _collect_aep_config_signals(html)
    aep_artifacts = _discover_aep_launch_hosted_signals(
        html,
        base_url,
        discovery_method=discovery_method,
        launch_present=bool(launch_artifacts),
        alloy_present=bool(alloy_artifacts),
    )

    artifacts = launch_artifacts + gtm_artifacts + alloy_artifacts + aep_artifacts
    return artifacts, signals


def _discover_from_url(
    url: str,
    base_url: str,
    *,
    discovery_method: str,
) -> List[DiscoveredArtifact]:
    if not url:
        return []
    artifacts, _ = _discover_from_html(url, base_url, discovery_method=discovery_method)
    if artifacts:
        return artifacts

    absolute = _absolute_url(url, base_url)
    if parse_launch_library_url(absolute):
        record = parse_launch_library_url(absolute)
        return [
            DiscoveredArtifact(
                platform="adobe_launch",
                deployment_pattern="launch_hosted",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata=_launch_metadata(record or {}),
            )
        ]
    if parse_dtm_library_url(absolute):
        record = parse_dtm_library_url(absolute)
        return [
            DiscoveredArtifact(
                platform="adobe_dtm",
                deployment_pattern="launch_hosted",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata=_launch_metadata(record or {}),
            )
        ]
    gtm_id = _extract_gtm_id(absolute)
    if gtm_id and "gtm.js" in absolute.lower():
        return [
            DiscoveredArtifact(
                platform="gtm",
                deployment_pattern="gtm_container",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata={"container_id": gtm_id, "host": _path_host(absolute)},
            )
        ]
    if ALLOY_SCRIPT_ABS_RE.search(absolute):
        return [
            DiscoveredArtifact(
                platform="aep_standalone",
                deployment_pattern="standalone",
                artifact_url=absolute,
                source_page_url=base_url,
                discovery_method=discovery_method,
                status="discovered",
                metadata={"host": _path_host(absolute), "alloy_script": True},
            )
        ]
    return []


def _has_primary_artifact(artifacts: List[DiscoveredArtifact]) -> bool:
    for artifact in artifacts:
        if artifact.platform not in PRIMARY_PLATFORMS:
            continue
        url = (artifact.artifact_url or "").strip()
        if not url:
            continue
        if artifact.platform in {"adobe_launch", "adobe_dtm", "gtm", "aep_standalone"}:
            if url != artifact.source_page_url or artifact.status == "discovered":
                return True
        if artifact.platform == "aep_launch_hosted" and artifact.metadata.get(
            "datastream_id"
        ):
            return True
    return False


def _merge_artifacts(
    existing: List[DiscoveredArtifact],
    new_items: List[DiscoveredArtifact],
) -> List[DiscoveredArtifact]:
    seen = {(item.platform, item.artifact_url) for item in existing}
    merged = list(existing)
    for item in new_items:
        key = (item.platform, item.artifact_url)
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
    return merged


async def _fetch_page_html(
    page_url: str,
    *,
    timeout: float,
    client: Optional[httpx.AsyncClient] = None,
) -> Tuple[Optional[str], Optional[str]]:
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"},
        )
    try:
        response = await client.get(page_url)
        response.raise_for_status()
        return response.text, None
    except httpx.HTTPStatusError as exc:
        return None, f"HTTP {exc.response.status_code} fetching page HTML"
    except httpx.RequestError as exc:
        return None, f"Failed to fetch page HTML: {exc}"
    finally:
        if owns_client:
            await client.aclose()


async def _discover_via_cdp(
    page_url: str,
    *,
    timeout: float,
) -> Tuple[List[DiscoveredArtifact], List[str]]:
    warnings: List[str] = []
    try:
        import nodriver as uc
    except ImportError:
        return [], ["CDP fallback skipped: nodriver is not installed"]

    browser = None
    artifacts: List[DiscoveredArtifact] = []
    try:
        browser = await asyncio.wait_for(uc.start(headless=True), timeout=timeout)
        tab = await browser.get(page_url)
        await tab.sleep(2.0)

        script_urls = await tab.evaluate(
            """
            () => Array.from(document.scripts || [])
                .map((node) => String(node.src || '').trim())
                .filter(Boolean)
            """
        )
        if not isinstance(script_urls, list):
            script_urls = []

        for script_url in script_urls:
            artifacts = _merge_artifacts(
                artifacts,
                _discover_from_url(
                    str(script_url),
                    page_url,
                    discovery_method="cdp_dom",
                ),
            )

        html = await tab.evaluate(
            "document.documentElement ? document.documentElement.outerHTML : ''"
        )
        if isinstance(html, str) and html:
            html_artifacts, _ = _discover_from_html(
                html, page_url, discovery_method="cdp_dom"
            )
            artifacts = _merge_artifacts(artifacts, html_artifacts)

        try:
            from nodriver import cdp

            network_urls: List[str] = []

            def _on_request(event: Any) -> None:
                try:
                    network_urls.append(str(event.request.url))
                except Exception:
                    pass

            tab.add_handler(cdp.network.RequestWillBeSent, _on_request)
            await tab.send(cdp.network.enable())
            await tab.get(page_url)
            await tab.sleep(1.5)
            for network_url in network_urls:
                artifacts = _merge_artifacts(
                    artifacts,
                    _discover_from_url(
                        network_url,
                        page_url,
                        discovery_method="cdp_network",
                    ),
                )
        except Exception as network_exc:
            warnings.append(f"CDP network capture partial: {network_exc}")

        return artifacts, warnings
    except Exception as exc:
        logger.debug("Tag Scan CDP fallback failed for %s: %s", page_url, exc)
        return [], [f"CDP fallback failed: {exc}"]
    finally:
        if browser is not None:
            try:
                stop = getattr(browser, "stop", None)
                if callable(stop):
                    await stop()
                else:
                    await browser.aclose()
            except Exception:
                pass


async def discover_deployments(
    page_url: str,
    *,
    enable_cdp_fallback: bool = True,
    required_platforms: Optional[Set[str]] = None,
    http_timeout: float = 30.0,
    cdp_timeout: float = 15.0,
    client: Optional[httpx.AsyncClient] = None,
) -> DiscoveryResult:
    """Discover deployed tagging artifacts, preferring static HTML first.

    When ``required_platforms`` is provided (e.g. user selected GTM or AEP), CDP
    fallback also runs if those platforms are still missing after static HTML —
    even when Adobe Launch was already found.
    """
    normalized = (page_url or "").strip()
    if not normalized.startswith(("http://", "https://")):
        normalized = f"https://{normalized}"

    warnings: List[str] = []
    html, html_error = await _fetch_page_html(
        normalized, timeout=http_timeout, client=client
    )
    if html_error:
        warnings.append(html_error)

    artifacts: List[DiscoveredArtifact] = []
    signals: Dict[str, Any] = {}
    if html:
        artifacts, signals = _discover_from_html(
            html, normalized, discovery_method="static_html"
        )

    cdp_fallback_used = False
    needs_cdp = enable_cdp_fallback and (
        not _has_primary_artifact(artifacts)
        or _missing_required_platforms(artifacts, required_platforms)
    )
    if needs_cdp:
        cdp_artifacts, cdp_warnings = await _discover_via_cdp(
            normalized, timeout=cdp_timeout
        )
        if cdp_artifacts:
            artifacts = _merge_artifacts(artifacts, cdp_artifacts)
            cdp_fallback_used = True
        warnings.extend(cdp_warnings)

    platforms_detected = sorted({item.platform for item in artifacts})
    if html and cdp_fallback_used:
        discovery_method = "static_html+cdp"
    elif html:
        discovery_method = "static_html"
    elif cdp_fallback_used:
        discovery_method = "cdp"
    else:
        discovery_method = "none"

    return DiscoveryResult(
        source_page_url=normalized,
        discovery_method=discovery_method,
        platforms_detected=platforms_detected,
        artifacts=artifacts,
        signals=signals,
        warnings=warnings,
        cdp_fallback_used=cdp_fallback_used,
        static_html_available=bool(html),
    )


def _missing_required_platforms(
    artifacts: List[DiscoveredArtifact],
    required_platforms: Optional[Set[str]],
) -> bool:
    if not required_platforms:
        return False
    found = {item.platform for item in artifacts}
    return bool(required_platforms - found)
