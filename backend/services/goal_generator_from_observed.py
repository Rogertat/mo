"""Generate Define Goals metrics from observed adobeDataLayer pushes on heal rows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from services.adobe_trigger_types import PATH_ROOT_DEFAULT_TRIGGER_LABEL, canonicalize_trigger_type
from services.goal_generator import (
    generate_from_contract_dicts,
    generate_goal_tree_from_contracts,
)
from services.payload_path_resolver import (
    extract_leaf_paths,
    infer_datalayer_root,
    paths_to_dimension_mappings,
)
from services.tracking_contract_comparator import _observed_event_names
from services.tracking_contract_generator import TrackingContract

SOURCE_OBSERVED_DATALAYER = "observed_datalayer"

# Scenario id prefixes → interaction_filter_key when row lacks one.
_SCENARIO_FILTER_HINTS: Tuple[Tuple[str, str], ...] = (
    ("form_tracking_", "form"),
    ("scroll_depth", "scroll"),
    ("click_to_phone", "click_phone"),
    ("click_to_whatsapp", "click_whatsapp"),
    ("click_to_top", "click_to_top"),
    ("button_tracking", "cta"),
    ("button_click", "cta"),
    ("internal_search", "search"),
    ("site_search", "search"),
    ("hover_", "hover"),
)


def _read_observed_pushes(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read datalayer_pushes from row observed_contract or element_metadata."""
    for source in (row, row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else None):
        if not isinstance(source, dict):
            continue
        observed = source.get("observed_contract")
        if not isinstance(observed, dict):
            continue
        pushes = observed.get("datalayer_pushes")
        if isinstance(pushes, list):
            return [dict(item) for item in pushes if isinstance(item, dict)]
    return []


def _infer_interaction_filter_key(row: Dict[str, Any]) -> str:
    explicit = str(row.get("interaction_filter_key") or "").strip()
    if explicit:
        return explicit

    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    for prefix, filter_key in _SCENARIO_FILTER_HINTS:
        if scenario_id.startswith(prefix) or prefix.rstrip("_") in scenario_id:
            return filter_key

    category = str(row.get("category") or "").strip().lower()
    if "form" in category:
        return "form"
    if "scroll" in category:
        return "scroll"
    if "search" in category:
        return "search"
    if "hover" in category:
        return "hover"
    if "button" in category or "cta" in category or "click" in category:
        return "cta"
    if "page load" in category or "pageload" in category:
        return "page_load"
    return "cta"


def _event_name_from_push(push: Dict[str, Any]) -> str:
    names = _observed_event_names([push])
    return names[0] if names else ""


def _trigger_type_for_root(root: str, interaction_filter_key: str) -> str:
    root_key = str(root or "").strip().lower()
    label = PATH_ROOT_DEFAULT_TRIGGER_LABEL.get(root_key)
    if label:
        return label

    filter_key = str(interaction_filter_key or "").strip().lower()
    if filter_key == "form":
        return "Focus"
    if filter_key == "scroll":
        return "Scroll"
    if filter_key == "page_load":
        return "Page Load"
    if filter_key in {"search", "hover"}:
        return "Click"
    return "Click"


def _beacon_type_for_trigger(trigger_label: str) -> str:
    canonical = canonicalize_trigger_type(trigger_label)
    if canonical == "pageload":
        return "page"
    return "link"


def infer_contract_from_push(
    push: Dict[str, Any],
    *,
    interaction_filter_key: str,
    scenario_id: Optional[str] = None,
    platform: str = "adobe_launch",
    coarse_interaction: Optional[str] = None,
    issue_types: Optional[List[str]] = None,
    prefer_observed_event: bool = True,
    expected_event_name: Optional[str] = None,
) -> Optional[TrackingContract]:
    """Build a TrackingContract from one observed data layer push."""
    if not isinstance(push, dict):
        return None

    observed_event = _event_name_from_push(push)
    if not observed_event:
        return None

    event_name = observed_event
    if (
        prefer_observed_event
        and expected_event_name
        and str(expected_event_name).strip()
        and str(expected_event_name).strip().lower() != observed_event.lower()
    ):
        event_name = observed_event

    paths = extract_leaf_paths(push)
    root = infer_datalayer_root(paths, push)
    dimension_mappings = paths_to_dimension_mappings(paths)
    trigger_label = _trigger_type_for_root(root, interaction_filter_key)

    return TrackingContract(
        interaction_filter_key=interaction_filter_key,
        platform=platform,
        expected_datalayer_push=dict(push),
        datalayer_event_name=event_name,
        datalayer_root=root,
        event_trigger_type=trigger_label,
        beacon_type=_beacon_type_for_trigger(trigger_label),
        dimension_mappings=dimension_mappings,
        required_field_paths=list(paths),
        scenario_id=scenario_id,
        coarse_interaction=coarse_interaction,
        issue_types=list(issue_types or []),
    )


def _read_expected_event_name(row: Dict[str, Any]) -> Optional[str]:
    for source in (row, row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else None):
        if not isinstance(source, dict):
            continue
        expected = source.get("expected_contract")
        if isinstance(expected, dict):
            name = str(expected.get("datalayer_event_name") or "").strip()
            if name:
                return name
    return None


def infer_contracts_from_heal_rows(
    heal_rows: List[Dict[str, Any]],
    *,
    prefer_observed_over_expected: bool = True,
) -> List[TrackingContract]:
    """Infer tracking contracts from observed datalayer_pushes on heal rows."""
    contracts: List[TrackingContract] = []
    seen: Set[Tuple[str, str, str]] = set()

    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        pushes = _read_observed_pushes(row)
        if not pushes:
            continue

        filter_key = _infer_interaction_filter_key(row)
        scenario_id = str(row.get("scenario_id") or "").strip() or None
        expected_event = _read_expected_event_name(row)
        category = str(row.get("category") or "").strip() or None
        issue_types = [category] if category else []

        for push in pushes:
            contract = infer_contract_from_push(
                push,
                interaction_filter_key=filter_key,
                scenario_id=scenario_id,
                coarse_interaction=category,
                issue_types=issue_types,
                prefer_observed_event=prefer_observed_over_expected,
                expected_event_name=expected_event,
            )
            if contract is None:
                continue
            dedupe_key = (
                str(contract.interaction_filter_key or "").lower(),
                str(contract.datalayer_event_name or "").lower(),
                "|".join(sorted(contract.required_field_paths or [])),
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            contracts.append(contract)

    return contracts


def generate_from_observed_heal_rows(
    heal_rows: List[Dict[str, Any]],
    *,
    prefer_observed_over_expected: bool = True,
    dedupe: bool = True,
) -> Dict[str, Any]:
    """Build Define Goals tree from observed data layer pushes on heal rows."""
    contracts = infer_contracts_from_heal_rows(
        heal_rows,
        prefer_observed_over_expected=prefer_observed_over_expected,
    )
    if not contracts:
        return {
            "metrics": [],
            "goals": [],
            "source": SOURCE_OBSERVED_DATALAYER,
            "metric_count": 0,
        }

    contract_dicts = [contract.to_api_dict() for contract in contracts]
    result = generate_from_contract_dicts(contract_dicts, dedupe=dedupe)

    for metric in result.get("metrics") or []:
        if isinstance(metric, dict):
            metadata = dict(metric.get("metadata") or {})
            metadata["source"] = SOURCE_OBSERVED_DATALAYER
            metric["metadata"] = metadata

    goals = generate_goal_tree_from_contracts(contracts, dedupe=dedupe)
    return {
        "metrics": result.get("metrics") or [],
        "goals": goals,
        "source": SOURCE_OBSERVED_DATALAYER,
        "metric_count": len(result.get("metrics") or []),
    }


def heal_rows_have_observed_pushes(heal_rows: List[Dict[str, Any]]) -> bool:
    """Return True when any heal row carries non-empty observed datalayer_pushes."""
    for row in heal_rows:
        if _read_observed_pushes(row):
            return True
    return False
