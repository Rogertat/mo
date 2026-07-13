"""Shared prescriptive vs legacy evaluation for interaction probes."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.interaction.probes.beacon_capture import capture_tracking_during
from core.interaction.probes.probe_common import build_probe_scenario
from core.contract.comparator import (
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    apply_comparison_to_scenario,
    build_cta_prescriptive_ui_details,
    build_observed_tracking,
    compare,
)
from core.platform.aep_websdk.xdm_utils import aep_hits_have_link_click_evidence, describe_aep_cta_miss_reason, dedupe_aep_hits_by_payload
from core.contract.generator import TrackingContract, generate_contract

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
    section = str(element.get("section_heading") or element.get("nearest_heading") or "").strip()
    if section:
        meta["section_heading"] = section[:120]
        meta["nearest_heading"] = section[:120]
    form_heading = str(element.get("form_heading") or "").strip()
    if form_heading:
        meta["form_heading"] = form_heading[:120]
        if not meta.get("section_heading"):
            meta["section_heading"] = form_heading[:120]
            meta["nearest_heading"] = form_heading[:120]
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


# AEP Edge beacons can leave the browser 2-3.5s after the click that caused them (alloy queues the
# first events behind its identity/consent round trip — live-measured on the interactions bench,
# 2026-07-12). A 1.5s settle closed the window before a probe's own beacon arrived, so it landed in
# the NEXT probe's window instead: the true interaction under-reported and an unrelated one
# false-passed. Attribution (expected_signals) catches the rest.
AEP_SETTLE_SECONDS = 4.0


def _is_aep(platform: str) -> bool:
    """AEP beacons can lag their interaction (identity handshake) — drain before each window."""
    return str(platform or "").strip().lower() == "aep_websdk"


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
            # AEP: no blueprint for this subtype (e.g. image_click and the other 11 new subtypes
            # have no contract rows) — fall back to the LEGACY capture-based verdict instead of a
            # fabricated FAIL with "0 tracking calls" (on that path the interaction was never even
            # performed, which tanked real-site scores: vasopotweb image clicks DO fire linkClicks
            # yet scored FAIL/no_blueprint, 2026-07-02). gap_code=no_blueprint is kept as metadata
            # when tracking is absent so the missing contract stays visible. Other platforms keep
            # the hard-FAIL behaviour unchanged.
            if str(platform or "").strip().lower() == "aep_websdk":
                capture = await capture_tracking_during(
        page, action, quiesce=_is_aep(platform),
        settle_seconds=AEP_SETTLE_SECONDS if _is_aep(platform) else 1.5,
    )
                tracking_count = capture.interaction_count
                fallback_evidence = list(evidence)
                fallback_evidence.append(f"Tracking calls after interaction: {tracking_count}")
                fallback_evidence.append(
                    "No tracking blueprint configured for this interaction subtype - "
                    "verdict from observed tracking (legacy evaluation)"
                )
                scenario = build_probe_scenario(
                    scenario_id,
                    scenario_title,
                    interaction_kind=interaction_kind,
                    link_kind=link_kind,
                    control_label=control_label,
                    evidence=fallback_evidence,
                    tracking_count=tracking_count,
                )
                scenario["prescriptive_mode"] = True
                if tracking_count == 0:
                    scenario["gap_code"] = "no_blueprint"
                scenario["interaction_filter_key"] = interaction_filter_key
                if audit_logger:
                    audit_logger.info(
                        f"{scenario_title} prescriptive probe: {label} - no blueprint for "
                        f"'{interaction_filter_key}' (aep_websdk); legacy verdict "
                        f"{scenario['status']} from {tracking_count} tracking call(s)"
                    )
                return _attach_element_metadata(
                    scenario,
                    element=element,
                    control_label=control_label,
                    interaction_kind=interaction_kind,
                    link_kind=link_kind,
                )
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

        capture = await capture_tracking_during(
        page, action, quiesce=_is_aep(platform),
        settle_seconds=AEP_SETTLE_SECONDS if _is_aep(platform) else 1.5,
    )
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

    capture = await capture_tracking_during(
        page, action, quiesce=_is_aep(platform),
        settle_seconds=AEP_SETTLE_SECONDS if _is_aep(platform) else 1.5,
    )
    # interaction_count (not tracking_count) excludes AEP page-view-only beacons, so a click that
    # navigates can't be marked "tracked" merely because the destination page fired a page-view.
    tracking_count = capture.interaction_count
    evidence.append(f"Tracking calls after interaction: {tracking_count}")

    # F8: for AEP keys whose real-world XDM shape the ground-truth call log pins down, assert
    # THAT shape instead of accepting any interaction eventType — otherwise an unrelated beacon
    # landing in the capture window (e.g. a scroll event during a carousel click) false-PASSes.
    # Unconstrained keys and unreadable payloads keep the legacy verdict untouched.
    signal_status: Optional[str] = None
    if str(platform or "").strip().lower() == "aep_websdk":
        from core.interaction.probes.expected_signals import aep_signal_verdict

        verdict = aep_signal_verdict(interaction_filter_key, capture, control_label=control_label)
        if verdict is not None:
            signal_status, signal_detail = verdict
            evidence.append(signal_detail)

    scenario = build_probe_scenario(
        scenario_id,
        scenario_title,
        interaction_kind=interaction_kind,
        link_kind=link_kind,
        control_label=control_label,
        evidence=evidence,
        tracking_count=tracking_count,
        status=signal_status,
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
    section_heading: str = "",
    ga4_events: Optional[List[Dict[str, Any]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    href: str = "",
    platform: str = "gtm",
    session=None,
) -> Dict[str, Any]:
    """Apply GTM blueprint comparator results to a GA4 CTA scenario row."""
    section = str(section_heading or "").strip()
    placement = ""
    if not section:
        for line in scenario.get("evidence") or []:
            text = str(line)
            if 'Section: "' in text:
                section = text.split('Section: "', 1)[-1].rstrip('"')
                break
    for line in scenario.get("evidence") or []:
        text = str(line)
        if 'Placement: "' in text:
            placement = text.split('Placement: "', 1)[-1].rstrip('"')
            break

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
            platform=platform,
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
        "action_label": label,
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
    form_label: Optional[str] = None,
    section_heading: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply blueprint comparator results to a form tracking scenario row."""
    from core.platform.gtm.form_events import (
        GTM_FORM_PHASE_CANONICAL_EVENT,
        find_form_phase_events,
        normalize_prescriptive_form_phase,
    )

    filter_key = "form"
    form_label = str(form_label or "").strip() or f"Form {form_index}"
    section = str(section_heading or "").strip()
    element = {
        "text": form_label,
        "control_label": form_label,
        "form_name": form_label,
    }
    if section:
        element["section_heading"] = section
        element["nearest_heading"] = section
        element["form_heading"] = section
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = "no_blueprint"
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        return scenario

    platform_norm = str(platform or "").strip().lower()
    phase_key = normalize_prescriptive_form_phase(phase)
    phase_ga4_events = list(ga4_events or [])
    if platform_norm == "gtm":
        canonical_event = GTM_FORM_PHASE_CANONICAL_EVENT.get(phase_key, str(phase or "formStart"))
        expected = TrackingContract(
            interaction_filter_key=expected.interaction_filter_key,
            platform=expected.platform,
            expected_datalayer_push={"event": canonical_event},
            datalayer_event_name=canonical_event,
            datalayer_root=expected.datalayer_root,
            event_trigger_type=expected.event_trigger_type,
            beacon_type=expected.beacon_type,
            dimension_mappings=list(expected.dimension_mappings or []),
            required_field_paths=[],
            scenario_id=expected.scenario_id,
            coarse_interaction=expected.coarse_interaction,
            issue_types=list(expected.issue_types or []),
            discovery_id=expected.discovery_id,
        )
        phase_ga4_events = find_form_phase_events(phase_ga4_events, phase_key) or phase_ga4_events

    beacons: List[Dict[str, str]] = []
    pushes: List[Dict[str, Any]] = []
    for hit in hits or []:
        url = str(hit.get("url") or "")
        if not url:
            continue
        beacons.append({"url": url, "post_data": str(hit.get("post_data") or "")})

    if platform_norm == "gtm":
        for hit in phase_ga4_events:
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
    element_metadata = {
        "form_index": form_index,
        "phase": phase,
        "control_label": form_label,
        "form_name": form_label,
    }
    if section:
        element_metadata["section_heading"] = section
        element_metadata["nearest_heading"] = section
        element_metadata["form_heading"] = section
    scenario["element_metadata"] = element_metadata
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


def _downgrade_aep_cta_without_link_click_evidence(
    scenario: Dict[str, Any],
    *,
    label: str,
    section: str = "",
    aep_hits: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Never leave a CTA row as PASS/WARN when no link-click XDM was captured."""
    scenario["status"] = "FAIL"
    scenario["gap_code"] = GAP_MISSING_TRACKING
    scenario["details"] = (
        describe_aep_cta_miss_reason(
            [
                {"url": str(h.get("url") or ""), "post_data": str(h.get("post_data") or "")}
                for h in (aep_hits or [])
            ]
        )
        if aep_hits
        else (
            "No link-click XDM observed (web.webinteraction.linkClicks with linkClicks.value). "
            "A destination page-view /ee call alone does not prove CTA click tracking."
        )
    )
    scenario["recommendation"] = (
        "Implement AEP sendEvent with eventType=web.webinteraction.linkClicks "
        "and web.webInteraction.linkClicks.value=1 on CTA clicks."
    )
    scenario["ui_details"] = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label=label,
        section=section,
        platform="aep_websdk",
    )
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

    # Respect the row's already-classified subtype (card_click / hero_banner / ... from the
    # discovery inventory) — re-resolving from the label collapsed every row back to "cta",
    # which then CONTRADICTED the scoped-audit coverage check ("card_click: no matching control
    # found" right after two card controls were clicked — vasopotweb, 2026-07-02). Only resolve
    # from the label when the row carries no specific key.
    existing_key = str(scenario.get("interaction_filter_key") or "").strip().lower()
    if existing_key and existing_key not in {"", "cta"}:
        filter_key = existing_key
    else:
        filter_key = _resolve_cta_filter_key(label, section, placement)
    element = {
        "text": label,
        "control_label": label,
        "href": href or "<Click URL>",
        "placement_id": placement or section,
        "nearest_heading": section,
    }
    expected = generate_contract(filter_key, platform, element, session=session)
    if expected is None and filter_key not in {"", "cta", "button_click"}:
        # Subtype has no blueprint row — try the generic click contract before giving up.
        expected = generate_contract("button_click", platform, element, session=session)
    if expected is None:
        # No contract at all: keep the row's LEGACY verdict only when link-click evidence exists.
        scenario["prescriptive_mode"] = True
        scenario["interaction_filter_key"] = filter_key
        if not aep_hits_have_link_click_evidence(aep_hits):
            return _downgrade_aep_cta_without_link_click_evidence(
                scenario, label=label, section=section, aep_hits=aep_hits
            )
        if str(scenario.get("status") or "").upper() in ("", "FAIL"):
            scenario["gap_code"] = GAP_NO_BLUEPRINT
            scenario["ui_details"] = build_cta_prescriptive_ui_details(
                status=str(scenario.get("status") or "FAIL").upper() or "FAIL",
                gap_code=GAP_NO_BLUEPRINT,
                label=label,
                section=section,
                platform=platform,
            )
        return scenario

    deduped_hits = dedupe_aep_hits_by_payload(
        [h for h in (aep_hits or []) if isinstance(h, dict)]
    )
    beacons = [
        {
            "url": str(hit.get("url") or ""),
            "post_data": str(hit.get("post_data") or ""),
            "via_sendbeacon": bool(hit.get("via_sendbeacon")),
        }
        for hit in deduped_hits
        if hit.get("url")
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
    # MERGE — never replace: the row already carries the live-captured per-element
    # selector (Phase 1, services/element_selector.py); a wholesale rewrite here
    # silently destroyed it (found on audit 116, 2026-07-05).
    merged_meta = dict(scenario.get("element_metadata") or {})
    merged_meta["control_label"] = label
    merged_meta["section_heading"] = section
    merged_meta["href"] = href
    scenario["element_metadata"] = merged_meta
    if not aep_hits_have_link_click_evidence(aep_hits):
        scenario = _downgrade_aep_cta_without_link_click_evidence(
            scenario, label=label, section=section, aep_hits=aep_hits
        )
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
            platform=platform,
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
    from core.interaction.discovery.classifier import classify_interaction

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
    return "button_click"
