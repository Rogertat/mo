"""CDP action planning helpers for Phase 5 execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class Actionability:
    allowed: bool
    reason: str = ""
    timeout_seconds: float = 10.0


def evaluate_actionability(control: Dict[str, Any]) -> Actionability:
    visible = bool(control.get("visible", True))
    enabled = bool(control.get("enabled", True))
    stable = bool(control.get("stable", True))
    unobscured = bool(control.get("hit_target_ok", True))
    if not visible:
        return Actionability(False, "not_visible")
    if not enabled:
        return Actionability(False, "disabled")
    if not stable:
        return Actionability(False, "unstable_bounding_box")
    if not unobscured:
        return Actionability(False, "overlay_intercept")
    return Actionability(True, timeout_seconds=float(control.get("timeout_seconds") or 10.0))


def synthesize_form_value(control: Dict[str, Any], provided: Optional[str] = None) -> str:
    if provided is not None:
        return str(provided)
    input_type = str(control.get("input_type") or "text").strip().lower()
    if input_type == "email":
        return "test@example.com"
    if input_type == "tel":
        return "+10000000000"
    if input_type == "search":
        return "analytics test"
    return "test-value"


def build_action_plan(control: Dict[str, Any], *, action: str, value: Optional[str] = None) -> Dict[str, Any]:
    actionability = evaluate_actionability(control)
    plan = {
        "action": str(action or "").strip().lower(),
        "target_selector": str(control.get("selector") or ""),
        "scroll_into_view": True,
        "timeout_seconds": actionability.timeout_seconds,
        "actionability": {
            "allowed": actionability.allowed,
            "reason": actionability.reason,
        },
    }
    if plan["action"] in {"fill", "type", "submit"}:
        plan["value"] = synthesize_form_value(control, provided=value)
    return plan
