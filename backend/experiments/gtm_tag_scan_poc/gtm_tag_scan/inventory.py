"""Configured interaction inventory for GTM Tag Scan.

Each firing rule (predicate -> tag) becomes a discovered configured interaction.
This is NOT CDP page execution — Tag Scan never claims runtime proof.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .parser import FiringRuleDetail, GtmParseResult, PredicateDetail, TagDetail


@dataclass
class ConfiguredInteraction:
    interaction_id: str
    interaction_type: str  # configured_firing_rule
    subtype: str
    rule_index: int
    trigger_event: str = ""
    predicate_indices: List[int] = field(default_factory=list)
    tag_indices: List[int] = field(default_factory=list)
    tag_labels: List[str] = field(default_factory=list)
    tag_functions: List[str] = field(default_factory=list)
    disposition: str = "discovered"
    eligible: bool = True
    confidence: str = "high"
    reason_code: str = ""
    evidence_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _subtype_for_event(event_name: str) -> str:
    name = (event_name or "").strip()
    if not name:
        return "unknown"
    if name.startswith("gtm."):
        return name.replace("gtm.", "")
    lower = name.lower()
    if "click" in lower:
        return "click"
    if "scroll" in lower:
        return "scroll"
    if "form" in lower:
        return "form"
    if "search" in lower:
        return "search"
    if "video" in lower:
        return "video"
    if "error" in lower:
        return "error"
    if name in {"gtm.js", "gtm.dom", "gtm.load", "gtm.init"}:
        return name.replace("gtm.", "")
    return name


def _lookup_tags(tags: List[TagDetail], indices: List[int]) -> List[TagDetail]:
    out: List[TagDetail] = []
    for idx in indices:
        if 0 <= idx < len(tags):
            out.append(tags[idx])
    return out


def _lookup_predicates(
    predicates: List[PredicateDetail], indices: List[int]
) -> List[PredicateDetail]:
    out: List[PredicateDetail] = []
    for idx in indices:
        if 0 <= idx < len(predicates):
            out.append(predicates[idx])
    return out


def build_interaction_inventory(parse: GtmParseResult) -> List[ConfiguredInteraction]:
    """Discover configured interactions from recovered GTM firing rules."""
    interactions: List[ConfiguredInteraction] = []

    for rule in parse.firing_rules:
        tags = _lookup_tags(parse.tags, rule.tag_indices)
        preds = _lookup_predicates(parse.predicates, rule.predicate_indices)
        trigger = rule.trigger_event
        if not trigger:
            for pred in preds:
                if pred.event_name:
                    trigger = pred.event_name
                    break

        disposition = rule.disposition
        reason = ""
        if any(t.disposition == "unsupported" for t in tags):
            if disposition == "discovered":
                disposition = "unsupported"
        if not rule.tag_indices:
            disposition = "ambiguous"
            reason = "no_tags_recovered"
        elif disposition == "unsupported":
            reason = "unsupported_container_construct"
        elif disposition == "ambiguous":
            reason = "ambiguous_recovery"

        eligible = disposition in {"discovered", "mapped"}

        interactions.append(
            ConfiguredInteraction(
                interaction_id=f"rule:{rule.rule_index}",
                interaction_type="configured_firing_rule",
                subtype=_subtype_for_event(trigger),
                rule_index=rule.rule_index,
                trigger_event=trigger,
                predicate_indices=list(rule.predicate_indices),
                tag_indices=list(rule.tag_indices),
                tag_labels=[t.label for t in tags],
                tag_functions=[t.function for t in tags],
                disposition=disposition,
                eligible=eligible,
                confidence=rule.confidence,
                reason_code=reason,
                evidence_ids=[],
                metadata={
                    "predicate_labels": [p.label for p in preds],
                    "tag_ids": [t.tag_id for t in tags],
                },
            )
        )

    if not interactions and parse.tags:
        # Container has tags but no recoverable firing rules
        for tag in parse.tags:
            interactions.append(
                ConfiguredInteraction(
                    interaction_id=f"tag:{tag.tag_index}",
                    interaction_type="configured_tag",
                    subtype=tag.event_name or tag.function,
                    rule_index=-1,
                    trigger_event=tag.event_name,
                    tag_indices=[tag.tag_index],
                    tag_labels=[tag.label],
                    tag_functions=[tag.function],
                    disposition=tag.disposition,
                    eligible=tag.disposition == "discovered",
                    confidence="low",
                    reason_code="firing_rule_not_recovered",
                    metadata={"tag_id": tag.tag_id},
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
