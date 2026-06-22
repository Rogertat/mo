"""Audit-time Data Layer event logging for every scenario."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from services.adobe_heal_metrics import find_matching_metric_for_row, list_metric_specs_from_goals
from services.adobe_heal_runtime_proof import push_matches_event_key

logger = logging.getLogger(__name__)

AUDIT_DATA_LAYER_HOOK_SCRIPT = """
() => {
  window.__healProofPushes = window.__healProofPushes || [];
  const hookPush = (target) => {
    if (!target || typeof target.push !== "function" || target.__healProofHooked) return;
    const original = target.push.bind(target);
    target.push = function (...args) {
      try {
        const payload = args[0];
        if (payload && typeof payload === "object") {
          window.__healProofPushes.push(JSON.parse(JSON.stringify(payload)));
        }
      } catch (e) {}
      return original(...args);
    };
    target.__healProofHooked = true;
  };
  hookPush(window.adobeDataLayer);
  hookPush(window.dataLayer);
  hookPush(window.digitalData);
  for (const target of [window.adobeDataLayer, window.dataLayer, window.digitalData]) {
    if (Array.isArray(target)) {
      target.forEach((entry) => {
        if (entry && typeof entry === "object") {
          window.__healProofPushes.push(JSON.parse(JSON.stringify(entry)));
        }
      });
    }
  }
}
"""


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
    matched = find_matching_metric_for_row(metric_specs, _scenario_row(scenario))
    expected = str((matched or {}).get("event_name") or "").strip()
    scenario_id = str(scenario.get("scenario_id") or "unknown")

    if not matched or not expected:
        return [
            "Data Layer Event Not Found:",
            f"* Expected Event Name: {expected or '(not configured)'}",
            (
                "* Reason: No Define Goals metric with datalayer_event_name is mapped "
                f"to scenario '{scenario_id}'."
            ),
        ]

    matching_pushes = [push for push in pushes if push_matches_event_key(push, expected)]
    trigger_type = _read_trigger_type_display(matched)
    paths = list(dict.fromkeys(matched.get("event_paths") or []))
    path_label = ", ".join(paths) if paths else "(not configured)"

    if matching_pushes:
        lines = [
            "Data Layer Event Found:",
            f"* Event Name: {expected}",
            f"* Trigger Type: {trigger_type}",
            f"* Data Layer Path: {path_label}",
        ]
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

    return [
        "Data Layer Event Not Found:",
        f"* Expected Event Name: {expected}",
        f"* Reason: {reason}",
    ]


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
