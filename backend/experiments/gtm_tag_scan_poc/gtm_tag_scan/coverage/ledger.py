"""Coverage ledger for GTM Tag Scan — every recovered item gets a disposition."""

from __future__ import annotations

from typing import Dict, List

from ..parser import GtmParseResult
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
        if existing.disposition == "discovered" and item.disposition != "discovered":
            self.items[item.item_id] = item
            return item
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
    parse: GtmParseResult,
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

    for macro in parse.macros:
        label = macro.name or macro.function or f"macro-{macro.macro_index}"
        ledger.record(
            LedgerItem(
                item_id=f"macro:{macro.macro_index}",
                item_type="macro",
                label=label,
                disposition=macro.disposition,
                confidence=macro.confidence,
                source_hint=macro.source_hint,
                metadata={
                    "function": macro.function,
                    "constant_value": macro.constant_value,
                },
            )
        )

    for tag in parse.tags:
        ledger.record(
            LedgerItem(
                item_id=f"tag:{tag.tag_index}",
                item_type="tag",
                label=tag.label,
                disposition=tag.disposition,
                confidence=tag.confidence,
                source_hint=tag.source_hint,
                metadata={
                    "tag_id": tag.tag_id,
                    "function": tag.function,
                    "event_name": tag.event_name,
                },
            )
        )

    for pred in parse.predicates:
        ledger.record(
            LedgerItem(
                item_id=f"predicate:{pred.predicate_index}",
                item_type="predicate",
                label=pred.label,
                disposition=pred.disposition,
                confidence=pred.confidence,
                source_hint=pred.source_hint,
                metadata={"function": pred.function, "event_name": pred.event_name},
            )
        )

    for rule in parse.firing_rules:
        ledger.record(
            LedgerItem(
                item_id=f"firing_rule:{rule.rule_index}",
                item_type="rule",
                label=rule.trigger_event or f"rule-{rule.rule_index}",
                disposition=rule.disposition,
                confidence=rule.confidence,
                source_hint=rule.source_hint,
                metadata={
                    "predicate_indices": rule.predicate_indices,
                    "tag_indices": rule.tag_indices,
                },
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
    events_collected: int = 0,
    tag_types_found: int = 0,
) -> CoverageSummary:
    macros = ledger.by_type("macro")
    tags = ledger.by_type("tag")
    predicates = ledger.by_type("predicate")
    rules = ledger.by_type("rule")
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
        macros_found=len(macros),
        tags_found=len(tags),
        predicates_found=len(predicates),
        firing_rules_found=len(rules),
        tag_types_found=tag_types_found,
        interactions_discovered=interactions_discovered,
        interactions_eligible=interactions_eligible,
        interactions_observed=None,
        interactions_skipped=interactions_skipped,
        interactions_ambiguous=interactions_ambiguous,
        interactions_unsupported=interactions_unsupported,
        events_collected=events_collected,
        actions_collected=len(tags),
        evidence_links=evidence_links,
        skipped_items=skipped[:50],
    )
