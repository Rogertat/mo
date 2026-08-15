"""Audit-time Data Layer event logging for every scenario."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from core.heal.launch.core.metrics_matcher import find_matching_metric_for_row, list_metric_specs_from_goals
from core.contract.datalayer_event_matcher import filter_pushes_matching_event_key
from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT

logger = logging.getLogger(__name__)


def resolve_goals_from_payload(project_data: Any) -> List[Any]:
    """Resolve goals[] from saved complete-details payloads."""
    if not isinstance(project_data, dict):
        return []

    goals = project_data.get("goals")
    if isinstance(goals, list):
        return goals

    for key in ("details", "project_data", "projectData"):
        nested = project_data.get(key)
        if isinstance(nested, dict) and isinstance(nested.get("goals"), list):
            return nested["goals"]
    return []


def load_active_project_goals(project_id: Optional[int]) -> List[Any]:
    """Load active Define Goals for a project (best effort)."""
    if not project_id:
        return []
    try:
        from sqlmodel import Session, select

        from database import engine
        from models import ProjectCompleteDetailsDB

        with Session(engine) as session:
            row = session.exec(
                select(ProjectCompleteDetailsDB)
                .where(ProjectCompleteDetailsDB.project_id == project_id)
                .where(ProjectCompleteDetailsDB.is_active == True)  # noqa: E712
                .order_by(ProjectCompleteDetailsDB.updated_date.desc())
            ).first()
            if not row or not row.project_data:
                return []
            return resolve_goals_from_payload(row.project_data)
    except Exception as exc:
        logger.debug("Failed to load project goals for data layer audit logging: %s", exc)
        return []


def project_requires_data_layer_capture(goals: List[Any]) -> bool:
    """True when Define Goals maps at least one datalayer_event_name for auditing."""
    specs = list_metric_specs_from_goals(goals)
    return any(str(spec.get("event_name") or "").strip() for spec in specs)


def _scenario_row(scenario: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "scenario_id": scenario.get("scenario_id"),
        "category": scenario.get("scenario_title") or "",
        "scenario_title": scenario.get("scenario_title") or "",
    }


def _read_trigger_type_display(spec: Dict[str, Any]) -> str:
    metric = spec.get("metric") if isinstance(spec.get("metric"), dict) else {}
    for event in metric.get("events") or []:
        if not isinstance(event, dict):
            continue
        raw = event.get("event_trigger_type")
        if raw is not None and str(raw).strip():
            return str(raw).strip()
    return "Unknown"


def _infer_trigger_type_for_scenario(
    scenario: Dict[str, Any],
    matched_spec: Optional[Dict[str, Any]],
) -> str:
    if matched_spec:
        return _read_trigger_type_display(matched_spec)
    filter_key = str(scenario.get("interaction_filter_key") or "").strip().lower()
    if filter_key == "scroll" or filter_key.startswith("scroll") or "scroll" in filter_key:
        return "Scroll"
    if filter_key.startswith("hover"):
        return "Hover"
    if filter_key == "form" or filter_key.startswith("form"):
        return "Form"
    if filter_key in {"page_load", "pageload"} or filter_key.startswith("page_"):
        return "Page Load"
    return "Click"


def _scroll_subtype_label(filter_key: str) -> str:
    return " ".join(part.capitalize() for part in str(filter_key or "").strip().lower().split("_"))


def _is_scroll_subtype_filter_key(filter_key: str) -> bool:
    key = str(filter_key or "").strip().lower()
    return bool(key) and key != "scroll" and ("scroll" in key or key.endswith("_scroll"))


def _push_matches_scroll_subtype(push: Dict[str, Any], filter_key: str) -> bool:
    scroll = push.get("scroll")
    if not isinstance(scroll, dict):
        return False
    subtype = str(scroll.get("subtype") or "").strip().lower()
    if not subtype:
        return False
    key = str(filter_key or "").strip().lower()
    label = _scroll_subtype_label(key).lower()
    normalized = subtype.replace(" ", "_")
    return normalized == key or subtype == label


def _filter_pushes_for_scenario_subtype(
    pushes: List[Dict[str, Any]],
    filter_key: str,
) -> List[Dict[str, Any]]:
    if not _is_scroll_subtype_filter_key(filter_key):
        return pushes
    matched = [
        push
        for push in pushes
        if isinstance(push, dict) and _push_matches_scroll_subtype(push, filter_key)
    ]
    return matched


def _observed_event_names(pushes: List[Dict[str, Any]]) -> List[str]:
    observed: List[str] = []
    for push in pushes:
        if not isinstance(push, dict):
            continue
        for key in ("event", "eventKey", "eventName"):
            value = str(push.get(key) or "").strip()
            if value and value not in observed:
                observed.append(value)
    return observed


def _format_payload(payload: Dict[str, Any]) -> str:
    try:
        text = json.dumps(payload, default=str, ensure_ascii=False)
    except Exception:
        return "(unavailable)"
    if len(text) > 500:
        return text[:497] + "..."
    return text


def format_data_layer_audit_log(
    scenario: Dict[str, Any],
    *,
    pushes: List[Dict[str, Any]],
    metric_specs: List[Dict[str, Any]],
) -> List[str]:
    """Build human-readable audit log lines for one scenario."""
    from core.contract.goal_generator_from_observed import (
        select_site_interaction_push,
        _event_name_from_push,
    )

    scenario_id = str(scenario.get("scenario_id") or "unknown")

    # Site-crawled event only — no blueprint / Define Goals event-name fallback.
    expected = ""
    expected_paths: List[str] = []
    site_push = None
    lines_prefix_note: Optional[str] = None
    filter_key = str(scenario.get("interaction_filter_key") or "").strip()

    expected_contract = scenario.get("expected_contract")
    if isinstance(expected_contract, dict):
        # Paths from scenario contract are fine; event name must still come from site.
        expected_paths = list(expected_contract.get("required_field_paths") or [])
        if not filter_key:
            filter_key = str(
                expected_contract.get("interaction_filter_key") or ""
            ).strip()

    observed_on_scenario = scenario.get("observed_contract")
    if isinstance(observed_on_scenario, dict):
        site_push = select_site_interaction_push(
            list(observed_on_scenario.get("datalayer_pushes") or []),
            interaction_filter_key=filter_key,
        )
    if site_push is None:
        site_push = select_site_interaction_push(
            pushes, interaction_filter_key=filter_key
        )
    if site_push is not None and _is_scroll_subtype_filter_key(filter_key):
        if not _push_matches_scroll_subtype(site_push, filter_key):
            subtype_pushes = _filter_pushes_for_scenario_subtype(pushes, filter_key)
            site_push = subtype_pushes[-1] if subtype_pushes else None
    if site_push is not None:
        site_event = _event_name_from_push(site_push)
        if site_event:
            expected = site_event
            lines_prefix_note = f"* Event source: crawled from site ('{site_event}')"

    # Field paths may still come from a matched metric; never invent expected event.
    matched = find_matching_metric_for_row(metric_specs, _scenario_row(scenario))
    if not expected_paths and matched:
        expected_paths = list(dict.fromkeys((matched or {}).get("event_paths") or []))

    if not expected:
        return [
            "Data Layer Event Not Found:",
            f"* Expected Event Name: {expected or '(not configured)'}",
            (
                "* Reason: No site data-layer interaction event was captured and no "
                f"Define Goals metric is mapped to scenario '{scenario_id}'."
            ),
        ]

    matching_pushes = filter_pushes_matching_event_key(
        pushes,
        expected,
        event_paths=list(dict.fromkeys(expected_paths or (matched or {}).get("event_paths") or [])),
        interaction_filter_key=filter_key or None,
    )
    matching_pushes = _filter_pushes_for_scenario_subtype(matching_pushes, filter_key)
    trigger_type = _infer_trigger_type_for_scenario(scenario, matched)
    paths = list(dict.fromkeys(expected_paths or (matched or {}).get("event_paths") or []))
    path_label = ", ".join(paths) if paths else "(from site push)"

    if matching_pushes:
        lines = [
            "Data Layer Event Found:",
            f"* Event Name: {expected}",
        ]
        if lines_prefix_note:
            lines.append(lines_prefix_note)
        lines.extend(
            [
                f"* Trigger Type: {trigger_type}",
                f"* Data Layer Path: {path_label}",
            ]
        )
        payload = matching_pushes[-1]
        lines.append(f"* Event Payload: {_format_payload(payload)}")
        return lines

    observed = _observed_event_names(pushes)
    if not pushes:
        reason = (
            "No matching event was detected in the Data Layer during the audit. "
            "No Data Layer pushes were captured — verify adobeDataLayer/dataLayer is "
            "initialized and events fire for this scenario."
        )
    elif observed:
        reason = (
            f"No matching event was detected in the Data Layer during the audit. "
            f"Expected '{expected}' but observed: {', '.join(observed[:8])}."
        )
    else:
        reason = "No matching event was detected in the Data Layer during the audit."

    lines = [
        "Data Layer Event Not Found:",
        f"* Expected Event Name: {expected}",
    ]
    if lines_prefix_note:
        lines.append(lines_prefix_note)
    lines.append(f"* Reason: {reason}")
    return lines


def log_scenario_data_layer_details(
    audit_logger: Any,
    scenario: Dict[str, Any],
    pushes: List[Dict[str, Any]],
    goals: List[Any],
) -> None:
    """Write Data Layer found/not-found details for one scenario to audit logs."""
    specs = list_metric_specs_from_goals(goals)
    lines = format_data_layer_audit_log(scenario, pushes=pushes, metric_specs=specs)
    scenario_id = str(scenario.get("scenario_id") or "unknown")
    audit_logger.info(f"Data Layer audit — scenario: {scenario_id}")
    for line in lines:
        audit_logger.info(line, {"scenario_id": scenario_id, "data_layer_audit": True})


def log_all_scenarios_data_layer_details(
    audit_logger: Any,
    scenarios: List[Dict[str, Any]],
    pushes: List[Dict[str, Any]],
    goals: List[Any],
) -> None:
    """Log Data Layer event details for every audit scenario."""
    if not scenarios:
        return
    audit_logger.info(
        f"Logging Data Layer event details for {len(scenarios)} scenario(s)",
        {"data_layer_audit": True, "scenario_count": len(scenarios)},
    )
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            continue
        log_scenario_data_layer_details(audit_logger, scenario, pushes, goals)
