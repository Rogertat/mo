"""Shared prescriptive vs legacy evaluation for interaction probes."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from core.interaction.probes.beacon_capture import capture_tracking_during
from core.interaction.probes.probe_common import build_probe_scenario
from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH
from core.contract.comparator import (
    GAP_EXIT_LINK,
    GAP_MISSING_DATALAYER,
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    GAP_WRONG_BEACON_TYPE,
    GAP_WRONG_EVENT,
    apply_comparison_to_scenario,
    build_cta_prescriptive_ui_details,
    build_scoped_prescriptive_ui_details,
    build_observed_tracking,
    compare,
)
from core.platform.aep_websdk.xdm_utils import (
    aep_hits_have_link_click_evidence,
    aep_hits_have_search_evidence,
    describe_aep_cta_miss_reason,
    dedupe_aep_hits_by_payload,
)
from core.contract.generator import TrackingContract, generate_contract
from core.contract.data_layer_globals import push_evidence_keys

ProbeAction = Callable[[], Awaitable[None]]


def _is_adobe_launch_platform(platform: str) -> bool:
    return str(platform or "").strip().lower() in {
        PLATFORM_ADOBE_LAUNCH,
        "launch",
        "adobe",
        "adobe_analytics",
    }


def _try_adobe_launch_beacon_heal_proof(
    scenario: Dict[str, Any],
    *,
    expected: TrackingContract,
    observed,
    platform: str,
    ui_context: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """PASS Adobe Launch rows when lnk_o/lnk_d fired but no site DL event was crawled.

    Blueprint DL fallback stays disabled; compare() with the blueprint contract
    accepts custom/download link beacons as heal proof.

    Exit-link-only (lnk_e) compare results are Mis-Track (WARN), not heal PASS.
    """
    if not _is_adobe_launch_platform(platform) or expected is None:
        return None
    if not list(getattr(observed, "beacons", None) or []):
        return None
    result = compare(expected, observed)
    status = str(result.status or "").upper()
    gap = str(result.gap_code or "").strip().lower()

    # Exit-only → Mistracked; surface WARN without calling it heal proof.
    if status == "WARN" and gap == GAP_EXIT_LINK:
        evidence = list(scenario.get("evidence") or [])
        evidence.append("Only automatic exit-link beacon(s) (pe=lnk_e) observed")
        scenario["evidence"] = evidence
        scenario = apply_comparison_to_scenario(
            scenario,
            expected=expected,
            result=result,
            prescriptive_mode=True,
            ui_context=ui_context,
        )
        scenario["expected_event_name"] = str(
            getattr(expected, "datalayer_event_name", "") or ""
        )
        scenario["expected_event_source"] = "exit_link_mistracked"
        scenario["ui_details"] = (
            "Exit Link (lnk_e) fired — mistracked; "
            "expected Custom Link (lnk_o) click tracking"
        )
        scenario["recommendation"] = (
            "Replace automatic exit-link (lnk_e) with intentional custom link "
            "(lnk_o) click tracking for this interaction"
        )
        return scenario

    if status not in {"PASS", "WARN"}:
        return None
    evidence = list(scenario.get("evidence") or [])
    evidence.append(
        "Heal proof: Adobe custom/download link beacon observed without site DL event"
    )
    scenario["evidence"] = evidence
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
        ui_context=ui_context,
    )
    scenario["expected_event_name"] = str(getattr(expected, "datalayer_event_name", "") or "")
    scenario["expected_event_source"] = "heal_proof_beacon"
    return scenario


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
    source = str(element.get("selector_source") or "").strip()
    if source:
        meta["selector_source"] = source
    if element.get("selector_unique") is not None:
        meta["selector_unique"] = bool(element.get("selector_unique"))
    tag = str(element.get("tag") or element.get("tag_name") or "").strip()
    if tag and not meta.get("tag"):
        meta["tag"] = tag
    href = str(element.get("href") or "").strip()
    if href and not meta.get("href"):
        meta["href"] = href
    element_id = str(element.get("id") or "").strip()
    if element_id and not meta.get("id"):
        meta["id"] = element_id[:120]
    data_attrs = element.get("data_attrs")
    if isinstance(data_attrs, dict) and data_attrs and not meta.get("data_attrs"):
        meta["data_attrs"] = dict(data_attrs)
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
    product = str(element.get("product") or "").strip()
    if product and not meta.get("product"):
        meta["product"] = product[:80]
    form_heading = str(element.get("form_heading") or "").strip()
    if form_heading:
        meta["form_heading"] = form_heading[:120]
        if not meta.get("section_heading"):
            meta["section_heading"] = form_heading[:120]
            meta["nearest_heading"] = form_heading[:120]
    scenario["element_metadata"] = {k: v for k, v in meta.items() if v not in (None, "")}
    return scenario


def _apply_scoped_probe_ui_details(
    scenario: Dict[str, Any],
    *,
    interaction_filter_key: str,
    control_label: str,
    element: Dict[str, Any],
    tracking_count: int,
    platform: str,
) -> Dict[str, Any]:
    """Set plain-language ui_details for probed interactions with a known control."""
    label = str(control_label or "").strip()
    if not label and isinstance(element, dict):
        label = str(element.get("control_label") or element.get("text") or "").strip()
    if not label:
        return scenario
    key = str(interaction_filter_key or "").strip().lower()
    section = ""
    if isinstance(element, dict):
        section = str(
            element.get("section_heading") or element.get("nearest_heading") or ""
        ).strip()
    scenario["ui_details"] = build_scoped_prescriptive_ui_details(
        status=str(scenario.get("status") or ""),
        gap_code=scenario.get("gap_code"),
        label=label,
        section=section,
        interaction_filter_key=key,
        tracking_count=tracking_count,
        platform=platform,
    )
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
    return str(platform or "").strip().lower() in {"aep_websdk", "aep", "websdk"}


def _enforce_aep_probe_link_click_proof(
    scenario: Dict[str, Any],
    *,
    capture,
    interaction_filter_key: str,
    control_label: str = "",
) -> Dict[str, Any]:
    """Block Accurate when click-to-top/CTA probes had no attributable linkClicks interact.

    The AEP blueprint compare can PASS on a leftover linkClicks beacon from an earlier click
    (or an anonymous residual). That made Click to top show Accurate while manual DevTools
    inspection saw no interact for the control.
    """
    from core.interaction.probes.expected_signals import (
        SIGNAL_LINK_CLICK,
        aep_signal_verdict,
        expected_signal_for,
    )
    from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

    if expected_signal_for(interaction_filter_key) != SIGNAL_LINK_CLICK:
        return scenario

    status = str(scenario.get("status") or "").upper()
    if status not in {"PASS", "WARN"}:
        return scenario

    label = str(control_label or scenario.get("control_label") or "").strip()
    beacon_rows = []
    edge_link_click_rows = []
    for b in getattr(capture, "beacons", None) or []:
        if isinstance(b, dict):
            row = {
                "url": str(b.get("url") or ""),
                "post_data": str(b.get("post_data") or ""),
            }
        else:
            row = {
                "url": str(getattr(b, "url", "") or ""),
                "post_data": str(getattr(b, "post_data", "") or ""),
            }
        beacon_rows.append(row)
        if is_aep_tracking_url(row["url"]):
            edge_link_click_rows.append(row)

    # Accurate requires a real Edge /ee|/interact body — adobeDataLayer alone is not enough.
    has_edge_link = aep_hits_have_link_click_evidence(edge_link_click_rows)
    if getattr(capture, "interaction_count", 0) <= 0 or not has_edge_link:
        scenario["status"] = "FAIL"
        scenario["gap_code"] = GAP_MISSING_TRACKING
        evidence = list(scenario.get("evidence") or [])
        evidence.append(
            "No attributable AEP /ee linkClicks interact in this probe window — "
            "cannot mark Accurate"
        )
        scenario["evidence"] = evidence
        scenario["details"] = (
            f'While clicking "{label or interaction_filter_key}", no AEP /interact '
            "linkClicks calls were observed."
        )
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            label=label or interaction_filter_key,
            platform="aep_websdk",
        )
        scenario["recommendation"] = (
            "Deploy an AEP Web SDK rule that fires sendEvent "
            "(web.webinteraction.linkClicks) when this control is clicked."
        )
        return scenario

    verdict = aep_signal_verdict(
        interaction_filter_key, capture, control_label=label
    )
    if verdict is None:
        return scenario
    signal_status, signal_detail = verdict
    if signal_status == "PASS":
        evidence = list(scenario.get("evidence") or [])
        evidence.append(signal_detail)
        scenario["evidence"] = evidence
        return scenario

    scenario["status"] = signal_status
    if signal_status == "WARN":
        scenario["gap_code"] = (
            GAP_EXIT_LINK if "exit" in signal_detail.lower() else "wrong_event"
        )
    else:
        scenario["gap_code"] = GAP_MISSING_TRACKING
    evidence = list(scenario.get("evidence") or [])
    evidence.append(signal_detail)
    scenario["evidence"] = evidence
    scenario["details"] = signal_detail
    scenario["ui_details"] = build_cta_prescriptive_ui_details(
        status=signal_status,
        gap_code=str(scenario.get("gap_code") or ""),
        label=label or interaction_filter_key,
        platform="aep_websdk",
    )
    if signal_status == "FAIL":
        scenario["recommendation"] = (
            "Deploy an AEP Web SDK rule that fires sendEvent "
            "(web.webinteraction.linkClicks) when this control is clicked."
        )
    return scenario


def _enforce_aep_probe_search_proof(
    scenario: Dict[str, Any],
    *,
    capture,
    interaction_filter_key: str,
    control_label: str = "",
) -> Dict[str, Any]:
    """Block Accurate when search probes had no attributable internalSearch /ee interact.

    The AEP blueprint compare can PASS on leftover interaction XDM from an earlier probe, or on
    adobeDataLayer noise, while DevTools shows zero search-shaped Edge calls for the search action.
    """
    from core.interaction.probes.expected_signals import (
        SIGNAL_SEARCH,
        aep_signal_verdict,
        expected_signal_for,
    )
    from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

    if expected_signal_for(interaction_filter_key) != SIGNAL_SEARCH:
        return scenario

    status = str(scenario.get("status") or "").upper()
    if status not in {"PASS", "WARN"}:
        return scenario

    label = str(control_label or scenario.get("control_label") or "").strip()
    edge_search_rows = []
    for b in getattr(capture, "beacons", None) or []:
        if isinstance(b, dict):
            row = {
                "url": str(b.get("url") or ""),
                "post_data": str(b.get("post_data") or ""),
            }
        else:
            row = {
                "url": str(getattr(b, "url", "") or ""),
                "post_data": str(getattr(b, "post_data", "") or ""),
            }
        if is_aep_tracking_url(row["url"]):
            edge_search_rows.append(row)

    has_edge_search = aep_hits_have_search_evidence(edge_search_rows)
    if getattr(capture, "interaction_count", 0) <= 0 or not has_edge_search:
        scenario["status"] = "FAIL"
        scenario["gap_code"] = GAP_MISSING_TRACKING
        evidence = list(scenario.get("evidence") or [])
        evidence.append(
            "No attributable AEP /ee internalSearch interact in this probe window — "
            "cannot mark Accurate"
        )
        scenario["evidence"] = evidence
        scenario["details"] = (
            f'While searching via "{label or interaction_filter_key}", no AEP /interact '
            "internalSearch calls were observed."
        )
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            label=label or interaction_filter_key,
            platform="aep_websdk",
        )
        scenario["recommendation"] = (
            "Deploy an AEP Web SDK rule that fires sendEvent "
            "(web.webinteraction.internalSearch) when a site search is submitted."
        )
        return scenario

    verdict = aep_signal_verdict(
        interaction_filter_key, capture, control_label=label
    )
    if verdict is None:
        return scenario
    signal_status, signal_detail = verdict
    if signal_status == "PASS":
        evidence = list(scenario.get("evidence") or [])
        evidence.append(signal_detail)
        scenario["evidence"] = evidence
        return scenario

    scenario["status"] = signal_status
    if signal_status == "WARN":
        scenario["gap_code"] = "wrong_event"
    else:
        scenario["gap_code"] = GAP_MISSING_TRACKING
    evidence = list(scenario.get("evidence") or [])
    evidence.append(signal_detail)
    scenario["evidence"] = evidence
    scenario["details"] = signal_detail
    scenario["ui_details"] = build_cta_prescriptive_ui_details(
        status=signal_status,
        gap_code=str(scenario.get("gap_code") or ""),
        label=label or interaction_filter_key,
        platform="aep_websdk",
    )
    if signal_status == "FAIL":
        scenario["recommendation"] = (
            "Deploy an AEP Web SDK rule that fires sendEvent "
            "(web.webinteraction.internalSearch) when a site search is submitted."
        )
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
    """Run a probe interaction and return a legacy or prescriptive scenario row.

    Always writes an ATTEMPT detail line (with interaction_type) when an audit
    detection-run logger is attached, so form/phone/image/hover/etc. match CTA logs.
    """
    import time

    from core.interaction.crawl_logging import pipeline_stage_for_subtype
    from core.interaction.detection_logger import log_interaction_attempt

    started = time.time()
    label = log_label or control_label or scenario_title
    page_url = None
    try:
        page_url = page.url
    except Exception:
        page_url = None

    scenario: Optional[Dict[str, Any]] = None
    fail_note: Optional[str] = None
    try:
        scenario = await _evaluate_probe_interaction_core(
            page,
            action,
            scenario_id=scenario_id,
            scenario_title=scenario_title,
            interaction_filter_key=interaction_filter_key,
            element=element,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            interaction_kind=interaction_kind,
            link_kind=link_kind,
            control_label=control_label,
            evidence_lines=evidence_lines,
            audit_logger=audit_logger,
            log_label=log_label,
        )
        return scenario
    except Exception as exc:
        fail_note = str(exc)
        raise
    finally:
        status = str((scenario or {}).get("status") or "").upper()
        if fail_note:
            outcome = "failed"
            tracking = None
            note = fail_note
        elif status == "PASS":
            outcome = "ok"
            tracking = str((scenario or {}).get("details") or "PASS")
            note = None
        elif status == "WARN":
            outcome = "warn"
            tracking = str((scenario or {}).get("details") or "WARN")
            note = None
        elif status:
            outcome = "failed"
            tracking = str((scenario or {}).get("details") or status)
            note = None
        else:
            outcome = "ok"
            tracking = None
            note = None
        selector = None
        if isinstance(element, dict):
            selector = element.get("selector") or (
                (element.get("element") or {}).get("selector")
                if isinstance(element.get("element"), dict)
                else None
            )
        log_interaction_attempt(
            audit_logger,
            url=page_url,
            stage=pipeline_stage_for_subtype(interaction_filter_key),
            action="interact",
            label=label,
            outcome=outcome,
            duration_s=max(0.0, time.time() - started),
            selector=str(selector) if selector else None,
            tracking=tracking,
            note=note,
            interaction_type=interaction_filter_key,
        )


async def _evaluate_probe_interaction_core(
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
        from core.contract.goal_generator_from_observed import (
            SOURCE_NO_SITE_EVENT,
            SOURCE_SITE_CRAWLED,
            prefer_site_contract,
            select_site_interaction_push,
            _event_name_from_push,
        )

        blueprint_event = str(getattr(expected, "datalayer_event_name", "") or "").strip()
        site_push = select_site_interaction_push(
            list(capture.datalayer_pushes or []),
            interaction_filter_key=interaction_filter_key,
        )
        site_event = _event_name_from_push(site_push) if site_push else ""
        site_expected = prefer_site_contract(
            expected,
            list(capture.datalayer_pushes or []),
            interaction_filter_key=interaction_filter_key,
            scenario_id=scenario_id,
            platform=platform,
            audit_logger=audit_logger,
        )
        # Blueprint fallback disabled — do not reinject hardcoded contract.
        # expected = site_expected or expected
        # AEP Web SDK exception (2026-07-13): the Edge XDM beacon IS the tracking — a
        # "site datalayer event" is a Launch/GTM concept the Web SDK path never had.
        # When the site pushes no datalayer event, judge the captured beacons against
        # the BLUEPRINT XDM contract (the pre-merge AEP behavior; live bite: the
        # backlog-13 input_fields cycle deployed rules that FIRED, yet every row
        # hard-failed missing_datalayer without a beacon ever being compared).
        # Launch/GTM keep the site-event-only rule + heal-proof rescue, unchanged.
        aep_blueprint_contract = site_expected is None and _is_aep(platform)
        if aep_blueprint_contract:
            site_expected = expected
        if site_expected is None:
            evidence.append(
                "No usable site interaction event crawled; blueprint fallback disabled"
            )
            evidence.append(
                f"Tracking calls after interaction: {capture.tracking_count}"
            )
            evidence.append(
                f"Data layer pushes after interaction: {len(capture.datalayer_pushes)}"
            )
            scenario = build_probe_scenario(
                scenario_id,
                scenario_title,
                interaction_kind=interaction_kind,
                link_kind=link_kind,
                control_label=control_label,
                evidence=evidence,
                tracking_count=capture.tracking_count,
                status="FAIL",
            )
            healed = _try_adobe_launch_beacon_heal_proof(
                scenario,
                expected=expected,
                observed=observed,
                platform=platform,
                ui_context={"control_label": control_label},
            )
            if healed is not None:
                healed["interaction_filter_key"] = interaction_filter_key
                if capture.datalayer_pushes or capture.beacons:
                    healed["observed_contract"] = {
                        "datalayer_pushes": list(capture.datalayer_pushes),
                        "datalayer_candidates": list(capture.datalayer_candidates),
                        "capture_window": dict(capture.capture_window),
                        "beacons": [
                            {"url": b.url, "post_data": b.post_data} for b in capture.beacons
                        ],
                    }
                if audit_logger:
                    audit_logger.info(
                        f"{scenario_title} prescriptive probe: {label} - "
                        f"status={healed.get('status')} gap={healed.get('gap_code')} "
                        f"event='' source=heal_proof_beacon",
                        {
                            "scenario_id": scenario_id,
                            "expected_event_name": healed.get("expected_event_name") or "",
                            "expected_event_source": "heal_proof_beacon",
                            "blueprint_fallback_event": blueprint_event or None,
                            "site_event_crawled": False,
                            "blueprint_fallback_disabled": True,
                            "heal_proof_beacon": True,
                        },
                    )
                return _attach_element_metadata(
                    healed,
                    element=element,
                    control_label=control_label,
                    interaction_kind=interaction_kind,
                    link_kind=link_kind,
                )
            scenario["prescriptive_mode"] = True
            scenario["gap_code"] = GAP_MISSING_DATALAYER
            scenario["interaction_filter_key"] = interaction_filter_key
            scenario["expected_event_name"] = ""
            scenario["expected_event_source"] = SOURCE_NO_SITE_EVENT
            scenario["recommendation"] = (
                "Site must push a data-layer interaction event on this click; "
                "blueprint fallback is disabled."
            )
            # Keep the audit verdict grounded in observed site behavior (FAIL and
            # no expected_event_name), but expose a non-empty Adobe Launch
            # blueprint as the Technical Fix source. Empty event names and other
            # platforms retain the explicit site-event-only policy.
            if (
                _is_adobe_launch_platform(platform)
                and blueprint_event
                and interaction_filter_key in {"dropdown", "search"}
            ):
                try:
                    contract_payload = expected.to_api_dict()
                    discovery_id = str(element.get("discovery_id") or "").strip()
                    if discovery_id:
                        contract_payload["discovery_id"] = discovery_id
                    if scenario_id:
                        contract_payload["scenario_id"] = scenario_id
                    scenario["expected_contract"] = contract_payload
                    scenario["recommendation"] = (
                        "Site must push a data-layer interaction event on this click; "
                        "the blueprint contract is available for review before heal deployment."
                    )
                    evidence.append(
                        "Blueprint expected_contract attached for reviewed Technical Fix only"
                    )
                    scenario["evidence"] = evidence
                except Exception:
                    pass
            if capture.datalayer_pushes:
                scenario["observed_contract"] = {
                    "datalayer_pushes": list(capture.datalayer_pushes),
                    "datalayer_candidates": list(capture.datalayer_candidates),
                    "capture_window": dict(capture.capture_window),
                    "beacons": [
                        {"url": b.url, "post_data": b.post_data} for b in capture.beacons
                    ],
                }
            if audit_logger:
                audit_logger.info(
                    f"{scenario_title} prescriptive probe: {label} - "
                    f"status=FAIL gap={GAP_MISSING_DATALAYER} "
                    f"event='' source={SOURCE_NO_SITE_EVENT}",
                    {
                        "scenario_id": scenario_id,
                        "expected_event_name": "",
                        "expected_event_source": SOURCE_NO_SITE_EVENT,
                        "blueprint_fallback_event": blueprint_event or None,
                        "site_event_crawled": False,
                        "blueprint_fallback_disabled": True,
                    },
                )
            return _attach_element_metadata(
                scenario,
                element=element,
                control_label=control_label,
                interaction_kind=interaction_kind,
                link_kind=link_kind,
            )

        expected = site_expected
        used_event = str(getattr(expected, "datalayer_event_name", "") or "").strip()
        event_source = (
            "aep_blueprint_contract" if aep_blueprint_contract else SOURCE_SITE_CRAWLED
        )
        evidence.append(
            f"Expected XDM contract from the AEP blueprint: '{used_event}'"
            if aep_blueprint_contract
            else f"Expected event crawled from site: '{site_event or used_event}'"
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
        scenario["expected_event_name"] = used_event
        scenario["expected_event_source"] = event_source
        # Always require attributable Edge linkClicks for AEP click probes — leftover
        # beacons / site DL matches must not mark Accurate (live: click-to-top Accurate
        # while DevTools shows 0 /ee calls for the arrow).
        if _is_aep(platform):
            scenario = _enforce_aep_probe_link_click_proof(
                scenario,
                capture=capture,
                interaction_filter_key=interaction_filter_key,
                control_label=control_label,
            )
            scenario = _enforce_aep_probe_search_proof(
                scenario,
                capture=capture,
                interaction_filter_key=interaction_filter_key,
                control_label=control_label,
            )
        if capture.datalayer_pushes:
            scenario["observed_contract"] = {
                "datalayer_pushes": list(capture.datalayer_pushes),
                "datalayer_candidates": list(capture.datalayer_candidates),
                "capture_window": dict(capture.capture_window),
                "beacons": [
                    {"url": b.url, "post_data": b.post_data} for b in capture.beacons
                ],
            }
        if audit_logger:
            audit_logger.info(
                f"{scenario_title} prescriptive probe: {label} - "
                f"status={scenario['status']} gap={scenario.get('gap_code')} "
                f"event='{used_event}' source={event_source}",
                {
                    "scenario_id": scenario_id,
                    "expected_event_name": used_event,
                    "expected_event_source": event_source,
                    "blueprint_fallback_event": blueprint_event or None,
                    "site_event_crawled": not aep_blueprint_contract,
                    "blueprint_fallback_disabled": True,
                },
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
    # Automatic exit/outbound-only proof → Mistracked, not Accurate (all platforms).
    try:
        from core.platform.launch.analytics_beacon import ss_beacons_are_exit_link_only
        from core.platform.aep_websdk.xdm_utils import (
            aep_link_clicks_are_exit_only,
            parse_aep_post_data,
        )
        from core.platform.gtm.ga4_collect_utils import (
            ga4_events_from_beacon,
            gtm_click_proofs_are_outbound_exit_only,
        )

        status_u = str(scenario.get("status") or "").upper()
        if status_u == "PASS" and ss_beacons_are_exit_link_only(capture.beacons):
            scenario["status"] = "WARN"
            scenario["gap_code"] = "exit_link"
            scenario["ui_details"] = (
                "Exit Link (lnk_e) fired — mistracked; "
                "expected Custom Link (lnk_o) click tracking"
            )
            scenario["recommendation"] = (
                "Replace automatic exit-link (lnk_e) with intentional custom link "
                "(lnk_o) click tracking for this interaction"
            )
            evidence.append("Only automatic exit-link beacon(s) (pe=lnk_e) observed")
            scenario["evidence"] = list(evidence)
            scenario["details"] = (
                "Tracking calls after interaction: "
                f"{tracking_count} (exit link / lnk_e only — mistracked)"
            )
        elif status_u == "PASS":
            aep_pushes = []
            gtm_pushes = []
            for beacon in capture.beacons or []:
                url = str(getattr(beacon, "url", "") or "")
                post = str(getattr(beacon, "post_data", "") or "")
                if isinstance(beacon, dict):
                    url = str(beacon.get("url") or "")
                    post = str(beacon.get("post_data") or "")
                aep_pushes.extend(parse_aep_post_data(post))
                gtm_pushes.extend(ga4_events_from_beacon(url, post))
            if aep_link_clicks_are_exit_only(aep_pushes):
                scenario["status"] = "WARN"
                scenario["gap_code"] = "exit_link"
                scenario["ui_details"] = (
                    "Exit-link XDM fired (webInteraction.type=exit) — mistracked; "
                    "expected intentional linkClicks with type=other"
                )
                scenario["recommendation"] = (
                    "Replace automatic webInteraction.type=exit with intentional "
                    "linkClicks using type=other for this interaction"
                )
                evidence.append("Only automatic exit-link XDM (type=exit) observed")
                scenario["evidence"] = list(evidence)
                scenario["details"] = (
                    "Tracking calls after interaction: "
                    f"{tracking_count} (AEP type=exit only — mistracked)"
                )
            elif gtm_click_proofs_are_outbound_exit_only(gtm_pushes):
                scenario["status"] = "WARN"
                scenario["gap_code"] = "exit_link"
                scenario["ui_details"] = (
                    "Outbound/exit-style GA4 tracking fired — mistracked; "
                    "expected intentional click event (e.g. cta_click)"
                )
                scenario["recommendation"] = (
                    "Replace automatic outbound/exit-style GA4 tracking with an "
                    "intentional click event for this interaction"
                )
                evidence.append("Only automatic outbound/exit-style GA4 tracking observed")
                scenario["evidence"] = list(evidence)
                scenario["details"] = (
                    "Tracking calls after interaction: "
                    f"{tracking_count} (outbound/exit only — mistracked)"
                )
    except Exception:
        pass
    if _is_aep(platform):
        scenario = _enforce_aep_probe_link_click_proof(
            scenario,
            capture=capture,
            interaction_filter_key=interaction_filter_key,
            control_label=control_label,
        )
        scenario = _enforce_aep_probe_search_proof(
            scenario,
            capture=capture,
            interaction_filter_key=interaction_filter_key,
            control_label=control_label,
        )
    if audit_logger:
        audit_logger.info(
            f"{scenario_title} probe: {label} - tracking calls={tracking_count}"
            f" status={scenario.get('status')}"
        )
    scenario = _attach_element_metadata(
        scenario,
        element=element,
        control_label=control_label,
        interaction_kind=interaction_kind,
        link_kind=link_kind,
    )
    scenario["interaction_filter_key"] = interaction_filter_key
    return _apply_scoped_probe_ui_details(
        scenario,
        interaction_filter_key=interaction_filter_key,
        control_label=control_label,
        element=element,
        tracking_count=tracking_count,
        platform=platform,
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
    from core.contract.goal_generator_from_observed import (
        SOURCE_NO_SITE_EVENT,
        SOURCE_SITE_CRAWLED,
        prefer_site_contract,
    )

    site_expected = prefer_site_contract(
        expected,
        pushes,
        interaction_filter_key=filter_key,
        scenario_id=str(scenario.get("scenario_id") or "").strip() or None,
        platform=platform,
    )
    # Blueprint fallback disabled:
    # expected = site_expected or expected
    # AEP Web SDK exception — see the probe path above: judge Edge XDM beacons against
    # the blueprint contract when the site pushes no datalayer event.
    aep_blueprint_contract = site_expected is None and _is_aep(platform)
    if aep_blueprint_contract:
        site_expected = expected
    if site_expected is None:
        healed = _try_adobe_launch_beacon_heal_proof(
            scenario,
            expected=expected,
            observed=observed,
            platform=platform,
            ui_context={"control_label": label, "section_heading": section},
        )
        if healed is not None:
            healed["interaction_filter_key"] = filter_key
            if pushes or beacons:
                healed["observed_contract"] = {"datalayer_pushes": pushes, "beacons": beacons}
            return healed
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_MISSING_DATALAYER
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        scenario["expected_event_source"] = SOURCE_NO_SITE_EVENT
        scenario["expected_event_name"] = ""
        scenario["recommendation"] = (
            "Site must push a click data-layer event; blueprint cta_click "
            "fallback is disabled."
        )
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_MISSING_DATALAYER,
            label=label,
            section=section,
            platform=platform,
        )
        if pushes:
            scenario["observed_contract"] = {"datalayer_pushes": pushes, "beacons": beacons}
        return scenario

    expected = site_expected
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
        ui_context={"control_label": label, "section_heading": section},
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["expected_event_name"] = str(expected.datalayer_event_name or "")
    scenario["expected_event_source"] = (
        "aep_blueprint_contract" if aep_blueprint_contract else SOURCE_SITE_CRAWLED
    )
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
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    platform: str = "adobe_launch",
    session=None,
    form_label: Optional[str] = None,
    section_heading: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply site-crawled contract (site event only) to a form scenario row."""
    from core.platform.gtm.form_events import (
        event_matches_gtm_form_phase,
        filter_form_phase_pushes,
        find_form_phase_events,
        normalize_prescriptive_form_phase,
    )
    from core.contract.goal_generator_from_observed import (
        SOURCE_NO_SITE_EVENT,
        SOURCE_SITE_CRAWLED,
        prefer_site_contract,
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
    blueprint = generate_contract(filter_key, platform, element, session=session)
    # Blueprint event names (formStart / form_start) are templates only — site push wins.

    platform_norm = str(platform or "").strip().lower()
    phase_key = normalize_prescriptive_form_phase(phase)
    phase_ga4_events = list(ga4_events or [])

    beacons: List[Dict[str, str]] = []
    pushes: List[Dict[str, Any]] = []
    capture_candidates: List[Dict[str, Any]] = []
    capture_window: Dict[str, Any] = {}
    for hit in hits or []:
        if not isinstance(hit, dict):
            continue
        url = str(hit.get("url") or "")
        if url:
            beacons.append({"url": url, "post_data": str(hit.get("post_data") or "")})
        for push_key in push_evidence_keys():
            raw_push = hit.get(push_key)
            if isinstance(raw_push, dict):
                pushes.append(dict(raw_push))
            elif isinstance(raw_push, list):
                pushes.extend(dict(item) for item in raw_push if isinstance(item, dict))
        hit_event = str(hit.get("event") or hit.get("eventName") or "").strip()
        if hit_event:
            pushes.append({"event": hit_event})
        raw_candidates = hit.get("datalayer_candidates")
        if isinstance(raw_candidates, list):
            capture_candidates.extend(
                dict(item) for item in raw_candidates if isinstance(item, dict)
            )
        if isinstance(hit.get("capture_window"), dict):
            capture_window.update(hit["capture_window"])

    for push in datalayer_pushes or []:
        if isinstance(push, dict):
            pushes.append(dict(push))

    if platform_norm == "gtm":
        # Hardcoded GTM phase event (form_start / form_submit) disabled — use site/GA4 only.
        # from core.platform.gtm.form_events import GTM_FORM_PHASE_CANONICAL_EVENT
        # canonical_event = GTM_FORM_PHASE_CANONICAL_EVENT.get(...)
        phase_ga4_events = find_form_phase_events(phase_ga4_events, phase_key) or phase_ga4_events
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

    # Keep only pushes that match this form lifecycle phase (Adobe + GTM).
    phase_pushes = filter_form_phase_pushes(pushes, phase_key)
    if not phase_pushes:
        # Fallback: keep pushes whose event string already matched via hit.event alias
        phase_pushes = [
            p
            for p in pushes
            if isinstance(p, dict)
            and event_matches_gtm_form_phase(
                str(p.get("event") or p.get("eventName") or ""),
                phase_key,
            )
        ]

    observed = build_observed_tracking(beacons=beacons, datalayer_pushes=phase_pushes or pushes)
    site_expected = prefer_site_contract(
        blueprint,
        phase_pushes,
        interaction_filter_key=filter_key,
        scenario_id=str(scenario.get("scenario_id") or "").strip() or None,
        platform=platform,
    )
    # Blueprint fallback disabled:
    # expected = site_expected or blueprint
    # AEP Web SDK exception — see the probe path above: judge Edge XDM beacons against
    # the blueprint contract when the site pushes no datalayer event.
    aep_blueprint_contract = site_expected is None and _is_aep(platform)
    if aep_blueprint_contract:
        site_expected = blueprint
    if site_expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_MISSING_DATALAYER
        scenario["interaction_filter_key"] = filter_key
        scenario["status"] = "FAIL"
        scenario["expected_event_source"] = SOURCE_NO_SITE_EVENT
        scenario["expected_event_name"] = ""
        scenario["recommendation"] = (
            "Site must push a form data-layer event; blueprint formStart/form_start "
            "fallback is disabled."
        )
        if pushes:
            scenario["observed_contract"] = {
                "datalayer_pushes": pushes,
                "datalayer_candidates": capture_candidates,
                "capture_window": capture_window,
                "beacons": beacons,
            }
        return scenario

    expected = site_expected
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["expected_event_name"] = str(expected.datalayer_event_name or "")
    scenario["expected_event_source"] = (
        "aep_blueprint_contract" if aep_blueprint_contract else SOURCE_SITE_CRAWLED
    )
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
    # Keep live/form address stamped before enrich (Phase 2).
    preexisting = (
        dict(scenario.get("element_metadata") or {})
        if isinstance(scenario.get("element_metadata"), dict)
        else {}
    )
    for key in ("selector", "selector_source", "selector_unique", "tag", "id", "data_attrs"):
        if preexisting.get(key) not in (None, "") and key not in element_metadata:
            element_metadata[key] = preexisting[key]
    scenario["element_metadata"] = element_metadata
    if phase_pushes or pushes:
        scenario["observed_contract"] = {
            "datalayer_pushes": phase_pushes or pushes,
            "datalayer_candidates": capture_candidates,
            "capture_window": capture_window,
            "beacons": beacons,
        }
    return scenario


def _scroll_subtype_label(filter_key: str) -> str:
    return " ".join(
        part.capitalize()
        for part in str(filter_key or "").strip().lower().split("_")
    )


def _select_scroll_subtype_site_push(
    pushes: List[Dict[str, Any]],
    filter_key: str,
) -> Optional[Dict[str, Any]]:
    """Pick a scrollInteraction push for a scroll subtype row."""
    from core.audit.data_layer_logging import (
        _filter_pushes_for_scenario_subtype,
        _is_scroll_subtype_filter_key,
    )

    key = str(filter_key or "").strip().lower()
    if not pushes or not _is_scroll_subtype_filter_key(key):
        return None

    matched = _filter_pushes_for_scenario_subtype(pushes, key)
    if matched:
        return dict(matched[-1])

    subtype_label = _scroll_subtype_label(key)
    for push in reversed(list(pushes)):
        if not isinstance(push, dict):
            continue
        event_name = str(push.get("event") or push.get("eventName") or "").strip().lower()
        if "scroll" not in event_name and not isinstance(push.get("scroll"), dict):
            continue
        clone = dict(push)
        scroll_obj = dict(clone.get("scroll") or {})
        scroll_obj["subtype"] = subtype_label
        clone["scroll"] = scroll_obj
        return clone
    return None


def enrich_scroll_scenario_prescriptive(
    scenario: Dict[str, Any],
    *,
    scroll_events: Optional[List[Dict[str, Any]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    beacons: Optional[List[Dict[str, str]]] = None,
    interaction_filter_key: Optional[str] = None,
    platform: str = "adobe_launch",
    session=None,
) -> Dict[str, Any]:
    """Apply site-crawled contract (site event only) to a scroll scenario."""
    from core.contract.goal_generator_from_observed import (
        SOURCE_NO_SITE_EVENT,
        SOURCE_SITE_CRAWLED,
        prefer_site_contract,
    )

    filter_key = str(
        interaction_filter_key or scenario.get("interaction_filter_key") or "scroll"
    ).strip().lower()
    control_label = (
        "Scroll depth" if filter_key == "scroll" else _scroll_subtype_label(filter_key)
    )
    element = {
        "text": "<Scroll Percent>",
        "control_label": control_label,
    }
    blueprint = generate_contract(filter_key, platform, element, session=session)
    # Blueprint event names (scrollDepth / scroll) are templates only — site push wins.

    beacons = list(beacons or [])
    pushes: List[Dict[str, Any]] = list(datalayer_pushes or [])
    beacon_rows: List[Dict[str, str]] = []
    # Launch / AEP audits must not synthesize GA4 display-label pushes into the
    # contract pool (e.g. event="Scroll Depth") — that pollutes site-event selection.
    include_ga4_synthetic = str(platform or "").strip().lower() in {"gtm", "ga4"}
    for event in scroll_events or []:
        if not isinstance(event, dict):
            continue
        url = str(event.get("url") or "")
        post_data = str(event.get("post_data") or "")
        if url:
            beacon_rows.append({"url": url, "post_data": post_data})
        event_type = str(event.get("type") or "")
        if include_ga4_synthetic and event_type == "GA4" and event.get("is_scroll_event"):
            push: Dict[str, Any] = {"event": str(event.get("event_name") or "scroll")}
            for pct in event.get("percents") or []:
                if pct is not None and str(pct).strip():
                    push["percent_scrolled"] = str(pct).strip()
                    break
            if event.get("percent") is not None and "percent_scrolled" not in push:
                push["percent_scrolled"] = str(event.get("percent"))
            pushes.append(push)
        for push_key in push_evidence_keys():
            raw_push = event.get(push_key)
            if isinstance(raw_push, dict):
                pushes.append(dict(raw_push))
            elif isinstance(raw_push, list):
                pushes.extend(dict(item) for item in raw_push if isinstance(item, dict))
        site_event = str(event.get("event") or event.get("event_name") or "").strip()
        if site_event and event_type != "GA4":
            scroll_push: Dict[str, Any] = {"event": site_event}
            if event.get("percent") is not None:
                scroll_push["percent"] = str(event.get("percent"))
            pushes.append(scroll_push)
    for row in beacons:
        if isinstance(row, dict) and row.get("url"):
            beacon_rows.append(
                {
                    "url": str(row.get("url") or ""),
                    "post_data": str(row.get("post_data") or ""),
                }
            )

    if filter_key != "scroll":
        subtype_push = _select_scroll_subtype_site_push(pushes, filter_key)
        pushes = [subtype_push] if subtype_push else pushes

    observed = build_observed_tracking(beacons=beacon_rows, datalayer_pushes=pushes)
    site_expected = prefer_site_contract(
        blueprint,
        pushes,
        interaction_filter_key=filter_key,
        scenario_id=str(scenario.get("scenario_id") or "").strip() or None,
        platform=platform,
    )
    # Blueprint fallback disabled:
    # expected = site_expected or blueprint
    # AEP Web SDK exception — see the probe path above: judge Edge XDM beacons against
    # the blueprint contract when the site pushes no datalayer event.
    aep_blueprint_contract = site_expected is None and _is_aep(platform)
    if aep_blueprint_contract:
        site_expected = blueprint
    if site_expected is None:
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_MISSING_DATALAYER
        scenario["interaction_filter_key"] = filter_key
        # Launch audits: no Adobe site event → Not Present (INFO). GTM keeps FAIL.
        platform_norm = str(platform or "").strip().lower()
        if platform_norm in {"adobe_launch", "launch", "adobe"}:
            scenario["status"] = "INFO"
            scenario["recommendation"] = (
                "Adobe Launch scroll tracking is Not Present for this interaction "
                "(no adobeDataLayer scroll event observed). GA4/GTM is ignored."
            )
        else:
            scenario["status"] = "FAIL"
            scenario["recommendation"] = (
                "Site must push a scroll data-layer event; blueprint scrollDepth/scroll "
                "fallback is disabled."
            )
        scenario["expected_event_source"] = SOURCE_NO_SITE_EVENT
        scenario["expected_event_name"] = ""
        if pushes:
            scenario["observed_contract"] = {
                "datalayer_pushes": pushes,
                "beacons": beacon_rows,
            }
        return scenario

    expected = site_expected
    result = compare(expected, observed)
    scenario = apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    scenario["interaction_filter_key"] = filter_key
    scenario["expected_event_name"] = str(expected.datalayer_event_name or "")
    scenario["expected_event_source"] = (
        "aep_blueprint_contract" if aep_blueprint_contract else SOURCE_SITE_CRAWLED
    )
    scenario["element_metadata"] = {"control_label": control_label}
    if pushes or beacon_rows:
        scenario["observed_contract"] = {
            "datalayer_pushes": pushes,
            "beacons": beacon_rows,
        }

    if filter_key == "scroll":
        from core.interaction.scroll_engine import compute_datalayer_scroll_milestones

        dl_meta = compute_datalayer_scroll_milestones(pushes)
        scenario.update(dl_meta)
        evidence = list(scenario.get("evidence") or [])
        dl_summary = str(dl_meta.get("datalayer_scroll_milestones_summary") or "").strip()
        dl_percents = dl_meta.get("datalayer_scroll_percents") or []
        if dl_summary:
            evidence.append(f"Data layer scroll depth milestones: {dl_summary}")
        if dl_percents:
            evidence.append(
                "Data layer scroll percents: "
                + ", ".join(f"{p}%" for p in dl_percents)
            )
        scenario["evidence"] = evidence
        if dl_meta.get("datalayer_scroll_milestones_met_count", 0) == 0 and pushes:
            scenario["status"] = "FAIL"
            scenario["details"] = (
                f"{scenario.get('details', '')} — scroll data-layer event(s) were observed "
                "but no scroll percentage (25/50/75/100) could be parsed"
            ).strip(" —")
        elif not dl_meta.get("datalayer_scroll_milestones_all_met") and dl_percents:
            current = str(scenario.get("status") or "").upper()
            if current == "PASS":
                scenario["status"] = "WARN"
            scenario["details"] = (
                f"{scenario.get('details', '')} — data layer scroll percentage did not cover "
                f"all depth milestones ({dl_summary})"
            ).strip(" —")

    return scenario


def enrich_scroll_subtype_scenarios_prescriptive(
    scenarios: List[Dict[str, Any]],
    *,
    page_datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    discovery_mode: str = "off",
    audit_type: str = "launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Attach expected_contract (Technical Fix source) to scroll subtype audit rows."""
    from core.interaction.discovery.platform_utils import prescriptive_probe_context

    prescriptive_mode, platform = prescriptive_probe_context(discovery_mode, audit_type)
    if not prescriptive_mode:
        return scenarios

    page_pushes = list(page_datalayer_pushes or [])
    enriched: List[Dict[str, Any]] = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            continue
        filter_key = str(scenario.get("interaction_filter_key") or "").strip().lower()
        observed = (
            scenario.get("observed_contract")
            if isinstance(scenario.get("observed_contract"), dict)
            else {}
        )
        capture_pushes = list(observed.get("datalayer_pushes") or [])
        capture_beacons = list(observed.get("beacons") or [])
        merged_pushes = capture_pushes + page_pushes
        enriched.append(
            enrich_scroll_scenario_prescriptive(
                scenario,
                scroll_events=[],
                datalayer_pushes=merged_pushes,
                beacons=capture_beacons,
                interaction_filter_key=filter_key or None,
                platform=platform,
                session=session,
            )
        )
    return enriched


def _downgrade_aep_cta_without_link_click_evidence(
    scenario: Dict[str, Any],
    *,
    label: str,
    section: str = "",
    aep_hits: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """CTA without link-click XDM: Mistracked when Edge traffic arrived, else Dark Data."""
    from util.aep_xdm_utils import aep_hits_have_page_view_evidence

    hits = list(aep_hits or [])
    has_edge_traffic = bool(hits)
    # Wrong tracking present (page view / other Edge) → Mistracked; silence → Dark Data.
    if has_edge_traffic:
        scenario["status"] = "WARN"
        scenario["gap_code"] = (
            GAP_WRONG_BEACON_TYPE
            if aep_hits_have_page_view_evidence(hits)
            else GAP_WRONG_EVENT
        )
        scenario["details"] = describe_aep_cta_miss_reason(
            [
                {"url": str(h.get("url") or ""), "post_data": str(h.get("post_data") or "")}
                for h in hits
            ]
        )
        scenario["recommendation"] = (
            "Replace page-view-only / wrong Edge tracking with AEP sendEvent "
            "eventType=web.webinteraction.linkClicks and web.webInteraction.linkClicks.value=1 "
            "on CTA clicks."
        )
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="WARN",
            gap_code=str(scenario["gap_code"]),
            label=label,
            section=section,
            platform="aep_websdk",
        )
        return scenario

    scenario["status"] = "FAIL"
    scenario["gap_code"] = GAP_MISSING_TRACKING
    scenario["details"] = (
        "No link-click XDM observed (web.webinteraction.linkClicks with linkClicks.value). "
        "A destination page-view /ee call alone does not prove CTA click tracking."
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
    existing_filter_key = str(scenario.get("interaction_filter_key") or "").strip().lower()
    if isinstance(inventory_item, dict):
        inv_meta = dict(inventory_item.get("element_metadata") or {})
        inv_element = dict(inventory_item.get("element") or {})
        discovery_id = inventory_item.get("discovery_id")
        if not existing_filter_key:
            existing_filter_key = str(
                inventory_item.get("interaction_filter_key") or ""
            ).strip().lower()

    # Prefer live address already stamped on the scenario / WorkerResult (Phase 1).
    preexisting_meta = (
        dict(scenario.get("element_metadata") or {})
        if isinstance(scenario.get("element_metadata"), dict)
        else {}
    )
    live_selector_info = getattr(worker_result, "selector_info", None)
    if not isinstance(live_selector_info, dict):
        live_selector_info = {}
    if not live_selector_info.get("selector") and preexisting_meta.get("selector"):
        # Scenario already carries live fields from _generate_cta_scenarios.
        live_selector_info = {
            "selector": preexisting_meta.get("selector"),
            "source": preexisting_meta.get("selector_source") or "",
        }
        if preexisting_meta.get("selector_unique") is not None:
            live_selector_info["unique"] = preexisting_meta.get("selector_unique")

    element_metadata = {
        "control_label": button_name,
        "placement_id": placement or inv_meta.get("placement_id") or inv_element.get("placement_id") or "",
        "section_heading": section or inv_meta.get("section_heading") or "",
        "link_kind": inv_meta.get("link_kind"),
        "interaction_kind": inv_meta.get("interaction_kind"),
        "discovery_id": discovery_id or preexisting_meta.get("discovery_id"),
        "selector": inv_element.get("selector"),
        "tag": inv_element.get("tag") or inv_meta.get("tag") or preexisting_meta.get("tag"),
        "href": inv_element.get("href") or inv_meta.get("href") or preexisting_meta.get("href"),
        "class": inv_element.get("class") or inv_meta.get("class") or preexisting_meta.get("class"),
        "id": inv_element.get("id") or inv_meta.get("id") or preexisting_meta.get("id"),
        "data_attrs": inv_element.get("data_attrs")
        or inv_meta.get("data_attrs")
        or preexisting_meta.get("data_attrs"),
        "parent_container": inv_element.get("parent_container")
        or inv_meta.get("parent_container")
        or preexisting_meta.get("parent_container"),
        "aria_haspopup": inv_element.get("aria_haspopup")
        or inv_meta.get("aria_haspopup")
        or preexisting_meta.get("aria_haspopup"),
    }
    element_metadata = {k: v for k, v in element_metadata.items() if v not in (None, "")}
    from core.interaction.element_selector import merge_live_selector_into_metadata

    element_metadata = merge_live_selector_into_metadata(
        element_metadata,
        selector_info=live_selector_info if live_selector_info.get("selector") else None,
        inventory_item=inventory_item if isinstance(inventory_item, dict) else None,
    )

    # Prefer the inventory/discovery key so footer links stay text_link and dropdowns stay hover_dropdown.
    if existing_filter_key and existing_filter_key not in {"", "cta"}:
        filter_key = existing_filter_key
    else:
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
    pushes = list(getattr(worker_result, "datalayer_pushes", None) or [])
    candidates = list(getattr(worker_result, "datalayer_candidates", None) or [])
    capture_window = dict(getattr(worker_result, "capture_window", None) or {})
    if candidates:
        pushes = [
            dict(candidate["payload"])
            for candidate in candidates
            if isinstance(candidate, dict) and isinstance(candidate.get("payload"), dict)
        ]
    observed = build_observed_tracking(beacons=beacons, datalayer_pushes=pushes)
    if observed.tracking_count == 0 and int(getattr(worker_result, "tracking_calls", 0) or 0) == 0:
        observed = build_observed_tracking(datalayer_pushes=pushes)

    from core.contract.goal_generator_from_observed import (
        SOURCE_NO_SITE_EVENT,
        SOURCE_SITE_CRAWLED,
        prefer_site_contract,
        select_site_interaction_push,
        _event_name_from_push,
    )

    blueprint_event = str(getattr(expected, "datalayer_event_name", "") or "").strip()
    site_push = select_site_interaction_push(
        pushes,
        interaction_filter_key=filter_key,
    )
    site_event = _event_name_from_push(site_push) if site_push else ""
    site_expected = prefer_site_contract(
        expected,
        pushes,
        interaction_filter_key=filter_key,
        scenario_id=str(scenario.get("scenario_id") or "").strip() or None,
        platform=platform,
    )
    # Blueprint fallback disabled — do not reinject hardcoded contract.
    # expected = site_expected or expected
    if site_expected is None:
        healed = _try_adobe_launch_beacon_heal_proof(
            scenario,
            expected=expected,
            observed=observed,
            platform=platform,
            ui_context={"control_label": button_name, "section_heading": section},
        )
        if healed is not None:
            healed["interaction_filter_key"] = filter_key
            healed["element_metadata"] = element_metadata
            if pushes or beacons:
                healed["observed_contract"] = {
                    "datalayer_pushes": pushes,
                    "datalayer_candidates": candidates,
                    "capture_window": capture_window,
                    "beacons": beacons,
                }
            return healed
        evidence = list(scenario.get("evidence") or [])
        evidence.append(
            "No usable site interaction event crawled; attaching blueprint "
            "expected_contract for per-element heal only"
        )
        scenario["evidence"] = evidence
        scenario["status"] = "FAIL"
        scenario["prescriptive_mode"] = True
        scenario["gap_code"] = GAP_MISSING_DATALAYER
        scenario["expected_event_name"] = ""
        scenario["expected_event_source"] = SOURCE_NO_SITE_EVENT
        scenario["interaction_filter_key"] = filter_key
        scenario["element_metadata"] = element_metadata
        # Keep audit FAIL (no site event), but expose the blueprint contract so
        # Launch heal can still create a selector-scoped rule for this element.
        try:
            contract_payload = expected.to_api_dict()
            if discovery_id:
                contract_payload["discovery_id"] = discovery_id
            scenario_id = str(scenario.get("scenario_id") or "").strip()
            if scenario_id:
                contract_payload["scenario_id"] = scenario_id
            scenario["expected_contract"] = contract_payload
        except Exception:
            pass
        scenario["recommendation"] = (
            "Site must push a data-layer interaction event on this click; "
            "heal can deploy the blueprint contract scoped to this element."
        )
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status="FAIL",
            gap_code=GAP_MISSING_DATALAYER,
            label=button_name,
            section=section,
            platform=platform,
        )
        return scenario

    expected = site_expected
    used_event = str(getattr(expected, "datalayer_event_name", "") or "").strip()
    event_source = SOURCE_SITE_CRAWLED
    scenario["expected_event_name"] = used_event
    scenario["expected_event_source"] = event_source
    evidence = list(scenario.get("evidence") or [])
    evidence.append(f"Expected event crawled from site: '{site_event or used_event}'")
    scenario["evidence"] = evidence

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
    if pushes:
        scenario["observed_contract"] = {
            "datalayer_pushes": pushes,
            "datalayer_candidates": candidates,
            "capture_window": capture_window,
            "beacons": beacons,
        }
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
    if "logo" in haystack:
        return "logo_home"
    if "popup" in haystack or "modal" in haystack:
        return "popup"
    return "button_click"
