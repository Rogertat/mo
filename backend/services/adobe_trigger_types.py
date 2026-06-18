"""Canonical Define Goals event_trigger_type vocabulary (instance-agnostic).

Maps explicit UI / XDR labels to stable tokens used for:
  - beacon_type selection (page → s.t, link → s.tl)
  - heal row ↔ metric matching
  - Launch rule intent validation

No regex normalization and no default fallbacks: missing or unknown values
must be corrected in Define Goals before deploy.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

# Lookup keys are str(value).strip().lower() — explicit aliases only.
TRIGGER_TYPE_ALIASES: Dict[str, str] = {
    # Page view (Adobe Send Beacon type=page / s.t)
    "pageload": "pageload",
    "page load": "pageload",
    "page-load": "pageload",
    "page_load": "pageload",
    "pageview": "pageload",
    "page view": "pageload",
    # Legacy non-pageload label (Adobe Send Beacon type=link / s.tl)
    "non-page load": "interaction",
    "non page load": "interaction",
    "non-page-load": "interaction",
    "non_page_load": "interaction",
    # Interaction triggers (link beacon)
    "click": "click",
    "focus": "focus",
    "submit": "submit",
    "blur": "blur",
    "change": "change",
    "scroll": "scroll",
    "mouseover": "mouseover",
}

PAGELOAD_CANONICAL = "pageload"
INTERACTION_CANONICAL = "interaction"

LINK_BEACON_TYPE = "link"
PAGE_BEACON_TYPE = "page"
CUSTOM_LINK_TYPE = "o"

__all__ = [
    "CUSTOM_LINK_TYPE",
    "INTERACTION_CANONICAL",
    "LINK_BEACON_TYPE",
    "PAGELOAD_CANONICAL",
    "PAGE_BEACON_TYPE",
    "TRIGGER_TYPE_ALIASES",
    "beacon_type_for_canonical_trigger",
    "beacon_type_for_trigger",
    "canonicalize_trigger_type",
    "is_pageload_canonical",
    "is_pageload_trigger",
    "list_supported_trigger_labels",
    "validate_goals_event_trigger_types",
]


def list_supported_trigger_labels() -> List[str]:
    """Human-readable labels accepted in Define Goals event_trigger_type."""
    return sorted(set(TRIGGER_TYPE_ALIASES.keys()))


def canonicalize_trigger_type(value: Any) -> Optional[str]:
    """Return canonical trigger token, or None when value is missing/unknown."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return TRIGGER_TYPE_ALIASES.get(text.lower())


def is_pageload_canonical(canonical: str) -> bool:
    return str(canonical or "").strip() == PAGELOAD_CANONICAL


def is_pageload_trigger(value: Any) -> bool:
    canonical = canonicalize_trigger_type(value)
    return is_pageload_canonical(canonical or "")


def beacon_type_for_canonical_trigger(canonical: str) -> str:
    """Map canonical trigger to Adobe Launch Send Beacon type."""
    if is_pageload_canonical(canonical):
        return PAGE_BEACON_TYPE
    return LINK_BEACON_TYPE


def beacon_type_for_trigger(value: Any) -> Optional[str]:
    canonical = canonicalize_trigger_type(value)
    if canonical is None:
        return None
    return beacon_type_for_canonical_trigger(canonical)


def _metric_events(metric: Dict[str, Any]) -> List[Dict[str, Any]]:
    events = metric.get("events") or []
    return [event for event in events if isinstance(event, dict)]


def validate_goals_event_trigger_types(goals: List[Any]) -> Optional[str]:
    """
    Return an error when any metric event lacks or uses an unknown event_trigger_type.
    """
    if not isinstance(goals, list):
        return None

    supported = ", ".join(list_supported_trigger_labels())

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        goal_name = str(goal.get("goal_name") or goal.get("name") or "goal")
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "kpi")
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    metric_name = str(
                        metric.get("metric_name") or metric.get("name") or "metric"
                    )
                    events = _metric_events(metric)
                    if not events:
                        continue
                    for event in events:
                        raw = event.get("event_trigger_type")
                        canonical = canonicalize_trigger_type(raw)
                        if canonical is None:
                            event_label = str(event.get("event_name") or "event")
                            raw_display = repr(raw) if raw is not None else "missing"
                            return (
                                f"Define Goals metric '{metric_name}' (KPI '{kpi_name}', "
                                f"goal '{goal_name}') event '{event_label}' has invalid "
                                f"event_trigger_type {raw_display}. "
                                f"Set an explicit value. Supported labels: {supported}"
                            )
    return None


def collect_canonical_trigger_types_from_goals(goals: List[Any]) -> Set[str]:
    """Collect canonical trigger tokens present in goals (for heal matching)."""
    tokens: Set[str] = set()
    if not isinstance(goals, list):
        return tokens
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    for event in _metric_events(metric):
                        canonical = canonicalize_trigger_type(event.get("event_trigger_type"))
                        if canonical:
                            tokens.add(canonical)
    return tokens
