"""Recover Adobe Tags property name and domains from Turbine public builds."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List

from .js_extract import extract_balanced, find_assignment_start

PROPERTY_BLOCK_RE = re.compile(
    r"""(?<![A-Za-z0-9_])property\s*[:=]\s*\{""",
)
COMPANY_BLOCK_RE = re.compile(
    r"""(?<![A-Za-z0-9_])company\s*[:=]\s*\{""",
)


@dataclass
class PropertyMetadata:
    property_name: str = ""
    property_id: str = ""
    domains: List[str] = field(default_factory=list)
    company_org_id: str = ""
    confidence: str = "low"
    source_hint: str = "turbine.property"

    def to_dict(self) -> dict:
        return asdict(self)


def _string_field(block: str, key: str) -> str:
    match = re.search(
        rf"""(?:^|[,{{\s]){re.escape(key)}\s*:\s*["']([^"']*)["']""",
        block,
    )
    return match.group(1).strip() if match else ""


def _extract_domains(block: str) -> List[str]:
    start = find_assignment_start(block, "domains")
    if start is None:
        return []
    array_lit = extract_balanced(block, start)
    if not array_lit:
        return []
    domains = re.findall(r"""["']([^"']+)["']""", array_lit)
    # Preserve order, drop duplicates
    seen: set[str] = set()
    out: List[str] = []
    for domain in domains:
        d = domain.strip()
        if d and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def _extract_company_org_id(text: str) -> str:
    match = COMPANY_BLOCK_RE.search(text or "")
    if not match:
        return ""
    block = extract_balanced(text, match.end() - 1)
    if not block:
        return ""
    return _string_field(block, "orgId")


def extract_property_metadata(text: str) -> PropertyMetadata:
    """Parse `property:{name, settings:{domains:[...]}}` from a Launch build."""
    body = text or ""
    meta = PropertyMetadata()
    match = PROPERTY_BLOCK_RE.search(body)
    if not match:
        meta.source_hint = "not_found"
        return meta

    block = extract_balanced(body, match.end() - 1)
    if not block:
        meta.source_hint = "parse_failed"
        return meta

    meta.property_name = _string_field(block, "name")
    meta.property_id = _string_field(block, "id")
    meta.domains = _extract_domains(block)
    meta.company_org_id = _extract_company_org_id(body)

    if meta.property_name and meta.domains:
        meta.confidence = "high"
    elif meta.property_name or meta.domains:
        meta.confidence = "medium"
    else:
        meta.confidence = "low"
    return meta
