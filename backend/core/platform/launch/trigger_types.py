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
    "page-view": "pageload",
    "page_view": "pageload",
    "dom ready": "pageload",
    "dom-ready": "pageload",
    "domready": "pageload",
    "library loaded": "pageload",
    "library-loaded": "pageload",
    "libraryloaded": "pageload",
    "page top": "pageload",
    "page-top": "pageload",
    "page bottom": "pageload",
    "page-bottom": "pageload",
    # Legacy non-pageload label (Adobe Send Beacon type=link / s.tl)
    "non-page load": "interaction",
    "non page load": "interaction",
    "non-page-load": "interaction",
    "non_page_load": "interaction",
    "interaction": "interaction",
    # Interaction triggers (link beacon)
    "click": "click",
    "focus": "focus",
    "submit": "submit",
    "blur": "blur",
    "change": "change",
    "scroll": "scroll",
    # Hover family — mouseover / mouseenter canonicalize to hover
    "hover": "hover",
    "mouseover": "hover",
    "mouse over": "hover",
    "mouseenter": "hover",
    "mouse enter": "hover",
    # Form-field family (Focus/Blur/Change also accepted as distinct Define Goals labels)
    "form_field": "form_field",
    "form field": "form_field",
    "form-field": "form_field",
    # Media / viewport / time
    "media": "media",
    "video": "media",
    "viewport": "viewport",
    "enters viewport": "viewport",
    "enters-viewport": "viewport",
    "time": "time",
    "timer": "time",
    "time on page": "time",
    "time-on-page": "time",
    "time_on_page": "time",
    # Launch-specific module kinds
    "direct_call": "direct_call",
    "direct call": "direct_call",
    "direct-call": "direct_call",
    "data_element_change": "data_element_change",
    "data element change": "data_element_change",
    "data-element-changed": "data_element_change",
    "data element changed": "data_element_change",
    "history_change": "history_change",
    "history change": "history_change",
    "history-change": "history_change",
}

# Display labels emitted by Tag Scan draft builders — must round-trip via aliases.
DRAFT_TRIGGER_LABELS: Dict[str, str] = {
    "pageload": "Pageload",
    "interaction": "Non-Page Load",
    "click": "Click",
    "focus": "Focus",
    "blur": "Blur",
    "change": "Change",
    "form_field": "Form Field",
    "submit": "Submit",
    "scroll": "Scroll",
    "hover": "Hover",
    "media": "Media",
    "viewport": "Viewport",
    "time": "Time On Page",
    "direct_call": "Direct Call",
    "data_element_change": "Data Element Change",
    "history_change": "History Change",
}

# Equivalence sets for Tag Scan rule-kind matching (rule may emit any member).
TRIGGER_KIND_EQUIVALENTS: Dict[str, Set[str]] = {
    "hover": {"hover", "mouseover"},
    "form_field": {"form_field", "focus", "blur", "change"},
    "focus": {"form_field", "focus", "blur", "change"},
    "blur": {"form_field", "focus", "blur", "change"},
    "change": {"form_field", "focus", "blur", "change"},
    "pageload": {"pageload", "library_loaded"},
}

from core.constants.adobe_aep import (
    CUSTOM_LINK_TYPE,
    INTERACTION_CANONICAL,
    LINK_BEACON_TYPE,
    PAGELOAD_CANONICAL,
    PAGE_BEACON_TYPE,
)

PATH_ROOT_DEFAULT_TRIGGER_LABEL: Dict[str, str] = {
    "internalcampaign": "Click",
    "form": "Focus",
    "searches": "Click",
    "search": "Click",
    "scroll": "Scroll",
    "video": "Click",
    "page": "Page Load",
    # Hover inject uses the hover.* data-layer root (not clickInteraction).
    "hover": "Hover",
}

__all__ = [
    "CUSTOM_LINK_TYPE",
    "DRAFT_TRIGGER_LABELS",
    "INTERACTION_CANONICAL",
    "LINK_BEACON_TYPE",
    "PAGELOAD_CANONICAL",
    "PAGE_BEACON_TYPE",
    "PATH_ROOT_DEFAULT_TRIGGER_LABEL",
    "TRIGGER_KIND_EQUIVALENTS",
    "TRIGGER_TYPE_ALIASES",
    "beacon_type_for_canonical_trigger",
    "beacon_type_for_trigger",
    "canonicalize_trigger_type",
    "draft_trigger_label_for_canonical",
    "infer_event_trigger_type_label",
    "is_pageload_canonical",
    "is_pageload_trigger",
    "list_supported_trigger_labels",
    "normalize_goals_missing_event_trigger_types",
    "trigger_kinds_compatible",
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


def draft_trigger_label_for_canonical(canonical: str) -> str:
    """Human label for a canonical token; always round-trips via canonicalize."""
    key = str(canonical or "").strip().lower()
    if key in DRAFT_TRIGGER_LABELS:
        return DRAFT_TRIGGER_LABELS[key]
    return DRAFT_TRIGGER_LABELS.get("click", "Click")


def trigger_kinds_compatible(expected: str, rule_kinds: Set[str]) -> bool:
    """True when expected canonical trigger is satisfied by inferred rule kinds."""
    want = str(expected or "").strip().lower()
    if not want:
        return False
    accepted = TRIGGER_KIND_EQUIVALENTS.get(want, {want})
    return bool(accepted & set(rule_kinds or set()))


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


def _read_data_layer_paths(node: Any) -> List[str]:
    if not isinstance(node, dict):
        return []
    paths: List[str] = []
    for key in ("data_layer_path", "datalayer_path", "data_layer_paths", "datalayer_paths"):
        raw = node.get(key)
        if isinstance(raw, str):
            trimmed = raw.strip()
            if trimmed:
                paths.append(trimmed)
            continue
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, str):
                    trimmed = entry.strip()
                    if trimmed:
                        paths.append(trimmed)
    return paths


def _path_root(path: str) -> str:
    return str(path or "").split(".", 1)[0].strip().lower()


def _collect_metric_path_roots(metric: Dict[str, Any], kpi: Dict[str, Any]) -> Set[str]:
    roots: Set[str] = set()
    for event in _metric_events(metric):
        for path in _read_data_layer_paths(event):
            root = _path_root(path)
            if root:
                roots.add(root)
    for dimension in kpi.get("dimensions") or []:
        if not isinstance(dimension, dict):
            continue
        for evar in dimension.get("evars") or []:
            if not isinstance(evar, dict):
                continue
            for path in _read_data_layer_paths(evar):
                root = _path_root(path)
                if root:
                    roots.add(root)
    return roots


def _infer_from_datalayer_event_name(metric: Dict[str, Any], event: Dict[str, Any]) -> Optional[str]:
    candidates = [
        event.get("datalayer_event_name"),
        event.get("event_datalayer_event_name"),
        metric.get("datalayer_event_name"),
    ]
    for raw in candidates:
        text = str(raw or "").strip().lower()
        if not text:
            continue
        if "scroll" in text:
            return "Scroll"
        if "hover" in text:
            return "Hover"
        if "click" in text:
            return "Click"
        if any(token in text for token in ("pageload", "pageview", "page_load", "page-view", "page load")):
            return "Page Load"
        if any(token in text for token in ("formstart", "form_start", "formfocus")):
            return "Focus"
        if any(token in text for token in ("formsubmit", "form_submit")):
            return "Submit"
    return None


def infer_event_trigger_type_label(
    metric: Dict[str, Any],
    event: Dict[str, Any],
    *,
    kpi: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Infer a supported Define Goals trigger label from explicit data-layer contract fields."""
    kpi_node = kpi if isinstance(kpi, dict) else {}
    for root in sorted(_collect_metric_path_roots(metric, kpi_node)):
        label = PATH_ROOT_DEFAULT_TRIGGER_LABEL.get(root)
        if label:
            return label
    return _infer_from_datalayer_event_name(metric, event)


def normalize_goals_missing_event_trigger_types(goals: List[Any]) -> int:
    """Fill missing event_trigger_type values from data-layer path roots / event names."""
    if not isinstance(goals, list):
        return 0

    fixed = 0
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
                        if canonicalize_trigger_type(event.get("event_trigger_type")):
                            continue
                        label = infer_event_trigger_type_label(metric, event, kpi=kpi)
                        if not label:
                            continue
                        event["event_trigger_type"] = label
                        fixed += 1
    return fixed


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
