"""Merge multiple Tag Scan parse results from the same platform.

Pure functions: union details, prefer richer parse_status, recalculate counts.
A single input is returned unchanged.
"""

from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional, Sequence, TypeVar

from core.audit.tag_scan.schemas import (
    GtmFinding,
    GtmParseResult,
    GtmTagDetail,
    GtmTriggerDetail,
    GtmVariableDetail,
    LaunchDataElement,
    LaunchFinding,
    LaunchParseResult,
    LaunchPropertyMetadata,
    LaunchRuleDetail,
)

_PARSE_STATUS_RANK: Dict[str, int] = {
    "failed": 0,
    "partial": 1,
    "complete": 2,
}

T = TypeVar("T")


def merge_gtm_parse_results(results: List[GtmParseResult]) -> GtmParseResult:
    """Union GTM parse outputs; one result is returned as-is."""
    if not results:
        return GtmParseResult(parse_status="failed", warnings=["no_gtm_parse_results"])
    if len(results) == 1:
        return results[0]

    richest = _pick_richest_gtm(results)
    tag_details = _union_gtm_tags(results)
    trigger_details = _union_gtm_triggers(results)
    variable_details = _union_gtm_variables(results)
    relationships = _union_rule_relationships(results)
    return GtmParseResult(
        parser_version=richest.parser_version,
        artifact_url=richest.artifact_url or _first_non_empty(r.artifact_url for r in results),
        container_id=richest.container_id or _first_non_empty(r.container_id for r in results),
        container_version=(
            richest.container_version
            or _first_non_empty(r.container_version for r in results)
        ),
        parse_status=_richer_parse_status(r.parse_status for r in results),
        warnings=_dedupe_strings(w for r in results for w in r.warnings),
        tags=_gtm_tag_findings(tag_details),
        triggers=_gtm_trigger_findings(trigger_details),
        variables=_gtm_variable_findings(variable_details),
        tag_details=tag_details,
        trigger_details=trigger_details,
        variable_details=variable_details,
        rule_relationships=relationships,
        limitations=_dedupe_strings(item for r in results for item in r.limitations),
        counts={
            "tags": len(tag_details),
            "triggers": len(trigger_details),
            "variables": len(variable_details),
            "rules": len(relationships),
        },
    )


def merge_launch_parse_results(results: List[LaunchParseResult]) -> LaunchParseResult:
    """Union Launch parse outputs; one result is returned as-is."""
    if not results:
        return LaunchParseResult(parse_status="failed", warnings=["no_launch_parse_results"])
    if len(results) == 1:
        return results[0]

    richest = _pick_richest_launch(results)
    rule_details = _union_launch_rules(results)
    data_element_details = _union_launch_data_elements(results)
    merged = LaunchParseResult(
        parser_version=richest.parser_version,
        artifact_url=richest.artifact_url or _first_non_empty(r.artifact_url for r in results),
        parse_status=_richer_parse_status(r.parse_status for r in results),
        warnings=_dedupe_strings(w for r in results for w in r.warnings),
        build_metadata=_merge_string_dicts(r.build_metadata for r in results),
        org_ids=_union_launch_findings(r.org_ids for r in results),
        extensions=_union_launch_findings(r.extensions for r in results),
        delegates=_union_launch_findings(r.delegates for r in results),
        rules=_union_launch_findings(r.rules for r in results) or _rules_from_details(rule_details),
        data_elements=(
            _union_launch_findings(r.data_elements for r in results)
            or _data_elements_from_details(data_element_details)
        ),
        rule_details=rule_details,
        data_element_details=data_element_details,
        environment_names_in_build=_union_launch_findings(
            r.environment_names_in_build for r in results
        ),
        event_types=_union_launch_findings(r.event_types for r in results),
        report_suite_candidates=_union_launch_findings(
            r.report_suite_candidates for r in results
        ),
        custom_code_indicators=_union_launch_findings(
            r.custom_code_indicators for r in results
        ),
        property_metadata=_prefer_property_metadata(r.property_metadata for r in results),
        limitations=_dedupe_strings(item for r in results for item in r.limitations),
    )
    merged.counts = _launch_counts(merged)
    return merged


def _pick_richest_gtm(results: Sequence[GtmParseResult]) -> GtmParseResult:
    return max(
        results,
        key=lambda item: (
            _PARSE_STATUS_RANK.get(item.parse_status, 0),
            len(item.tag_details),
            len(item.trigger_details),
            1 if item.container_id else 0,
        ),
    )


def _pick_richest_launch(results: Sequence[LaunchParseResult]) -> LaunchParseResult:
    return max(
        results,
        key=lambda item: (
            _PARSE_STATUS_RANK.get(item.parse_status, 0),
            len(item.rule_details),
            len(item.data_element_details),
            len(item.extensions),
        ),
    )


def _richer_parse_status(statuses: Iterable[str]) -> str:
    best = "failed"
    best_rank = -1
    for status in statuses:
        rank = _PARSE_STATUS_RANK.get(str(status or ""), 0)
        if rank > best_rank:
            best = str(status or "failed")
            best_rank = rank
    return best


def _union_by_key(
    items: Iterable[T],
    key_fn: Callable[[T], str],
    richer_fn: Callable[[T], int],
) -> List[T]:
    by_key: Dict[str, T] = {}
    order: List[str] = []
    for item in items:
        key = key_fn(item) or f"anon:{len(order)}"
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = item
            order.append(key)
            continue
        if richer_fn(item) > richer_fn(existing):
            by_key[key] = item
    return [by_key[key] for key in order]


def _gtm_tag_key(tag: GtmTagDetail) -> str:
    if tag.tag_id:
        return f"id:{tag.tag_id}"
    return f"fb:{(tag.name or '').strip()}:{(tag.function or '').strip()}"


def _gtm_tag_richness(tag: GtmTagDetail) -> int:
    name = tag.name or ""
    field_score = (
        (2 if name else 0)
        + (1 if tag.function else 0)
        + (1 if tag.event_name else 0)
        + (1 if tag.disposition == "discovered" else 0)
        + len(tag.settings_summary)
        + len(tag.trigger_ids)
    )
    return field_score * 100 + min(len(name), 80)


def _union_gtm_tags(results: Sequence[GtmParseResult]) -> List[GtmTagDetail]:
    return _union_by_key(
        (tag for result in results for tag in result.tag_details),
        _gtm_tag_key,
        _gtm_tag_richness,
    )


def _gtm_trigger_key(trigger: GtmTriggerDetail) -> str:
    if trigger.trigger_id:
        return f"id:{trigger.trigger_id}"
    return f"fb:{(trigger.name or '').strip()}:{(trigger.trigger_type or '').strip()}"


def _gtm_trigger_richness(trigger: GtmTriggerDetail) -> int:
    return (
        (2 if trigger.name else 0)
        + (1 if trigger.trigger_type and trigger.trigger_type != "unknown" else 0)
        + (1 if trigger.event_name else 0)
        + len(trigger.settings_summary)
    )


def _union_gtm_triggers(results: Sequence[GtmParseResult]) -> List[GtmTriggerDetail]:
    return _union_by_key(
        (item for result in results for item in result.trigger_details),
        _gtm_trigger_key,
        _gtm_trigger_richness,
    )


def _gtm_variable_key(variable: GtmVariableDetail) -> str:
    if variable.variable_id:
        return f"id:{variable.variable_id}"
    return f"fb:{(variable.name or '').strip()}:{(variable.function or '').strip()}"


def _gtm_variable_richness(variable: GtmVariableDetail) -> int:
    return (2 if variable.name else 0) + (1 if variable.function else 0) + len(
        variable.settings_summary
    )


def _union_gtm_variables(results: Sequence[GtmParseResult]) -> List[GtmVariableDetail]:
    return _union_by_key(
        (item for result in results for item in result.variable_details),
        _gtm_variable_key,
        _gtm_variable_richness,
    )


def _union_rule_relationships(results: Sequence[GtmParseResult]) -> List[List[str]]:
    seen: set[tuple[str, ...]] = set()
    ordered: List[List[str]] = []
    for result in results:
        for relation in result.rule_relationships:
            key = tuple(str(part) for part in relation)
            if key in seen:
                continue
            seen.add(key)
            ordered.append(list(key))
    return ordered


def _gtm_tag_findings(details: Sequence[GtmTagDetail]) -> List[GtmFinding]:
    return [
        GtmFinding(
            kind="tag",
            value=tag.name or tag.event_name or tag.function or tag.tag_id,
            source_hint=tag.source_hint or "resource.tags",
        )
        for tag in details
    ]


def _gtm_trigger_findings(details: Sequence[GtmTriggerDetail]) -> List[GtmFinding]:
    return [
        GtmFinding(
            kind="trigger",
            value=item.name or item.event_name or item.trigger_id,
            source_hint=item.source_hint or "resource.predicates",
        )
        for item in details
    ]


def _gtm_variable_findings(details: Sequence[GtmVariableDetail]) -> List[GtmFinding]:
    return [
        GtmFinding(
            kind="variable",
            value=item.name or item.function or item.variable_id,
            source_hint=item.source_hint or "resource.macros",
        )
        for item in details
    ]


def _launch_rule_key(rule: LaunchRuleDetail) -> str:
    if rule.rule_id:
        return f"id:{rule.rule_id}"
    return f"fb:{(rule.name or '').strip()}"


def _launch_rule_richness(rule: LaunchRuleDetail) -> int:
    name = rule.name or ""
    field_score = (
        (2 if name else 0)
        + len(rule.events)
        + len(rule.conditions)
        + len(rule.actions)
    )
    return field_score * 100 + min(len(name), 80)


def _union_launch_rules(results: Sequence[LaunchParseResult]) -> List[LaunchRuleDetail]:
    return _union_by_key(
        (item for result in results for item in result.rule_details),
        _launch_rule_key,
        _launch_rule_richness,
    )


def _launch_de_key(item: LaunchDataElement) -> str:
    return f"id:{(item.name or '').strip()}:{(item.module_path or '').strip()}"


def _launch_de_richness(item: LaunchDataElement) -> int:
    return (2 if item.name else 0) + (1 if item.module_path else 0) + len(
        item.settings_summary
    )


def _union_launch_data_elements(
    results: Sequence[LaunchParseResult],
) -> List[LaunchDataElement]:
    return _union_by_key(
        (item for result in results for item in result.data_element_details),
        _launch_de_key,
        _launch_de_richness,
    )


def _union_launch_findings(
    groups: Iterable[Iterable[LaunchFinding]],
) -> List[LaunchFinding]:
    seen: set[tuple[str, str]] = set()
    ordered: List[LaunchFinding] = []
    for group in groups:
        for item in group:
            key = (item.kind, item.value)
            if key in seen:
                continue
            seen.add(key)
            ordered.append(item)
    return ordered


def _rules_from_details(details: Sequence[LaunchRuleDetail]) -> List[LaunchFinding]:
    return [
        LaunchFinding(
            kind="rule",
            value=rule.name,
            confidence=rule.confidence,
            source_hint=rule.source_hint,
        )
        for rule in details
        if rule.name
    ]


def _data_elements_from_details(
    details: Sequence[LaunchDataElement],
) -> List[LaunchFinding]:
    return [
        LaunchFinding(
            kind="data_element",
            value=item.name,
            confidence=item.confidence,
            source_hint=item.source_hint,
        )
        for item in details
        if item.name
    ]


def _prefer_property_metadata(
    candidates: Iterable[Optional[LaunchPropertyMetadata]],
) -> Optional[LaunchPropertyMetadata]:
    rank = {"high": 3, "medium": 2, "low": 1}
    best: Optional[LaunchPropertyMetadata] = None
    best_score = -1
    for item in candidates:
        if item is None:
            continue
        score = rank.get(item.confidence, 0) + (1 if item.property_name else 0)
        if score > best_score:
            best = item
            best_score = score
    return best


def _merge_string_dicts(dicts: Iterable[Dict[str, str]]) -> Dict[str, str]:
    merged: Dict[str, str] = {}
    for item in dicts:
        for key, value in (item or {}).items():
            if key not in merged or not merged[key]:
                merged[key] = value
    return merged


def _launch_counts(result: LaunchParseResult) -> Dict[str, int]:
    return {
        "extensions": len(result.extensions),
        "delegates": len(result.delegates),
        "rules": len(result.rules),
        "rule_details": len(result.rule_details),
        "data_elements": len(result.data_elements),
        "data_element_details": len(result.data_element_details),
        "event_types": len(result.event_types),
        "environments_mentioned": len(result.environment_names_in_build),
        "custom_code_indicators": len(result.custom_code_indicators),
    }


def _first_non_empty(values: Iterable[str]) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _dedupe_strings(values: Iterable[str]) -> List[str]:
    seen: set[str] = set()
    ordered: List[str] = []
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        ordered.append(text)
    return ordered
