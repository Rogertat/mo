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
        if self.tracking_contract is not None:
            payload["tracking_contract"] = dict(self.tracking_contract)
        return payload


@dataclass
class RawInteractionCandidate:
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    discovery_source: str
    classification_signals: Dict[str, Any] = field(default_factory=dict)
