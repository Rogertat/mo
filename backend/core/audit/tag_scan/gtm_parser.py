"""Heuristic parser for public GTM container runtime artifacts."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, urlparse

from core.audit.tag_scan.js_extract import extract_balanced, find_assignment_start
from core.audit.tag_scan.schemas import (
    GtmFinding,
    GtmParseResult,
    GtmTagDetail,
    GtmTriggerDetail,
    GtmVariableDetail,
)

PARSER_VERSION = "gtm-1.0"

CONTAINER_ID_RE = re.compile(r"\b(GTM-[A-Z0-9]+)\b", re.IGNORECASE)
VERSION_RE = re.compile(
    r"""["']version["']\s*:\s*["']?([^"',}\s]+)["']?""",
    re.IGNORECASE,
)
RESOURCE_KEYS = (
    "data",
    "resource",
    "__resource",
    "gtm_resource",
    "_resource",
    "gtmResource",
)
OPAQUE_TAG_FUNCTIONS = frozenset({"__html", "__img", "__sp", "__fsl"})
GA4_TAG_FUNCTIONS = frozenset({"__gaawe", "__gaawc"})
PAGEVIEW_HINTS = frozenset({"pageview", "page_view", "pageload", "page_load"})
HARVEST_TAG_RE = re.compile(
    r"\b(__gaawe|__gaawc|__ua|__awct|__gclidw|__html)\b"
)
TRIGGER_FUNCTION_TYPES = {
    "__cl": "click",
    "__lcl": "click",
    "__fsl": "form_submit",
    "__evl": "element_visibility",
    "__sdl": "scroll",
    "__tl": "timer",
    "__e": "custom_event",
    "__hl": "history_change",
    "__js": "js_error",
    "__ytl": "youtube",
    "__tdu": "trigger_group",
    "__ev": "custom_event",
}

LIMITATIONS = [
    "Configuration assessment only — recovered from public GTM container artifacts.",
    "Does not prove tags fired on live pages or that triggers evaluated at runtime.",
    "Opaque custom HTML tags and unsupported GTM functions are marked ambiguous.",
]


def parse_gtm_container(body: str, *, artifact_url: str = "") -> GtmParseResult:
    """Parse a fetched GTM container script into normalized tag/trigger/variable details."""
    text = body or ""
    if not text.strip():
        return _failed_result(artifact_url, ["empty_gtm_container_body"])

    container_id = _extract_container_id(text, artifact_url)
    resource, resource_warnings, resource_partial = _extract_resource_object(text)
    warnings = list(resource_warnings)

    if resource is None:
        drift = _detect_format_drift(text)
        if drift:
            warnings.append(drift)
        harvested = _harvest_unparsed_container(
            text,
            artifact_url=artifact_url,
            container_id=container_id,
            warnings=warnings,
        )
        if harvested is not None:
            return harvested
        if drift:
            return _partial_or_failed(
                artifact_url,
                container_id,
                warnings,
                failed=not container_id,
            )
        return _failed_result(
            artifact_url,
            warnings + ["gtm_resource_object_not_recovered"],
            container_id=container_id,
        )

    version = str(resource.get("version") or "").strip()
    if not version:
        match = VERSION_RE.search(text)
        if match:
            version = match.group(1).strip()

    tag_details, tag_warnings = _parse_tags(resource, text)
    trigger_details, trigger_warnings = _parse_triggers(resource)
    variable_details, variable_warnings = _parse_variables(resource)
    rule_relationships = _parse_rule_relationships(resource)

    warnings.extend(tag_warnings)
    warnings.extend(trigger_warnings)
    warnings.extend(variable_warnings)

    _attach_triggers_to_tags(tag_details, trigger_details, rule_relationships)

    tags = [
        GtmFinding(kind="tag", value=_tag_label(tag), source_hint="resource.tags")
        for tag in tag_details
    ]
    triggers = [
        GtmFinding(
            kind="trigger",
            value=_trigger_label(trigger),
            source_hint="resource.predicates",
        )
        for trigger in trigger_details
    ]
    variables = [
        GtmFinding(
            kind="variable",
            value=_variable_label(variable),
            source_hint="resource.macros",
        )
        for variable in variable_details
    ]

    parse_status = "complete"
    if resource_partial or warnings or any(
        item.disposition != "discovered"
        for item in (*tag_details, *trigger_details, *variable_details)
    ):
        parse_status = "partial"
    if not tag_details and not trigger_details:
        parse_status = "failed"
        warnings.append("no_recoverable_gtm_tags_or_triggers")

    return GtmParseResult(
        parser_version=PARSER_VERSION,
        artifact_url=artifact_url,
        container_id=container_id,
        container_version=version,
        parse_status=parse_status,
        warnings=_dedupe(warnings),
        tags=tags,
        triggers=triggers,
        variables=variables,
        tag_details=tag_details,
        trigger_details=trigger_details,
        variable_details=variable_details,
        rule_relationships=rule_relationships,
        limitations=list(LIMITATIONS),
        counts={
            "tags": len(tag_details),
            "triggers": len(trigger_details),
            "variables": len(variable_details),
            "rules": len(rule_relationships),
        },
    )


def _failed_result(
    artifact_url: str,
    warnings: List[str],
    *,
    container_id: str = "",
) -> GtmParseResult:
    return GtmParseResult(
        parser_version=PARSER_VERSION,
        artifact_url=artifact_url,
        container_id=container_id,
        parse_status="failed",
        warnings=_dedupe(warnings),
        limitations=list(LIMITATIONS),
    )


def _partial_or_failed(
    artifact_url: str,
    container_id: str,
    warnings: List[str],
    *,
    failed: bool,
) -> GtmParseResult:
    return GtmParseResult(
        parser_version=PARSER_VERSION,
        artifact_url=artifact_url,
        container_id=container_id,
        parse_status="failed" if failed else "partial",
        warnings=_dedupe(warnings),
        limitations=list(LIMITATIONS),
    )


def _extract_container_id(text: str, artifact_url: str) -> str:
    if artifact_url:
        query = parse_qs(urlparse(artifact_url).query)
        for key in ("id", "gtm"):
            values = query.get(key) or []
            for value in values:
                match = CONTAINER_ID_RE.search(value)
                if match:
                    return match.group(1).upper()
    match = CONTAINER_ID_RE.search(text)
    return match.group(1).upper() if match else ""


def _extract_resource_object(
    text: str,
) -> Tuple[Optional[Dict[str, Any]], List[str], bool]:
    warnings: List[str] = []
    partial = False

    for key in RESOURCE_KEYS:
        start = find_assignment_start(text, key)
        if start is None:
            continue
        literal = extract_balanced(text, start)
        if not literal:
            continue
        try:
            parsed = json.loads(_jsonish_to_json(literal))
        except json.JSONDecodeError:
            warnings.append(f"gtm_{key}_json_decode_failed")
            partial = True
            continue
        if isinstance(parsed, dict) and "resource" in parsed and isinstance(
            parsed["resource"], dict
        ):
            return parsed["resource"], warnings, partial
        if key == "data" and isinstance(parsed, dict) and "resource" in parsed:
            nested = parsed.get("resource")
            if isinstance(nested, dict):
                return nested, warnings, partial
        if isinstance(parsed, dict) and any(
            field in parsed for field in ("tags", "macros", "predicates", "rules")
        ):
            return parsed, warnings, partial

    for field in ("tags", "macros", "predicates"):
        start = find_assignment_start(text, field)
        if start is None:
            continue
        # Field exists but no enclosing resource object — treat as drift/partial.
        warnings.append("gtm_embedded_fields_without_resource_wrapper")
        partial = True
        break

    return None, warnings, partial


def _detect_format_drift(text: str) -> str:
    lowered = text.lower()
    if "googletagmanager.com" in lowered or "google_tag_manager" in lowered:
        return "gtm_container_format_drift_or_unsupported_encoding"
    return ""


def _parse_tags(
    resource: Dict[str, Any],
    full_text: str,
) -> Tuple[List[GtmTagDetail], List[str]]:
    warnings: List[str] = []
    raw_tags = resource.get("tags") or []
    if not isinstance(raw_tags, list):
        return [], ["gtm_tags_array_missing"]

    details: List[GtmTagDetail] = []
    for index, raw in enumerate(raw_tags):
        if not isinstance(raw, dict):
            warnings.append("gtm_tag_entry_not_object")
            continue
        tag_id = _stringify_id(raw.get("tag_id"), fallback=f"tag_{index + 1}")
        function = str(raw.get("function") or raw.get("type") or "").strip()
        settings = _summarize_tag_settings(raw)
        event_name = _extract_tag_event_name(raw, settings)
        name = _extract_tag_name(raw, settings, event_name)

        disposition = "discovered"
        confidence = "high"
        has_custom_code = function in OPAQUE_TAG_FUNCTIONS
        if has_custom_code:
            disposition = "ambiguous"
            confidence = "low"
            warnings.append(f"gtm_opaque_tag_function:{tag_id}")
        elif not function:
            disposition = "ambiguous"
            confidence = "low"

        is_page_view = bool(raw.get("once_on_load")) or _is_pageview_event(event_name, function)
        is_ga4_event = function in GA4_TAG_FUNCTIONS

        details.append(
            GtmTagDetail(
                tag_id=tag_id,
                name=name,
                function=function,
                settings_summary=settings,
                event_name=event_name,
                is_page_view=is_page_view,
                is_ga4_event=is_ga4_event,
                has_custom_code=has_custom_code,
                confidence=confidence,
                disposition=disposition,
            )
        )

    if not details and "tags" in resource:
        warnings.append("gtm_tags_array_empty")

    _ = full_text
    return details, warnings


def _parse_triggers(
    resource: Dict[str, Any],
) -> Tuple[List[GtmTriggerDetail], List[str]]:
    warnings: List[str] = []
    predicates = resource.get("predicates") or resource.get("triggers") or []
    if not isinstance(predicates, list):
        return [], ["gtm_predicates_array_missing"]

    details: List[GtmTriggerDetail] = []
    for index, raw in enumerate(predicates):
        if not isinstance(raw, dict):
            warnings.append("gtm_predicate_entry_not_object")
            continue
        trigger_id = _stringify_id(
            raw.get("predicate_id") or raw.get("trigger_id"),
            fallback=f"trigger_{index + 1}",
        )
        function = str(raw.get("function") or raw.get("type") or "").strip()
        settings = _summarize_trigger_settings(raw)
        event_name = _extract_trigger_event_name(raw, settings)
        name = str(
            raw.get("name")
            or raw.get("trigger_name")
            or raw.get("publicId")
            or raw.get("vtp_name")
            or settings.get("vtp_name")
            or ""
        ).strip()
        trigger_type = _infer_trigger_type(function, settings, event_name)

        disposition = "discovered"
        confidence = "high"
        if function in {"_cn", "_eq"} and not event_name:
            disposition = "ambiguous"
            confidence = "medium"

        details.append(
            GtmTriggerDetail(
                trigger_id=trigger_id,
                name=name,
                trigger_type=trigger_type,
                predicate_ids=[trigger_id],
                settings_summary=settings,
                event_name=event_name,
                confidence=confidence,
                disposition=disposition,
            )
        )

    return details, warnings


def _parse_variables(
    resource: Dict[str, Any],
) -> Tuple[List[GtmVariableDetail], List[str]]:
    warnings: List[str] = []
    macros = resource.get("macros") or resource.get("variables") or []
    if not isinstance(macros, list):
        return [], ["gtm_macros_array_missing"]

    details: List[GtmVariableDetail] = []
    for index, raw in enumerate(macros):
        if not isinstance(raw, dict):
            warnings.append("gtm_macro_entry_not_object")
            continue
        variable_id = _stringify_id(
            raw.get("macro_id") or raw.get("variable_id"),
            fallback=f"var_{index + 1}",
        )
        function = str(raw.get("function") or raw.get("type") or "").strip()
        settings = _summarize_variable_settings(raw)
        name = str(
            raw.get("name")
            or raw.get("vtp_name")
            or settings.get("vtp_name")
            or settings.get("name")
            or ""
        ).strip()
        details.append(
            GtmVariableDetail(
                variable_id=variable_id,
                name=name,
                function=function,
                settings_summary=settings,
            )
        )

    return details, warnings


def _parse_rule_relationships(resource: Dict[str, Any]) -> List[List[str]]:
    rules = resource.get("rules") or []
    if not isinstance(rules, list):
        return []

    relationships: List[List[str]] = []
    for rule in rules:
        if not isinstance(rule, list):
            continue
        relationships.append([str(part) for part in rule])
    return relationships


def _attach_triggers_to_tags(
    tags: List[GtmTagDetail],
    triggers: List[GtmTriggerDetail],
    relationships: List[List[str]],
) -> None:
    if not relationships:
        return
    trigger_ids = {trigger.trigger_id for trigger in triggers}
    tag_by_id = {tag.tag_id: tag for tag in tags}
    for relationship in relationships:
        if len(relationship) < 2:
            continue
        tag_id = str(relationship[0])
        tag = tag_by_id.get(tag_id)
        if tag is None:
            continue
        linked = [part for part in relationship[1:] if part in trigger_ids]
        if linked:
            tag.trigger_ids = _dedupe_list(tag.trigger_ids + linked)


def _summarize_tag_settings(raw: Dict[str, Any]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for key, value in raw.items():
        if key in {"tag_id", "function", "type", "name", "tag_name"}:
            continue
        if key.startswith("vtp_") or key in {
            "once_on_load",
            "once_per_event",
            "setup_tags",
            "teardown_tags",
        }:
            summary[key] = _normalize_setting_value(value)
    return summary


def _summarize_trigger_settings(raw: Dict[str, Any]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for key, value in raw.items():
        if key in {"predicate_id", "trigger_id", "function", "type", "name"}:
            continue
        if key.startswith("vtp_") or key.startswith("arg"):
            summary[key] = _normalize_setting_value(value)
    return summary


def _summarize_variable_settings(raw: Dict[str, Any]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for key, value in raw.items():
        if key in {"macro_id", "variable_id", "function", "type"}:
            continue
        if key.startswith("vtp_") or key == "name":
            summary[key] = _normalize_setting_value(value)
    return summary


def _normalize_setting_value(value: Any) -> Any:
    if isinstance(value, list):
        return [_normalize_setting_value(item) for item in value[:6]]
    if isinstance(value, dict):
        return {
            str(k): _normalize_setting_value(v)
            for k, v in list(value.items())[:8]
        }
    if isinstance(value, str) and len(value) > 240:
        return value[:240] + "…"
    return value


def _extract_tag_name(raw: Dict[str, Any], settings: Dict[str, Any], event_name: str) -> str:
    for candidate in (
        raw.get("name"),
        raw.get("tag_name"),
        raw.get("publicId"),
        raw.get("vtp_name"),
        settings.get("vtp_name"),
    ):
        text = str(candidate or "").strip()
        if text and len(text) <= 160:
            return text
    return event_name


def _extract_tag_event_name(raw: Dict[str, Any], settings: Dict[str, Any]) -> str:
    for candidate in (
        raw.get("vtp_eventName"),
        settings.get("vtp_eventName"),
        raw.get("event_name"),
        settings.get("eventName"),
    ):
        normalized = _normalize_event_name(candidate)
        if normalized:
            return normalized
    if raw.get("once_on_load") or settings.get("once_on_load"):
        return "pageLoad"
    return ""


def _normalize_event_name(value: Any) -> str:
    if isinstance(value, list) and value:
        return _normalize_event_name(value[0])
    if value is None:
        return ""
    return str(value).strip()


def _extract_trigger_event_name(raw: Dict[str, Any], settings: Dict[str, Any]) -> str:
    for candidate in (
        raw.get("event_name"),
        raw.get("vtp_eventName"),
        settings.get("eventName"),
        settings.get("vtp_eventName"),
        raw.get("arg1"),
    ):
        normalized = _normalize_event_name(candidate)
        if normalized:
            return normalized
    return ""


def _infer_trigger_type(function: str, settings: Dict[str, Any], event_name: str) -> str:
    mapped = TRIGGER_FUNCTION_TYPES.get(function)
    if mapped:
        return mapped
    explicit = str(settings.get("vtp_triggerType") or "").strip().lower()
    if explicit:
        return explicit
    lowered = function.lower()
    if "pageview" in lowered or _is_pageview_event(event_name, function):
        return "pageload"
    if "click" in lowered or settings.get("vtp_clickElement"):
        return "click"
    if "custom" in lowered or event_name:
        return "custom_event"
    if function in {"_eq", "_cn", "_re"}:
        return "custom_event"
    return "unknown"


def _is_pageview_event(event_name: str, function: str) -> bool:
    if function in {"__ua", "__gaawc"}:
        return True
    normalized = event_name.replace("-", "_").replace(" ", "_").lower()
    return normalized in PAGEVIEW_HINTS or normalized.startswith("page")


def _stringify_id(value: Any, *, fallback: str) -> str:
    if value is None or value == "":
        return fallback
    return str(value)


def _tag_label(tag: GtmTagDetail) -> str:
    if tag.name:
        return tag.name
    if tag.event_name:
        return tag.event_name
    if tag.function:
        return f"{tag.function}:{tag.tag_id}"
    return tag.tag_id


def _trigger_label(trigger: GtmTriggerDetail) -> str:
    if trigger.name:
        return trigger.name
    if trigger.event_name:
        return trigger.event_name
    return trigger.trigger_id


def _variable_label(variable: GtmVariableDetail) -> str:
    if variable.name:
        return variable.name
    if variable.function:
        return f"{variable.function}:{variable.variable_id}"
    return variable.variable_id


def _harvest_unparsed_container(
    text: str,
    *,
    artifact_url: str,
    container_id: str,
    warnings: List[str],
) -> Optional[GtmParseResult]:
    tokens = _dedupe(HARVEST_TAG_RE.findall(text))
    if not tokens and not container_id:
        return None

    tag_details = [
        GtmTagDetail(
            tag_id=f"harvested:{token}",
            name="",
            function=token,
            confidence="low",
            source_hint="body_token_harvest",
            disposition="ambiguous",
            has_custom_code=token in OPAQUE_TAG_FUNCTIONS,
            is_ga4_event=token in GA4_TAG_FUNCTIONS,
        )
        for token in tokens
    ]
    harvest_warnings = list(warnings) + ["gtm_resource_object_not_recovered"]
    harvest_warnings.append("gtm_tag_functions_harvested_without_resource")
    tags = [
        GtmFinding(
            kind="tag",
            value=token,
            confidence="low",
            source_hint="body_token_harvest",
            notes="ambiguous harvest from public container body",
        )
        for token in tokens
    ]
    return GtmParseResult(
        parser_version=PARSER_VERSION,
        artifact_url=artifact_url,
        container_id=container_id,
        parse_status="partial",
        warnings=_dedupe(harvest_warnings),
        tags=tags,
        tag_details=tag_details,
        limitations=list(LIMITATIONS),
        counts={
            "tags": len(tag_details),
            "triggers": 0,
            "variables": 0,
            "rules": 0,
        },
    )


def _jsonish_to_json(literal: str) -> str:
    # GTM literals are JSON-compatible in supported fixtures; normalize trailing commas lightly.
    cleaned = re.sub(r",\s*([}\]])", r"\1", literal)
    return cleaned


def _dedupe(values: List[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def _dedupe_list(values: List[str]) -> List[str]:
    return _dedupe(values)
