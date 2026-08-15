"""Discover Adobe Launch / DTM container URLs from a page or direct script URL."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from .errors import InvalidInputError

LAUNCH_FILENAME_RE = re.compile(
    r"launch-([a-zA-Z0-9]+)(?:-([a-zA-Z0-9_-]+))?\.min\.js",
    re.IGNORECASE,
)
DTM_FILENAME_RE = re.compile(
    r"satelliteLib-([a-zA-Z0-9]+)(?:\.min)?\.js",
    re.IGNORECASE,
)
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


@dataclass
class ContainerRef:
    url: str
    library_id: str
    environment_token: Optional[str]
    container_type: str  # launch | dtm
    company_hint: str = ""
    property_hint: str = ""
    host: str = ""
    source: str = ""  # page_html | direct_url | local_file

    def to_dict(self) -> dict:
        return asdict(self)


def _path_hints(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url)
    segments = [s for s in (parsed.path or "").split("/") if s]
    company = segments[-3] if len(segments) >= 3 else ""
    prop = segments[-2] if len(segments) >= 2 else ""
    return company, prop, parsed.netloc or ""


def parse_launch_url(url: str, source: str = "direct_url") -> Optional[ContainerRef]:
    text = (url or "").strip()
    match = LAUNCH_FILENAME_RE.search(text)
    if not match:
        return None
    company, prop, host = _path_hints(text)
    return ContainerRef(
        url=text,
        library_id=match.group(1) or "",
        environment_token=(match.group(2) or None),
        container_type="launch",
        company_hint=company,
        property_hint=prop,
        host=host,
        source=source,
    )


def parse_dtm_url(url: str, source: str = "direct_url") -> Optional[ContainerRef]:
    text = (url or "").strip()
    match = DTM_FILENAME_RE.search(text)
    if not match:
        return None
    company, prop, host = _path_hints(text)
    return ContainerRef(
        url=text,
        library_id=match.group(1) or "",
        environment_token=None,
        container_type="dtm",
        company_hint=company,
        property_hint=prop,
        host=host,
        source=source,
    )


def discover_containers_in_html(html: str, base_url: str) -> List[ContainerRef]:
    found: List[ContainerRef] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        absolute = urljoin(base_url, (raw or "").strip())
        if absolute.startswith("//"):
            absolute = "https:" + absolute
        if absolute in seen:
            return
        ref = parse_launch_url(absolute, source="page_html") or parse_dtm_url(
            absolute, source="page_html"
        )
        if ref is None:
            return
        seen.add(absolute)
        found.append(ref)

    for pattern in (LAUNCH_SRC_RE, DTM_SRC_RE, LAUNCH_ABS_RE, DTM_ABS_RE):
        for match in pattern.finditer(html or ""):
            _add(match.group(1))

    return found


def resolve_input_target(url_or_path: str) -> tuple[str, str]:
    """
    Classify CLI input.

    Returns (kind, value): page_url | container_url | local_file
    """
    text = (url_or_path or "").strip()
    if not text:
        raise InvalidInputError(
            "Empty URL / path.",
            hint="Provide a page URL, launch-*.min.js URL, or local .js file.",
        )

    lower = text.lower()
    if lower.startswith("http://") or lower.startswith("https://"):
        if LAUNCH_FILENAME_RE.search(text) or DTM_FILENAME_RE.search(text):
            return "container_url", text
        return "page_url", text

    if lower.startswith("file:"):
        raise InvalidInputError(
            "file:// URLs are not supported as input.",
            hint="Pass a local filesystem path instead.",
        )

    return "local_file", text
