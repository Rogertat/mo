"""Orchestrate DOM collectors and classification into discovered interactions."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from core.constants.discovery import DEFAULT_DISCOVERY_MODE, VALID_DISCOVERY_MODES

from core.interaction.discovery.classifier import classify_interaction
from core.interaction.discovery.collector_registry import collect_all_candidates
from core.interaction.discovery.discovery_graph import build_discovery_graph, build_region_path
from core.interaction.discovery.models import DiscoveredInteraction, RawInteractionCandidate
from core.interaction.discovery.scope_filter import filter_discoveries_by_scope
from core.contract.generator import generate_contract

logger = logging.getLogger(__name__)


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
    classification_cache=None,
) -> List[DiscoveredInteraction]:
    discoveries: List[DiscoveredInteraction] = []
    seen_ids: set[str] = set()

    for candidate in candidates:
        discovery_id = build_discovery_id(page_url, candidate.element)
        if discovery_id in seen_ids:
            continue
        seen_ids.add(discovery_id)

        enriched_meta = dict(candidate.element_metadata)
        element = candidate.element if isinstance(candidate.element, dict) else {}
        for key in (
            "tag",
            "href",
            "class",
            "text",
            "aria_label",
            "selector",
            "nearest_heading",
            "has_image",
            "role",
            "input_type",
            "parent_container",
            "aria_haspopup",
        ):
            value = element.get(key)
            if value is not None and str(value).strip() and not enriched_meta.get(key):
                enriched_meta[key] = value
        if element.get("placement_id") and not enriched_meta.get("placement_id"):
            enriched_meta["placement_id"] = element.get("placement_id")

        filter_key, confidence, classifier_signals = classify_interaction(
            enriched_meta,
            session=session,
            classification_cache=classification_cache,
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
                region_path=build_region_path(candidate),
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
    classification_cache=None,
    discovery_mode: str = "inventory_only",
) -> List[Dict[str, Any]]:
    """Light DOM inventory for one loaded page."""
    if page is None:
        return []

    candidates: List[RawInteractionCandidate] = await collect_all_candidates(
        page,
        page_url=page_url,
        project_config=project_config,
        interaction_scope=interaction_scope,
        audit_logger=audit_logger,
    )
    discoveries = candidates_to_discoveries(
        candidates,
        page_url=page_url,
        platform=platform,
        include_contracts=include_contracts,
        session=session,
        classification_cache=classification_cache,
    )
    discoveries = filter_discoveries_by_scope(discoveries, interaction_scope)

    if audit_logger:
        from core.interaction.crawl_logging import log_discovery_crawl_summary

        discovery_dicts = [item.to_dict() for item in discoveries]
        log_discovery_crawl_summary(
            audit_logger,
            url=page_url,
            discoveries=discovery_dicts,
            interaction_scope=interaction_scope,
            discovery_mode=discovery_mode,
            session=session,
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
        "discovery_graph": build_discovery_graph(items),
    }


def attach_discovery_metadata(
    technical_details: Dict[str, Any],
    discoveries: Sequence[Dict[str, Any]],
) -> None:
    """Persist flat discoveries plus summary graph on audit technical_details."""
    if not discoveries:
        return
    summary = summarize_discoveries(discoveries)
    technical_details["discovered_interactions"] = list(discoveries)
    technical_details["discovered_summary"] = summary
    technical_details["discovery_graph"] = summary.get("discovery_graph") or {}