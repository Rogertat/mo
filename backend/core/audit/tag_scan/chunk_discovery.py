"""Discover public script chunks referenced by already-fetched Tag Scan bodies.

Pure URL extraction only — no auth, Reactor API, or extra HTTP.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Set
from urllib.parse import urljoin, urlparse

from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
)

DEFAULT_MAX_REFERENCED_CHUNKS = 5
_ALLOWED_SCHEMES = frozenset({"http", "https"})
_GTM_PLATFORMS = frozenset({"gtm"})
_LAUNCH_PLATFORMS = frozenset({"adobe_launch", "adobe_dtm"})
_AEP_PLATFORMS = frozenset({"aep_launch_hosted", "aep_standalone"})
_SCAN_PLATFORMS = _GTM_PLATFORMS | _LAUNCH_PLATFORMS | _AEP_PLATFORMS

# Bounded classes avoid catastrophic backtracking on long minified bodies.
_ABS_JS_RE = re.compile(
    r"""https?://[^\s"'<>\\]{1,400}\.js(?:\?[^\s"'<>\\]{0,300})?""",
    re.IGNORECASE,
)
_GTM_ABS_RE = re.compile(
    r"""https?://[^\s"'<>\\]{1,300}(?:gtm\.js\?id=GTM-[A-Z0-9]+|gtag/js\?id=[A-Z0-9\-]+)(?:&[^\s"'<>\\]{0,200})?""",
    re.IGNORECASE,
)
_LAUNCH_ABS_RE = re.compile(
    r"""https?://[^\s"'<>\\]{1,300}(?:launch-[A-Za-z0-9_-]+\.min\.js|satelliteLib-[A-Za-z0-9]+(?:\.min)?\.js)""",
    re.IGNORECASE,
)
_PROTO_REL_JS_RE = re.compile(
    r"""//[^\s"'<>\\]{1,400}\.js(?:\?[^\s"'<>\\]{0,300})?""",
    re.IGNORECASE,
)
_REL_JS_RE = re.compile(
    r"""["']((?:\./|\.\./|/)[^"'\\]{1,400}\.js(?:\?[^"']{0,300})?)["']""",
    re.IGNORECASE,
)
_GTM_LOADER_BASE_RE = re.compile(
    r"""['"](https?://(?:www\.)?googletagmanager\.com/gtm\.js\?id=)['"]""",
    re.IGNORECASE,
)
_GTAG_LOADER_BASE_RE = re.compile(
    r"""['"](https?://(?:www\.)?googletagmanager\.com/gtag/js\?id=)['"]""",
    re.IGNORECASE,
)
_CONTAINER_ID_RE = re.compile(r"\b(GTM-[A-Z0-9]+)\b", re.IGNORECASE)
_MEASUREMENT_ID_RE = re.compile(r"\b(G-[A-Z0-9]+)\b", re.IGNORECASE)


def discover_referenced_chunks(
    discovery: DiscoveryResult,
    fetch_result: FetchResult,
    *,
    max_urls: int = DEFAULT_MAX_REFERENCED_CHUNKS,
) -> List[DiscoveredArtifact]:
    """Return new ``DiscoveredArtifact`` rows for referenced public script URLs."""
    source_page = _normalize_url(discovery.source_page_url)
    seen = _already_known_urls(fetch_result, source_page)
    found: List[DiscoveredArtifact] = []

    for artifact in fetch_result.artifacts or []:
        if len(found) >= max_urls:
            break
        if not _is_scannable_artifact(artifact):
            continue
        parent_url = str(artifact.url or "").strip()
        for raw_url in _extract_script_urls(artifact.body or "", parent_url):
            if len(found) >= max_urls:
                break
            normalized = _normalize_url(raw_url)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            found.append(
                _to_discovered_artifact(
                    url=normalized,
                    parent=artifact,
                    source_page_url=discovery.source_page_url,
                    discovery_method=_discovery_method(discovery),
                )
            )
    return found


def _is_scannable_artifact(artifact: FetchedArtifact) -> bool:
    if str(artifact.status or "") != "fetched":
        return False
    if not (artifact.body or "").strip():
        return False
    platform = str(artifact.platform or "")
    return platform in _SCAN_PLATFORMS or not platform


def _already_known_urls(fetch_result: FetchResult, source_page: str) -> Set[str]:
    known: Set[str] = set()
    if source_page:
        known.add(source_page)
    for artifact in fetch_result.artifacts or []:
        normalized = _normalize_url(artifact.url)
        if normalized:
            known.add(normalized)
    for skipped in fetch_result.skipped_urls or []:
        normalized = _normalize_url(skipped)
        if normalized:
            known.add(normalized)
    return known


def _extract_script_urls(body: str, parent_url: str) -> List[str]:
    ordered: List[str] = []
    seen: Set[str] = set()
    for raw in _iter_candidate_urls(body):
        absolute = _to_absolute_http_url(raw, parent_url)
        if not absolute or absolute in seen:
            continue
        seen.add(absolute)
        ordered.append(absolute)
    return ordered


def _iter_candidate_urls(body: str) -> Iterable[str]:
    text = body or ""
    yield from _GTM_ABS_RE.findall(text)
    yield from _LAUNCH_ABS_RE.findall(text)
    yield from _ABS_JS_RE.findall(text)
    for match in _PROTO_REL_JS_RE.finditer(text):
        yield "https:" + match.group(0)
    yield from _REL_JS_RE.findall(text)
    yield from _reconstruct_gtm_loader_urls(text)


def _reconstruct_gtm_loader_urls(text: str) -> List[str]:
    urls: List[str] = []
    if _GTM_LOADER_BASE_RE.search(text):
        match = _CONTAINER_ID_RE.search(text)
        if match:
            urls.append(
                f"https://www.googletagmanager.com/gtm.js?id={match.group(1).upper()}"
            )
    if _GTAG_LOADER_BASE_RE.search(text):
        match = _MEASUREMENT_ID_RE.search(text)
        if match:
            urls.append(
                f"https://www.googletagmanager.com/gtag/js?id={match.group(1).upper()}"
            )
    return urls


def _to_absolute_http_url(raw: str, parent_url: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith("//"):
        text = "https:" + text
    elif text.startswith(("./", "../", "/")):
        text = urljoin(parent_url or "", text)
    normalized = _normalize_url(text)
    if not normalized:
        return ""
    if normalized == _normalize_url(parent_url):
        return ""
    return normalized


def _normalize_url(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        return ""
    if not parsed.netloc:
        return ""
    return parsed._replace(fragment="").geturl()


def _discovery_method(discovery: DiscoveryResult) -> str:
    method = str(discovery.discovery_method or "").strip()
    if method.startswith("static_html"):
        return "static_html"
    if method in {"cdp", "cdp_dom", "cdp_network"}:
        return "cdp_network" if method == "cdp" else method
    return "static_html"


def _to_discovered_artifact(
    *,
    url: str,
    parent: FetchedArtifact,
    source_page_url: str,
    discovery_method: str,
) -> DiscoveredArtifact:
    platform, pattern = _infer_platform(url, parent)
    return DiscoveredArtifact(
        platform=platform,
        deployment_pattern=pattern,
        artifact_url=url,
        source_page_url=source_page_url,
        discovery_method=discovery_method,
        status="discovered",
        metadata={
            "referenced_chunk": True,
            "parent_artifact_url": parent.url,
        },
    )


def _infer_platform(url: str, parent: FetchedArtifact) -> tuple[str, str]:
    lowered = (url or "").lower()
    parent_platform = str(parent.platform or "")
    parent_pattern = _pattern_for_parent(parent_platform)
    if "googletagmanager.com" in lowered or "gtm.js" in lowered or "gtag/js" in lowered:
        return "gtm", "gtm_container"
    if "satellitelib-" in lowered:
        return "adobe_dtm", "launch_hosted"
    if re.search(r"launch-[a-z0-9_-]+\.min\.js", lowered):
        return "adobe_launch", "launch_hosted"
    if re.search(r"alloy(?:\.min)?\.js", lowered):
        return "aep_standalone", "standalone"
    if parent_platform:
        return parent_platform, parent_pattern
    return "gtm", "gtm_container"


def _pattern_for_parent(platform: str) -> str:
    if platform in _GTM_PLATFORMS:
        return "gtm_container"
    if platform in {"aep_standalone"}:
        return "standalone"
    if platform in _LAUNCH_PLATFORMS or platform in _AEP_PLATFORMS:
        return "launch_hosted"
    return "hybrid"


def extract_script_urls_from_body(
    body: str,
    *,
    parent_url: str = "",
) -> List[str]:
    """Public helper for tests and callers that only need URL strings."""
    return _extract_script_urls(body, parent_url)


def is_http_script_url(url: str) -> bool:
    """True when *url* is a normalized http(s) URL."""
    return bool(_normalize_url(url))
