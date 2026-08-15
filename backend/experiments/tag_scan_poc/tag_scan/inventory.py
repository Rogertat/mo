"""Configured interaction inventory for AEP/Launch Tag Scan.

Sources:
1. Launch rule events/actions (configured_rule_event)
2. Alloy clickCollection capability (alloy_auto_collection)
3. XDM data-element templates with eventType (configured_xdm_template)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .adobe_parser import ParseResult, RuleDetail


@dataclass
class ConfiguredInteraction:
    interaction_id: str
    interaction_type: str
    subtype: str
    rule_id: str = ""
    rule_name: str = ""
    event_module: str = ""
    event_delegate: str = ""
    event_key: str = ""
    event_type: str = ""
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
    for et in event.settings_summary.get("event_types") or []:
        return str(et)
    if "click" in leaf:
        return "click"
    if "submit" in leaf or "form" in leaf:
        return "form_submit"
    if "scroll" in leaf:
        return "scroll"
    if "library" in leaf or "page" in leaf:
        return "page_load"
    if "send" in leaf:
        return "send_event"
    return leaf or "event"


def _subtype_from_event_type(event_type: str) -> str:
    et = (event_type or "").lower()
    if "pageview" in et or "webpagedetails" in et:
        return "page_view"
    if "linkclick" in et.replace(".", "").replace("_", "") or "linkclicks" in et:
        return "link_click"
    if "formsubmit" in et.replace(".", "").replace("_", ""):
        return "form_submit"
    if "formstart" in et.replace(".", "").replace("_", ""):
        return "form_start"
    if "scroll" in et:
        return "scroll"
    if "search" in et:
        return "search"
    return event_type or "xdm_event"


def build_interaction_inventory(parse: ParseResult) -> List[ConfiguredInteraction]:
    interactions: List[ConfiguredInteraction] = []

    # 1) Rule-based configured interactions
    for rule in parse.rule_details:
        if not rule.events:
            # Action-only / send-event rules still count as interactions
            if rule.actions:
                event_types: List[str] = []
                refs: List[str] = []
                for action in rule.actions:
                    event_types.extend(action.settings_summary.get("event_types") or [])
                    refs.extend(action.data_element_refs)
                et = event_types[0] if event_types else ""
                interactions.append(
                    ConfiguredInteraction(
                        interaction_id=f"rule:{rule.rule_id}:action:0",
                        interaction_type="configured_rule_event",
                        subtype=_subtype_from_event_type(et) if et else "send_event",
                        rule_id=rule.rule_id,
                        rule_name=rule.name,
                        event_type=et,
                        action_count=len(rule.actions),
                        actions=[a.delegate_id or a.leaf for a in rule.actions],
                        data_element_refs=sorted(set(refs)),
                        disposition=rule.disposition,
                        eligible=rule.disposition in {"discovered", "mapped"},
                        confidence=rule.confidence,
                        reason_code="" if rule.events else "event_inferred_from_actions",
                        metadata={"action_modules": [a.module_path for a in rule.actions]},
                    )
                )
            else:
                interactions.append(
                    ConfiguredInteraction(
                        interaction_id=f"rule:{rule.rule_id}:event:none",
                        interaction_type="configured_rule_event",
                        subtype="unknown",
                        rule_id=rule.rule_id,
                        rule_name=rule.name,
                        disposition="ambiguous",
                        eligible=False,
                        confidence="low",
                        reason_code="event_not_recovered",
                    )
                )
            continue

        for idx, event in enumerate(rule.events):
            refs: List[str] = list(event.data_element_refs)
            event_types: List[str] = list(event.settings_summary.get("event_types") or [])
            for action in rule.actions:
                refs.extend(action.data_element_refs)
                event_types.extend(action.settings_summary.get("event_types") or [])
            refs = sorted(set(refs))
            et = event_types[0] if event_types else ""
            disposition = event.disposition
            if any(a.disposition == "unsupported" for a in rule.actions):
                if disposition == "discovered":
                    disposition = "unsupported"
            if rule.disposition == "ambiguous" and disposition == "discovered":
                disposition = "ambiguous"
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
                    event_type=et,
                    action_count=len(rule.actions),
                    condition_count=len(rule.conditions),
                    actions=[a.delegate_id or a.leaf for a in rule.actions],
                    data_element_refs=refs,
                    disposition=disposition,
                    eligible=disposition in {"discovered", "mapped"},
                    confidence=event.confidence or rule.confidence,
                    reason_code=(
                        "unsupported_container_construct"
                        if disposition == "unsupported"
                        else ("ambiguous_recovery" if disposition == "ambiguous" else "")
                    ),
                    metadata={
                        "settings": event.settings_summary,
                        "action_modules": [a.module_path for a in rule.actions],
                    },
                )
            )

    # 2) Alloy automatic click collection (even when rules[] is empty)
    if parse.alloy_config is not None and parse.has_alloy_markers:
        enabled = parse.alloy_config.click_collection_enabled
        interactions.append(
            ConfiguredInteraction(
                interaction_id="alloy:click_collection",
                interaction_type="alloy_auto_collection",
                subtype="link_click",
                event_type="web.webinteraction.linkClicks",
                disposition="discovered",
                eligible=bool(enabled),
                confidence="high",
                reason_code="" if enabled else "click_collection_disabled",
                metadata={
                    "click_collection_enabled": enabled,
                    "instance": parse.alloy_config.instance_name,
                    "edge_config_id": parse.alloy_config.edge_config_id,
                    "note": (
                        "Built-in alloy click collection - independent of Launch rules"
                    ),
                },
            )
        )

    # 3) XDM data-element templates carrying eventType
    for de in parse.data_element_details:
        if not de.event_types and not de.is_xdm:
            continue
        for et in de.event_types or ([""] if de.is_xdm else []):
            interactions.append(
                ConfiguredInteraction(
                    interaction_id=f"xdm_de:{de.name}:{et or 'template'}",
                    interaction_type="configured_xdm_template",
                    subtype=_subtype_from_event_type(et) if et else "xdm_object",
                    rule_name=de.name,
                    event_type=et,
                    event_module=de.module_path,
                    data_element_refs=list(
                        de.settings_summary.get("data_element_refs") or []
                    ),
                    disposition=de.disposition,
                    eligible=de.disposition in {"discovered", "mapped"} and bool(et),
                    confidence=de.confidence,
                    reason_code=(
                        "unsupported_container_construct"
                        if de.disposition == "unsupported"
                        else ("" if et else "xdm_template_without_event_type")
                    ),
                    metadata={"data_element": de.name, "is_xdm": de.is_xdm},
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
