"""Coverage ledger for AEP/Launch Tag Scan."""

from __future__ import annotations

from typing import Dict, List

from ..adobe_parser import ParseResult
from .schemas import CoverageSummary, LedgerItem


class TagScanLedger:
    def __init__(self) -> None:
        self.items: Dict[str, LedgerItem] = {}

    def record(self, item: LedgerItem) -> LedgerItem:
        existing = self.items.get(item.item_id)
        if existing is None:
            self.items[item.item_id] = item
            return item
        if existing.disposition == "discovered" and item.disposition != "discovered":
            self.items[item.item_id] = item
            return item
        existing.evidence_ids = list(
            dict.fromkeys(existing.evidence_ids + item.evidence_ids)
        )
        if item.metadata:
            existing.metadata.update(item.metadata)
        return existing

    def all_items(self) -> List[LedgerItem]:
        return list(self.items.values())

    def by_type(self, item_type: str) -> List[LedgerItem]:
        return [i for i in self.items.values() if i.item_type == item_type]


def build_ledger_from_parse(
    parse: ParseResult,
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
    for ds in parse.datastream_ids:
        ledger.record(
            LedgerItem(
                item_id=f"datastream:{ds.value}",
                item_type="datastream",
                label=ds.value,
                disposition="discovered",
                confidence=ds.confidence,
                source_hint=ds.source_hint,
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
                    metadata={"rule_name": rule.name},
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
                    metadata={"rule_name": rule.name},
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
                metadata={
                    "is_xdm": de.is_xdm,
                    "event_types": de.event_types,
                },
            )
        )
    if parse.property_metadata and parse.property_metadata.property_name:
        pm = parse.property_metadata
        ledger.record(
            LedgerItem(
                item_id=f"property:{pm.property_name}",
                item_type="property",
                label=pm.property_name,
                disposition="discovered",
                confidence=pm.confidence,
                source_hint=pm.source_hint,
                metadata={"domains": list(pm.domains)},
            )
        )
    for et in parse.event_types:
        ledger.record(
            LedgerItem(
                item_id=f"event_type:{et.value}",
                item_type="event_type",
                label=et.value,
                disposition="discovered",
                confidence=et.confidence,
                source_hint=et.source_hint,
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
    parse: ParseResult,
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
    click_enabled = None
    if parse.alloy_config is not None:
        click_enabled = parse.alloy_config.click_collection_enabled
    return CoverageSummary(
        platform_guess=parse.platform_guess,
        container_files_checked=container_files_checked,
        container_files_failed=container_files_failed,
        extensions_found=len(ledger.by_type("extension")),
        rules_found=len(ledger.by_type("rule")),
        data_elements_found=len(ledger.by_type("data_element")),
        datastream_ids_found=len(ledger.by_type("datastream")),
        interactions_discovered=interactions_discovered,
        interactions_eligible=interactions_eligible,
        interactions_observed=None,
        interactions_skipped=interactions_skipped,
        interactions_ambiguous=interactions_ambiguous,
        interactions_unsupported=interactions_unsupported,
        events_collected=len(ledger.by_type("event")),
        actions_collected=len(ledger.by_type("action")),
        evidence_links=evidence_links,
        container_rules_parsed=len(ledger.by_type("rule")),
        xdm_event_types_found=len(ledger.by_type("event_type")),
        click_collection_enabled=click_enabled,
        skipped_items=skipped[:50],
    )
