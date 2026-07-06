"""Shared prescriptive vs legacy evaluation for interaction probes."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from services.interaction_probes.beacon_capture import capture_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario
from services.tracking_contract_comparator import (
    GAP_NO_BLUEPRINT,
    apply_comparison_to_scenario,
    build_cta_prescriptive_ui_details,
    build_observed_tracking,
    compare,
)
from services.tracking_contract_generator import generate_contract

ProbeAction = Callable[[], Awaitable[None]]


def _attach_element_metadata(
    scenario: Dict[str, Any],
    *,
    element: Dict[str, Any],
    control_label: str = "",
    interaction_kind: Optional[str] = None,
    link_kind: Optional[str] = None,
) -> Dict[str, Any]:
    """Merge DOM selector and labels from the probed element into element_metadata."""
    meta = dict(scenario.get("element_metadata") or {})
    if interaction_kind and not meta.get("interaction_kind"):
        meta["interaction_kind"] = interaction_kind
    if link_kind and not meta.get("link_kind"):
        meta["link_kind"] = link_kind
    label = (
        control_label
        or str(element.get("control_label") or element.get("text") or "").strip()
    )
    if label:
        meta["control_label"] = label
    selector = str(element.get("selector") or "").strip()
    if selector:
        meta["selector"] = selector[:256]
    aria = str(element.get("aria_label") or "").strip()
    if aria:
        meta["aria_label"] = aria
    text = str(element.get("text") or "").strip()
    if text and not meta.get("text"):
        meta["text"] = text
    scenario["element_metadata"] = {k: v for k, v in meta.items() if v not in (None, "")}
    return scenario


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
    recommendation = "No tracking blueprint configured for this interaction subtype"
    scenario["recommendation"] = recommendation
    scenario["ui_details"] = recommendation
    scenario["details"] = recommendation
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
            return _attach_element_metadata(
                _no_blueprint_scenario(
                    scenario_id=scenario_id,
                    scenario_title=scenario_title,
                    interaction_filter_key=interaction_filter_key,
                    control_label=control_label,
                    interaction_kind=interaction_kind,
                    link_kind=link_kind,
                    evidence=evidence or [f"Control: {control_label or interaction_filter_key}"],
                ),
                element=element,
                control_label=control_label,
                interaction_kind=interaction_kind,
                link_kind=link_kind,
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
                f"{scenario_title} prescriptive probe: {label} - "
                f"status={scenario['status']} gap={scenario.get('gap_code')}"
            )
        return _attach_element_metadata(
            scenario,
            element=element,
            control_label=control_label,
            interaction_kind=interaction_kind,
            link_kind=link_kind,
        )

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
        audit_logger.info(
            f"{scenario_title} probe: {label} - tracking calls={tracking_count}"
        )
    return _attach_element_metadata(
        scenario,
        element=element,
        control_label=control_label,
        interaction_kind=interaction_kind,
        link_kind=link_kind,
    )


def enrich_gtm_cta_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    label: str,
    ga4_events: Optional[List[Dict[str, Any]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    href: str = "",
    platform: str = "gtm",
    session=None,
) -> Dict[str, Any]:
    """Apply GTM blueprint comparator results to a GA4 CTA scenario row."""
    section = ""
    placement = ""
    for line in scenario.get("evidence") or []:
        text = str(line)
        if 'Section: "' in text:
            section = text.split('Section: "', 1)[-1].rstrip('"')
        if 'Placement: "' in text:
            placement = text.split('Placement: "', 1)[-1].rstrip('"')

    filter_key = _resolve_cta_filter_key(label, section, placement)
    element = {
        "text": label,
        "control_label": label,
        "href": href or "<Click URL>",
        "placement_id": placement or section,
        "nearest_heading": section,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_NO_BLUEPRINT
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_NO_BLUEPRINT,
            label=label,
            section=section,
        )
        return scenario

    pushes: List[Dict[str, Any]] = list(datalayer_pushes or [])
    beacons: List[Dict[str, str]] = []
    for hit in ga4_events or []:
        if not isinstance(hit, dict):
            continue
        event_name = str(hit.get("eventName") or hit.get("en") or "").strip()
        row: Dict[str, Any] = {"event": event_name} if event_name else {}
        params = hit.get("parameters") if isinstance(hit.get("parameters"), dict) else {}
        for key, value in params.items():
            if value is None:
                continue
            field = str(key)
            row[field] = str(value)
            if field.startswith("ep.") and field[3:] not in row:
                row[field[3:]] = str(value)
        if row:
            pushes.append(row)
        collect_url = str(hit.get("collectUrl") or hit.get("url") or "")
        if collect_url:
            beacons.append({"url": collect_url, "post_data": ""})

    observed = build_observed_tracking(beacons=beacons, datalayer_pushes=pushes)
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
        ui_context={"control_label": label, "section_heading": section},
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = {
        "control_label": label,
        "placement_id": placement,
        "section_heading": section,
        "href": href,
    }
    return scenario


def enrich_form_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    form_index: int,
    phase: str = "formStart",
    hits: Optional[List[Dict[str, Any]]] = None,
    ga4_events: Optional[List[Dict[str, Any]]] = None,
    platform: str = "adobe_launch",
    session=None,
) -> Dict[str, Any]:
    """Apply blueprint comparator results to a form tracking scenario row."""
    filter_key = "form"
    form_label = f"Form {form_index}"
    element = {
        "text": form_label,
        "control_label": form_label,
        "form_name": form_label,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = "no_blueprint"
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        return scenario

    beacons: List[Dict[str, str]] = []
    pushes: List[Dict[str, Any]] = []
    for hit in hits or []:
        url = str(hit.get("url") or "")
        if not url:
            continue
        beacons.append({"url": url, "post_data": str(hit.get("post_data") or "")})

    platform_norm = str(platform or "").strip().lower()
    if platform_norm == "gtm":
        for hit in ga4_events or []:
            if not isinstance(hit, dict):
                continue
            event_name = str(hit.get("eventName") or hit.get("en") or "").strip()
            row: Dict[str, Any] = {"event": event_name} if event_name else {}
            params = hit.get("parameters") if isinstance(hit.get("parameters"), dict) else {}
            for key, value in params.items():
                if value is None:
                    continue
                field = str(key)
                row[field] = str(value)
                if field.startswith("ep.") and field[3:] not in row:
                    row[field[3:]] = str(value)
            if row:
                pushes.append(row)
            collect_url = str(hit.get("collectUrl") or hit.get("url") or "")
            if collect_url:
                beacons.append({"url": collect_url, "post_data": ""})

    observed = build_observed_tracking(beacons=beacons, datalayer_pushes=pushes)
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = {
        "form_index": form_index,
        "phase": phase,
        "control_label": form_label,
    }
    return scenario


def enrich_scroll_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    scroll_events: Optional[List[Dict[str, Any]]] = None,
    platform: str = "adobe_launch",
    session=None,
) -> Dict[str, Any]:
    """Apply blueprint comparator results to a scroll depth scenario row."""
    filter_key = "scroll"
    element = {
        "text": "<Scroll Percent>",
        "control_label": "Scroll depth",
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = "no_blueprint"
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        return scenario

    beacons: List[Dict[str, str]] = []
    pushes: List[Dict[str, Any]] = []
    for event in scroll_events or []:
        if not isinstance(event, dict):
            continue
        url = str(event.get("url") or "")
        post_data = str(event.get("post_data") or "")
        if url:
            beacons.append({"url": url, "post_data": post_data})
        event_type = str(event.get("type") or "")
        if event_type == "GA4" and event.get("is_scroll_event"):
            push: Dict[str, Any] = {"event": str(event.get("event_name") or "scroll")}
            for pct in event.get("percents") or []:
                if pct is not None and str(pct).strip():
                    push["percent_scrolled"] = str(pct).strip()
                    break
            if event.get("percent") is not None and "percent_scrolled" not in push:
                push["percent_scrolled"] = str(event.get("percent"))
            pushes.append(push)

    observed = build_observed_tracking(beacons=beacons, datalayer_pushes=pushes)
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = {"control_label": "Scroll depth"}
    return scenario


def enrich_aep_cta_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    label: str,
    aep_hits: Optional[List[Dict[str, Any]]] = None,
    href: str = "",
    platform: str = "aep_websdk",
    session=None,
) -> Dict[str, Any]:
    """Apply AEP XDM blueprint comparator results to a CTA scenario row."""
    section = ""
    placement = ""
    for line in scenario.get("evidence") or []:
        text = str(line)
        if text.startswith("Section:"):
            section = text.split(":", 1)[-1].strip().strip('"')

    filter_key = _resolve_cta_filter_key(label, section, placement)
    element = {
        "text": label,
        "control_label": label,
        "href": href or "<Click URL>",
        "placement_id": placement or section,
        "nearest_heading": section,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_NO_BLUEPRINT
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_NO_BLUEPRINT,
            label=label,
            section=section,
        )
        return scenario

    beacons = [
        {
            "url": str(hit.get("url") or ""),
            "post_data": str(hit.get("post_data") or ""),
        }
        for hit in (aep_hits or [])
        if isinstance(hit, dict) and hit.get("url")
    ]
    observed = build_observed_tracking(beacons=beacons)
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
        ui_context={"control_label": label, "section_heading": section},
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = {
        "control_label": label,
        "section_heading": section,
        "href": href,
    }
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

    inventory_item = getattr(worker_result, "inventory_item", None)
    inv_meta: Dict[str, Any] = {}
    inv_element: Dict[str, Any] = {}
    discovery_id = None
    if isinstance(inventory_item, dict):
        inv_meta = dict(inventory_item.get("element_metadata") or {})
        inv_element = dict(inventory_item.get("element") or {})
        discovery_id = inventory_item.get("discovery_id")

    element_metadata = {
        "control_label": button_name,
        "placement_id": placement or inv_meta.get("placement_id") or inv_element.get("placement_id") or "",
        "section_heading": section or inv_meta.get("section_heading") or "",
        "link_kind": inv_meta.get("link_kind"),
        "interaction_kind": inv_meta.get("interaction_kind"),
        "discovery_id": discovery_id,
        "selector": inv_element.get("selector"),
    }
    element_metadata = {k: v for k, v in element_metadata.items() if v not in (None, "")}

    filter_key = _resolve_cta_filter_key(
        button_name,
        section,
        placement,
        element_metadata=element_metadata,
        session=session,
    )
    element = {
        "text": button_name.replace("Button Click - Interaction", "").strip() or button_name,
        "control_label": button_name,
        "placement_id": element_metadata.get("placement_id") or placement or section,
        "nearest_heading": section,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_NO_BLUEPRINT
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        scenario["element_metadata"] = element_metadata
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_NO_BLUEPRINT,
            label=button_name,
            section=section,
        )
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
        ui_context={"control_label": button_name, "section_heading": section},
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["element_metadata"] = element_metadata
    return scenario


def _resolve_cta_filter_key(
    button_name: str,
    section: str,
    placement: str,
    *,
    element_metadata: Optional[Dict[str, Any]] = None,
    session=None,
) -> str:
    from services.interaction_discovery.classifier import classify_interaction

    meta = dict(element_metadata or {})
    meta.setdefault("control_label", button_name)
    if placement and not meta.get("placement_id"):
        meta["placement_id"] = placement
    if section and not meta.get("section_heading"):
        meta["section_heading"] = section

    classified_key, _, _ = classify_interaction(meta, session=session)
    if classified_key:
        return classified_key

    haystack = f"{button_name} {section} {placement}".lower()
    if "hero" in haystack or "banner" in haystack:
        return "hero_banner"
    if "logo" in haystack or "home" in haystack:
        return "logo_home"
    if "popup" in haystack or "modal" in haystack:
        return "popup"
    return "cta"
