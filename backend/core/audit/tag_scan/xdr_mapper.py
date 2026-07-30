"""Tag Scan XDR mapping for Launch, GTM, and AEP Web SDK platform parsers."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlmodel import Session

from core.audit.tag_scan.schemas import (
    AepEventMarker,
    AepParseResult,
    DiscoveryResult,
    FetchResult,
    GtmParseResult,
    GtmTagDetail,
    LaunchParseResult,
    LaunchRuleDetail,
    XdrMappingItem,
    XdrMappingResult,
)
from core.platform.launch.trigger_types import canonicalize_trigger_type

CLASSIFICATION_MAPPED = "mapped"
CLASSIFICATION_MISSING = "missing"
CLASSIFICATION_AMBIGUOUS = "ambiguous"
CLASSIFICATION_UNSUPPORTED = "unsupported"
CLASSIFICATION_NOT_APPLICABLE = "not_applicable"
# Inventory-only rows when no XDR blueprint exists (not a mapping failure).
CLASSIFICATION_OBSERVED = "observed"

_CLASSIFICATION_KEYS = (
    CLASSIFICATION_MAPPED,
    CLASSIFICATION_MISSING,
    CLASSIFICATION_AMBIGUOUS,
    CLASSIFICATION_UNSUPPORTED,
    CLASSIFICATION_NOT_APPLICABLE,
    CLASSIFICATION_OBSERVED,
)

COMPLETENESS_AWAITING_BLUEPRINT = "awaiting_blueprint"

_LAUNCH_PLATFORMS = frozenset({"adobe_launch", "adobe_dtm", "launch"})
_GTM_PLATFORMS = frozenset({"gtm"})
_AEP_PLATFORMS = frozenset({"aep", "aep_websdk", "aep_launch_hosted", "aep_standalone"})

_PAGE_VIEW_XDM_HINTS = frozenset(
    {
        "web.webpagedetails.pageviews",
        "web.webPageDetails.pageViews".lower(),
        "pageviews",
        "pageview",
    }
)

_EVENT_NAME_RE = re.compile(r"\bevent\d+\b", re.IGNORECASE)


def load_launch_xdr_expectations(
    project_data: dict | None,
    *,
    platform_scope: str = "launch",
) -> list[dict]:
    """Flatten XDR events from the goals -> kpi_categories -> kpis -> metrics tree."""
    if not isinstance(project_data, dict):
        return []

    goals = project_data.get("goals") or []
    if not isinstance(goals, list):
        return []

    expectations: list[dict] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        goal_id = goal.get("goal_id")
        goal_name = goal.get("goal_name") or goal.get("name") or ""

        kpi_categories = goal.get("kpi_categories") or []
        if not isinstance(kpi_categories, list):
            continue

        for category in kpi_categories:
            if not isinstance(category, dict):
                continue
            category_id = category.get("kpi_category_id")
            category_name = category.get("kpi_category_name") or category.get("name") or ""

            kpis = category.get("kpis") or []
            if not isinstance(kpis, list):
                continue

            for kpi in kpis:
                if not isinstance(kpi, dict):
                    continue
                kpi_id = kpi.get("kpi_id")
                kpi_name = kpi.get("kpi_name") or kpi.get("name") or ""

                metrics = kpi.get("metrics") or []
                if not isinstance(metrics, list):
                    continue

                for metric in metrics:
                    if not isinstance(metric, dict):
                        continue
                    metric_id = metric.get("metric_id")
                    metric_name = metric.get("metric_name") or metric.get("name") or ""

                    events = metric.get("events") or []
                    if not isinstance(events, list):
                        continue

                    for event in events:
                        if not isinstance(event, dict):
                            continue
                        event_name = str(
                            event.get("event_name")
                            or event.get("name")
                            or ""
                        ).strip()
                        datalayer_event_name = str(
                            event.get("datalayer_event_name")
                            or event.get("event_datalayer_event_name")
                            or ""
                        ).strip()
                        if not event_name and not datalayer_event_name:
                            continue

                        xdr_item = event_name or datalayer_event_name
                        expectations.append(
                            {
                                "xdr_item": xdr_item,
                                "goal_id": goal_id,
                                "goal_name": goal_name,
                                "kpi_category_id": category_id,
                                "kpi_category_name": category_name,
                                "kpi_id": kpi_id,
                                "kpi_name": kpi_name,
                                "metric_id": metric_id,
                                "metric_name": metric_name,
                                "event_id": event.get("event_id"),
                                "event_name": event_name,
                                "event_trigger_type": event.get("event_trigger_type"),
                                "datalayer_event_name": datalayer_event_name,
                                "event_scope": event.get("event_scope"),
                                "event_details": event.get("event_details"),
                                "platform_scope": platform_scope,
                            }
                        )

    return expectations


def load_gtm_xdr_expectations(project_data: dict | None) -> list[dict]:
    """Flatten XDR expectations scoped for GTM Tag Scan mapping."""
    return load_launch_xdr_expectations(project_data, platform_scope="gtm")


def load_aep_xdr_expectations(project_data: dict | None) -> list[dict]:
    """Flatten XDR expectations scoped for AEP Web SDK Tag Scan mapping."""
    return load_launch_xdr_expectations(project_data, platform_scope="aep")


def load_project_xdr_expectations(
    session: Session,
    project_id: int,
    *,
    platform: str = "launch",
) -> list[dict]:
    """Load flattened XDR expectations for a project and parser platform."""
    from db.query.project_queries import get_complete_details_by_project

    row = get_complete_details_by_project(session, project_id, active_only=True)
    if row is None or not isinstance(row.project_data, dict):
        return []
    normalized = _normalize_platform(platform)
    if normalized in _GTM_PLATFORMS:
        return load_gtm_xdr_expectations(row.project_data)
    if normalized in _AEP_PLATFORMS:
        return load_aep_xdr_expectations(row.project_data)
    return load_launch_xdr_expectations(row.project_data)


REASON_NO_XDR_EXPECTATIONS = "no_xdr_expectations"
REASON_DRAFT_FROM_CONTAINER = "draft_from_container"


def map_launch_parse_to_xdr(
    parse: LaunchParseResult,
    expectations: list[dict],
    *,
    platform: str = "launch",
) -> XdrMappingResult:
    """Compare Launch parser output against flattened XDR expectations."""
    normalized_platform = _normalize_platform(platform)
    if not expectations:
        return build_observed_inventory_mapping(
            platform=normalized_platform,
            launch_parse=parse,
        )

    items: list[XdrMappingItem] = []
    for expectation in expectations:
        if not isinstance(expectation, dict):
            continue
        if normalized_platform not in _LAUNCH_PLATFORMS:
            items.append(
                _build_item(
                    platform=normalized_platform,
                    expectation=expectation,
                    classification=CLASSIFICATION_NOT_APPLICABLE,
                    confidence="high",
                    reason="platform_not_supported_in_launch_mapper",
                )
            )
            continue

        item = _classify_expectation(parse, expectation, platform=normalized_platform)
        items.append(item)

    return XdrMappingResult(
        platform=normalized_platform,
        items=items,
        counts=_count_classifications(items),
    )


def map_gtm_parse_to_xdr(
    parse: GtmParseResult,
    expectations: list[dict],
    *,
    platform: str = "gtm",
) -> XdrMappingResult:
    """Compare GTM parser output against flattened XDR expectations."""
    normalized_platform = _normalize_platform(platform)
    if not expectations:
        return build_observed_inventory_mapping(
            platform=normalized_platform,
            gtm_parse=parse,
        )

    items: list[XdrMappingItem] = []
    for expectation in expectations:
        if not isinstance(expectation, dict):
            continue
        if normalized_platform not in _GTM_PLATFORMS:
            items.append(
                _build_item(
                    platform=normalized_platform,
                    expectation=expectation,
                    classification=CLASSIFICATION_NOT_APPLICABLE,
                    confidence="high",
                    reason="platform_not_supported_in_gtm_mapper",
                )
            )
            continue

        items.append(_classify_gtm_expectation(parse, expectation, platform=normalized_platform))

    return XdrMappingResult(
        platform=normalized_platform,
        items=items,
        counts=_count_classifications(items),
    )


def map_aep_parse_to_xdr(
    parse: AepParseResult,
    expectations: list[dict],
    *,
    platform: str = "aep",
) -> XdrMappingResult:
    """Compare AEP Web SDK parser output against flattened XDR expectations."""
    normalized_platform = _normalize_platform(platform)
    if not expectations:
        return build_observed_inventory_mapping(
            platform=normalized_platform,
            aep_parse=parse,
        )

    items: list[XdrMappingItem] = []
    for expectation in expectations:
        if not isinstance(expectation, dict):
            continue
        if normalized_platform not in _AEP_PLATFORMS:
            items.append(
                _build_item(
                    platform=normalized_platform,
                    expectation=expectation,
                    classification=CLASSIFICATION_NOT_APPLICABLE,
                    confidence="high",
                    reason="platform_not_supported_in_aep_mapper",
                )
            )
            continue

        items.append(
            _classify_aep_expectation(parse, expectation, platform=normalized_platform)
        )

    return XdrMappingResult(
        platform=normalized_platform,
        items=items,
        counts=_count_classifications(items),
    )


def build_observed_inventory_mapping(
    *,
    platform: str,
    launch_parse: LaunchParseResult | None = None,
    gtm_parse: GtmParseResult | None = None,
    aep_parse: AepParseResult | None = None,
) -> XdrMappingResult:
    """Emit observed container inventory when the project has no XDR expectations.

    Without a blueprint there is nothing to classify as mapped/missing, but Tag Scan
    should still surface recovered rules/tags so the UI is not empty.

    Inventory rows use classification ``observed`` (not unsupported/Mistracked).
    """
    normalized_platform = _normalize_platform(platform)
    items: list[XdrMappingItem] = []

    if launch_parse is not None and normalized_platform in _LAUNCH_PLATFORMS:
        for rule in launch_parse.rule_details:
            label = str(rule.name or rule.rule_id or "unnamed_launch_rule").strip()
            trigger = _observed_launch_trigger(rule)
            items.append(
                XdrMappingItem(
                    item_id=str(rule.rule_id or label),
                    interaction_type=trigger,
                    tracking_event=label,
                    platform=normalized_platform,
                    xdr_item=label,
                    classification=CLASSIFICATION_OBSERVED,
                    confidence="medium",
                    reason_code=REASON_NO_XDR_EXPECTATIONS,
                    source_refs=[{"artifact_url": launch_parse.artifact_url}],
                    expected={},
                    observed={
                        "matched_rule_id": rule.rule_id,
                        "matched_rule_name": rule.name,
                        "event_count": len(rule.events),
                        "action_count": len(rule.actions),
                        "inventory_only": True,
                        "draft_candidate": True,
                    },
                    matched_rule_id=rule.rule_id or None,
                    matched_rule_name=rule.name or None,
                )
            )

    if gtm_parse is not None and normalized_platform in _GTM_PLATFORMS:
        for tag in gtm_parse.tag_details:
            label = str(
                tag.name or tag.event_name or tag.tag_id or "unnamed_gtm_tag"
            ).strip()
            trigger = str(tag.event_name or ("page_view" if tag.is_page_view else "")).strip()
            items.append(
                XdrMappingItem(
                    item_id=str(tag.tag_id or label),
                    interaction_type=trigger or "unknown",
                    tracking_event=label,
                    platform=normalized_platform,
                    xdr_item=label,
                    classification=CLASSIFICATION_OBSERVED,
                    confidence="medium",
                    reason_code=REASON_NO_XDR_EXPECTATIONS,
                    source_refs=[{"artifact_url": gtm_parse.artifact_url}],
                    expected={},
                    observed={
                        "matched_rule_id": tag.tag_id,
                        "matched_rule_name": tag.name or tag.event_name or tag.tag_id,
                        "matched_tag_id": tag.tag_id,
                        "matched_tag_name": tag.name or tag.event_name or tag.tag_id,
                        "inventory_only": True,
                        "draft_candidate": True,
                    },
                    matched_rule_id=tag.tag_id or None,
                    matched_rule_name=tag.name or tag.event_name or tag.tag_id or None,
                )
            )

    if aep_parse is not None and normalized_platform in _AEP_PLATFORMS:
        for marker in aep_parse.event_markers:
            label = str(
                marker.name
                or marker.xdm_event_type
                or marker.datalayer_event_name
                or marker.marker_id
                or "unnamed_aep_marker"
            ).strip()
            trigger = str(
                marker.datalayer_event_name or marker.event_type or marker.xdm_event_type or ""
            ).strip()
            items.append(
                XdrMappingItem(
                    item_id=str(marker.marker_id or label),
                    interaction_type=trigger or "unknown",
                    tracking_event=label,
                    platform=normalized_platform,
                    xdr_item=label,
                    classification=CLASSIFICATION_OBSERVED,
                    confidence="medium",
                    reason_code=REASON_NO_XDR_EXPECTATIONS,
                    source_refs=[{"artifact_url": marker.artifact_url or ""}],
                    expected={},
                    observed={
                        "matched_rule_id": marker.marker_id,
                        "matched_rule_name": label,
                        "xdm_event_type": marker.xdm_event_type,
                        "inventory_only": True,
                        "draft_candidate": True,
                    },
                    matched_rule_id=marker.marker_id or None,
                    matched_rule_name=label,
                )
            )

    if not items:
        items.append(
            XdrMappingItem(
                item_id="xdr_blueprint_missing",
                interaction_type="",
                tracking_event="No XDR blueprint — no container rules recovered",
                platform=normalized_platform,
                xdr_item="No XDR blueprint — no container rules recovered",
                classification=CLASSIFICATION_OBSERVED,
                confidence="high",
                reason_code=REASON_NO_XDR_EXPECTATIONS,
                source_refs=[],
                expected={},
                observed={"inventory_only": True, "draft_candidate": False},
            )
        )

    return XdrMappingResult(
        platform=normalized_platform,
        items=items,
        counts=_count_classifications(items),
    )


def build_draft_blueprint_from_parse(
    *,
    platform: str,
    launch_parse: LaunchParseResult | None = None,
    gtm_parse: GtmParseResult | None = None,
    aep_parse: AepParseResult | None = None,
    project_title: str = "",
    project_domain: str = "",
) -> dict | None:
    """Draft a Define Goals tree from recovered container inventory (Option C).

    Returns None when there are no draftable rules/tags/markers. The draft is
    reviewable — saving it is a separate explicit step.
    """
    normalized_platform = _normalize_platform(platform)
    metrics: list[dict] = []

    if launch_parse is not None and normalized_platform in _LAUNCH_PLATFORMS:
        for index, rule in enumerate(launch_parse.rule_details, start=1):
            draft = _draft_metric_from_launch_rule(rule, index=index)
            if draft:
                metrics.append(draft)

    if gtm_parse is not None and normalized_platform in _GTM_PLATFORMS:
        for index, tag in enumerate(gtm_parse.tag_details, start=1):
            draft = _draft_metric_from_gtm_tag(tag, index=index)
            if draft:
                metrics.append(draft)

    if aep_parse is not None and normalized_platform in _AEP_PLATFORMS:
        for index, marker in enumerate(aep_parse.event_markers, start=1):
            draft = _draft_metric_from_aep_marker(marker, index=index)
            if draft:
                metrics.append(draft)

    if not metrics:
        return None

    return {
        "project_title": project_title or "Draft from Tag Scan",
        "project_platform": "web",
        "project_domain": project_domain or "",
        "goals": [
            {
                "goal_id": -1,
                "goal_name": "Draft from Tag Scan",
                "kpi_categories": [
                    {
                        "kpi_category_id": -1,
                        "kpi_category_name": "Observed container inventory",
                        "kpis": [
                            {
                                "kpi_id": -1,
                                "kpi_name": "Deployed rules and tags",
                                "metrics": metrics,
                            }
                        ],
                    }
                ],
            }
        ],
        "draft_meta": {
            "source": "tag_scan",
            "platform": normalized_platform,
            "generated_from": "observed_inventory",
            "metric_count": len(metrics),
            "reason_code": REASON_DRAFT_FROM_CONTAINER,
        },
    }


def _draft_trigger_label(raw: str) -> str:
    canonical = canonicalize_trigger_type(raw)
    if canonical == "pageload":
        return "Pageload"
    if canonical == "click":
        return "Click"
    if canonical == "scroll":
        return "Scroll"
    if canonical == "submit":
        return "Submit"
    if canonical == "focus":
        return "Focus"
    if canonical == "change":
        return "Change"
    if canonical == "blur":
        return "Blur"
    if canonical == "mouseover":
        return "Mouseover"
    if canonical == "interaction":
        return "Click"
    lowered = str(raw or "").strip().lower()
    if lowered in {"pageload", "page_load", "pageview", "libraryloaded", "domready"}:
        return "Pageload"
    if lowered in {"page_view", "pageview"}:
        return "Pageload"
    if lowered:
        return str(raw).strip()[:64] or "Click"
    return "Click"


def _draft_metric_from_launch_rule(rule: LaunchRuleDetail, *, index: int) -> dict | None:
    label = str(rule.name or rule.rule_id or "").strip()
    if not label:
        return None
    trigger_raw = _observed_launch_trigger(rule)
    datalayer = ""
    if rule.events:
        settings = (
            rule.events[0].settings_summary
            if isinstance(rule.events[0].settings_summary, dict)
            else {}
        )
        datalayer = str(settings.get("eventKey") or settings.get("type") or "").strip()
    if not datalayer and trigger_raw not in {"unknown", ""}:
        datalayer = trigger_raw
    trigger_label = _draft_trigger_label(trigger_raw or datalayer)
    return {
        "metric_id": -index,
        "metric_name": label,
        "events": [
            {
                "event_id": -index,
                "event_name": label,
                "datalayer_event_name": datalayer or label,
                "event_trigger_type": trigger_label,
                "event_scope": "Global",
                "event_details": (
                    f"Drafted from Tag Scan Launch rule "
                    f"{rule.rule_id or label}"
                ),
            }
        ],
        "dimensions": [],
    }


def _draft_metric_from_gtm_tag(tag: GtmTagDetail, *, index: int) -> dict | None:
    label = str(tag.name or tag.event_name or tag.tag_id or "").strip()
    if not label:
        return None
    datalayer = str(tag.event_name or ("page_view" if tag.is_page_view else "")).strip()
    trigger_label = _draft_trigger_label(
        "pageload" if tag.is_page_view else (datalayer or "click")
    )
    return {
        "metric_id": -index,
        "metric_name": label,
        "events": [
            {
                "event_id": -index,
                "event_name": label,
                "datalayer_event_name": datalayer or label,
                "event_trigger_type": trigger_label,
                "event_scope": "Global",
                "event_details": f"Drafted from Tag Scan GTM tag {tag.tag_id or label}",
            }
        ],
        "dimensions": [],
    }


def _draft_metric_from_aep_marker(marker: AepEventMarker, *, index: int) -> dict | None:
    label = str(
        marker.name
        or marker.xdm_event_type
        or marker.datalayer_event_name
        or marker.marker_id
        or ""
    ).strip()
    if not label:
        return None
    datalayer = str(
        marker.datalayer_event_name or marker.event_type or marker.xdm_event_type or ""
    ).strip()
    trigger_label = _draft_trigger_label(datalayer or marker.event_type or "click")
    return {
        "metric_id": -index,
        "metric_name": label,
        "events": [
            {
                "event_id": -index,
                "event_name": label,
                "datalayer_event_name": datalayer or label,
                "event_trigger_type": trigger_label,
                "event_scope": "Global",
                "event_details": (
                    f"Drafted from Tag Scan AEP marker {marker.marker_id or label}"
                ),
            }
        ],
        "dimensions": [],
    }


def _observed_launch_trigger(rule: LaunchRuleDetail) -> str:
    if not rule.events:
        return "unknown"
    event = rule.events[0]
    settings = event.settings_summary if isinstance(event.settings_summary, dict) else {}
    for key in ("eventKey", "method", "type"):
        value = settings.get(key)
        if value:
            return str(value)
    return str(event.leaf or "unknown")


def build_coverage_summary(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    parse: LaunchParseResult,
    mapping: XdrMappingResult,
    *,
    gtm_parse: GtmParseResult | None = None,
) -> dict:
    """Build Tag Scan coverage summary fields for evidence_summary."""
    return build_tag_scan_coverage_summary(
        discovery,
        fetch,
        mapping,
        launch_parse=parse,
        gtm_parse=gtm_parse,
    )


def build_tag_scan_coverage_summary(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    *,
    launch_parse: LaunchParseResult | None = None,
    gtm_parse: GtmParseResult | None = None,
    aep_parse: AepParseResult | None = None,
    audit_context: str | None = None,
) -> dict:
    """Build Tag Scan coverage summary for Launch, GTM, and/or AEP parser output."""
    from core.platform.display_labels import platforms_for_user_display

    fetched_or_attempted = [
        artifact
        for artifact in fetch.artifacts
        if artifact.status
        in {"fetched", "missing", "auth_required", "inaccessible"}
    ]
    counts = dict(mapping.counts)
    launch_parse = launch_parse or LaunchParseResult(parse_status="failed")
    launch_rules_count = len(launch_parse.rule_details)
    gtm_tags = len(gtm_parse.tag_details) if gtm_parse is not None else None
    aep_signals = len(aep_parse.config_signals) if aep_parse is not None else None

    if gtm_parse is not None or aep_parse is not None:
        launch_rules_found = launch_rules_count if launch_rules_count > 0 else None
    else:
        launch_rules_found = launch_rules_count

    platforms_display = list(discovery.platforms_detected_display or [])
    if not platforms_display:
        platforms_display = platforms_for_user_display(
            discovery.platforms_detected,
            audit_context=audit_context,
        )

    return {
        "scan_type": "tag_scan",
        "container_files_checked": len(fetched_or_attempted),
        "platforms_detected": list(discovery.platforms_detected),
        "platforms_detected_display": platforms_display,
        "launch_rules_found": launch_rules_found,
        "gtm_tags_found": gtm_tags,
        "aep_config_signals_found": aep_signals,
        "xdr_items_mapped": counts.get(CLASSIFICATION_MAPPED, 0),
        "xdr_items_missing": counts.get(CLASSIFICATION_MISSING, 0),
        "xdr_items_ambiguous": counts.get(CLASSIFICATION_AMBIGUOUS, 0),
        "xdr_items_unsupported": counts.get(CLASSIFICATION_UNSUPPORTED, 0),
        "xdr_items_observed": counts.get(CLASSIFICATION_OBSERVED, 0),
        "exact_validation_run": False,
    }


def tag_scan_classification_to_status(
    classification: str | None,
    *,
    reason_code: str | None = None,
) -> str:
    """Map Tag Scan classifications to Page/Deep scenario statuses.

    ``mapped`` and ``observed`` are PASS (Accurate). Legacy inventory rows stored
    as unsupported with ``no_xdr_expectations`` also count as PASS.
    """
    value = str(classification or "").strip().lower()
    reason = str(reason_code or "").strip().lower()

    if value in {CLASSIFICATION_MAPPED, CLASSIFICATION_OBSERVED}:
        return "PASS"
    if value == CLASSIFICATION_MISSING:
        return "FAIL"
    if value == CLASSIFICATION_NOT_APPLICABLE:
        return "INFO"
    if value in {CLASSIFICATION_AMBIGUOUS, CLASSIFICATION_UNSUPPORTED}:
        if reason == REASON_NO_XDR_EXPECTATIONS:
            return "PASS"
        return "WARN"
    return "WARN"


def _tag_scan_scenario_id_for_trigger(interaction_type: str | None, index: int) -> str:
    """Choose scenario_ids that land in the same PRD categories as Page/Deep Scan."""
    trigger = str(interaction_type or "").strip().lower().replace("-", "_").replace(" ", "_")

    if trigger in {
        "pageload",
        "page_load",
        "pageview",
        "page_view",
        "libraryloaded",
        "library_loaded",
        "domready",
        "dom_ready",
    }:
        return "adobe_launch"
    if trigger in {"form", "form_submit", "submit", "formstart", "form_start"}:
        return f"form_tracking_{index}"
    if trigger in {"scroll", "scroll_depth"}:
        return "scroll_depth_tracking"
    if "404" in trigger or "error" in trigger:
        return "page404_error_tagging"
    if trigger in {
        "click",
        "button",
        "button_click",
        "cta",
        "custom",
        "search",
        "video",
        "unknown",
        "",
    }:
        return f"cta_interaction_{index}"
    return f"cta_interaction_{index}"


def tag_scan_mapping_to_scenario_results(
    mapping: XdrMappingResult,
) -> List[Dict[str, Any]]:
    """Convert Tag Scan mapping items into Page/Deep-compatible scenario dicts."""
    scenarios: List[Dict[str, Any]] = []
    for index, item in enumerate(mapping.items or [], start=1):
        status = tag_scan_classification_to_status(
            item.classification,
            reason_code=item.reason_code,
        )
        title = str(
            item.tracking_event or item.xdr_item or item.item_id or f"item_{index}"
        ).strip()
        scenarios.append(
            {
                "scenario_id": _tag_scan_scenario_id_for_trigger(
                    item.interaction_type, index
                ),
                "scenario_title": title,
                "status": status,
            }
        )
    return scenarios


def calculate_tag_scan_health_score(mapping: XdrMappingResult) -> Dict[str, Any]:
    """Score Tag Scan with the same PRD weighted formula as Page/Deep Scan.

    Classifications map to statuses first (``mapped``/``observed`` → PASS), then
    ``calculate_weighted_health_score`` applies PASS=1.0 / WARN=0.5 / FAIL=0.0
    with category weights.
    """
    from core.audit.scoring import (
        calculate_weighted_health_score,
        category_scores_to_percentage_map,
        count_scenario_statuses,
    )

    scenarios = tag_scan_mapping_to_scenario_results(mapping)
    counts = count_scenario_statuses(scenarios)
    if not scenarios:
        return {
            "health_score": 0,
            "total_scenarios": 0,
            "passed_scenarios": 0,
            "failed_scenarios": 0,
            "warning_scenarios": 0,
            "category_scores": {},
            "category_breakdown": {},
        }

    weighted = calculate_weighted_health_score(scenarios)
    category_breakdown = weighted.get("category_scores") or {}

    return {
        "health_score": int(weighted.get("health_score", 0) or 0),
        "total_scenarios": counts["total"],
        "passed_scenarios": counts["passed"],
        "failed_scenarios": counts["failed"],
        "warning_scenarios": counts["warning"],
        "category_scores": category_scores_to_percentage_map(category_breakdown),
        "category_breakdown": category_breakdown,
    }


def determine_completeness_status(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    parse: LaunchParseResult,
    mapping: XdrMappingResult,
    *,
    gtm_parse: GtmParseResult | None = None,
    platform: str = "launch",
) -> str:
    """Completeness rules for Launch or GTM Tag Scan slices."""
    return determine_tag_scan_completeness_status(
        discovery,
        fetch,
        mapping,
        platform=platform,
        launch_parse=parse,
        gtm_parse=gtm_parse,
    )


def determine_tag_scan_completeness_status(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    *,
    platform: str,
    launch_parse: LaunchParseResult | None = None,
    gtm_parse: GtmParseResult | None = None,
    aep_parse: AepParseResult | None = None,
) -> str:
    normalized = _normalize_platform(platform)
    if normalized in _GTM_PLATFORMS:
        return _determine_gtm_completeness(discovery, fetch, mapping, gtm_parse)
    if normalized in _AEP_PLATFORMS:
        return _determine_aep_completeness(discovery, fetch, mapping, aep_parse)
    return _determine_launch_completeness(discovery, fetch, mapping, launch_parse)


def _is_inventory_only_mapping(mapping: XdrMappingResult) -> bool:
    """True when every item is no-XDR inventory (observed), not a mapping failure."""
    items = list(mapping.items or [])
    if not items:
        return False
    return all(
        item.classification == CLASSIFICATION_OBSERVED
        or item.reason_code == REASON_NO_XDR_EXPECTATIONS
        for item in items
    )


def _true_unresolved_count(mapping: XdrMappingResult) -> int:
    """Ambiguous/unsupported that are real mapping issues (excludes inventory-only)."""
    count = int(mapping.counts.get(CLASSIFICATION_AMBIGUOUS, 0) or 0)
    for item in mapping.items or []:
        if item.classification != CLASSIFICATION_UNSUPPORTED:
            continue
        if item.reason_code == REASON_NO_XDR_EXPECTATIONS:
            continue
        count += 1
    return count


def _determine_launch_completeness(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: LaunchParseResult | None,
) -> str:
    launch_parse = parse or LaunchParseResult(parse_status="failed")
    launch_detected = any(
        platform in _LAUNCH_PLATFORMS or platform in {"adobe_launch", "adobe_dtm"}
        for platform in discovery.platforms_detected
    )
    launch_artifacts = [
        artifact
        for artifact in discovery.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
    ]
    if not launch_detected and not launch_artifacts:
        return "failed"

    fetched_launch = [
        artifact
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
        and artifact.status == "fetched"
    ]
    if not fetched_launch:
        return "failed"

    if launch_parse.parse_status == "failed":
        return "failed"

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if (
        launch_parse.parse_status == "partial"
        or launch_parse.warnings
        or fetch_warnings
        or missing_refs
        or unresolved > 0
    ):
        return "partial"

    if inventory_only:
        return COMPLETENESS_AWAITING_BLUEPRINT

    return "complete"


def _determine_gtm_completeness(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: GtmParseResult | None,
) -> str:
    gtm_parse = parse or GtmParseResult(parse_status="failed")
    gtm_detected = "gtm" in set(discovery.platforms_detected)
    gtm_artifacts = [artifact for artifact in discovery.artifacts if artifact.platform == "gtm"]
    if not gtm_detected and not gtm_artifacts:
        return "failed"

    fetched_gtm = [
        artifact
        for artifact in fetch.artifacts
        if artifact.platform == "gtm" and artifact.status == "fetched"
    ]
    if not fetched_gtm:
        return "failed"

    if gtm_parse.parse_status == "failed":
        return "failed"

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform == "gtm"
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if (
        gtm_parse.parse_status == "partial"
        or gtm_parse.warnings
        or fetch_warnings
        or missing_refs
        or unresolved > 0
    ):
        return "partial"

    if inventory_only:
        return COMPLETENESS_AWAITING_BLUEPRINT

    return "complete"


def _determine_aep_completeness(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: AepParseResult | None,
) -> str:
    aep_parse = parse or AepParseResult(parse_status="failed")
    aep_detected = bool(
        {"aep_launch_hosted", "aep_standalone"} & set(discovery.platforms_detected)
    )
    aep_artifacts = [
        artifact
        for artifact in discovery.artifacts
        if artifact.platform in {"aep_launch_hosted", "aep_standalone"}
    ]
    if not aep_detected and not aep_artifacts:
        return "failed"

    has_launch_fetch = any(
        artifact.platform in {"adobe_launch", "adobe_dtm"} and artifact.status == "fetched"
        for artifact in fetch.artifacts
    )
    has_alloy_fetch = any(
        artifact.platform == "aep_standalone" and artifact.status == "fetched"
        for artifact in fetch.artifacts
    )
    if aep_parse.deployment_pattern == "standalone" and not has_alloy_fetch:
        return "failed"
    if aep_parse.deployment_pattern in {"launch_hosted", "hybrid"} and not (
        has_launch_fetch or has_alloy_fetch
    ):
        if not aep_parse.config_signals:
            return "failed"

    if aep_parse.parse_status == "failed":
        return "failed"

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm", "aep_standalone"}
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if (
        aep_parse.parse_status == "partial"
        or aep_parse.warnings
        or fetch_warnings
        or missing_refs
        or unresolved > 0
    ):
        return "partial"

    if inventory_only:
        return COMPLETENESS_AWAITING_BLUEPRINT

    return "complete"


def _normalize_platform(platform: str) -> str:
    value = str(platform or "launch").strip().lower()
    if value in {"adobe_launch", "adobe_dtm"}:
        return value
    if value == "launch":
        return "launch"
    if value == "gtm":
        return "gtm"
    if value in {"aep", "aep_websdk", "aep_launch_hosted", "aep_standalone"}:
        return "aep"
    return value


def _count_classifications(items: Sequence[XdrMappingItem]) -> dict[str, int]:
    counts = {key: 0 for key in _CLASSIFICATION_KEYS}
    for item in items:
        counts[item.classification] = counts.get(item.classification, 0) + 1
    return counts


def _build_item(
    *,
    platform: str,
    expectation: dict,
    classification: str,
    confidence: str,
    reason: str,
    source: Optional[dict] = None,
    matched_rule: Optional[LaunchRuleDetail] = None,
    matched_tag: Optional[GtmTagDetail] = None,
    matched_marker: Optional[AepEventMarker] = None,
) -> XdrMappingItem:
    xdr_item = str(expectation.get("xdr_item") or expectation.get("event_name") or "")
    trigger = str(expectation.get("event_trigger_type") or "").strip()
    matched_id = None
    matched_name = None
    if matched_rule is not None:
        matched_id = matched_rule.rule_id
        matched_name = matched_rule.name
    elif matched_tag is not None:
        matched_id = matched_tag.tag_id
        matched_name = matched_tag.name or matched_tag.event_name or matched_tag.tag_id
    elif matched_marker is not None:
        matched_id = matched_marker.marker_id
        matched_name = matched_marker.name or matched_marker.xdm_event_type or matched_marker.marker_id
    return XdrMappingItem(
        item_id=xdr_item,
        interaction_type=trigger,
        tracking_event=xdr_item,
        platform=platform,
        xdr_item=xdr_item,
        classification=classification,
        confidence=confidence,
        reason_code=reason,
        source_refs=[source] if source else [],
        expected=dict(expectation),
        observed={
            "matched_rule_id": matched_id,
            "matched_rule_name": matched_name,
            "matched_tag_id": matched_id,
            "matched_tag_name": matched_name,
        },
        matched_rule_id=matched_id,
        matched_rule_name=matched_name,
    )


def _classify_expectation(
    parse: LaunchParseResult,
    expectation: dict,
    *,
    platform: str,
) -> XdrMappingItem:
    expected_trigger = canonicalize_trigger_type(expectation.get("event_trigger_type"))
    event_name = str(expectation.get("event_name") or "").strip()
    datalayer_event_name = str(expectation.get("datalayer_event_name") or "").strip()
    search_terms = _expectation_search_terms(event_name, datalayer_event_name)

    candidates: list[Tuple[LaunchRuleDetail, dict]] = []
    for rule in parse.rule_details:
        score = _score_rule_match(
            rule,
            expected_trigger=expected_trigger,
            search_terms=search_terms,
            datalayer_event_name=datalayer_event_name,
        )
        if score["considered"]:
            candidates.append((rule, score))

    if not candidates:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MISSING,
            confidence="high",
            reason="no_matching_launch_rule",
            source={"artifact_url": parse.artifact_url},
        )

    candidates.sort(
        key=lambda pair: (
            pair[1]["confidence_rank"],
            pair[1]["event_name_match"],
            pair[1]["trigger_match"],
            pair[1]["send_beacon"],
        ),
        reverse=True,
    )
    best_rule, best_score = candidates[0]

    if best_score["unsupported"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_UNSUPPORTED,
            confidence="medium",
            reason="custom_code_only_match",
            source=_rule_source(parse, best_rule),
            matched_rule=best_rule,
        )

    if best_score["mapped"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MAPPED,
            confidence="high" if best_score["event_name_match"] else "medium",
            reason="rule_action_chain_match",
            source=_rule_source(parse, best_rule),
            matched_rule=best_rule,
        )

    return _build_item(
        platform=platform,
        expectation=expectation,
        classification=CLASSIFICATION_AMBIGUOUS,
        confidence="low",
        reason=best_score.get("reason") or "partial_rule_match",
        source=_rule_source(parse, best_rule),
        matched_rule=best_rule,
    )


def _expectation_search_terms(
    event_name: str,
    datalayer_event_name: str,
) -> Set[str]:
    terms: Set[str] = set()
    for value in (event_name, datalayer_event_name):
        normalized = str(value or "").strip()
        if normalized:
            terms.add(normalized.lower())
    return terms


def _score_rule_match(
    rule: LaunchRuleDetail,
    *,
    expected_trigger: Optional[str],
    search_terms: Set[str],
    datalayer_event_name: str,
) -> dict:
    trigger_kinds = _infer_rule_trigger_kinds(rule)
    blob = _rule_search_blob(rule).lower()
    event_keys = _rule_event_keys(rule)

    event_name_match = any(term in blob for term in search_terms)
    datalayer_match = bool(
        datalayer_event_name
        and datalayer_event_name.lower() in {key.lower() for key in event_keys}
    )
    trigger_match = _trigger_matches(expected_trigger, trigger_kinds, event_keys)
    send_beacon = _rule_has_send_beacon(rule)
    custom_code_rule = _rule_uses_custom_code(rule)

    considered = trigger_match or event_name_match or datalayer_match
    unsupported = custom_code_rule and not send_beacon
    if custom_code_rule and expected_trigger == "scroll":
        considered = True
        trigger_match = True

    mapped = (
        send_beacon
        and trigger_match
        and (event_name_match or datalayer_match)
        and not unsupported
    )

    reason = "partial_rule_match"
    confidence_rank = 0
    if mapped:
        confidence_rank = 4
        reason = "rule_action_chain_match"
    elif unsupported:
        confidence_rank = 1
        reason = "custom_code_only_match"
    elif trigger_match and (event_name_match or datalayer_match):
        confidence_rank = 3
        reason = "trigger_and_identifier_without_beacon_chain"
    elif trigger_match:
        confidence_rank = 2
        reason = "trigger_match_only"
    elif event_name_match or datalayer_match:
        confidence_rank = 2
        reason = "identifier_match_only"

    return {
        "considered": considered,
        "mapped": mapped,
        "unsupported": unsupported,
        "trigger_match": trigger_match,
        "event_name_match": event_name_match or datalayer_match,
        "send_beacon": send_beacon,
        "confidence_rank": confidence_rank,
        "reason": reason,
    }


def _trigger_matches(
    expected_trigger: Optional[str],
    trigger_kinds: Set[str],
    event_keys: Set[str],
) -> bool:
    if not expected_trigger:
        return bool(trigger_kinds)

    if expected_trigger == "pageload":
        if "pageload" in trigger_kinds or "library_loaded" in trigger_kinds:
            return True
        return "datalayer" in trigger_kinds and bool(event_keys)

    if expected_trigger == "click":
        return "click" in trigger_kinds

    if expected_trigger == "submit":
        return "submit" in trigger_kinds

    if expected_trigger == "scroll":
        return "scroll" in trigger_kinds or "custom_code" in trigger_kinds

    return expected_trigger in trigger_kinds


def _infer_rule_trigger_kinds(rule: LaunchRuleDetail) -> Set[str]:
    kinds: Set[str] = set()
    for event in rule.events:
        path = str(event.module_path or "").lower()
        delegate = str(event.delegate_id or "").lower()
        settings = event.settings_summary or {}

        if "custom-code" in path or "custom-code" in delegate:
            kinds.add("custom_code")
        if "click" in path or "click" in delegate:
            kinds.add("click")
        if "submit" in path or "submit" in delegate:
            kinds.add("submit")
        if "scroll" in path or "scroll" in delegate:
            kinds.add("scroll")
        if "library-loaded" in path or "libraryloaded" in delegate:
            kinds.add("pageload")
            kinds.add("library_loaded")
        if "datalayer" in path or "datalayerpush" in path:
            kinds.add("datalayer")
            event_key = str(settings.get("eventKey") or "").strip().lower()
            if event_key in {"pageload", "page_load", "page load", "pageview"}:
                kinds.add("pageload")

    if rule.has_custom_code:
        kinds.add("custom_code")
    return kinds


def _rule_event_keys(rule: LaunchRuleDetail) -> Set[str]:
    keys: Set[str] = set()
    for event in rule.events:
        event_key = str((event.settings_summary or {}).get("eventKey") or "").strip()
        if event_key:
            keys.add(event_key)
    return keys


def _rule_search_blob(rule: LaunchRuleDetail) -> str:
    parts = [rule.name]
    for event in rule.events:
        parts.append(event.module_path)
        parts.append(event.delegate_id)
        parts.append(json.dumps(event.settings_summary or {}, sort_keys=True, default=str))
    for action in rule.actions:
        parts.append(action.module_path)
        parts.append(json.dumps(action.settings_summary or {}, sort_keys=True, default=str))
    blob = " ".join(parts)
    for match in _EVENT_NAME_RE.findall(blob):
        parts.append(match)
    return " ".join(parts)


def _rule_has_send_beacon(rule: LaunchRuleDetail) -> bool:
    for action in rule.actions:
        if action.is_send_beacon:
            return True
        path = str(action.module_path or "").lower()
        if "sendbeacon" in path or "send-beacon" in path:
            return True
    return False


def _rule_uses_custom_code(rule: LaunchRuleDetail) -> bool:
    if rule.has_custom_code:
        return True
    for event in rule.events:
        path = str(event.module_path or "").lower()
        if "custom-code" in path:
            return True
    for action in rule.actions:
        if action.is_custom_code:
            return True
        path = str(action.module_path or "").lower()
        if "custom-code" in path:
            return True
    return False


def _rule_source(parse: LaunchParseResult, rule: LaunchRuleDetail) -> dict:
    return {
        "artifact_url": parse.artifact_url,
        "rule_id": rule.rule_id,
        "rule_name": rule.name,
        "location_hint": "launch_rule",
    }


def _classify_gtm_expectation(
    parse: GtmParseResult,
    expectation: dict,
    *,
    platform: str,
) -> XdrMappingItem:
    expected_trigger = canonicalize_trigger_type(expectation.get("event_trigger_type"))
    event_name = str(expectation.get("event_name") or "").strip()
    datalayer_event_name = str(expectation.get("datalayer_event_name") or "").strip()
    search_terms = _expectation_search_terms(event_name, datalayer_event_name)

    candidates: list[Tuple[GtmTagDetail, dict]] = []
    for tag in parse.tag_details:
        score = _score_gtm_tag_match(
            tag,
            parse=parse,
            expected_trigger=expected_trigger,
            search_terms=search_terms,
            datalayer_event_name=datalayer_event_name,
        )
        if score["considered"]:
            candidates.append((tag, score))

    if not candidates:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MISSING,
            confidence="high",
            reason="no_matching_gtm_tag",
            source={"artifact_url": parse.artifact_url, "container_id": parse.container_id},
        )

    candidates.sort(
        key=lambda pair: (
            pair[1]["confidence_rank"],
            pair[1]["event_name_match"],
            pair[1]["trigger_match"],
            pair[1]["ga4_event"],
        ),
        reverse=True,
    )
    best_tag, best_score = candidates[0]

    if best_score["unsupported"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_UNSUPPORTED,
            confidence="medium",
            reason="opaque_gtm_tag_configuration",
            source=_gtm_tag_source(parse, best_tag),
            matched_tag=best_tag,
        )

    if best_score["mapped"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MAPPED,
            confidence="high" if best_score["event_name_match"] else "medium",
            reason="gtm_tag_trigger_match",
            source=_gtm_tag_source(parse, best_tag),
            matched_tag=best_tag,
        )

    return _build_item(
        platform=platform,
        expectation=expectation,
        classification=CLASSIFICATION_AMBIGUOUS,
        confidence="low",
        reason=best_score.get("reason") or "partial_gtm_tag_match",
        source=_gtm_tag_source(parse, best_tag),
        matched_tag=best_tag,
    )


def _score_gtm_tag_match(
    tag: GtmTagDetail,
    *,
    parse: GtmParseResult,
    expected_trigger: Optional[str],
    search_terms: Set[str],
    datalayer_event_name: str,
) -> dict:
    blob = _gtm_tag_search_blob(tag, parse).lower()
    event_name_match = any(term in blob for term in search_terms)
    datalayer_match = bool(
        datalayer_event_name
        and datalayer_event_name.lower() in blob
    )
    trigger_kinds = _infer_gtm_tag_trigger_kinds(tag, parse)
    trigger_match = _trigger_matches(expected_trigger, trigger_kinds, {tag.event_name})
    ga4_event = tag.is_ga4_event
    opaque = tag.has_custom_code or tag.disposition in {"ambiguous", "unsupported"}

    considered = trigger_match or event_name_match or datalayer_match
    unsupported = opaque and not (event_name_match or datalayer_match)
    mapped = (
        not unsupported
        and tag.disposition == "discovered"
        and trigger_match
        and (event_name_match or datalayer_match or tag.is_page_view)
    )

    reason = "partial_gtm_tag_match"
    confidence_rank = 0
    if mapped:
        confidence_rank = 4
        reason = "gtm_tag_trigger_match"
    elif unsupported:
        confidence_rank = 1
        reason = "opaque_gtm_tag_configuration"
    elif trigger_match and (event_name_match or datalayer_match):
        confidence_rank = 3
        reason = "gtm_trigger_and_identifier_without_clear_tag_semantics"
    elif trigger_match:
        confidence_rank = 2
        reason = "gtm_trigger_match_only"
    elif event_name_match or datalayer_match:
        confidence_rank = 2
        reason = "gtm_identifier_match_only"

    return {
        "considered": considered,
        "mapped": mapped,
        "unsupported": unsupported,
        "trigger_match": trigger_match,
        "event_name_match": event_name_match or datalayer_match,
        "ga4_event": ga4_event,
        "confidence_rank": confidence_rank,
        "reason": reason,
    }


def _infer_gtm_tag_trigger_kinds(tag: GtmTagDetail, parse: GtmParseResult) -> Set[str]:
    kinds: Set[str] = set()
    if tag.is_page_view:
        kinds.add("pageload")
    if tag.has_custom_code:
        kinds.add("custom_code")
    trigger_lookup = {trigger.trigger_id: trigger for trigger in parse.trigger_details}
    for trigger_id in tag.trigger_ids:
        trigger = trigger_lookup.get(trigger_id)
        if trigger is None:
            continue
        if trigger.trigger_type:
            kinds.add(trigger.trigger_type)
        if trigger.event_name:
            kinds.add("custom_event")
    if tag.event_name:
        kinds.add("custom_event")
    return kinds


def _gtm_tag_search_blob(tag: GtmTagDetail, parse: GtmParseResult) -> str:
    parts = [tag.name, tag.function, tag.event_name, tag.tag_id]
    parts.append(json.dumps(tag.settings_summary or {}, sort_keys=True, default=str))
    trigger_lookup = {trigger.trigger_id: trigger for trigger in parse.trigger_details}
    for trigger_id in tag.trigger_ids:
        trigger = trigger_lookup.get(trigger_id)
        if trigger is None:
            continue
        parts.extend([trigger.name, trigger.trigger_type, trigger.event_name])
        parts.append(json.dumps(trigger.settings_summary or {}, sort_keys=True, default=str))
    return " ".join(part for part in parts if part)


def _gtm_tag_source(parse: GtmParseResult, tag: GtmTagDetail) -> dict:
    return {
        "artifact_url": parse.artifact_url,
        "container_id": parse.container_id,
        "tag_id": tag.tag_id,
        "tag_name": tag.name or tag.event_name or tag.tag_id,
        "location_hint": "gtm_tag",
    }


def _classify_aep_expectation(
    parse: AepParseResult,
    expectation: dict,
    *,
    platform: str,
) -> XdrMappingItem:
    expected_trigger = canonicalize_trigger_type(expectation.get("event_trigger_type"))
    event_name = str(expectation.get("event_name") or "").strip()
    datalayer_event_name = str(expectation.get("datalayer_event_name") or "").strip()
    search_terms = _expectation_search_terms(event_name, datalayer_event_name)

    candidates: list[Tuple[AepEventMarker, dict]] = []
    for marker in parse.event_markers:
        score = _score_aep_marker_match(
            marker,
            parse=parse,
            expected_trigger=expected_trigger,
            search_terms=search_terms,
            datalayer_event_name=datalayer_event_name,
        )
        if score["considered"]:
            candidates.append((marker, score))

    if not candidates:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MISSING,
            confidence="high",
            reason="no_matching_aep_event_marker",
            source=_aep_source(parse),
        )

    candidates.sort(
        key=lambda pair: (
            pair[1]["confidence_rank"],
            pair[1]["event_name_match"],
            pair[1]["trigger_match"],
            pair[1]["send_event"],
        ),
        reverse=True,
    )
    best_marker, best_score = candidates[0]

    if best_score["unsupported"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_UNSUPPORTED,
            confidence="medium",
            reason="runtime_only_or_opaque_aep_configuration",
            source=_aep_marker_source(parse, best_marker),
            matched_marker=best_marker,
        )

    if best_score["mapped"]:
        return _build_item(
            platform=platform,
            expectation=expectation,
            classification=CLASSIFICATION_MAPPED,
            confidence="high" if best_score["event_name_match"] else "medium",
            reason="aep_sendevent_configuration_match",
            source=_aep_marker_source(parse, best_marker),
            matched_marker=best_marker,
        )

    return _build_item(
        platform=platform,
        expectation=expectation,
        classification=CLASSIFICATION_AMBIGUOUS,
        confidence="low",
        reason=best_score.get("reason") or "partial_aep_marker_match",
        source=_aep_marker_source(parse, best_marker),
        matched_marker=best_marker,
    )


def _score_aep_marker_match(
    marker: AepEventMarker,
    *,
    parse: AepParseResult,
    expected_trigger: Optional[str],
    search_terms: Set[str],
    datalayer_event_name: str,
) -> dict:
    blob = _aep_marker_search_blob(marker).lower()
    event_name_match = any(term in blob for term in search_terms)
    datalayer_match = bool(
        datalayer_event_name
        and datalayer_event_name.lower() in blob
    )
    trigger_kinds = _infer_aep_marker_trigger_kinds(marker)
    trigger_match = _trigger_matches(
        expected_trigger,
        trigger_kinds,
        {marker.datalayer_event_name} if marker.datalayer_event_name else set(),
    )
    send_event = _marker_has_send_event(marker)
    opaque = marker.disposition in {"ambiguous", "unsupported"} or marker.has_custom_code
    runtime_only = marker.disposition == "ambiguous" and not marker.xdm_event_type

    considered = trigger_match or event_name_match or datalayer_match
    unsupported = runtime_only or (opaque and not (event_name_match or datalayer_match))
    mapped = (
        not unsupported
        and marker.disposition == "discovered"
        and send_event
        and trigger_match
        and (event_name_match or datalayer_match or _marker_is_page_view(marker))
    )

    reason = "partial_aep_marker_match"
    confidence_rank = 0
    if mapped:
        confidence_rank = 4
        reason = "aep_sendevent_configuration_match"
    elif unsupported:
        confidence_rank = 1
        reason = "runtime_only_or_opaque_aep_configuration"
    elif trigger_match and (event_name_match or datalayer_match):
        confidence_rank = 3
        reason = "aep_trigger_and_identifier_without_clear_sendevent"
    elif trigger_match:
        confidence_rank = 2
        reason = "aep_trigger_match_only"
    elif event_name_match or datalayer_match:
        confidence_rank = 2
        reason = "aep_identifier_match_only"

    return {
        "considered": considered,
        "mapped": mapped,
        "unsupported": unsupported,
        "trigger_match": trigger_match,
        "event_name_match": event_name_match or datalayer_match,
        "send_event": send_event,
        "confidence_rank": confidence_rank,
        "reason": reason,
    }


def _infer_aep_marker_trigger_kinds(marker: AepEventMarker) -> Set[str]:
    kinds: Set[str] = set()
    xdm = (marker.xdm_event_type or "").lower()
    datalayer = (marker.datalayer_event_name or "").lower()

    if _marker_is_page_view(marker):
        kinds.add("pageload")
    if "click" in xdm or "click" in datalayer or "cta" in (marker.name or "").lower():
        kinds.add("click")
    if "submit" in xdm or "submit" in datalayer or "form" in xdm:
        kinds.add("submit")
    if "scroll" in xdm:
        kinds.add("scroll")
    if marker.has_custom_code:
        kinds.add("custom_code")
    if datalayer:
        kinds.add("datalayer")
        if datalayer in {"pageload", "page_load", "page load", "pageview"}:
            kinds.add("pageload")
    if marker.source == "launch_rule" and datalayer == "pageload":
        kinds.add("pageload")
    return kinds


def _marker_is_page_view(marker: AepEventMarker) -> bool:
    xdm = (marker.xdm_event_type or "").lower()
    name = (marker.name or "").lower()
    datalayer = (marker.datalayer_event_name or "").lower()
    if any(hint in xdm for hint in _PAGE_VIEW_XDM_HINTS):
        return True
    if datalayer in {"pageload", "page_load", "page load", "pageview"}:
        return True
    return "page view" in name or "pageview" in name


def _marker_has_send_event(marker: AepEventMarker) -> bool:
    if marker.xdm_event_type:
        return True
    if marker.datalayer_event_name and marker.disposition == "discovered":
        return True
    return marker.name.lower() == "sendevent" and marker.disposition == "ambiguous"


def _aep_marker_search_blob(marker: AepEventMarker) -> str:
    parts = [
        marker.name,
        marker.event_type,
        marker.xdm_event_type,
        marker.datalayer_event_name,
        marker.marker_id,
        marker.rule_id,
        json.dumps(marker.settings_summary or {}, sort_keys=True, default=str),
    ]
    return " ".join(part for part in parts if part)


def _aep_source(parse: AepParseResult) -> dict:
    return {
        "deployment_pattern": parse.deployment_pattern,
        "artifact_urls": parse.artifact_urls,
        "datastream_id": parse.datastream_id,
        "location_hint": "aep_websdk",
    }


def _aep_marker_source(parse: AepParseResult, marker: AepEventMarker) -> dict:
    return {
        **_aep_source(parse),
        "marker_id": marker.marker_id,
        "marker_name": marker.name or marker.xdm_event_type or marker.marker_id,
        "source": marker.source,
        "artifact_url": marker.artifact_url,
    }
