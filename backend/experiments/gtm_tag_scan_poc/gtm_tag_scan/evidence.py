"""Evidence correlation for GTM Tag Scan configuration artifacts.

Links firing rules -> predicates -> tags using recovered gtm.js indices.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set

from .inventory import ConfiguredInteraction
from .parser import GtmParseResult


@dataclass
class EvidenceLink:
    evidence_id: str
    kind: str  # rule_to_predicate | rule_to_tag | tag_to_macro
    from_id: str
    to_id: str
    label: str
    confidence: str = "high"
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceBundle:
    links: List[EvidenceLink] = field(default_factory=list)
    known_macros: Set[str] = field(default_factory=set)
    orphan_macro_refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "links": [link.to_dict() for link in self.links],
            "known_macros": sorted(self.known_macros),
            "orphan_macro_refs": list(self.orphan_macro_refs),
            "counts": {
                "links": len(self.links),
                "known_macros": len(self.known_macros),
                "orphan_macro_refs": len(self.orphan_macro_refs),
            },
        }


def correlate_evidence(
    parse: GtmParseResult,
    interactions: List[ConfiguredInteraction],
) -> EvidenceBundle:
    """Link firing rules to predicates and tags (config-side evidence graph)."""
    known: Set[str] = {str(m.macro_index) for m in parse.macros}
    if parse.macros:
        for macro in parse.macros:
            if macro.name:
                known.add(macro.name)

    bundle = EvidenceBundle(known_macros=set(known))
    link_n = 0

    rules_by_index = {r.rule_index: r for r in parse.firing_rules}

    for interaction in interactions:
        rule = rules_by_index.get(interaction.rule_index)
        evidence_ids: List[str] = []

        for pred_idx in interaction.predicate_indices:
            link_n += 1
            eid = f"ev-{link_n}"
            label = ""
            if 0 <= pred_idx < len(parse.predicates):
                label = parse.predicates[pred_idx].label
            bundle.links.append(
                EvidenceLink(
                    evidence_id=eid,
                    kind="rule_to_predicate",
                    from_id=interaction.interaction_id,
                    to_id=f"predicate:{pred_idx}",
                    label=f"{interaction.trigger_event or 'trigger'} -> {label or pred_idx}",
                    confidence="high",
                )
            )
            evidence_ids.append(eid)

        for tag_idx in interaction.tag_indices:
            link_n += 1
            eid = f"ev-{link_n}"
            tag_label = ""
            tag_fn = ""
            if 0 <= tag_idx < len(parse.tags):
                tag = parse.tags[tag_idx]
                tag_label = tag.label
                tag_fn = tag.function
            bundle.links.append(
                EvidenceLink(
                    evidence_id=eid,
                    kind="rule_to_tag",
                    from_id=interaction.interaction_id,
                    to_id=f"tag:{tag_idx}",
                    label=f"{interaction.trigger_event or 'trigger'} -> {tag_label or tag_idx}",
                    confidence="high" if tag_fn else "medium",
                    notes=tag_fn,
                )
            )
            evidence_ids.append(eid)

        interaction.evidence_ids = evidence_ids

    return bundle
