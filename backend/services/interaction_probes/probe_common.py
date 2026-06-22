"""Shared helpers for building probe scenario rows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def build_probe_scenario(
    scenario_id: str,
    scenario_title: str,
    *,
    interaction_kind: Optional[str] = None,
    link_kind: Optional[str] = None,
    control_label: str = "",
    evidence: Optional[List[str]] = None,
    tracking_count: int = 0,
    status: Optional[str] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    if interaction_kind:
        meta["interaction_kind"] = interaction_kind
    if link_kind:
        meta["link_kind"] = link_kind
    if control_label:
        meta["control_label"] = control_label

    resolved_status = status or ("PASS" if tracking_count > 0 else "FAIL")
    return {
        "scenario_id": scenario_id,
        "scenario_title": scenario_title,
        "status": resolved_status,
        "evidence": list(evidence or []),
        "details": f"Tracking calls after interaction: {tracking_count}",
        "recommendation": (
            "Interaction tracking is firing for this control"
            if resolved_status == "PASS"
            else "Implement analytics tracking for this interaction"
        ),
        "element_metadata": meta,
    }
