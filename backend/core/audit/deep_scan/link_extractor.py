"""Extract rendered / static hyperlinks for Deep Scan discovery."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Iterable, List, Set
from urllib.parse import urljoin


class _HrefCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []
        self.canonicals: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attr_map = {k.lower(): v for k, v in attrs if k}
        if tag.lower() == "a":
            href = attr_map.get("href")
            if href:
                self.hrefs.append(str(href).strip())
        if tag.lower() == "link":
            rel = str(attr_map.get("rel") or "").lower()
            href = attr_map.get("href")
            if href and "canonical" in rel:
                self.canonicals.append(str(href).strip())


_JS_ROUTE_HINT = re.compile(
    r"""(?:href|to|path)\s*[:=]\s*['"](/[^'"]+)['"]""",
    re.IGNORECASE,
)


def extract_links_from_html(html: str, *, base_url: str) -> list[str]:
    """Parse anchor/canonical hrefs and resolve them against ``base_url``."""
    if not html:
        return []
    parser = _HrefCollector()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        # Fall through with whatever was collected.
        pass

    found: list[str] = []
    seen: Set[str] = set()
    for raw in [*parser.canonicals, *parser.hrefs]:
        if not raw or raw.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        absolute = urljoin(base_url, raw)
        if absolute in seen:
            continue
        seen.add(absolute)
        found.append(absolute)
    return found


def extract_js_route_hints(html: str, *, base_url: str) -> list[str]:
    """Best-effort extraction of path-like strings from inline JS (SPA hints)."""
    if not html:
        return []
    found: list[str] = []
    seen: Set[str] = set()
    for match in _JS_ROUTE_HINT.finditer(html):
        path = match.group(1)
        absolute = urljoin(base_url, path)
        if absolute in seen:
            continue
        seen.add(absolute)
        found.append(absolute)
    return found


def merge_link_sources(*groups: Iterable[str]) -> list[str]:
    """Dedupe link groups while preserving order."""
    seen: Set[str] = set()
    out: List[str] = []
    for group in groups:
        for item in group:
            value = str(item or "").strip()
            if not value or value in seen:
                continue
            seen.add(value)
            out.append(value)
    return out
