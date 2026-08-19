"""Heuristic parser for public Adobe Launch / Turbine builds.

Recovers configuration that commonly survives minification:
extensions, rules (events/conditions/actions), data elements, build metadata.

Supports both:
- Classic delegate descriptors: ``ext::events::click``
- Modern Turbine modulePath form: ``adobe-analytics/src/lib/actions/setVariables.js``
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from core.audit.tag_scan.js_extract import (
    extract_balanced,
    find_assignment_start,
    split_top_level_object_entries,
    split_top_level_objects,
)
from core.audit.tag_scan.schemas import (
    LaunchDataElement,
    LaunchFinding,
    LaunchParseResult,
    LaunchPropertyMetadata,
    LaunchRuleComponent,
    LaunchRuleDetail,
)

# --- regexes -----------------------------------------------------------------

BUILD_INFO_RE = re.compile(
    r"""buildInfo\s*[:=]\s*\{([^}]{0,800})\}""",
    re.IGNORECASE,
)
BUILD_FIELD_RE = re.compile(
    r"""["']?(buildDate|turbineBuildDate|turbineVersion|appVersion|minified)["']?\s*[:=]\s*["']?([^"',}\s]+)["']?""",
    re.IGNORECASE,
)
ORG_ID_RE = re.compile(r"\b([A-Z0-9]{24}@AdobeOrg)\b")

KNOWN_EXTENSIONS = {
    "core": "Core",
    "adobe-analytics": "Adobe Analytics",
    "adobe-mcid": "Experience Cloud ID Service",
    "adobe-alloy": "Adobe Experience Platform Web SDK",
    "adobe-target": "Adobe Target",
    "adobe-audience-manager": "Adobe Audience Manager",
    "adobe-privacy": "Adobe Privacy",
    "facebook-pixel": "Facebook Pixel",
    "google-global-site-tag": "Google Global Site Tag",
    "youtube": "YouTube",
    "gcoe-adobe-client-data-layer": "Adobe Client Data Layer (GCoE)",
    "common-analytics-plugins": "Common Analytics Plugins",
}

DELEGATE_RE = re.compile(
    r"""([a-z0-9\-]+)::(?:events|conditions|actions|dataElements|extensionConfiguration)::([a-z0-9\-]+)""",
    re.IGNORECASE,
)
MODULE_PATH_RE = re.compile(
    r"""["']?modulePath["']?\s*[:=]\s*["']([^"']+\.js)["']""",
    re.IGNORECASE,
)
MODULE_PATH_NORMALIZE_RE = re.compile(
    r"""^([a-z0-9\-]+)/src/lib/(events|conditions|actions|dataElements)/([a-zA-Z0-9_\-]+)\.js$""",
    re.IGNORECASE,
)
NAMED_RESOURCE_RE = re.compile(
    r"""["'](?:name|displayName)["']\s*[:=]\s*["']([^"']{2,160})["']"""
    r"""|(?<![A-Za-z0-9_])(?:name|displayName)\s*[:=]\s*["']([^"']{2,160})["']"""
)
DATA_ELEMENT_HINT_RE = re.compile(
    r"""dataElements|data\.element|data-element|custom-code|path\s*[:=]|jsObject|\bdom\b""",
    re.IGNORECASE,
)
ENV_NAME_IN_BODY_RE = re.compile(
    r"""["'](development|staging|production|dev|stage|prod)["']""",
    re.IGNORECASE,
)
EVENT_TYPE_RE = re.compile(
    r"""["']eventType["']\s*[:=]\s*["']([^"']+)["']"""
    r"""|["']((?:web\.webinteraction|web\.webpagedetails)\.[A-Za-z0-9_.]+)["']"""
)
DE_REF_RE = re.compile(r"""%([^%]{1,160})%""")
# Word-boundary aware so ``eventType:"..."`` is not misread as ``type``.
STRING_FIELD_RE = re.compile(
    r"""(?:["'](id|name|displayName|title|label|modulePath|eventKey|method|scope|type|eventType|attribute|path)["']"""
    r"""|(?<![A-Za-z0-9_])(id|name|displayName|title|label|modulePath|eventKey|method|scope|type|eventType|attribute|path))"""
    r"""\s*[:=]\s*["']([^"']*)["']""",
    re.IGNORECASE,
)
CUSTOM_CODE_RE = re.compile(r"custom[-_]?code", re.IGNORECASE)

PROPERTY_BLOCK_RE = re.compile(
    r"""(?<![A-Za-z0-9_])property\s*[:=]\s*\{""",
)
COMPANY_BLOCK_RE = re.compile(
    r"""(?<![A-Za-z0-9_])company\s*[:=]\s*\{""",
)

PARSER_VERSION = "launch-1.0"

LIMITATIONS = [
    "Public Launch builds are minified; display names may be incomplete or missing.",
    "Rules and data elements are recovered from Turbine literals where present; "
    "otherwise heuristics are used - not a full AST parse.",
    "Custom-code modules are opaque and must not be treated as fully understood config.",
    "Authenticated Reactor API property exports are out of scope for this parser.",
    "This is a configuration assessment only; it does not prove tags fired at runtime.",
    "Tag Scan interactions are configured rule events/actions, not live page CTA execution.",
]


def _dedupe_findings(items: List[LaunchFinding]) -> List[LaunchFinding]:
    seen: set[tuple[str, str]] = set()
    out: List[LaunchFinding] = []
    for item in items:
        key = (item.kind, item.value)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _extract_build_metadata(text: str) -> Dict[str, str]:
    meta: Dict[str, str] = {}
    for block in BUILD_INFO_RE.finditer(text):
        for field_match in BUILD_FIELD_RE.finditer(block.group(1)):
            key = field_match.group(1)
            value = field_match.group(2).strip().strip("'\"")
            if key and value:
                meta[key] = value
    for key in ("buildDate", "turbineBuildDate", "turbineVersion"):
        if key in meta:
            continue
        match = re.search(
            rf"""["']?{key}["']?\s*[:=]\s*["']([^"']+)["']""",
            text,
            re.IGNORECASE,
        )
        if match:
            meta[key] = match.group(1)
    return meta


def normalize_module_path(module_path: str) -> Tuple[str, str, str, str]:
    """Return (extension, component_kind, leaf, delegate_id)."""
    path = (module_path or "").strip()
    match = MODULE_PATH_NORMALIZE_RE.match(path)
    if match:
        ext, kind, leaf = match.group(1), match.group(2), match.group(3)
        delegate = f"{ext}::{kind}::{leaf}"
        return ext, kind, leaf, delegate
    parts = path.replace("\\", "/").split("/")
    ext = parts[0] if parts else ""
    leaf = parts[-1].replace(".js", "") if parts else path
    kind = "unknown"
    for candidate in ("events", "conditions", "actions", "dataElements"):
        if candidate in parts:
            kind = candidate
            break
    delegate = f"{ext}::{kind}::{leaf}" if ext else path
    return ext, kind, leaf, delegate


def _settings_summary(settings_literal: str) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    if not settings_literal:
        return summary
    for match in STRING_FIELD_RE.finditer(settings_literal):
        key = match.group(1) or match.group(2) or ""
        value = match.group(3) or ""
        if key in {"modulePath", "id", "name"}:
            continue
        if key and value and key not in summary:
            summary[key] = value
    refs = sorted(set(DE_REF_RE.findall(settings_literal)))
    if refs:
        summary["data_element_refs"] = refs
    if CUSTOM_CODE_RE.search(settings_literal) or "function(" in settings_literal:
        summary["has_opaque_code"] = True
    return summary


def _top_level_string_fields(object_literal: str) -> Dict[str, str]:
    """Read string fields only at the top level of a ``{...}`` object."""
    fields: Dict[str, str] = {}
    inner = object_literal.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        return fields
    body = inner[1:-1]
    key_re = re.compile(
        r"""\s*(?:["'](id|name|displayName|title|label|modulePath|eventKey|method|scope|type|attribute|path)["']"""
        r"""|(?<![A-Za-z0-9_])(id|name|displayName|title|label|modulePath|eventKey|method|scope|type|attribute|path))"""
        r"""\s*[:=]\s*["']([^"']*)["']"""
    )
    i = 0
    n = len(body)
    depth = 0
    in_str: Optional[str] = None
    escape = False
    while i < n:
        ch = body[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"'):
            in_str = ch
            i += 1
            continue
        if ch in "{[":
            depth += 1
            i += 1
            continue
        if ch in "}]":
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0:
            match = key_re.match(body, i)
            if match:
                key = match.group(1) or match.group(2) or ""
                value = match.group(3) or ""
                if key and key not in fields:
                    fields[key] = value
                i = match.end()
                continue
        i += 1
    return fields


def _display_name(fields: Dict[str, str]) -> str:
    for key in ("name", "displayName", "title", "label"):
        value = str(fields.get(key) or "").strip()
        if value:
            return value
    return ""


def _data_element_display_name(entry_key: str, fields: Dict[str, str]) -> str:
    display = _display_name(fields)
    key = (entry_key or "").strip()
    if display and (not key or re.fullmatch(r"[0-9a-fA-F-]{8,}", key)):
        return display
    return key or display


def _parse_components(
    parent_literal: str,
    key: str,
    component_type: str,
) -> List[LaunchRuleComponent]:
    start = find_assignment_start(parent_literal, key)
    if start is None:
        return []
    array_lit = extract_balanced(parent_literal, start)
    if not array_lit:
        return []
    components: List[LaunchRuleComponent] = []
    for obj in split_top_level_objects(array_lit):
        fields = _top_level_string_fields(obj)
        module_path = fields.get("modulePath", "")
        ext, kind, leaf, delegate = normalize_module_path(module_path)
        settings_start = find_assignment_start(obj, "settings")
        settings_lit = (
            extract_balanced(obj, settings_start) if settings_start is not None else ""
        ) or ""
        summary = _settings_summary(settings_lit)
        refs = list(summary.pop("data_element_refs", []) or [])
        is_custom = bool(
            CUSTOM_CODE_RE.search(module_path) or summary.get("has_opaque_code")
        )
        is_send_beacon = "sendbeacon" in module_path.lower() or "send-beacon" in module_path.lower()
        disposition = "unsupported" if is_custom else "discovered"
        confidence = "medium" if is_custom or not module_path else "high"
        components.append(
            LaunchRuleComponent(
                component_type=component_type,
                module_path=module_path,
                extension=ext,
                leaf=leaf or kind,
                delegate_id=delegate,
                settings_summary=summary,
                data_element_refs=refs,
                is_custom_code=is_custom,
                is_send_beacon=is_send_beacon,
                source_offset=parent_literal.find(obj),
                confidence=confidence,
                disposition=disposition,
            )
        )
    return components


def _extract_turbine_rules(text: str) -> List[LaunchRuleDetail]:
    start = find_assignment_start(text, "rules")
    if start is None:
        return []
    array_lit = extract_balanced(text, start)
    if not array_lit:
        return []
    details: List[LaunchRuleDetail] = []
    for obj in split_top_level_objects(array_lit):
        fields = _top_level_string_fields(obj)
        rule_id = fields.get("id", "")
        name = _display_name(fields)
        if not name and not rule_id:
            continue
        events = _parse_components(obj, "events", "event")
        conditions = _parse_components(obj, "conditions", "condition")
        actions = _parse_components(obj, "actions", "action")
        disposition = "discovered"
        if any(c.disposition == "unsupported" for c in events + conditions + actions):
            disposition = "ambiguous"
        has_custom_code = any(
            c.is_custom_code for c in events + conditions + actions
        )
        details.append(
            LaunchRuleDetail(
                rule_id=rule_id or f"anon-{len(details) + 1}",
                name=name or rule_id or f"unnamed-rule-{len(details) + 1}",
                events=events,
                conditions=conditions,
                actions=actions,
                confidence="high" if name and events else "medium",
                disposition=disposition,
                has_custom_code=has_custom_code,
            )
        )
    return details


def _extract_turbine_data_elements(text: str) -> List[LaunchDataElement]:
    start = find_assignment_start(text, "dataElements")
    if start is None:
        return []
    obj_lit = extract_balanced(text, start)
    if not obj_lit or not obj_lit.startswith("{"):
        return []
    details: List[LaunchDataElement] = []
    for name, value in split_top_level_object_entries(obj_lit):
        if not name or not value.startswith("{"):
            continue
        fields = _top_level_string_fields(value)
        module_path = fields.get("modulePath", "")
        ext, _kind, leaf, _delegate = normalize_module_path(module_path)
        settings_start = find_assignment_start(value, "settings")
        settings_lit = (
            extract_balanced(value, settings_start) if settings_start is not None else ""
        ) or ""
        summary = _settings_summary(settings_lit)
        summary.pop("data_element_refs", None)
        is_custom = bool(
            CUSTOM_CODE_RE.search(module_path) or summary.get("has_opaque_code")
        )
        details.append(
            LaunchDataElement(
                name=_data_element_display_name(name, fields),
                module_path=module_path,
                extension=ext,
                leaf=leaf,
                settings_summary=summary,
                is_custom_code=is_custom,
                confidence="high" if module_path else "medium",
                disposition="unsupported" if is_custom else "discovered",
            )
        )
    return details


def _extract_extensions_from_block(text: str) -> List[LaunchFinding]:
    findings: List[LaunchFinding] = []
    start = find_assignment_start(text, "extensions")
    if start is not None:
        obj_lit = extract_balanced(text, start)
        if obj_lit and obj_lit.startswith("{"):
            for key, value in split_top_level_object_entries(obj_lit):
                display = key
                dm = re.search(
                    r"""["']?displayName["']?\s*[:=]\s*["']([^"']+)["']""",
                    value,
                    re.I,
                )
                if dm:
                    display = f"{key} ({dm.group(1)})"
                elif key in KNOWN_EXTENSIONS:
                    display = f"{key} ({KNOWN_EXTENSIONS[key]})"
                findings.append(
                    LaunchFinding(
                        kind="extension",
                        value=display,
                        confidence="high",
                        source_hint="turbine.extensions",
                    )
                )
    return findings


def _extract_extensions(text: str) -> List[LaunchFinding]:
    findings = _extract_extensions_from_block(text)
    seen = {f.value.split(" ")[0] for f in findings}
    for package, label in KNOWN_EXTENSIONS.items():
        if package in seen:
            continue
        if package == "core":
            if (
                "core::" in text
                or re.search(r'["\']core["\']', text)
                or "extensions:{core:" in text
            ):
                findings.append(
                    LaunchFinding(
                        kind="extension",
                        value=f"{package} ({label})",
                        confidence="medium",
                        source_hint="package/delegate marker",
                    )
                )
            continue
        if package in text:
            findings.append(
                LaunchFinding(
                    kind="extension",
                    value=f"{package} ({label})",
                    confidence="high",
                    source_hint=f"string:{package}",
                )
            )
    return _dedupe_findings(findings)


def _extract_delegates(text: str) -> List[LaunchFinding]:
    findings: List[LaunchFinding] = []
    for match in DELEGATE_RE.finditer(text):
        findings.append(
            LaunchFinding(
                kind="delegate",
                value=match.group(0),
                confidence="high",
                source_hint="delegate_descriptor_id",
                notes=f"extension={match.group(1)}; component={match.group(2)}",
            )
        )
    for match in MODULE_PATH_RE.finditer(text):
        _ext, kind, leaf, delegate = normalize_module_path(match.group(1))
        if kind == "unknown":
            continue
        findings.append(
            LaunchFinding(
                kind="delegate",
                value=delegate,
                confidence="high",
                source_hint="modulePath",
                notes=f"modulePath={match.group(1)}",
            )
        )
    return _dedupe_findings(findings)


def _classify_named_resources(
    text: str,
) -> tuple[List[LaunchFinding], List[LaunchFinding]]:
    """Fallback heuristic when Turbine structured blocks are unavailable."""
    rules: List[LaunchFinding] = []
    data_elements: List[LaunchFinding] = []
    skip = {
        "name",
        "settings",
        "data",
        "true",
        "false",
        "null",
        "undefined",
        "alloy",
        "core",
        "type",
        "value",
        "path",
        "module",
    }

    for match in NAMED_RESOURCE_RE.finditer(text):
        name = (match.group(1) or match.group(2) or "").strip()
        if len(name) < 2 or name.lower() in skip:
            continue
        if name.startswith("http") or "{" in name or "}" in name or ";" in name:
            continue
        if re.fullmatch(r"[0-9a-fA-F-]{16,}", name):
            continue

        window = text[max(0, match.start() - 350):match.end() + 350]
        window_l = window.lower()
        near = text[match.start():match.end() + 120]

        explicit_rule = bool(
            re.search(r"""["']type["']\s*[:=]\s*["']rule["']""", near, re.I)
        )
        explicit_de = bool(
            re.search(r"""["']path["']\s*[:=]""", near, re.I)
            or re.search(
                r"""["']type["']\s*[:=]\s*["']data[_-]?element["']""", near, re.I
            )
        )

        is_de = explicit_de or bool(
            DATA_ELEMENT_HINT_RE.search(window)
            or "dataelements" in window_l
            or "::dataelements::" in window_l
        )
        is_rule = explicit_rule or bool(
            "rule" in window_l
            or "::events::" in window_l
            or "::actions::" in window_l
            or "eventtype" in window_l
            or "sendevent" in window_l.replace("-", "")
        )

        if explicit_de or (is_de and not explicit_rule and not is_rule):
            data_elements.append(
                LaunchFinding(
                    kind="data_element",
                    value=name,
                    confidence="medium" if not explicit_de else "high",
                    source_hint="name near data-element markers",
                )
            )
        elif explicit_rule or is_rule:
            rules.append(
                LaunchFinding(
                    kind="rule",
                    value=name,
                    confidence="medium" if not explicit_rule else "high",
                    source_hint="name near rule/event/action markers",
                )
            )
        elif re.search(
            r"\b(click|page|form|scroll|search|view|track|tag|rule)\b", name, re.I
        ):
            rules.append(
                LaunchFinding(
                    kind="rule_candidate",
                    value=name,
                    confidence="low",
                    source_hint="name keyword heuristic",
                    notes="Could be a rule or another named resource",
                )
            )

    return _dedupe_findings(rules)[:80], _dedupe_findings(data_elements)[:80]


# --- property metadata (ported from POC property_metadata.py) ----------------


def _property_string_field(block: str, key: str) -> str:
    match = re.search(
        rf"""(?:^|[,{{\s]){re.escape(key)}\s*:\s*["']([^"']*)["']""",
        block,
    )
    return match.group(1).strip() if match else ""


def _extract_property_domains(block: str) -> List[str]:
    start = find_assignment_start(block, "domains")
    if start is None:
        return []
    array_lit = extract_balanced(block, start)
    if not array_lit:
        return []
    domains = re.findall(r"""["']([^"']+)["']""", array_lit)
    seen: set[str] = set()
    out: List[str] = []
    for domain in domains:
        d = domain.strip()
        if d and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def _extract_company_org_id(text: str) -> str:
    match = COMPANY_BLOCK_RE.search(text or "")
    if not match:
        return ""
    block = extract_balanced(text, match.end() - 1)
    if not block:
        return ""
    return _property_string_field(block, "orgId")


def _extract_property_metadata(text: str) -> LaunchPropertyMetadata:
    """Parse ``property:{name, settings:{domains:[...]}}`` from a Launch build."""
    body = text or ""
    meta = LaunchPropertyMetadata()
    match = PROPERTY_BLOCK_RE.search(body)
    if not match:
        meta.source_hint = "not_found"
        return meta

    block = extract_balanced(body, match.end() - 1)
    if not block:
        meta.source_hint = "parse_failed"
        return meta

    meta.property_name = _property_string_field(block, "name")
    meta.property_id = _property_string_field(block, "id")
    meta.domains = _extract_property_domains(block)
    meta.company_org_id = _extract_company_org_id(body)

    if meta.property_name and meta.domains:
        meta.confidence = "high"
    elif meta.property_name or meta.domains:
        meta.confidence = "medium"
    else:
        meta.confidence = "low"
    return meta


def _build_counts(result: LaunchParseResult) -> Dict[str, int]:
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


def parse_launch_build(body: str, *, artifact_url: str = "") -> LaunchParseResult:
    """Parse a public Adobe Launch / Turbine build body into structured findings."""
    text = body or ""
    result = LaunchParseResult(parser_version=PARSER_VERSION, artifact_url=artifact_url)
    result.build_metadata = _extract_build_metadata(text)
    result.extensions = _extract_extensions(text)

    result.rule_details = _extract_turbine_rules(text)
    result.data_element_details = _extract_turbine_data_elements(text)

    if result.rule_details:
        result.rules = [
            LaunchFinding(
                kind="rule",
                value=rule.name,
                confidence=rule.confidence,
                source_hint=rule.source_hint,
                notes=(
                    f"id={rule.rule_id}; events={len(rule.events)}; "
                    f"actions={len(rule.actions)}"
                ),
            )
            for rule in result.rule_details
        ]
    if result.data_element_details:
        result.data_elements = [
            LaunchFinding(
                kind="data_element",
                value=de.name,
                confidence=de.confidence,
                source_hint=de.source_hint,
                notes=f"module={de.module_path}" if de.module_path else "",
            )
            for de in result.data_element_details
        ]

    if not result.rules or not result.data_elements:
        fallback_rules, fallback_des = _classify_named_resources(text)
        if not result.rules:
            result.rules = fallback_rules
        if not result.data_elements:
            result.data_elements = fallback_des

    result.delegates = _extract_delegates(text)
    for rule in result.rule_details:
        for comp in rule.events + rule.conditions + rule.actions:
            if not comp.delegate_id:
                continue
            result.delegates.append(
                LaunchFinding(
                    kind="delegate",
                    value=comp.delegate_id,
                    confidence=comp.confidence,
                    source_hint="rule_component",
                    notes=f"rule={rule.name}",
                )
            )
    for de in result.data_element_details:
        if de.module_path:
            _e, _k, _l, delegate = normalize_module_path(de.module_path)
            result.delegates.append(
                LaunchFinding(
                    kind="delegate",
                    value=delegate,
                    confidence=de.confidence,
                    source_hint="data_element",
                    notes=f"de={de.name}",
                )
            )
    result.delegates = _dedupe_findings(result.delegates)

    for match in ORG_ID_RE.finditer(text):
        result.org_ids.append(
            LaunchFinding(
                kind="org_id",
                value=match.group(1),
                confidence="high",
                source_hint="@AdobeOrg",
            )
        )
    result.org_ids = _dedupe_findings(result.org_ids)

    for match in ENV_NAME_IN_BODY_RE.finditer(text):
        result.environment_names_in_build.append(
            LaunchFinding(
                kind="environment_mention",
                value=match.group(1),
                confidence="low",
                source_hint="string literal in build",
                notes="Mention only - not proof of a published archive for that env",
            )
        )
    result.environment_names_in_build = _dedupe_findings(
        result.environment_names_in_build
    )

    for match in EVENT_TYPE_RE.finditer(text):
        value = (match.group(1) or match.group(2) or "").strip()
        if not value:
            continue
        result.event_types.append(
            LaunchFinding(
                kind="event_type",
                value=value,
                confidence="high",
                source_hint="XDM/eventType literal",
            )
        )
    for rule in result.rule_details:
        for event in rule.events:
            event_key = event.settings_summary.get("eventKey")
            if event_key:
                result.event_types.append(
                    LaunchFinding(
                        kind="event_type",
                        value=str(event_key),
                        confidence="high",
                        source_hint=f"rule:{rule.name}",
                        notes=f"module={event.leaf}",
                    )
                )
    result.event_types = _dedupe_findings(result.event_types)

    if "adobe-analytics" in text or "reportSuite" in text:
        for match in re.finditer(
            r"""["'](?:reportSuiteIds?|reportSuites?)["']\s*[:=]\s*["']([^"']+)["']""",
            text,
            re.I,
        ):
            result.report_suite_candidates.append(
                LaunchFinding(
                    kind="report_suite",
                    value=match.group(1),
                    confidence="high",
                    source_hint="reportSuite assignment",
                )
            )
        for match in re.finditer(
            r"""(?<![A-Za-z0-9_])reportSuiteIds?\s*[:=]\s*["']([^"']+)["']""",
            text,
            re.I,
        ):
            result.report_suite_candidates.append(
                LaunchFinding(
                    kind="report_suite",
                    value=match.group(1),
                    confidence="high",
                    source_hint="reportSuite assignment",
                )
            )
    result.report_suite_candidates = _dedupe_findings(result.report_suite_candidates)

    for rule in result.rule_details:
        for comp in rule.events + rule.conditions + rule.actions:
            if comp.is_custom_code:
                result.custom_code_indicators.append(
                    LaunchFinding(
                        kind="custom_code",
                        value=f"{rule.name} / {comp.component_type}:{comp.leaf}",
                        confidence="medium",
                        source_hint="rule_component",
                        notes="Custom code is opaque in public builds",
                    )
                )
    for de in result.data_element_details:
        if de.is_custom_code:
            result.custom_code_indicators.append(
                LaunchFinding(
                    kind="custom_code",
                    value=de.name,
                    confidence="medium",
                    source_hint="data_element",
                    notes="Custom code is opaque in public builds",
                )
            )
    result.custom_code_indicators = _dedupe_findings(result.custom_code_indicators)

    result.property_metadata = _extract_property_metadata(text)
    result.limitations = list(LIMITATIONS)
    result.counts = _build_counts(result)
    if not text.strip():
        result.parse_status = "failed"
        result.warnings.append("empty_launch_build_body")
    elif not result.rule_details:
        rules_start = find_assignment_start(text, "rules")
        rules_lit = (
            extract_balanced(text, rules_start) if rules_start is not None else None
        )
        # Published builds may intentionally ship rules:[] while keeping XDM /
        # analytics config in dataElements (common on Launch-hosted AEP).
        if rules_lit == "[]" and (
            result.data_element_details or result.extensions or result.event_types
        ):
            result.parse_status = "complete"
        else:
            result.parse_status = "partial"
            result.warnings.append("no_structured_rules_recovered")
    return result
