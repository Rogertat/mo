"""Heuristic parser for public Adobe Launch builds (AEP Web SDK focus).

Recovers Turbine rules/events/actions/DEs plus AEP-specific signals:
adobe-alloy, edgeConfigId/datastream, XDM eventTypes, clickCollection.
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

UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
ORG_ID_RE = re.compile(r"\b([A-Z0-9]{24}@AdobeOrg)\b")
EDGE_CONFIG_RE = re.compile(
    r"""["']?(?:edgeConfigId|stagingEdgeConfigId|developmentEdgeConfigId|datastreamId|configId)"""
    r"""["']?\s*[:=]\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
INSTANCE_NAME_RE = re.compile(
    r"""(?:^|[;,{{\s])["']?name["']?\s*[:=]\s*["'](alloy[0-9]?|aep)["']""",
    re.IGNORECASE | re.MULTILINE,
)
EVENT_TYPE_RE = re.compile(
    r"""["']eventType["']\s*[:=]\s*["']([^"']{3,120})["']"""
    r"""|(?<![A-Za-z0-9_])eventType\s*[:=]\s*["']([^"']{3,120})["']"""
    r"""|["']((?:web\.webinteraction|web\.webpagedetails)\.[A-Za-z0-9_.]+)["']"""
)
SPLIT_REF_RE = re.compile(
    r"""["']([^"']*launch-[a-zA-Z0-9]+(?:-[a-zA-Z0-9_-]+)?(?:-[a-zA-Z0-9]+)?\.min\.js)["']""",
    re.IGNORECASE,
)
DELEGATE_RE = re.compile(
    r"""([a-z0-9\-]+)::(?:events|conditions|actions|dataElements|extensionConfiguration)::([a-z0-9\-]+)""",
    re.IGNORECASE,
)
MODULE_PATH_RE = re.compile(
    r"""["']?modulePath["']?\s*[:=]\s*["']([^"']+\.js)["']""",
    re.IGNORECASE,
)
MODULE_PATH_NORMALIZE_RE = re.compile(
    r"""^([a-z0-9\-]+)/(?:src|dist)/lib/(events|conditions|actions|dataElements)/"""
    r"""([a-zA-Z0-9_\-]+)(?:/index)?\.js$""",
    re.IGNORECASE,
)
STRING_FIELD_RE = re.compile(
    r"""["']?(id|name|modulePath|eventKey|method|scope|type|attribute|path|eventType)"""
    r"""["']?\s*[:=]\s*["']([^"']*)["']""",
    re.IGNORECASE,
)
DE_REF_RE = re.compile(r"""%([^%]{1,160})%""")
CUSTOM_CODE_RE = re.compile(r"custom[-_]?code|customCode", re.IGNORECASE)
CLICK_COLLECTION_RE = re.compile(
    r"""["']?clickCollectionEnabled["']?\s*[:=]\s*(!0|!1|true|false)""",
    re.IGNORECASE,
)
EDGE_DOMAIN_RE = re.compile(
    r"""["']?edgeDomain["']?\s*[:=]\s*["']([^"']+)["']""",
    re.IGNORECASE,
)

EXTENSION_MARKERS = {
    "adobe-alloy": "Adobe Experience Platform Web SDK",
    "adobe-analytics": "Adobe Analytics",
    "adobe-mcid": "Experience Cloud ID Service",
    "core": "Core",
    "gcoe-adobe-client-data-layer": "Adobe Client Data Layer (GCoE)",
}

DELEGATE_MARKERS = {
    "adobe-alloy::extensionConfiguration::config": "extension_config",
    "adobe-alloy::actions::send-event": "send_event_action",
    "adobe-alloy::dataElements::xdm-object": "xdm_data_element",
    "core::events::library-loaded": "trigger_library_loaded",
    "core::events::click": "trigger_click",
    "core::events::submit": "trigger_submit",
    "core::events::change": "trigger_change",
    "core::events::focus": "trigger_focus",
    "core::dataElements::custom-code": "custom_code_data_element",
    "core::actions::custom-code": "custom_code_action",
}


@dataclass
class Finding:
    kind: str
    value: str
    confidence: str
    source_hint: str = ""
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RuleComponent:
    component_type: str
    module_path: str = ""
    extension: str = ""
    leaf: str = ""
    delegate_id: str = ""
    settings_summary: Dict[str, Any] = field(default_factory=dict)
    data_element_refs: List[str] = field(default_factory=list)
    is_custom_code: bool = False
    confidence: str = "high"
    disposition: str = "discovered"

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
    event_types: List[str] = field(default_factory=list)
    is_custom_code: bool = False
    is_xdm: bool = False
    confidence: str = "high"
    source_hint: str = "turbine.dataElements"
    disposition: str = "discovered"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AlloyConfig:
    instance_name: str = ""
    edge_config_id: str = ""
    staging_edge_config_id: str = ""
    development_edge_config_id: str = ""
    edge_domain: str = ""
    click_collection_enabled: Optional[bool] = None
    confidence: str = "high"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ParseResult:
    parser_version: str = "adobe-aep-poc-0.2"
    has_satellite_markers: bool = False
    has_alloy_markers: bool = False
    platform_guess: str = "unknown"
    extensions: List[Finding] = field(default_factory=list)
    datastream_ids: List[Finding] = field(default_factory=list)
    org_ids: List[Finding] = field(default_factory=list)
    instance_names: List[Finding] = field(default_factory=list)
    delegates: List[Finding] = field(default_factory=list)
    event_types: List[Finding] = field(default_factory=list)
    rules: List[Finding] = field(default_factory=list)
    data_elements: List[Finding] = field(default_factory=list)
    rule_details: List[RuleDetail] = field(default_factory=list)
    data_element_details: List[DataElementDetail] = field(default_factory=list)
    alloy_config: Optional[AlloyConfig] = None
    rule_name_candidates: List[Finding] = field(default_factory=list)
    split_file_refs: List[Finding] = field(default_factory=list)
    custom_code_indicators: List[Finding] = field(default_factory=list)
    property_metadata: Optional[PropertyMetadata] = None
    limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parser_version": self.parser_version,
            "has_satellite_markers": self.has_satellite_markers,
            "has_alloy_markers": self.has_alloy_markers,
            "platform_guess": self.platform_guess,
            "extensions": [f.to_dict() for f in self.extensions],
            "datastream_ids": [f.to_dict() for f in self.datastream_ids],
            "org_ids": [f.to_dict() for f in self.org_ids],
            "instance_names": [f.to_dict() for f in self.instance_names],
            "delegates": [f.to_dict() for f in self.delegates],
            "event_types": [f.to_dict() for f in self.event_types],
            "rules": [f.to_dict() for f in self.rules],
            "data_elements": [f.to_dict() for f in self.data_elements],
            "rule_details": [r.to_dict() for r in self.rule_details],
            "data_element_details": [d.to_dict() for d in self.data_element_details],
            "alloy_config": self.alloy_config.to_dict() if self.alloy_config else None,
            "rule_name_candidates": [f.to_dict() for f in self.rule_name_candidates],
            "split_file_refs": [f.to_dict() for f in self.split_file_refs],
            "custom_code_indicators": [f.to_dict() for f in self.custom_code_indicators],
            "property_metadata": (
                self.property_metadata.to_dict() if self.property_metadata else None
            ),
            "limitations": list(self.limitations),
            "counts": {
                "extensions": len(self.extensions),
                "rules": len(self.rule_details) or len(self.rules),
                "data_elements": len(self.data_element_details) or len(self.data_elements),
                "event_types": len(self.event_types),
                "datastream_ids": len(self.datastream_ids),
                "delegates": len(self.delegates),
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


def normalize_module_path(module_path: str) -> Tuple[str, str, str, str]:
    path = (module_path or "").strip()
    match = MODULE_PATH_NORMALIZE_RE.match(path)
    if match:
        ext, kind, leaf = match.group(1), match.group(2), match.group(3)
        # normalize xdmObject -> xdm-object style for classic parity
        leaf_norm = re.sub(r"([a-z])([A-Z])", r"\1-\2", leaf).lower()
        return ext, kind, leaf, f"{ext}::{kind}::{leaf_norm}"
    parts = path.replace("\\", "/").split("/")
    ext = parts[0] if parts else ""
    leaf = parts[-1].replace(".js", "").replace("index", "") if parts else path
    if leaf == "" and len(parts) >= 2:
        leaf = parts[-2]
    kind = "unknown"
    for candidate in ("events", "conditions", "actions", "dataElements"):
        if candidate in parts:
            kind = candidate
            break
    leaf_norm = re.sub(r"([a-z])([A-Z])", r"\1-\2", leaf).lower()
    delegate = f"{ext}::{kind}::{leaf_norm}" if ext else path
    return ext, kind, leaf, delegate


def _bool_token(token: str) -> Optional[bool]:
    t = (token or "").strip().lower()
    if t in {"!0", "true"}:
        return True
    if t in {"!1", "false"}:
        return False
    return None


def _settings_summary(settings_literal: str) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    if not settings_literal:
        return summary
    for match in STRING_FIELD_RE.finditer(settings_literal):
        key = match.group(1)
        value = match.group(2)
        if key in {"modulePath", "id"}:
            continue
        if key and value and key not in summary:
            summary[key] = value
    refs = sorted(set(DE_REF_RE.findall(settings_literal)))
    if refs:
        summary["data_element_refs"] = refs
    event_types = sorted(
        set(
            (m.group(1) or m.group(2) or m.group(3) or "")
            for m in EVENT_TYPE_RE.finditer(settings_literal)
        )
        - {""}
    )
    if event_types:
        summary["event_types"] = event_types
    if CUSTOM_CODE_RE.search(settings_literal) or "function(" in settings_literal:
        summary["has_opaque_code"] = True
    return summary


def _top_level_string_fields(object_literal: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    inner = object_literal.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        return fields
    body = inner[1:-1]
    key_re = re.compile(
        r"""\s*(?:["'](id|name|modulePath|eventKey|method|scope|type|attribute|path|eventType)["']"""
        r"""|(?<![A-Za-z0-9_])(id|name|modulePath|eventKey|method|scope|type|attribute|path|eventType))"""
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


def _parse_components(parent_literal: str, key: str, component_type: str) -> List[RuleComponent]:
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
                confidence="medium" if is_custom or not module_path else "high",
                disposition="unsupported" if is_custom else "discovered",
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
    # Empty rules array is meaningful for AEP (e.g. rolled-back property)
    if array_lit.strip() in {"[]", "[ ]"}:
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
                confidence="high" if name and (events or actions) else "medium",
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
        event_types = list(summary.pop("event_types", []) or [])
        refs = list(summary.pop("data_element_refs", []) or [])
        if refs:
            summary["data_element_refs"] = refs
        is_custom = bool(CUSTOM_CODE_RE.search(module_path) or summary.get("has_opaque_code"))
        is_xdm = "xdm" in (leaf or "").lower() or "xdm-object" in (_delegate or "") or bool(
            event_types
        )
        details.append(
            DataElementDetail(
                name=name,
                module_path=module_path,
                extension=ext,
                leaf=leaf,
                settings_summary=summary,
                event_types=event_types,
                is_custom_code=is_custom,
                is_xdm=is_xdm,
                confidence="high" if module_path else "medium",
                disposition="unsupported" if is_custom else "discovered",
            )
        )
    return details


def _extract_alloy_config(text: str) -> AlloyConfig:
    cfg = AlloyConfig()
    for match in EDGE_CONFIG_RE.finditer(text):
        key_match = re.search(
            r"(edgeConfigId|stagingEdgeConfigId|developmentEdgeConfigId|datastreamId|configId)",
            match.group(0),
            re.I,
        )
        key = (key_match.group(1) if key_match else "").lower()
        value = match.group(1)
        if "staging" in key:
            cfg.staging_edge_config_id = cfg.staging_edge_config_id or value
        elif "development" in key:
            cfg.development_edge_config_id = cfg.development_edge_config_id or value
        else:
            cfg.edge_config_id = cfg.edge_config_id or value
    edge_domain = EDGE_DOMAIN_RE.search(text)
    if edge_domain:
        cfg.edge_domain = edge_domain.group(1)
    for match in INSTANCE_NAME_RE.finditer(text):
        cfg.instance_name = match.group(1)
        break
    cc = CLICK_COLLECTION_RE.search(text)
    if cc:
        cfg.click_collection_enabled = _bool_token(cc.group(1))
    return cfg


def parse_adobe_container(body: str) -> ParseResult:
    text = body or ""
    result = ParseResult()

    result.has_satellite_markers = "_satellite" in text or "satellite" in text[:2000].lower()
    result.has_alloy_markers = (
        "adobe-alloy" in text
        or "window.alloy" in text
        or "__alloyNS" in text
        or "edgeConfigId" in text
    )

    # Extensions from Turbine block + markers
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
                elif key in EXTENSION_MARKERS:
                    display = f"{key} ({EXTENSION_MARKERS[key]})"
                result.extensions.append(
                    Finding(
                        kind="extension",
                        value=display,
                        confidence="high",
                        source_hint="turbine.extensions",
                    )
                )
    seen_ext = {e.value.split(" ")[0] for e in result.extensions}
    for marker, label in EXTENSION_MARKERS.items():
        if marker in seen_ext:
            continue
        if marker == "core":
            if "core::" in text or re.search(r'["\']core["\']', text) or "extensions:{core:" in text:
                result.extensions.append(
                    Finding(
                        kind="extension",
                        value=f"{marker} ({label})",
                        confidence="medium",
                        source_hint="package marker",
                    )
                )
            continue
        if marker in text:
            result.extensions.append(
                Finding(
                    kind="extension",
                    value=f"{marker} ({label})",
                    confidence="high" if marker == "adobe-alloy" else "medium",
                    source_hint=f"string:{marker}",
                )
            )

    result.rule_details = _extract_turbine_rules(text)
    result.data_element_details = _extract_turbine_data_elements(text)
    result.alloy_config = _extract_alloy_config(text)

    if result.rule_details:
        result.rules = [
            Finding(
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
            Finding(
                kind="data_element",
                value=de.name,
                confidence=de.confidence,
                source_hint=de.source_hint,
                notes=(
                    f"module={de.module_path}"
                    + (f"; eventTypes={','.join(de.event_types)}" if de.event_types else "")
                ),
            )
            for de in result.data_element_details
        ]

    for match in EDGE_CONFIG_RE.finditer(text):
        value = (match.group(1) or "").strip()
        if not value:
            continue
        result.datastream_ids.append(
            Finding(
                kind="datastream_id",
                value=value,
                confidence="high" if UUID_RE.fullmatch(value) else "medium",
                source_hint="edgeConfigId|datastreamId|configId assignment",
            )
        )
    if not result.datastream_ids:
        for match in UUID_RE.finditer(text):
            start_i = max(0, match.start() - 80)
            window = text[start_i : match.end() + 40]
            if re.search(r"edgeConfig|datastream|configId|alloy", window, re.I):
                result.datastream_ids.append(
                    Finding(
                        kind="datastream_id",
                        value=match.group(0),
                        confidence="low",
                        source_hint="uuid near alloy/datastream keywords",
                        notes="Heuristic proximity match",
                    )
                )

    for match in ORG_ID_RE.finditer(text):
        result.org_ids.append(
            Finding(
                kind="org_id",
                value=match.group(1),
                confidence="high",
                source_hint="@AdobeOrg",
            )
        )

    if result.alloy_config and result.alloy_config.instance_name:
        result.instance_names.append(
            Finding(
                kind="instance_name",
                value=result.alloy_config.instance_name,
                confidence="high",
                source_hint="alloy instances[].name",
            )
        )
    for match in INSTANCE_NAME_RE.finditer(text):
        result.instance_names.append(
            Finding(
                kind="instance_name",
                value=match.group(1),
                confidence="medium",
                source_hint="instances[].name-like assignment",
            )
        )

    for marker, kind in DELEGATE_MARKERS.items():
        if marker in text:
            confidence = "medium" if "custom-code" in marker else "high"
            notes = ""
            if "custom-code" in marker:
                notes = "Custom code is opaque in public builds - treat as ambiguous"
                result.custom_code_indicators.append(
                    Finding(
                        kind=kind,
                        value=marker,
                        confidence=confidence,
                        source_hint="delegate_descriptor_id",
                        notes=notes,
                    )
                )
            result.delegates.append(
                Finding(
                    kind=kind,
                    value=marker,
                    confidence=confidence,
                    source_hint="delegate_descriptor_id",
                    notes=notes,
                )
            )

    for match in DELEGATE_RE.finditer(text):
        result.delegates.append(
            Finding(
                kind="delegate",
                value=match.group(0),
                confidence="high",
                source_hint="delegate_descriptor_id",
            )
        )
    for match in MODULE_PATH_RE.finditer(text):
        _ext, kind, leaf, delegate = normalize_module_path(match.group(1))
        if kind == "unknown":
            continue
        kind_label = "delegate"
        if "send-event" in delegate or "sendEvent" in leaf:
            kind_label = "send_event_action"
        elif "xdm" in leaf.lower():
            kind_label = "xdm_data_element"
        result.delegates.append(
            Finding(
                kind=kind_label,
                value=delegate,
                confidence="high",
                source_hint="modulePath",
                notes=f"modulePath={match.group(1)}",
            )
        )
    for rule in result.rule_details:
        for comp in rule.events + rule.conditions + rule.actions:
            if comp.delegate_id:
                result.delegates.append(
                    Finding(
                        kind="delegate",
                        value=comp.delegate_id,
                        confidence=comp.confidence,
                        source_hint="rule_component",
                        notes=f"rule={rule.name}",
                    )
                )
            if comp.is_custom_code:
                result.custom_code_indicators.append(
                    Finding(
                        kind="custom_code",
                        value=f"{rule.name} / {comp.component_type}:{comp.leaf}",
                        confidence="medium",
                        source_hint="rule_component",
                    )
                )
    for de in result.data_element_details:
        if de.module_path:
            _e, _k, _l, delegate = normalize_module_path(de.module_path)
            kind_label = "xdm_data_element" if de.is_xdm else "delegate"
            result.delegates.append(
                Finding(
                    kind=kind_label,
                    value=delegate,
                    confidence=de.confidence,
                    source_hint="data_element",
                    notes=f"de={de.name}",
                )
            )
        if de.is_custom_code:
            result.custom_code_indicators.append(
                Finding(
                    kind="custom_code",
                    value=de.name,
                    confidence="medium",
                    source_hint="data_element",
                )
            )

    for match in EVENT_TYPE_RE.finditer(text):
        value = (match.group(1) or match.group(2) or match.group(3) or "").strip()
        if not value:
            continue
        result.event_types.append(
            Finding(
                kind="event_type",
                value=value,
                confidence="high" if value.startswith("web.") else "medium",
                source_hint="eventType/XDM literal",
            )
        )
    for de in result.data_element_details:
        for et in de.event_types:
            result.event_types.append(
                Finding(
                    kind="event_type",
                    value=et,
                    confidence="high",
                    source_hint=f"data_element:{de.name}",
                )
            )
    for rule in result.rule_details:
        for action in rule.actions:
            for et in action.settings_summary.get("event_types") or []:
                result.event_types.append(
                    Finding(
                        kind="event_type",
                        value=str(et),
                        confidence="high",
                        source_hint=f"rule:{rule.name}",
                    )
                )

    for match in SPLIT_REF_RE.finditer(text):
        result.split_file_refs.append(
            Finding(
                kind="split_file_ref",
                value=match.group(1),
                confidence="medium",
                source_hint="string reference to launch-*.min.js chunk",
            )
        )

    result.extensions = _dedupe(result.extensions)
    result.datastream_ids = _dedupe(result.datastream_ids)
    result.org_ids = _dedupe(result.org_ids)
    result.instance_names = _dedupe(result.instance_names)
    result.delegates = _dedupe(result.delegates)
    result.event_types = _dedupe(result.event_types)
    result.rules = _dedupe(result.rules)
    result.data_elements = _dedupe(result.data_elements)
    result.rule_name_candidates = list(result.rules)[:25]
    result.split_file_refs = _dedupe(result.split_file_refs)
    result.custom_code_indicators = _dedupe(result.custom_code_indicators)

    has_alloy_ext = any("adobe-alloy" in e.value for e in result.extensions)
    has_send = any(
        d.kind == "send_event_action" or "send-event" in d.value for d in result.delegates
    )
    if has_alloy_ext or has_send or result.datastream_ids:
        result.platform_guess = "aep_websdk"
    elif result.has_satellite_markers:
        result.platform_guess = "adobe_launch"
    else:
        result.platform_guess = "unknown"
    if has_alloy_ext and any("adobe-analytics" in e.value for e in result.extensions):
        result.platform_guess = "mixed"

    result.property_metadata = extract_property_metadata(text)

    result.limitations = [
        "Public Launch builds are minified; human-readable rule names may be incomplete.",
        "Custom-code actions/data elements are opaque - classified as unsupported/ambiguous.",
        "Empty rules[] with alloy clickCollection is valid AEP config - not a parser failure.",
        "This POC does not prove tags fired on live pages (configuration assessment only).",
        "Authenticated Reactor API exports are out of scope for this POC.",
        "Tag Scan interactions are configured events/XDM templates, not CDP page execution.",
    ]
    return result
