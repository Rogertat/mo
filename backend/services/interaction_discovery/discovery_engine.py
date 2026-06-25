"""Orchestrate DOM collectors and classification into discovered interactions."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from services.interaction_discovery.classifier import classify_interaction
from services.interaction_discovery.collectors.button_collector import collect_button_candidates
from services.interaction_discovery.collectors.form_collector import collect_form_candidates
from services.interaction_discovery.collectors.link_collector import collect_link_candidates
from services.interaction_discovery.collectors.search_collector import collect_search_candidates
from services.interaction_discovery.models import DiscoveredInteraction, RawInteractionCandidate
from services.interaction_discovery.scope_filter import filter_discoveries_by_scope
from services.tracking_contract_generator import generate_contract

logger = logging.getLogger(__name__)

VALID_DISCOVERY_MODES = frozenset({"off", "inventory_only", "prescriptive"})


def normalize_discovery_mode(value: Optional[str]) -> str:
    mode = str(value or "off").strip().lower()
    if mode not in VALID_DISCOVERY_MODES:
        raise ValueError(
            f"Invalid discovery_mode '{value}'. Expected one of: off, inventory_only, prescriptive"
        )
    return mode


def build_discovery_id(page_url: str, element: Dict[str, Any]) -> str:
    selector = str(element.get("selector") or "")
    href = str(element.get("href") or "")
    text = str(element.get("text") or "")
    tag = str(element.get("tag") or "")
    raw = f"{page_url}|{tag}|{selector}|{href}|{text}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return digest[:32]


def _merge_signals(*parts: Dict[str, Any]) -> Dict[str, Any]:
    merged: Dict[str, Any] = {}
    for part in parts:
        if part:
            merged.update(part)
    return merged


def candidates_to_discoveries(
    candidates: Sequence[RawInteractionCandidate],
    *,
    page_url: str,
    platform: str,
    include_contracts: bool,
    session=None,
) -> List[DiscoveredInteraction]:
    discoveries: List[DiscoveredInteraction] = []
    seen_ids: set[str] = set()

    for candidate in candidates:
        discovery_id = build_discovery_id(page_url, candidate.element)
        if discovery_id in seen_ids:
            continue
        seen_ids.add(discovery_id)

        filter_key, confidence, classifier_signals = classify_interaction(
            candidate.element_metadata,
            session=session,
        )
        signals = _merge_signals(
            candidate.classification_signals,
            classifier_signals,
        )

        contract_dict = None
        if include_contracts and filter_key:
            contract = generate_contract(
                filter_key,
                platform,
                candidate.element,
                discovery_id=discovery_id,
                session=session,
            )
            if contract is not None:
                contract_dict = contract.to_api_dict()

        discoveries.append(
            DiscoveredInteraction(
                discovery_id=discovery_id,
                page_url=page_url,
                interaction_filter_key=filter_key,
                classification_confidence=confidence,
                classification_signals=signals,
                element=dict(candidate.element),
                element_metadata=dict(candidate.element_metadata),
                discovery_source=candidate.discovery_source,
                tracking_contract=contract_dict,
            )
        )

    return discoveries


async def discover_interactions_on_page(
    page,
    *,
    page_url: str,
    platform: str,
    interaction_scope: Optional[Sequence[str]] = None,
    include_contracts: bool = True,
    project_config: Optional[Dict[str, Any]] = None,
    audit_logger=None,
    session=None,
) -> List[Dict[str, Any]]:
    """Light DOM inventory for one loaded page."""
    if page is None:
        return []

    candidates: List[RawInteractionCandidate] = []
    candidates.extend(
        await collect_link_candidates(page, page_url=page_url, project_config=project_config)
    )
    candidates.extend(await collect_button_candidates(page, page_url=page_url))
    candidates.extend(await collect_form_candidates(page, page_url=page_url))
    candidates.extend(await collect_search_candidates(page, page_url=page_url))

    discoveries = candidates_to_discoveries(
        candidates,
        page_url=page_url,
        platform=platform,
        include_contracts=include_contracts,
        session=session,
    )
    discoveries = filter_discoveries_by_scope(discoveries, interaction_scope)

    if audit_logger:
        classified = sum(1 for item in discoveries if item.interaction_filter_key)
        audit_logger.info(
            "Interaction discovery on %s: total=%s classified=%s unclassified=%s",
            page_url,
            len(discoveries),
            classified,
            len(discoveries) - classified,
        )

    return [item.to_dict() for item in discoveries]


def summarize_discoveries(items: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(items)
    classified = sum(1 for item in items if item.get("interaction_filter_key"))
    return {
        "total": total,
        "classified": classified,
        "unclassified": total - classified,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
