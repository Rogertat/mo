"""Evidence correlation for Tag Scan configuration artifacts.

CDP runtime correlates beacons to actions inside an evidence window.
Tag Scan correlates configured rule events to actions and data-element refs
using recovered container evidence (module paths, settings, DE names).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set

from .inventory import ConfiguredInteraction
from .parser import LaunchParseResult


@dataclass
class EvidenceLink:
    evidence_id: str
    kind: str  # event_to_action | action_to_data_element | event_to_data_element | orphan_ref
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
    parse: LaunchParseResult,
    interactions: List[ConfiguredInteraction],
) -> EvidenceBundle:
    """Link rule events → actions → data elements (config-side evidence graph)."""
    known: Set[str] = {de.name for de in parse.data_element_details}
    if not known:
        known = {f.value for f in parse.data_elements}

    bundle = EvidenceBundle(known_data_elements=set(known))
    link_n = 0
    seen_orphans: Set[str] = set()

    # Build rule lookup for action modules
    rules_by_id = {r.rule_id: r for r in parse.rule_details}

    for interaction in interactions:
        rule = rules_by_id.get(interaction.rule_id)
        evidence_ids: List[str] = []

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
                    if ref in known:
                        bundle.links.append(
                            EvidenceLink(
                                evidence_id=eid2,
                                kind="action_to_data_element",
                                from_id=f"rule:{rule.rule_id}:action:{a_idx}",
                                to_id=f"data_element:{ref}",
                                label=f"{action.leaf} uses %{ref}%",
                                confidence="high",
                            )
                        )
                    else:
                        bundle.links.append(
                            EvidenceLink(
                                evidence_id=eid2,
                                kind="orphan_ref",
                                from_id=f"rule:{rule.rule_id}:action:{a_idx}",
                                to_id=f"data_element:{ref}",
                                label=f"unresolved DE ref %{ref}%",
                                confidence="low",
                                notes="Referenced in settings but DE not recovered",
                            )
                        )
                        if ref not in seen_orphans:
                            seen_orphans.add(ref)
                            bundle.orphan_data_element_refs.append(ref)
                    evidence_ids.append(eid2)

            for ref in interaction.data_element_refs:
                if ref in known:
                    link_n += 1
                    eid = f"ev-{link_n}"
                    # Avoid duplicate event→DE if already covered via action
                    already = any(
                        link.kind == "action_to_data_element"
                        and link.to_id == f"data_element:{ref}"
                        and link.from_id.startswith(f"rule:{rule.rule_id}:")
                        for link in bundle.links
                    )
                    if already:
                        continue
                    bundle.links.append(
                        EvidenceLink(
                            evidence_id=eid,
                            kind="event_to_data_element",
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
