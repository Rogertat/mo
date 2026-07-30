"""Pure coverage-ledger records for runtime scans."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class UrlLedgerRow:
    url: str
    state: str
    reason: str = ""
    discovery_sources: List[str] = field(default_factory=list)


@dataclass
class InteractionLedgerRow:
    interaction_id: str
    interaction_filter_key: str
    state: str
    reason: str = ""
    eligible: bool = True
    attempted: bool = False
    observed: bool = False
    safety_classification: Optional[str] = None
    page_url: str = ""
    correlated_beacon_ids: List[str] = field(default_factory=list)


@dataclass
class JourneyLedgerRow:
    journey_key: str
    state: str
    reason: str = ""


@dataclass
class CoverageLedgerSnapshot:
    scan_type: str
    urls: Dict[str, UrlLedgerRow] = field(default_factory=dict)
    interactions: Dict[str, InteractionLedgerRow] = field(default_factory=dict)
    journeys: Dict[str, JourneyLedgerRow] = field(default_factory=dict)
