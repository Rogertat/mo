"""Canonical platform IDs and alias normalization (architecture §13.5)."""

from __future__ import annotations

from enum import Enum
from typing import FrozenSet, List, Optional, Sequence


class PlatformId(str, Enum):
    """Canonical platform identifiers used by PlatformRegistry and heal/audit entrypoints."""

    LAUNCH = "launch"
    GTM = "gtm"
    AEP_WEBSDK = "aep_websdk"


PLATFORM_LAUNCH = PlatformId.LAUNCH.value
PLATFORM_GTM = PlatformId.GTM.value
PLATFORM_AEP_WEBSDK = PlatformId.AEP_WEBSDK.value

CANONICAL_PLATFORM_IDS: FrozenSet[str] = frozenset(
    (PLATFORM_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK)
)

# Aliases → canonical (architecture §13.5 + existing audit/UI aliases).
PLATFORM_ID_ALIASES = {
    "adobe_launch": PLATFORM_LAUNCH,
    "adobe": PLATFORM_LAUNCH,
    "adobe_analytics": PLATFORM_LAUNCH,
    "aep": PLATFORM_AEP_WEBSDK,
    "websdk": PLATFORM_AEP_WEBSDK,
    "ga4": PLATFORM_GTM,
    "google_tag_manager": PLATFORM_GTM,
}


def normalize_platform_id(raw: Optional[str], *, default: str = PLATFORM_LAUNCH) -> str:
    """
    Normalize a platform / audit_type string to a canonical id.

    Returns a canonical id when ``raw`` is a known alias or already canonical.
    Unknown non-empty values are returned lowercased (callers validate).
    Empty / None uses ``default``.
    """
    if raw is None or str(raw).strip() == "":
        return default
    normalized = str(raw).strip().lower()
    if normalized in CANONICAL_PLATFORM_IDS:
        return normalized
    return PLATFORM_ID_ALIASES.get(normalized, normalized)


def is_canonical_platform_id(platform_id: str) -> bool:
    return normalize_platform_id(platform_id, default="") in CANONICAL_PLATFORM_IDS


def require_platform_id(raw: Optional[str]) -> str:
    """Normalize and raise ValueError if the result is not a canonical platform id."""
    normalized = normalize_platform_id(raw, default="")
    if normalized not in CANONICAL_PLATFORM_IDS:
        raise ValueError(
            f"Unsupported platform_id '{raw}'. Expected one of: "
            f"{', '.join(sorted(CANONICAL_PLATFORM_IDS))}"
        )
    return normalized


def coerce_canonical_platforms(
    platforms: Optional[Sequence[str]] = None,
    *,
    audit_type: Optional[str] = None,
) -> List[str]:
    """Build a deduped list of canonical platform ids (launch / gtm / aep_websdk).

    Prefers ``platforms`` entries; falls back to a single ``audit_type``.
    Aliases such as ``adobe_launch`` / ``aep`` / ``ga4`` are normalized.
    Unknown non-canonical values are skipped.
    """
    out: List[str] = []
    seen: set[str] = set()

    def _add(raw: Optional[str]) -> None:
        if raw is None or str(raw).strip() == "":
            return
        normalized = normalize_platform_id(str(raw), default="")
        if normalized not in CANONICAL_PLATFORM_IDS or normalized in seen:
            return
        seen.add(normalized)
        out.append(normalized)

    if platforms:
        for item in platforms:
            _add(str(item) if item is not None else None)
    if not out:
        _add(audit_type)
    return out


def infer_platform_from_technical_details(
    technical_details: Optional[dict] = None,
    *,
    default: Optional[str] = None,
) -> Optional[str]:
    """Infer canonical platform from audit technical_details when audit_type is missing.

    Used for Tag Scan rows that completed with ``tag_scan_status`` /
    ``tag_scan.mapping.platform`` but never stamped ``audit_type`` (older
    scheduled in-process path). Prefer explicit fields, then status prefix.
    """
    if not isinstance(technical_details, dict):
        return normalize_platform_id(default, default="") or None

    explicit = coerce_canonical_platforms(
        technical_details.get("platforms"),
        audit_type=technical_details.get("audit_type"),
    )
    if explicit:
        return explicit[0]

    tag_scan = technical_details.get("tag_scan")
    if isinstance(tag_scan, dict):
        mapping = tag_scan.get("mapping")
        if isinstance(mapping, dict):
            from_mapping = coerce_canonical_platforms(
                None, audit_type=mapping.get("platform")
            )
            if from_mapping:
                return from_mapping[0]
        parse = tag_scan.get("parse")
        if isinstance(parse, dict):
            if parse.get("gtm"):
                return PLATFORM_GTM
            if parse.get("aep") or parse.get("aep_websdk"):
                return PLATFORM_AEP_WEBSDK
            if parse.get("adobe_launch") or parse.get("launch"):
                return PLATFORM_LAUNCH

    status = str(
        technical_details.get("tag_scan_status")
        or (tag_scan.get("tag_scan_status") if isinstance(tag_scan, dict) else "")
        or ""
    ).strip().lower()
    if status.startswith("gtm_"):
        return PLATFORM_GTM
    if status.startswith("aep_"):
        return PLATFORM_AEP_WEBSDK
    if status.startswith("launch_"):
        return PLATFORM_LAUNCH

    if default is None:
        return None
    return normalize_platform_id(default)


def ensure_platform_fields_on_technical_details(
    technical_details: Optional[dict] = None,
    *,
    default: Optional[str] = None,
) -> dict:
    """Return a copy of technical_details with audit_type/platforms filled when missing."""
    technical = dict(technical_details or {})
    inferred = infer_platform_from_technical_details(technical, default=default)
    if not inferred:
        return technical
    technical["audit_type"] = inferred
    platforms = technical.get("platforms")
    if not isinstance(platforms, list) or not platforms:
        technical["platforms"] = [inferred]
    else:
        coerced = coerce_canonical_platforms(platforms, audit_type=inferred)
        technical["platforms"] = coerced or [inferred]
    return technical


def resolve_collection_platform_id(
    platforms: Optional[Sequence[str]] = None,
    *,
    audit_type: Optional[str] = None,
    default: str = PLATFORM_LAUNCH,
) -> str:
    """Resolve the platform id used for CDP / discovery collection.

    Uses the first canonical platform from ``platforms`` / ``audit_type``.
    Only falls back to ``default`` when no platform was provided.
    """
    coerced = coerce_canonical_platforms(platforms, audit_type=audit_type)
    if coerced:
        return coerced[0]
    return normalize_platform_id(default, default=PLATFORM_LAUNCH)
