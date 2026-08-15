"""Configured interaction inventory for Tag Scan.

Mirrors CDP interaction discovery semantics at the *configuration* layer:
each Launch rule event becomes a discovered interaction with linked actions.

This is NOT CDP page CTA/form execution — Tag Scan never claims runtime proof.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .parser import LaunchParseResult, RuleDetail


@dataclass
class ConfiguredInteraction:
    interaction_id: str
    interaction_type: str  # configured_rule_event
    subtype: str
    rule_id: str
    rule_name: str
    event_module: str = ""
    event_delegate: str = ""
    event_key: str = ""
    action_count: int = 0
    condition_count: int = 0
    actions: List[str] = field(default_factory=list)
    data_element_refs: List[str] = field(default_factory=list)
    disposition: str = "discovered"
    eligible: bool = True
    confidence: str = "high"
    reason_code: str = ""
    evidence_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _subtype_for_event(rule: RuleDetail, event_idx: int) -> str:
    if event_idx >= len(rule.events):
        return "unknown"
    event = rule.events[event_idx]
    leaf = (event.leaf or "").lower()
    event_key = str(event.settings_summary.get("eventKey") or "").lower()
    if event_key:
        return event_key
    if "click" in leaf:
        return "click"
    if "submit" in leaf or "form" in leaf:
        return "form_submit"
    if "scroll" in leaf:
        return "scroll"
    if "datalayer" in leaf or "data-layer" in leaf:
        return "data_layer"
    if "library" in leaf or "page" in leaf or "dom" in leaf or "window" in leaf:
        return "page_load"
    return leaf or "event"


def build_interaction_inventory(parse: LaunchParseResult) -> List[ConfiguredInteraction]:
    """Discover configured interactions from recovered Launch rules."""
    interactions: List[ConfiguredInteraction] = []

    for rule in parse.rule_details:
        if not rule.events:
            interactions.append(
                ConfiguredInteraction(
                    interaction_id=f"rule:{rule.rule_id}:event:none",
                    interaction_type="configured_rule_event",
                    subtype="unknown",
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    action_count=len(rule.actions),
                    condition_count=len(rule.conditions),
                    actions=[a.delegate_id or a.leaf for a in rule.actions],
                    disposition="ambiguous",
                    eligible=False,
                    confidence="low",
                    reason_code="event_not_recovered",
                    metadata={"note": "Rule recovered without event modules"},
                )
            )
            continue

        for idx, event in enumerate(rule.events):
            refs: List[str] = []
            refs.extend(event.data_element_refs)
            for action in rule.actions:
                refs.extend(action.data_element_refs)
            for condition in rule.conditions:
                refs.extend(condition.data_element_refs)
            refs = sorted(set(refs))

            disposition = event.disposition
            if any(a.disposition == "unsupported" for a in rule.actions):
                if disposition == "discovered":
                    disposition = "unsupported"
            if rule.disposition == "ambiguous" and disposition == "discovered":
                disposition = "ambiguous"

            eligible = disposition in {"discovered", "mapped"}
            reason = ""
            if disposition == "unsupported":
                reason = "unsupported_container_construct"
            elif disposition == "ambiguous":
                reason = "ambiguous_recovery"

            interactions.append(
                ConfiguredInteraction(
                    interaction_id=f"rule:{rule.rule_id}:event:{idx}",
                    interaction_type="configured_rule_event",
                    subtype=_subtype_for_event(rule, idx),
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    event_module=event.module_path,
                    event_delegate=event.delegate_id,
                    event_key=str(event.settings_summary.get("eventKey") or ""),
                    action_count=len(rule.actions),
                    condition_count=len(rule.conditions),
                    actions=[a.delegate_id or a.leaf for a in rule.actions],
                    data_element_refs=refs,
                    disposition=disposition,
                    eligible=eligible,
                    confidence=event.confidence if event.confidence else rule.confidence,
                    reason_code=reason,
                    evidence_ids=[],
                    metadata={
                        "settings": event.settings_summary,
                        "action_modules": [a.module_path for a in rule.actions],
                    },
                )
            )

    if not parse.rule_details:
        for idx, rule in enumerate(parse.rules):
            interactions.append(
                ConfiguredInteraction(
                    interaction_id=f"rule:name:{idx}",
                    interaction_type="configured_rule_event",
                    subtype="unknown",
                    rule_id=f"name-{idx}",
                    rule_name=rule.value,
                    disposition="ambiguous",
                    eligible=False,
                    confidence=rule.confidence,
                    reason_code="name_only_recovery",
                    metadata={"source_hint": rule.source_hint},
                )
            )

    return interactions


def inventory_counts(interactions: List[ConfiguredInteraction]) -> Dict[str, int]:
    return {
        "discovered": len(interactions),
        "eligible": sum(1 for i in interactions if i.eligible),
        "skipped": sum(1 for i in interactions if not i.eligible),
        "ambiguous": sum(1 for i in interactions if i.disposition == "ambiguous"),
        "unsupported": sum(1 for i in interactions if i.disposition == "unsupported"),
    }
