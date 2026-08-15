"""Evidence correlation for AEP/Launch Tag Scan configuration artifacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set

from .adobe_parser import ParseResult
from .inventory import ConfiguredInteraction


@dataclass
class EvidenceLink:
    evidence_id: str
    kind: str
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
    known_data_elements: Set[str] = field(default_factory=set)
    orphan_data_element_refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "links": [link.to_dict() for link in self.links],
            "known_data_elements": sorted(self.known_data_elements),
            "orphan_data_element_refs": list(self.orphan_data_element_refs),
            "counts": {
                "links": len(self.links),
                "known_data_elements": len(self.known_data_elements),
                "orphan_data_element_refs": len(self.orphan_data_element_refs),
            },
        }


def correlate_evidence(
    parse: ParseResult,
    interactions: List[ConfiguredInteraction],
) -> EvidenceBundle:
    known: Set[str] = {de.name for de in parse.data_element_details}
    if not known:
        known = {f.value for f in parse.data_elements}
    bundle = EvidenceBundle(known_data_elements=set(known))
    link_n = 0
    seen_orphans: Set[str] = set()
    rules_by_id = {r.rule_id: r for r in parse.rule_details}

    for interaction in interactions:
        evidence_ids: List[str] = []
        rule = rules_by_id.get(interaction.rule_id)

        if rule:
            for a_idx, action in enumerate(rule.actions):
                link_n += 1
                eid = f"ev-{link_n}"
                bundle.links.append(
                    EvidenceLink(
                        evidence_id=eid,
                        kind="event_to_action",
                        from_id=interaction.interaction_id,
                        to_id=f"rule:{rule.rule_id}:action:{a_idx}",
                        label=f"{interaction.subtype} -> {action.leaf or action.module_path}",
                        confidence="high" if action.module_path else "medium",
                        notes=action.delegate_id,
                    )
                )
                evidence_ids.append(eid)
                for ref in action.data_element_refs:
                    link_n += 1
                    eid2 = f"ev-{link_n}"
                    kind = (
                        "action_to_data_element"
                        if ref in known
                        else "orphan_ref"
                    )
                    bundle.links.append(
                        EvidenceLink(
                            evidence_id=eid2,
                            kind=kind,
                            from_id=f"rule:{rule.rule_id}:action:{a_idx}",
                            to_id=f"data_element:{ref}",
                            label=(
                                f"{action.leaf} uses %{ref}%"
                                if ref in known
                                else f"unresolved DE ref %{ref}%"
                            ),
                            confidence="high" if ref in known else "low",
                        )
                    )
                    if ref not in known and ref not in seen_orphans:
                        seen_orphans.add(ref)
                        bundle.orphan_data_element_refs.append(ref)
                    evidence_ids.append(eid2)

        if interaction.event_type:
            link_n += 1
            eid = f"ev-{link_n}"
            bundle.links.append(
                EvidenceLink(
                    evidence_id=eid,
                    kind="interaction_to_event_type",
                    from_id=interaction.interaction_id,
                    to_id=f"event_type:{interaction.event_type}",
                    label=f"{interaction.subtype} -> {interaction.event_type}",
                    confidence="high",
                )
            )
            evidence_ids.append(eid)

        if parse.alloy_config and parse.alloy_config.edge_config_id:
            if interaction.interaction_type in {
                "alloy_auto_collection",
                "configured_xdm_template",
                "configured_rule_event",
            }:
                link_n += 1
                eid = f"ev-{link_n}"
                bundle.links.append(
                    EvidenceLink(
                        evidence_id=eid,
                        kind="interaction_to_datastream",
                        from_id=interaction.interaction_id,
                        to_id=f"datastream:{parse.alloy_config.edge_config_id}",
                        label=(
                            f"{interaction.subtype} -> edgeConfig "
                            f"{parse.alloy_config.edge_config_id}"
                        ),
                        confidence="high",
                    )
                )
                evidence_ids.append(eid)

        for ref in interaction.data_element_refs:
            if ref in known:
                link_n += 1
                eid = f"ev-{link_n}"
                bundle.links.append(
                    EvidenceLink(
                        evidence_id=eid,
                        kind="interaction_to_data_element",
                        from_id=interaction.interaction_id,
                        to_id=f"data_element:{ref}",
                        label=f"{interaction.subtype} references %{ref}%",
                        confidence="medium",
                    )
                )
                evidence_ids.append(eid)
            elif ref not in seen_orphans:
                seen_orphans.add(ref)
                bundle.orphan_data_element_refs.append(ref)

        interaction.evidence_ids = evidence_ids

    return bundle
