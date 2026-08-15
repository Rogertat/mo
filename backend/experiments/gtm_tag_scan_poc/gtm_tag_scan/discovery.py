"""Discover Google Tag Manager gtm.js URLs from a page or direct script URL."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import List, Optional
from urllib.parse import parse_qs, urljoin, urlparse

from .errors import InvalidInputError

GTM_CONTAINER_RE = re.compile(r"GTM-[A-Z0-9]+", re.IGNORECASE)
GTM_FILENAME_RE = re.compile(r"gtm\.js", re.IGNORECASE)
GTM_LOCAL_FILE_RE = re.compile(r"gtm[-_].*\.js", re.IGNORECASE)
GTM_SRC_RE = re.compile(
    r"""(?:src|href)\s*=\s*["']([^"']*gtm\.js[^"']*)["']""",
    re.IGNORECASE,
)
GTM_ABS_RE = re.compile(
    r"""(https?://[^\s"'<>]*gtm\.js\?[^\s"'<>]*)""",
    re.IGNORECASE,
)
GTM_NOSCRIPT_RE = re.compile(
    r"""googletagmanager\.com/ns\.html\?id=(GTM-[A-Z0-9]+)""",
    re.IGNORECASE,
)
# Standard GTM bootstrap: })(window,document,'script','dataLayer','GTM-XXXX');
GTM_EMBED_RE = re.compile(
    r"""document\s*,\s*['"]script['"]\s*,\s*['"][^'"]+['"]\s*,\s*['"](GTM-[A-Z0-9]+)['"]\s*\)""",
    re.IGNORECASE,
)
GTM_CANONICAL_HOST = "www.googletagmanager.com"


@dataclass
class ContainerRef:
    url: str
    container_id: str
    host: str = ""
    source: str = ""  # page_html | direct_url | local_file

    def to_dict(self) -> dict:
        return asdict(self)


def canonical_gtm_url(container_id: str) -> str:
    return f"https://{GTM_CANONICAL_HOST}/gtm.js?id={container_id.upper()}"


def _container_id_from_url(url: str) -> str:
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    for key in ("id", "gtm"):
        if key in params and params[key]:
            match = GTM_CONTAINER_RE.search(params[key][0])
            if match:
                return match.group(0).upper()
    match = GTM_CONTAINER_RE.search(url)
    return match.group(0).upper() if match else ""


def _gtm_url_missing_id(url: str) -> bool:
    """True when gtm.js URL has an empty or missing container id (dynamic embed fragment)."""
    if "gtm.js" not in (urlparse(url).path or "").lower():
        return False
    params = parse_qs(urlparse(url).query)
    id_val = (params.get("id") or [""])[0].strip()
    return not id_val or not GTM_CONTAINER_RE.search(id_val)


def parse_gtm_url(url: str, source: str = "direct_url") -> Optional[ContainerRef]:
    text = (url or "").strip()
    is_gtm_file = bool(
        GTM_FILENAME_RE.search(text) or GTM_LOCAL_FILE_RE.search(text)
    )
    if not is_gtm_file:
        return None
    container_id = _container_id_from_url(text)
    if not container_id:
        match = GTM_CONTAINER_RE.search(text)
        container_id = match.group(0).upper() if match else ""
    fetch_url = canonical_gtm_url(container_id) if container_id else text
    if container_id and _gtm_url_missing_id(text):
        source = f"{source}_canonicalized"
    return ContainerRef(
        url=fetch_url,
        container_id=container_id,
        host=urlparse(fetch_url).netloc or GTM_CANONICAL_HOST,
        source=source,
    )


def discover_containers_in_html(html: str, base_url: str) -> List[ContainerRef]:
    found: List[ContainerRef] = []
    seen_ids: set[str] = set()
    body = html or ""

    def _record(container_id: str, *, source: str) -> None:
        cid = container_id.upper()
        if not cid or cid in seen_ids:
            return
        seen_ids.add(cid)
        found.append(
            ContainerRef(
                url=canonical_gtm_url(cid),
                container_id=cid,
                host=GTM_CANONICAL_HOST,
                source=source,
            )
        )

    # Most reliable: standard GTM IIFE embed ends with container id literal.
    for match in GTM_EMBED_RE.finditer(body):
        _record(match.group(1), source="page_html_embed")

    # noscript iframe
    for match in GTM_NOSCRIPT_RE.finditer(body):
        _record(match.group(1), source="page_html_noscript")

    # Literal gtm.js URLs in HTML (skip dynamic fragments like gtm.js?id='+i)
    for pattern in (GTM_SRC_RE, GTM_ABS_RE):
        for match in pattern.finditer(body):
            absolute = urljoin(base_url, match.group(1).strip())
            if absolute.startswith("//"):
                absolute = "https:" + absolute
            if _gtm_url_missing_id(absolute):
                continue
            container_id = _container_id_from_url(absolute)
            if container_id:
                _record(container_id, source="page_html")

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
            hint="Provide a page URL, gtm.js?id=GTM-XXXX URL, or local .js file.",
        )

    lower = text.lower()
    if lower.startswith("http://") or lower.startswith("https://"):
        if GTM_FILENAME_RE.search(text):
            return "container_url", text
        return "page_url", text

    if lower.endswith(".js") and (
        GTM_FILENAME_RE.search(text) or GTM_LOCAL_FILE_RE.search(text)
    ):
        return "local_file", text

    if lower.startswith("file:"):
        raise InvalidInputError(
            "file:// URLs are not supported as input.",
            hint="Pass a local filesystem path instead.",
        )

    return "local_file", text
