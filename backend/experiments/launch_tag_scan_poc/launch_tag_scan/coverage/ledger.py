"""Coverage ledger for Tag Scan — every recovered item gets a disposition."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..parser import LaunchParseResult
from .schemas import CoverageSummary, LedgerItem


class TagScanLedger:
    """In-memory ledger mirroring CDP coverage ledger semantics for containers."""

    def __init__(self) -> None:
        self.items: Dict[str, LedgerItem] = {}

    def record(self, item: LedgerItem) -> LedgerItem:
        existing = self.items.get(item.item_id)
        if existing is None:
            self.items[item.item_id] = item
            return item
        # Idempotent merge: keep stronger disposition preference for terminal states
        if existing.disposition == "discovered" and item.disposition != "discovered":
            self.items[item.item_id] = item
            return item
        # Merge evidence ids
        merged = list(dict.fromkeys(existing.evidence_ids + item.evidence_ids))
        existing.evidence_ids = merged
        if item.metadata:
            existing.metadata.update(item.metadata)
        return existing

    def all_items(self) -> List[LedgerItem]:
        return list(self.items.values())

    def by_type(self, item_type: str) -> List[LedgerItem]:
        return [i for i in self.items.values() if i.item_type == item_type]


def build_ledger_from_parse(
    parse: LaunchParseResult,
    *,
    container_id: str = "primary",
    container_ok: bool = True,
) -> TagScanLedger:
    ledger = TagScanLedger()
    ledger.record(
        LedgerItem(
            item_id=f"container:{container_id}",
            item_type="container",
            label=container_id,
            disposition="discovered" if container_ok else "missing",
            confidence="high",
            reason_code="" if container_ok else "container_fetch_failed",
            source_hint="fetch",
        )
    )

    for ext in parse.extensions:
        key = ext.value.split(" ")[0]
        ledger.record(
            LedgerItem(
                item_id=f"extension:{key}",
                item_type="extension",
                label=ext.value,
                disposition="discovered",
                confidence=ext.confidence,
                source_hint=ext.source_hint,
            )
        )

    for rule in parse.rule_details:
        ledger.record(
            LedgerItem(
                item_id=f"rule:{rule.rule_id}",
                item_type="rule",
                label=rule.name,
                disposition=rule.disposition,
                confidence=rule.confidence,
                source_hint=rule.source_hint,
                metadata={
                    "events": len(rule.events),
                    "conditions": len(rule.conditions),
                    "actions": len(rule.actions),
                },
            )
        )
        for idx, event in enumerate(rule.events):
            ledger.record(
                LedgerItem(
                    item_id=f"rule:{rule.rule_id}:event:{idx}",
                    item_type="event",
                    label=event.leaf or event.module_path or f"event-{idx}",
                    disposition=event.disposition,
                    confidence=event.confidence,
                    source_hint=event.delegate_id or event.module_path,
                    metadata={"rule_name": rule.name, "settings": event.settings_summary},
                )
            )
        for idx, action in enumerate(rule.actions):
            ledger.record(
                LedgerItem(
                    item_id=f"rule:{rule.rule_id}:action:{idx}",
                    item_type="action",
                    label=action.leaf or action.module_path or f"action-{idx}",
                    disposition=action.disposition,
                    confidence=action.confidence,
                    source_hint=action.delegate_id or action.module_path,
                    metadata={"rule_name": rule.name, "settings": action.settings_summary},
                )
            )

    # Fallback name-only rules when structured details missing
    if not parse.rule_details:
        for idx, rule in enumerate(parse.rules):
            ledger.record(
                LedgerItem(
                    item_id=f"rule:name:{idx}:{rule.value}",
                    item_type="rule",
                    label=rule.value,
                    disposition="ambiguous" if rule.confidence == "low" else "discovered",
                    confidence=rule.confidence,
                    source_hint=rule.source_hint,
                    reason_code="name_only_recovery",
                )
            )

    for de in parse.data_element_details:
        ledger.record(
            LedgerItem(
                item_id=f"data_element:{de.name}",
                item_type="data_element",
                label=de.name,
                disposition=de.disposition,
                confidence=de.confidence,
                source_hint=de.source_hint or de.module_path,
                metadata={"settings": de.settings_summary},
            )
        )
    if not parse.data_element_details:
        for de in parse.data_elements:
            ledger.record(
                LedgerItem(
                    item_id=f"data_element:{de.value}",
                    item_type="data_element",
                    label=de.value,
                    disposition="ambiguous" if de.confidence == "low" else "discovered",
                    confidence=de.confidence,
                    source_hint=de.source_hint,
                    reason_code="name_only_recovery",
                )
            )

    for cc in parse.custom_code_indicators:
        ledger.record(
            LedgerItem(
                item_id=f"custom_code:{cc.value}",
                item_type="custom_code",
                label=cc.value,
                disposition="unsupported",
                confidence=cc.confidence,
                reason_code="unsupported_container_construct",
                source_hint=cc.source_hint,
            )
        )

    return ledger


def summarize_coverage(
    ledger: TagScanLedger,
    *,
    interactions_discovered: int = 0,
    interactions_eligible: int = 0,
    interactions_skipped: int = 0,
    interactions_ambiguous: int = 0,
    interactions_unsupported: int = 0,
    evidence_links: int = 0,
    container_files_checked: int = 1,
    container_files_failed: int = 0,
) -> CoverageSummary:
    rules = ledger.by_type("rule")
    des = ledger.by_type("data_element")
    exts = ledger.by_type("extension")
    events = ledger.by_type("event")
    actions = ledger.by_type("action")
    skipped: List[Dict[str, str]] = []
    for item in ledger.all_items():
        if item.disposition in {"unsupported", "ambiguous"} and item.reason_code:
            skipped.append(
                {
                    "type": item.item_type,
                    "label": item.label,
                    "reason": item.reason_code,
                }
            )

    return CoverageSummary(
        container_files_checked=container_files_checked,
        container_files_failed=container_files_failed,
        extensions_found=len(exts),
        rules_found=len(rules),
        data_elements_found=len(des),
        interactions_discovered=interactions_discovered,
        interactions_eligible=interactions_eligible,
        interactions_observed=None,
        interactions_skipped=interactions_skipped,
        interactions_ambiguous=interactions_ambiguous,
        interactions_unsupported=interactions_unsupported,
        events_collected=len(events),
        actions_collected=len(actions),
        evidence_links=evidence_links,
        container_rules_parsed=len(rules),
        xdr_items_mapped=None,
        xdr_items_missing=None,
        exact_validation_run=False,
        skipped_items=skipped[:50],
    )
