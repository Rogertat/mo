"""Heuristic parser for public Adobe Launch / Turbine builds.

Recovers configuration that commonly survives minification:
extensions, rules (events/conditions/actions), data elements, build metadata.

Supports both:
- Classic delegate descriptors: `ext::events::click`
- Modern Turbine modulePath form: `adobe-analytics/src/lib/actions/setVariables.js`
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .js_extract import (
    extract_balanced,
    find_assignment_start,
    split_top_level_object_entries,
    split_top_level_objects,
)
from .property_metadata import PropertyMetadata, extract_property_metadata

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
    r"""["']name["']\s*[:=]\s*["']([^"']{2,160})["']"""
    r"""|(?<![A-Za-z0-9_])name\s*[:=]\s*["']([^"']{2,160})["']"""
)
DATA_ELEMENT_HINT_RE = re.compile(
    r"""dataElements|data.element|data-element|custom-code|path\s*[:=]|jsObject|dom\b""",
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
STRING_FIELD_RE = re.compile(
    r"""["']?(id|name|modulePath|eventKey|method|scope|type|attribute|path)["']?\s*[:=]\s*["']([^"']*)["']""",
    re.IGNORECASE,
)
CUSTOM_CODE_RE = re.compile(r"custom[-_]?code|customCode", re.IGNORECASE)


@dataclass
class Finding:
    kind: str
    value: str
    confidence: str
    source_hint: str = ""
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RuleComponent:
    component_type: str  # event | condition | action
    module_path: str = ""
    extension: str = ""
    leaf: str = ""
    delegate_id: str = ""
    settings_summary: Dict[str, Any] = field(default_factory=dict)
    data_element_refs: List[str] = field(default_factory=list)
    is_custom_code: bool = False
    source_offset: int = -1
    confidence: str = "high"
    disposition: str = "discovered"  # discovered | ambiguous | unsupported

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RuleDetail:
    rule_id: str
    name: str
    events: List[RuleComponent] = field(default_factory=list)
    conditions: List[RuleComponent] = field(default_factory=list)
    actions: List[RuleComponent] = field(default_factory=list)
    confidence: str = "high"
    source_hint: str = "turbine.rules"
    disposition: str = "discovered"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "events": [c.to_dict() for c in self.events],
            "conditions": [c.to_dict() for c in self.conditions],
            "actions": [c.to_dict() for c in self.actions],
            "confidence": self.confidence,
            "source_hint": self.source_hint,
            "disposition": self.disposition,
        }


@dataclass
class DataElementDetail:
    name: str
    module_path: str = ""
    extension: str = ""
    leaf: str = ""
    settings_summary: Dict[str, Any] = field(default_factory=dict)
    is_custom_code: bool = False
    confidence: str = "high"
    source_hint: str = "turbine.dataElements"
    disposition: str = "discovered"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LaunchParseResult:
    parser_version: str = "launch-poc-0.2"
    build_metadata: Dict[str, str] = field(default_factory=dict)
    org_ids: List[Finding] = field(default_factory=list)
    extensions: List[Finding] = field(default_factory=list)
    delegates: List[Finding] = field(default_factory=list)
    rules: List[Finding] = field(default_factory=list)
    data_elements: List[Finding] = field(default_factory=list)
    rule_details: List[RuleDetail] = field(default_factory=list)
    data_element_details: List[DataElementDetail] = field(default_factory=list)
    environment_names_in_build: List[Finding] = field(default_factory=list)
    event_types: List[Finding] = field(default_factory=list)
    report_suite_candidates: List[Finding] = field(default_factory=list)
    custom_code_indicators: List[Finding] = field(default_factory=list)
    property_metadata: Optional[PropertyMetadata] = None
    limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parser_version": self.parser_version,
            "build_metadata": dict(self.build_metadata),
            "org_ids": [f.to_dict() for f in self.org_ids],
            "extensions": [f.to_dict() for f in self.extensions],
            "delegates": [f.to_dict() for f in self.delegates],
            "rules": [f.to_dict() for f in self.rules],
            "data_elements": [f.to_dict() for f in self.data_elements],
            "rule_details": [r.to_dict() for r in self.rule_details],
            "data_element_details": [d.to_dict() for d in self.data_element_details],
            "environment_names_in_build": [
                f.to_dict() for f in self.environment_names_in_build
            ],
            "event_types": [f.to_dict() for f in self.event_types],
            "report_suite_candidates": [
                f.to_dict() for f in self.report_suite_candidates
            ],
            "custom_code_indicators": [
                f.to_dict() for f in self.custom_code_indicators
            ],
            "property_metadata": (
                self.property_metadata.to_dict() if self.property_metadata else None
            ),
            "limitations": list(self.limitations),
            "counts": {
                "extensions": len(self.extensions),
                "delegates": len(self.delegates),
                "rules": len(self.rules),
                "rule_details": len(self.rule_details),
                "data_elements": len(self.data_elements),
                "data_element_details": len(self.data_element_details),
                "event_types": len(self.event_types),
                "environments_mentioned": len(self.environment_names_in_build),
                "custom_code_indicators": len(self.custom_code_indicators),
            },
        }


def _dedupe(items: List[Finding]) -> List[Finding]:
    seen: set[tuple[str, str]] = set()
    out: List[Finding] = []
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
        # normalize camelCase leaf to kebab for classic parity where useful
        delegate = f"{ext}::{kind}::{leaf}"
        return ext, kind, leaf, delegate
    # fallback: first segment + basename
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
        key = match.group(1)
        value = match.group(2)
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
    """Read string fields only at the top level of a `{...}` object."""
    fields: Dict[str, str] = {}
    inner = object_literal.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        return fields
    body = inner[1:-1]
    key_re = re.compile(
        r"""\s*(?:["'](id|name|modulePath|eventKey|method|scope|type|attribute|path)["']"""
        r"""|(?<![A-Za-z0-9_])(id|name|modulePath|eventKey|method|scope|type|attribute|path))"""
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


def _parse_components(
    parent_literal: str,
    key: str,
    component_type: str,
) -> List[RuleComponent]:
    start = find_assignment_start(parent_literal, key)
    if start is None:
        return []
    array_lit = extract_balanced(parent_literal, start)
    if not array_lit:
        return []
    components: List[RuleComponent] = []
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
        is_custom = bool(CUSTOM_CODE_RE.search(module_path) or summary.get("has_opaque_code"))
        disposition = "unsupported" if is_custom else "discovered"
        confidence = "medium" if is_custom or not module_path else "high"
        components.append(
            RuleComponent(
                component_type=component_type,
                module_path=module_path,
                extension=ext,
                leaf=leaf or kind,
                delegate_id=delegate,
                settings_summary=summary,
                data_element_refs=refs,
                is_custom_code=is_custom,
                source_offset=parent_literal.find(obj),
                confidence=confidence,
                disposition=disposition,
            )
        )
    return components


def _extract_turbine_rules(text: str) -> List[RuleDetail]:
    start = find_assignment_start(text, "rules")
    if start is None:
        return []
    array_lit = extract_balanced(text, start)
    if not array_lit:
        return []
    details: List[RuleDetail] = []
    for obj in split_top_level_objects(array_lit):
        fields = _top_level_string_fields(obj)
        rule_id = fields.get("id", "")
        name = fields.get("name", "")
        if not name and not rule_id:
            continue
        events = _parse_components(obj, "events", "event")
        conditions = _parse_components(obj, "conditions", "condition")
        actions = _parse_components(obj, "actions", "action")
        disposition = "discovered"
        if any(c.disposition == "unsupported" for c in events + conditions + actions):
            disposition = "ambiguous"
        details.append(
            RuleDetail(
                rule_id=rule_id or f"anon-{len(details)+1}",
                name=name or rule_id or f"unnamed-rule-{len(details)+1}",
                events=events,
                conditions=conditions,
                actions=actions,
                confidence="high" if name and events else "medium",
                disposition=disposition,
            )
        )
    return details


def _extract_turbine_data_elements(text: str) -> List[DataElementDetail]:
    start = find_assignment_start(text, "dataElements")
    if start is None:
        return []
    obj_lit = extract_balanced(text, start)
    if not obj_lit or not obj_lit.startswith("{"):
        return []
    details: List[DataElementDetail] = []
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
        is_custom = bool(CUSTOM_CODE_RE.search(module_path) or summary.get("has_opaque_code"))
        details.append(
            DataElementDetail(
                name=name,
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


def _extract_extensions_from_block(text: str) -> List[Finding]:
    findings: List[Finding] = []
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
                    Finding(
                        kind="extension",
                        value=display,
                        confidence="high",
                        source_hint="turbine.extensions",
                    )
                )
    return findings


def _extract_extensions(text: str) -> List[Finding]:
    findings = _extract_extensions_from_block(text)
    seen = {f.value.split(" ")[0] for f in findings}
    for package, label in KNOWN_EXTENSIONS.items():
        if package in seen:
            continue
        if package == "core":
            if "core::" in text or re.search(r'["\']core["\']', text) or "extensions:{core:" in text:
                findings.append(
                    Finding(
                        kind="extension",
                        value=f"{package} ({label})",
                        confidence="medium",
                        source_hint="package/delegate marker",
                    )
                )
            continue
        if package in text:
            findings.append(
                Finding(
                    kind="extension",
                    value=f"{package} ({label})",
                    confidence="high",
                    source_hint=f"string:{package}",
                )
            )
    return _dedupe(findings)


def _extract_delegates(text: str) -> List[Finding]:
    findings: List[Finding] = []
    for match in DELEGATE_RE.finditer(text):
        findings.append(
            Finding(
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
            Finding(
                kind="delegate",
                value=delegate,
                confidence="high",
                source_hint="modulePath",
                notes=f"modulePath={match.group(1)}",
            )
        )
    return _dedupe(findings)


def _classify_named_resources(text: str) -> tuple[List[Finding], List[Finding]]:
    """Fallback heuristic when Turbine structured blocks are unavailable."""
    rules: List[Finding] = []
    data_elements: List[Finding] = []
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

        window = text[max(0, match.start() - 350) : match.end() + 350]
        window_l = window.lower()
        near = text[match.start() : match.end() + 120]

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
                Finding(
                    kind="data_element",
                    value=name,
                    confidence="medium" if not explicit_de else "high",
                    source_hint="name near data-element markers",
                )
            )
        elif explicit_rule or is_rule:
            rules.append(
                Finding(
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
                Finding(
                    kind="rule_candidate",
                    value=name,
                    confidence="low",
                    source_hint="name keyword heuristic",
                    notes="Could be a rule or another named resource",
                )
            )

    return _dedupe(rules)[:80], _dedupe(data_elements)[:80]


def parse_launch_container(body: str) -> LaunchParseResult:
    text = body or ""
    result = LaunchParseResult()
    result.build_metadata = _extract_build_metadata(text)
    result.extensions = _extract_extensions(text)

    result.rule_details = _extract_turbine_rules(text)
    result.data_element_details = _extract_turbine_data_elements(text)

    # Name findings from structured Turbine blocks take priority
    if result.rule_details:
        result.rules = [
            Finding(
                kind="rule",
                value=rule.name,
                confidence=rule.confidence,
                source_hint=rule.source_hint,
                notes=f"id={rule.rule_id}; events={len(rule.events)}; actions={len(rule.actions)}",
            )
            for rule in result.rule_details
        ]
    if result.data_element_details:
        result.data_elements = [
            Finding(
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
    # Enrich delegates from structured rule components
    for rule in result.rule_details:
        for comp in rule.events + rule.conditions + rule.actions:
            if not comp.delegate_id:
                continue
            result.delegates.append(
                Finding(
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
                Finding(
                    kind="delegate",
                    value=delegate,
                    confidence=de.confidence,
                    source_hint="data_element",
                    notes=f"de={de.name}",
                )
            )
    result.delegates = _dedupe(result.delegates)

    for match in ORG_ID_RE.finditer(text):
        result.org_ids.append(
            Finding(
                kind="org_id",
                value=match.group(1),
                confidence="high",
                source_hint="@AdobeOrg",
            )
        )
    result.org_ids = _dedupe(result.org_ids)

    for match in ENV_NAME_IN_BODY_RE.finditer(text):
        result.environment_names_in_build.append(
            Finding(
                kind="environment_mention",
                value=match.group(1),
                confidence="low",
                source_hint="string literal in build",
                notes="Mention only - not proof of a published archive for that env",
            )
        )
    result.environment_names_in_build = _dedupe(result.environment_names_in_build)

    for match in EVENT_TYPE_RE.finditer(text):
        value = (match.group(1) or match.group(2) or "").strip()
        if not value:
            continue
        result.event_types.append(
            Finding(
                kind="event_type",
                value=value,
                confidence="high",
                source_hint="XDM/eventType literal",
            )
        )
    # Event keys from rule settings (data-layer / Launch events)
    for rule in result.rule_details:
        for event in rule.events:
            event_key = event.settings_summary.get("eventKey")
            if event_key:
                result.event_types.append(
                    Finding(
                        kind="event_type",
                        value=str(event_key),
                        confidence="high",
                        source_hint=f"rule:{rule.name}",
                        notes=f"module={event.leaf}",
                    )
                )
    result.event_types = _dedupe(result.event_types)

    if "adobe-analytics" in text or "reportSuite" in text:
        for match in re.finditer(
            r"""["'](?:reportSuiteIds?|reportSuites?)["']\s*[:=]\s*["']([^"']+)["']""",
            text,
            re.I,
        ):
            result.report_suite_candidates.append(
                Finding(
                    kind="report_suite",
                    value=match.group(1),
                    confidence="high",
                    source_hint="reportSuite assignment",
                )
            )
        # unquoted key form
        for match in re.finditer(
            r"""(?<![A-Za-z0-9_])reportSuiteIds?\s*[:=]\s*["']([^"']+)["']""",
            text,
            re.I,
        ):
            result.report_suite_candidates.append(
                Finding(
                    kind="report_suite",
                    value=match.group(1),
                    confidence="high",
                    source_hint="reportSuite assignment",
                )
            )
    result.report_suite_candidates = _dedupe(result.report_suite_candidates)

    for rule in result.rule_details:
        for comp in rule.events + rule.conditions + rule.actions:
            if comp.is_custom_code:
                result.custom_code_indicators.append(
                    Finding(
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
                Finding(
                    kind="custom_code",
                    value=de.name,
                    confidence="medium",
                    source_hint="data_element",
                    notes="Custom code is opaque in public builds",
                )
            )
    result.custom_code_indicators = _dedupe(result.custom_code_indicators)

    result.property_metadata = extract_property_metadata(text)

    result.limitations = [
        "Public Launch builds are minified; display names may be incomplete or missing.",
        "Rules and data elements are recovered from Turbine literals where present; "
        "otherwise heuristics are used - not a full AST parse.",
        "Custom-code modules are opaque and must not be treated as fully understood config.",
        "Authenticated Reactor API property exports are out of scope for this POC.",
        "This is a configuration assessment, not runtime proof that tags fired.",
        "Tag Scan 'interactions' are configured rule events/actions, not CDP page CTA execution.",
    ]
    return result
