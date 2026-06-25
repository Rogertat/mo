"""Shared prescriptive vs legacy evaluation for interaction probes."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from services.interaction_probes.beacon_capture import capture_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario
from services.tracking_contract_comparator import (
    apply_comparison_to_scenario,
    build_observed_tracking,
    compare,
)
from services.tracking_contract_generator import generate_contract

ProbeAction = Callable[[], Awaitable[None]]


def _no_blueprint_scenario(
    *,
    scenario_id: str,
    scenario_title: str,
    interaction_filter_key: str,
    control_label: str,
    interaction_kind: Optional[str],
    link_kind: Optional[str],
    evidence: List[str],
) -> Dict[str, Any]:
    scenario = build_probe_scenario(
        scenario_id,
        scenario_title,
        interaction_kind=interaction_kind,
        link_kind=link_kind,
        control_label=control_label,
        evidence=evidence,
        tracking_count=0,
        status="FAIL",
    )
    scenario["prescriptive_mode"] = True
    scenario["gap_code"] = "no_blueprint"
    scenario["interaction_filter_key"] = interaction_filter_key
    scenario["recommendation"] = "No tracking blueprint configured for this interaction subtype"
    return scenario


async def evaluate_probe_interaction(
    page,
    action: ProbeAction,
    *,
    scenario_id: str,
    scenario_title: str,
    interaction_filter_key: str,
    element: Dict[str, Any],
    prescriptive_mode: bool,
    platform: str,
    session=None,
    interaction_kind: Optional[str] = None,
    link_kind: Optional[str] = None,
    control_label: str = "",
    evidence_lines: Optional[List[str]] = None,
    audit_logger=None,
    log_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Run a probe interaction and return a legacy or prescriptive scenario row."""
    evidence = list(evidence_lines or [])
    label = log_label or control_label or scenario_title

    if prescriptive_mode:
        expected = generate_contract(
            interaction_filter_key,
            platform,
            element,
            session=session,
        )
        if expected is None:
            return _no_blueprint_scenario(
                scenario_id=scenario_id,
                scenario_title=scenario_title,
                interaction_filter_key=interaction_filter_key,
                control_label=control_label,
                interaction_kind=interaction_kind,
                link_kind=link_kind,
                evidence=evidence or [f"Control: {control_label or interaction_filter_key}"],
            )

        capture = await capture_tracking_during(page, action)
        observed = build_observed_tracking(
            beacons=[{"url": b.url, "post_data": b.post_data} for b in capture.beacons],
            datalayer_pushes=capture.datalayer_pushes,
        )
        result = compare(expected, observed)
        evidence.extend(
            [
                f"Tracking calls after interaction: {capture.tracking_count}",
                f"Data layer pushes after interaction: {len(capture.datalayer_pushes)}",
                f"Prescriptive status: {result.status}",
            ]
        )
        if result.gap_code:
            evidence.append(f"Gap code: {result.gap_code}")

        scenario = build_probe_scenario(
            scenario_id,
            scenario_title,
            interaction_kind=interaction_kind,
            link_kind=link_kind,
            control_label=control_label,
            evidence=evidence,
            tracking_count=capture.tracking_count,
            status=result.status,
        )
        scenario = apply_comparison_to_scenario(
            scenario,
            expected=expected,
            result=result,
            prescriptive_mode=True,
        )
        if audit_logger:
            audit_logger.info(
                f"{scenario_title} prescriptive probe: {label} — "
                f"status={scenario['status']} gap={scenario.get('gap_code')}"
            )
        return scenario

    capture = await capture_tracking_during(page, action)
    tracking_count = capture.tracking_count
    evidence.append(f"Tracking calls after interaction: {tracking_count}")
    scenario = build_probe_scenario(
        scenario_id,
        scenario_title,
        interaction_kind=interaction_kind,
        link_kind=link_kind,
        control_label=control_label,
        evidence=evidence,
        tracking_count=tracking_count,
    )
    if audit_logger:
        audit_logger.info(f"{scenario_title} probe: {label} — tracking calls={tracking_count}")
    return scenario


def enrich_cta_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    worker_result: Any,
    platform: str,
    session=None,
    link_beacons: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Apply blueprint comparator results to a CTA worker scenario."""
    button_name = str(scenario.get("scenario_title") or "Button").strip()
    section = ""
    placement = ""
    for line in scenario.get("evidence") or []:
        text = str(line)
        if text.startswith("Section:"):
            section = text.split(":", 1)[-1].strip().strip('"')
        if text.startswith("Placement:"):
            placement = text.split(":", 1)[-1].strip().strip('"')

    filter_key = _resolve_cta_filter_key(button_name, section, placement)
    element = {
        "text": button_name.replace("Button Click - Interaction", "").strip() or button_name,
        "control_label": button_name,
        "placement_id": placement or section,
        "nearest_heading": section,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = "no_blueprint"
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        return scenario

    beacons = list(link_beacons or [])
    observed = build_observed_tracking(beacons=beacons)
    if observed.tracking_count == 0 and int(getattr(worker_result, "tracking_calls", 0) or 0) == 0:
        observed = build_observed_tracking()

    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = {
        "control_label": element["text"],
        "placement_id": placement,
        "section_heading": section,
    }
    return scenario


def _resolve_cta_filter_key(button_name: str, section: str, placement: str) -> str:
    haystack = f"{button_name} {section} {placement}".lower()
    if "hero" in haystack or "banner" in haystack:
        return "hero_banner"
    if "logo" in haystack or "home" in haystack:
        return "logo_home"
    if "popup" in haystack or "modal" in haystack:
        return "popup"
    return "cta"
