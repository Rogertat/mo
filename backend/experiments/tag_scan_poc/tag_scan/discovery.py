"""Locate Adobe Launch / DTM public container URLs from a page or direct script URL."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import List, Optional
from urllib.parse import urljoin, urlparse

LAUNCH_SCRIPT_RE = re.compile(
    r"""(?P<url>https?://[^\s"'<>]*launch-(?P<library_id>[a-zA-Z0-9]+)"""
    r"""(?:-(?P<environment>[a-zA-Z0-9_-]+))?\.min\.js)""",
    re.IGNORECASE,
)

# Relative / absolute / protocol-relative Launch script references in HTML
LAUNCH_SRC_RE = re.compile(
    r"""(?P<prefix>(?:src|href)\s*=\s*["'])"""
    r"""(?P<path>[^"']*launch-[a-zA-Z0-9]+(?:-[a-zA-Z0-9_-]+)?\.min\.js)"""
    r"""(?P<suffix>["'])""",
    re.IGNORECASE,
)

DTM_SRC_RE = re.compile(
    r"""(?P<prefix>(?:src|href)\s*=\s*["'])"""
    r"""(?P<path>[^"']*satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js)"""
    r"""(?P<suffix>["'])""",
    re.IGNORECASE,
)

DTM_SCRIPT_RE = re.compile(
    r"""(?P<url>https?://[^\s"'<>]*satelliteLib-(?P<library_id>[a-zA-Z0-9]+)(?:\.min)?\.js)""",
    re.IGNORECASE,
)

LAUNCH_FILENAME_RE = re.compile(
    r"launch-([a-zA-Z0-9]+)(?:-([a-zA-Z0-9_-]+))?\.min\.js",
    re.IGNORECASE,
)


@dataclass
class ContainerRef:
    url: str
    library_id: str
    environment: Optional[str]
    container_type: str  # launch | dtm | unknown
    org_hint: str = ""
    property_hint: str = ""
    source: str = ""  # page_html | direct_url | local_file

    def to_dict(self) -> dict:
        return asdict(self)


def _path_hints(url: str) -> tuple[str, str]:
    segments = [s for s in (urlparse(url).path or "").split("/") if s]
    org = segments[-3] if len(segments) >= 3 else ""
    prop = segments[-2] if len(segments) >= 2 else ""
    return org, prop


def parse_launch_url(url: str, source: str = "direct_url") -> Optional[ContainerRef]:
    text = (url or "").strip()
    if not text:
        return None
    match = LAUNCH_FILENAME_RE.search(text)
    if not match:
        return None
    org, prop = _path_hints(text)
    return ContainerRef(
        url=text,
        library_id=match.group(1) or "",
        environment=(match.group(2) or None),
        container_type="launch",
        org_hint=org,
        property_hint=prop,
        source=source,
    )


def parse_dtm_url(url: str, source: str = "direct_url") -> Optional[ContainerRef]:
    text = (url or "").strip()
    match = re.search(r"satelliteLib-([a-zA-Z0-9]+)(?:\.min)?\.js", text, re.I)
    if not match:
        return None
    org, prop = _path_hints(text)
    return ContainerRef(
        url=text,
        library_id=match.group(1) or "",
        environment=None,
        container_type="dtm",
        org_hint=org,
        property_hint=prop,
        source=source,
    )


def discover_containers_in_html(html: str, base_url: str) -> List[ContainerRef]:
    """Extract Launch/DTM script URLs from HTML markup."""
    found: List[ContainerRef] = []
    seen: set[str] = set()

    def _add(raw_url: str, source: str = "page_html") -> None:
        absolute = urljoin(base_url, raw_url.strip())
        if absolute.startswith("//"):
            absolute = "https:" + absolute
        if absolute in seen:
            return
        ref = parse_launch_url(absolute, source=source) or parse_dtm_url(absolute, source=source)
        if ref is None:
            return
        seen.add(absolute)
        found.append(ref)

    for match in LAUNCH_SRC_RE.finditer(html or ""):
        _add(match.group("path"))

    for match in LAUNCH_SCRIPT_RE.finditer(html or ""):
        _add(match.group("url"))

    for match in DTM_SRC_RE.finditer(html or ""):
        _add(match.group("path"))

    for match in DTM_SCRIPT_RE.finditer(html or ""):
        _add(match.group("url"))

    return found


def resolve_input_target(url_or_path: str) -> tuple[str, str]:
    """
    Classify CLI input.

    Returns (kind, value) where kind is:
      - page_url
      - container_url
      - local_file
    """
    text = (url_or_path or "").strip()
    if not text:
        raise ValueError("Empty URL / path")

    lower = text.lower()
    if lower.startswith("http://") or lower.startswith("https://"):
        if LAUNCH_FILENAME_RE.search(text) or "satellitelib-" in lower:
            return "container_url", text
        return "page_url", text

    return "local_file", text
