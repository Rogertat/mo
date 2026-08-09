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
