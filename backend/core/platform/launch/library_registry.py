"""Parse Adobe Launch script URLs into structured library records."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

LAUNCH_SCRIPT_RE = re.compile(
    r"launch-([a-zA-Z0-9]+)(?:-([a-zA-Z0-9_-]+))?\.min\.js",
    re.IGNORECASE,
)
DTM_SCRIPT_RE = re.compile(
    r"satelliteLib-([a-zA-Z0-9]+)(?:\.min)?\.js",
    re.IGNORECASE,
)


def _path_segments(url: str) -> List[str]:
    parsed = urlparse(str(url or ""))
    return [segment for segment in (parsed.path or "").split("/") if segment]


def is_launch_script_url(url: str) -> bool:
    """True when URL is an Adobe Launch container script (any environment)."""
    return parse_launch_library_url(url) is not None


def parse_launch_library_url(url: str) -> Optional[Dict[str, Any]]:
    """Return a launch library record when the URL is a Launch container script."""
    url_text = str(url or "").strip()
    if not url_text:
        return None

    match = LAUNCH_SCRIPT_RE.search(url_text)
    if not match:
        return None

    segments = _path_segments(url_text)
    org_hint = segments[-3] if len(segments) >= 3 else ""
    property_hint = segments[-2] if len(segments) >= 2 else ""
    library_id = match.group(1) or ""
    environment = (match.group(2) or "").strip() or None

    name = f"launch-{library_id}"
    if environment:
        name = f"{name}-{environment}"

    return {
        "url": url_text,
        "library_id": library_id,
        "environment": environment,
        "org_hint": org_hint,
        "property_hint": property_hint,
        "container_type": "launch",
        "name": name,
    }


def parse_dtm_library_url(url: str) -> Optional[Dict[str, Any]]:
    """Return a DTM satelliteLib record when applicable."""
    url_text = str(url or "").strip()
    match = DTM_SCRIPT_RE.search(url_text)
    if not match:
        return None
    segments = _path_segments(url_text)
    return {
        "url": url_text,
        "library_id": match.group(1) or "",
        "environment": None,
        "org_hint": segments[-3] if len(segments) >= 3 else "",
        "property_hint": segments[-2] if len(segments) >= 2 else "",
        "container_type": "dtm",
        "name": f"satelliteLib-{match.group(1)}",
    }


def build_launch_libraries_from_urls(urls: List[str]) -> List[Dict[str, Any]]:
    """Dedupe Launch/DTM script URLs into structured library records."""
    libraries: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for url in urls or []:
        record = parse_launch_library_url(url) or parse_dtm_library_url(url)
        if record is None:
            continue
        key = str(record.get("url") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        libraries.append(record)

    return libraries
