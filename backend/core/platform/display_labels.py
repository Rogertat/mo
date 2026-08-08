"""User-facing platform labels and discovery collapse rules.

Internal artifact IDs (``adobe_launch``, ``aep_launch_hosted``, …) stay in
parsers and DB payloads. Use these helpers for logs, recommendations, and
API display fields.
"""

from __future__ import annotations

from typing import Iterable, List, Optional, Set


LABEL_ADOBE_LAUNCH = "Adobe Launch"

# Canonical display keys returned by platforms_for_user_display.
DISPLAY_AEP = "aep"
DISPLAY_LAUNCH = "launch"
DISPLAY_GTM = "gtm"

_AEP_INTERNAL = frozenset(
    {
        "aep",
        "aep_websdk",
        "aep_launch_hosted",
        "aep_standalone",
    }
)
_LAUNCH_INTERNAL = frozenset({"adobe_launch", "adobe_dtm", "launch"})
_GTM_INTERNAL = frozenset({"gtm", "google_tag_manager"})

PLATFORM_DISPLAY_LABELS = {
    DISPLAY_AEP: "AEP",
    DISPLAY_LAUNCH: LABEL_ADOBE_LAUNCH,
    DISPLAY_GTM: "GTM",
    "aep_websdk": "AEP",
    "adobe_launch": LABEL_ADOBE_LAUNCH,
    "adobe_dtm": "Adobe DTM",
}

_PARSER_PLATFORM_LABELS = {
    "aep": "AEP",
    "gtm": "GTM",
    "launch": LABEL_ADOBE_LAUNCH,
}


def _normalize_audit_context(raw: Optional[str]) -> Optional[str]:
    value = str(raw or "").strip().lower().replace("-", "_")
    if not value:
        return None
    if value in _AEP_INTERNAL:
        return DISPLAY_AEP
    if value in _GTM_INTERNAL:
        return DISPLAY_GTM
    if value in _LAUNCH_INTERNAL:
        return DISPLAY_LAUNCH
    return value


def platforms_for_user_display(
    platforms: Iterable[str],
    *,
    audit_context: Optional[str] = None,
) -> List[str]:
    """
    Collapse internal discovery IDs to user-facing platform keys.

    When the audit context is AEP (or AEP artifacts were detected),
    Launch-hosted artifacts are reported as ``aep`` rather than ``launch``.
    """
    raw: Set[str] = {
        str(p).strip().lower() for p in platforms if str(p or "").strip()
    }
    ctx = _normalize_audit_context(audit_context)
    is_aep_context = ctx == DISPLAY_AEP or bool(raw & _AEP_INTERNAL)

    display: Set[str] = set()
    for platform in raw:
        if platform in _AEP_INTERNAL:
            display.add(DISPLAY_AEP)
        elif platform in _LAUNCH_INTERNAL and is_aep_context:
            display.add(DISPLAY_AEP)
        elif platform in _LAUNCH_INTERNAL:
            display.add(DISPLAY_LAUNCH)
        elif platform in _GTM_INTERNAL:
            display.add(DISPLAY_GTM)
        else:
            display.add(platform)

    order = {DISPLAY_AEP: 0, DISPLAY_LAUNCH: 1, DISPLAY_GTM: 2}
    return sorted(display, key=lambda key: (order.get(key, 99), key))


def platform_display_label(platform_key: str) -> str:
    key = str(platform_key or "").strip().lower()
    return PLATFORM_DISPLAY_LABELS.get(key, key or "unknown")


def format_platforms_for_log(
    platforms: Iterable[str],
    *,
    audit_context: Optional[str] = None,
) -> List[str]:
    """Human labels for log lines (e.g. ``['AEP', 'GTM']``)."""
    return [
        platform_display_label(key)
        for key in platforms_for_user_display(
            platforms,
            audit_context=audit_context,
        )
    ]


def parser_platform_label(parser_platform: Optional[str]) -> str:
    key = str(parser_platform or "launch").strip().lower()
    return _PARSER_PLATFORM_LABELS.get(key, platform_display_label(key))
