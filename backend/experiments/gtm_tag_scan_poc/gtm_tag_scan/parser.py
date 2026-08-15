"""Heuristic parser for public GTM gtm.js runtime builds.

Recovers configuration that commonly survives minification:
macros (variables), tags, predicates (triggers), and firing rules.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from .container_metadata import ContainerMetadata, extract_container_metadata
from .js_extract import (
    extract_balanced,
    find_assignment_start,
    split_top_level_array_items,
    split_top_level_objects,
)

FUNCTION_RE = re.compile(r"""["']function["']\s*:\s*["']([^"']+)["']""")
TAG_ID_RE = re.compile(r"""["']tag_id["']\s*:\s*(\d+)""")
EVENT_NAME_RE = re.compile(r"""["']vtp_eventName["']\s*:\s*["']([^"']+)["']""")
MACRO_NAME_RE = re.compile(r"""["']vtp_name["']\s*:\s*["']([^"']+)["']""")
CONST_VALUE_RE = re.compile(r"""["']vtp_value["']\s*:\s*["']([^"']+)["']""")
ARG1_RE = re.compile(r"""["']arg1["']\s*:\s*["']([^"']+)["']""")
CUSTOM_HTML_RE = re.compile(r"""["']vtp_html["']\s*:\s*["']""")

TAG_TYPE_LABELS = {
    "__googtag": "GA4 Configuration",
    "__gaawe": "GA4 Event",
    "__html": "Custom HTML",
    "__sdl": "Scroll Depth",
    "__jel": "Element Visibility",
    "__hl": "History Change Listener",
    "__f": "Form Element",
    "__u": "URL",
    "__v": "Data Layer Variable",
    "__e": "Custom Event",
    "__c": "Constant",
    "__k": "1st Party Cookie",
    "__aev": "Auto-Event Variable",
}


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
class MacroDetail:
    macro_index: int
    function: str
    name: str = ""
    constant_value: str = ""
    confidence: str = "high"
    disposition: str = "discovered"
    source_hint: str = "gtm.macros"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TagDetail:
    tag_index: int
    tag_id: str
    function: str
    label: str
    event_name: str = ""
    is_custom_html: bool = False
    confidence: str = "high"
    disposition: str = "discovered"
    source_hint: str = "gtm.tags"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PredicateDetail:
    predicate_index: int
    function: str
    event_name: str = ""
    label: str = ""
    confidence: str = "high"
    disposition: str = "discovered"
    source_hint: str = "gtm.predicates"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FiringRuleDetail:
    rule_index: int
    predicate_indices: List[int] = field(default_factory=list)
    tag_indices: List[int] = field(default_factory=list)
    trigger_event: str = ""
    confidence: str = "high"
    disposition: str = "discovered"
    source_hint: str = "gtm.rules"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GtmParseResult:
    container_metadata: Optional[ContainerMetadata] = None
    macros: List[MacroDetail] = field(default_factory=list)
    tags: List[TagDetail] = field(default_factory=list)
    predicates: List[PredicateDetail] = field(default_factory=list)
    firing_rules: List[FiringRuleDetail] = field(default_factory=list)
    tag_types: List[Finding] = field(default_factory=list)
    event_names: List[Finding] = field(default_factory=list)
    custom_code_indicators: List[Finding] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    parser_version: str = "gtm-public-v1"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parser_version": self.parser_version,
            "container_metadata": (
                self.container_metadata.to_dict() if self.container_metadata else None
            ),
            "macros": [m.to_dict() for m in self.macros],
            "tags": [t.to_dict() for t in self.tags],
            "predicates": [p.to_dict() for p in self.predicates],
            "firing_rules": [r.to_dict() for r in self.firing_rules],
            "tag_types": [f.to_dict() for f in self.tag_types],
            "event_names": [f.to_dict() for f in self.event_names],
            "custom_code_indicators": [c.to_dict() for c in self.custom_code_indicators],
            "limitations": list(self.limitations),
        }


def _extract_resource_block(text: str) -> str:
    start = find_assignment_start(text, "resource")
    if start is None:
        return text
    block = extract_balanced(text, start)
    return block or text


def _extract_array(text: str, key: str) -> List[str]:
    start = find_assignment_start(text, key)
    if start is None:
        return []
    literal = extract_balanced(text, start)
    if not literal:
        return []
    return split_top_level_objects(literal)


def _extract_rules_array(text: str) -> List[str]:
    start = find_assignment_start(text, "rules")
    if start is None:
        return []
    literal = extract_balanced(text, start)
    if not literal:
        return []
    return split_top_level_array_items(literal)


def _parse_int_list(fragment: str) -> List[int]:
    out: List[int] = []
    for part in fragment.split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


def _tag_label(function: str, event_name: str = "") -> str:
    base = TAG_TYPE_LABELS.get(function, function)
    if event_name:
        return f"{base}: {event_name}"
    return base


def parse_gtm_container(body: str, *, url: str = "") -> GtmParseResult:
    """Parse macros, tags, predicates, and firing rules from gtm.js."""
    text = body or ""
    result = GtmParseResult()
    result.container_metadata = extract_container_metadata(text, url=url)

    resource = _extract_resource_block(text)
    macro_objs = _extract_array(resource, "macros")
    tag_objs = _extract_array(resource, "tags")
    predicate_objs = _extract_array(resource, "predicates")
    rule_items = _extract_rules_array(resource)

    if not macro_objs and not tag_objs:
        result.limitations.append(
            "Could not locate GTM resource arrays - parser may need updating for this build format."
        )
        return result

    tag_type_seen: set[str] = set()
    event_seen: set[str] = set()

    for idx, obj in enumerate(macro_objs):
        fn_match = FUNCTION_RE.search(obj)
        fn = fn_match.group(1) if fn_match else ""
        name_match = MACRO_NAME_RE.search(obj)
        const_match = CONST_VALUE_RE.search(obj)
        result.macros.append(
            MacroDetail(
                macro_index=idx,
                function=fn,
                name=name_match.group(1) if name_match else "",
                constant_value=const_match.group(1) if const_match else "",
            )
        )

    for idx, obj in enumerate(tag_objs):
        fn_match = FUNCTION_RE.search(obj)
        fn = fn_match.group(1) if fn_match else ""
        tag_id_match = TAG_ID_RE.search(obj)
        event_match = EVENT_NAME_RE.search(obj)
        event_name = event_match.group(1) if event_match else ""
        is_custom = bool(CUSTOM_HTML_RE.search(obj))
        tag_id = tag_id_match.group(1) if tag_id_match else str(idx)
        disposition = "unsupported" if is_custom and fn == "__html" else "discovered"
        result.tags.append(
            TagDetail(
                tag_index=idx,
                tag_id=tag_id,
                function=fn,
                label=_tag_label(fn, event_name),
                event_name=event_name,
                is_custom_html=is_custom,
                disposition=disposition,
            )
        )
        if fn and fn not in tag_type_seen:
            tag_type_seen.add(fn)
            result.tag_types.append(
                Finding(
                    kind="tag_type",
                    value=fn,
                    confidence="high",
                    source_hint="gtm.tags",
                    notes=TAG_TYPE_LABELS.get(fn, ""),
                )
            )
        if event_name and event_name not in event_seen:
            event_seen.add(event_name)
            result.event_names.append(
                Finding(
                    kind="ga4_event",
                    value=event_name,
                    confidence="high",
                    source_hint="gtm.tags",
                )
            )
        if is_custom:
            result.custom_code_indicators.append(
                Finding(
                    kind="custom_html",
                    value=f"tag_id={tag_id}",
                    confidence="medium",
                    source_hint="gtm.tags",
                    notes="Custom HTML tag body is opaque in public gtm.js",
                )
            )

    for idx, obj in enumerate(predicate_objs):
        fn_match = FUNCTION_RE.search(obj)
        fn = fn_match.group(1) if fn_match else ""
        arg1_match = ARG1_RE.search(obj)
        event_name = arg1_match.group(1) if arg1_match else ""
        label = event_name or fn
        result.predicates.append(
            PredicateDetail(
                predicate_index=idx,
                function=fn,
                event_name=event_name,
                label=label,
            )
        )
        if event_name and event_name not in event_seen and not event_name.startswith("gtm."):
            event_seen.add(event_name)
            result.event_names.append(
                Finding(
                    kind="trigger_event",
                    value=event_name,
                    confidence="high" if fn == "_eq" else "medium",
                    source_hint="gtm.predicates",
                )
            )

    for idx, rule_item in enumerate(rule_items):
        predicate_indices: List[int] = []
        tag_indices: List[int] = []
        # rule_item looks like: [["if",0],["add",0]] or nested arrays
        if_match = re.search(r"""\["if",([^\]]+)\]""", rule_item)
        add_match = re.search(r"""\["add",([^\]]+)\]""", rule_item)
        if if_match:
            predicate_indices = _parse_int_list(if_match.group(1))
        if add_match:
            tag_indices = _parse_int_list(add_match.group(1))

        trigger_event = ""
        for pred_idx in predicate_indices:
            if 0 <= pred_idx < len(result.predicates):
                candidate = result.predicates[pred_idx].event_name
                if candidate:
                    trigger_event = candidate
                    break

        disposition = "discovered"
        if not tag_indices:
            disposition = "ambiguous"

        result.firing_rules.append(
            FiringRuleDetail(
                rule_index=idx,
                predicate_indices=predicate_indices,
                tag_indices=tag_indices,
                trigger_event=trigger_event,
                disposition=disposition,
            )
        )

    if result.custom_code_indicators:
        result.limitations.append(
            f"{len(result.custom_code_indicators)} custom HTML tag(s) - bodies are not fully recoverable."
        )
    if any(t.function.startswith("__cvt_") for t in result.tags):
        result.limitations.append(
            "Community template tags detected - template semantics may be opaque."
        )

    return result
