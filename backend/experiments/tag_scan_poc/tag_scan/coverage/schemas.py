"""Tag Scan coverage schemas - Phase 9 dispositions (AEP/Launch)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LedgerItem:
    item_id: str
    item_type: str
    label: str
    disposition: str
    confidence: str = "medium"
    reason_code: str = ""
    source_hint: str = ""
    evidence_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CoverageSummary:
    scan_type: str = "tag_scan"
    platform_guess: str = "unknown"
    container_files_checked: int = 0
    container_files_failed: int = 0
    extensions_found: int = 0
    rules_found: int = 0
    data_elements_found: int = 0
    datastream_ids_found: int = 0
    interactions_discovered: int = 0
    interactions_eligible: int = 0
    interactions_observed: Optional[int] = None
    interactions_skipped: int = 0
    interactions_ambiguous: int = 0
    interactions_unsupported: int = 0
    events_collected: int = 0
    actions_collected: int = 0
    evidence_links: int = 0
    container_rules_parsed: int = 0
    xdm_event_types_found: int = 0
    click_collection_enabled: Optional[bool] = None
    xdr_items_mapped: Optional[int] = None
    xdr_items_missing: Optional[int] = None
    exact_validation_run: bool = False
    skipped_items: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CompletenessResult:
    status: str
    reason_codes: List[str] = field(default_factory=list)
    user_message: str = ""
    technical_details: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
