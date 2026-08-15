"""Recover GTM container identity and GA4 measurement hints from gtm.js."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List
from urllib.parse import parse_qs, urlparse

GTM_ID_RE = re.compile(r"GTM-[A-Z0-9]+", re.IGNORECASE)
GA4_ID_RE = re.compile(r"\bG-[A-Z0-9]+\b")
UA_ID_RE = re.compile(r"\bUA-\d+-\d+\b")
VERSION_RE = re.compile(r"""["']version["']\s*:\s*["']([^"']+)["']""")
BLOB_CONTAINER_RE = re.compile(r"""["']10["']\s*:\s*["'](GTM-[A-Z0-9]+)["']""", re.IGNORECASE)


@dataclass
class ContainerMetadata:
    container_id: str = ""
    container_version: str = ""
    measurement_ids: List[str] = field(default_factory=list)
    ua_ids: List[str] = field(default_factory=list)
    data_layer_name: str = "dataLayer"
    confidence: str = "low"
    source_hint: str = "gtm.resource"

    def to_dict(self) -> dict:
        return asdict(self)


def _unique(items: List[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def extract_container_metadata(text: str, *, url: str = "") -> ContainerMetadata:
    """Parse container id, version, and measurement ids from a gtm.js build."""
    body = text or ""
    meta = ContainerMetadata()

    if url:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        for key in ("id", "gtm"):
            if key in params and params[key]:
                match = GTM_ID_RE.search(params[key][0])
                if match:
                    meta.container_id = match.group(0).upper()
                    break

    if not meta.container_id:
        blob_match = BLOB_CONTAINER_RE.search(body)
        if blob_match:
            meta.container_id = blob_match.group(1).upper()
            meta.source_hint = "gtm.blob"

    if not meta.container_id:
        match = GTM_ID_RE.search(body[:50000])
        if match:
            meta.container_id = match.group(0).upper()
            meta.source_hint = "gtm.inline"

    version_match = VERSION_RE.search(body)
    if version_match:
        meta.container_version = version_match.group(1).strip()

    meta.measurement_ids = _unique(GA4_ID_RE.findall(body))
    meta.ua_ids = _unique(UA_ID_RE.findall(body))

    dl_match = re.search(r"""["']19["']\s*:\s*["']([^"']+)["']""", body)
    if dl_match and dl_match.group(1):
        meta.data_layer_name = dl_match.group(1)

    if meta.container_id and meta.container_version:
        meta.confidence = "high"
    elif meta.container_id:
        meta.confidence = "medium"
    else:
        meta.confidence = "low"
    return meta
