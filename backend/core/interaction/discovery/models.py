"""Data models for interaction discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class DiscoveredInteraction:
    discovery_id: str
    page_url: str
    interaction_filter_key: Optional[str]
    classification_confidence: float
    classification_signals: Dict[str, Any]
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    discovery_source: str
    tracking_contract: Optional[Dict[str, Any]] = None
    region_path: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "discovery_id": self.discovery_id,
            "page_url": self.page_url,
            "interaction_filter_key": self.interaction_filter_key,
            "classification_confidence": self.classification_confidence,
            "classification_signals": dict(self.classification_signals),
            "element": dict(self.element),
            "element_metadata": dict(self.element_metadata),
            "discovery_source": self.discovery_source,
        }
        if self.region_path:
            payload["region_path"] = list(self.region_path)
        if self.tracking_contract is not None:
            payload["tracking_contract"] = dict(self.tracking_contract)
        return payload


@dataclass
class Interaction:
    """Unified discovery + audit lifecycle record for one page interaction."""

    discovery_id: str
    page_url: str
    interaction_filter_key: Optional[str]
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    classification_confidence: float = 0.0
    classification_signals: Dict[str, Any] = field(default_factory=dict)
    discovery_source: str = ""
    tracking_contract: Optional[Dict[str, Any]] = None
    expected: Optional[Dict[str, Any]] = None
    observed: Optional[Dict[str, Any]] = None
    result: Optional[str] = None
    gap_code: Optional[str] = None
    timing_ms: Optional[float] = None
    audit_stage: Optional[str] = None

    @classmethod
    def from_discovery(cls, item: Dict[str, Any]) -> "Interaction":
        return cls(
            discovery_id=str(item.get("discovery_id") or ""),
            page_url=str(item.get("page_url") or ""),
            interaction_filter_key=item.get("interaction_filter_key"),
            element=dict(item.get("element") or {}),
            element_metadata=dict(item.get("element_metadata") or {}),
            classification_confidence=float(
                item.get("classification_confidence") or 0.0
            ),
            classification_signals=dict(
                item.get("classification_signals") or {}
            ),
            discovery_source=str(item.get("discovery_source") or ""),
            tracking_contract=(
                dict(item["tracking_contract"])
                if isinstance(item.get("tracking_contract"), dict)
                else None
            ),
        )

    @classmethod
    def from_discovered(cls, item: DiscoveredInteraction) -> "Interaction":
        return cls(
            discovery_id=item.discovery_id,
            page_url=item.page_url,
            interaction_filter_key=item.interaction_filter_key,
            element=dict(item.element),
            element_metadata=dict(item.element_metadata),
            classification_confidence=item.classification_confidence,
            classification_signals=dict(item.classification_signals),
            discovery_source=item.discovery_source,
            tracking_contract=(
                dict(item.tracking_contract)
                if item.tracking_contract is not None
                else None
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "discovery_id": self.discovery_id,
            "page_url": self.page_url,
            "interaction_filter_key": self.interaction_filter_key,
            "element": dict(self.element),
            "element_metadata": dict(self.element_metadata),
            "classification_confidence": self.classification_confidence,
            "classification_signals": dict(self.classification_signals),
            "discovery_source": self.discovery_source,
        }
        if self.tracking_contract is not None:
            payload["tracking_contract"] = dict(self.tracking_contract)
        if self.expected is not None:
            payload["expected"] = dict(self.expected)
        if self.observed is not None:
            payload["observed"] = dict(self.observed)
        if self.result is not None:
            payload["result"] = self.result
        if self.gap_code is not None:
            payload["gap_code"] = self.gap_code
        if self.timing_ms is not None:
            payload["timing_ms"] = self.timing_ms
        if self.audit_stage is not None:
            payload["audit_stage"] = self.audit_stage
        return payload


@dataclass
class RawInteractionCandidate:
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    discovery_source: str
    classification_signals: Dict[str, Any] = field(default_factory=dict)
