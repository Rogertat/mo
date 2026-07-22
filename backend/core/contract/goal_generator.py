"""Generate Define Goals metrics from prescriptive tracking contracts."""

from __future__ import annotations

import zlib
from typing import Any, Dict, List, Optional, Set, Tuple

from core.platform.launch.trigger_types import PATH_ROOT_DEFAULT_TRIGGER_LABEL, canonicalize_trigger_type
from core.contract.generator import TrackingContract

SOURCE_BLUEPRINT_GENERATED = "blueprint_generated"

GOAL_NAME = "Audit Prescription"

FILTER_KEY_LABELS: Dict[str, str] = {
    "click_phone": "Click to Phone",
    "click_whatsapp": "Click to WhatsApp",
    "click_to_top": "Click to Top",
    "cta": "CTA Click",
    "text_link": "Text Link Click",
    "logo_home": "Logo / Home Click",
    "hero_banner": "Hero Banner Click",
    "popup": "Pop-up Open",
    "dropdown": "Dropdown Menu",
    "location": "Location Click",
    "form": "Form Interaction",
    "search": "Site Search",
    "scroll": "Scroll Depth",
    "horizontal_scroll": "Horizontal Scroll",
    "infinite_scroll": "Infinite Scroll",
    "parallax_scroll": "Parallax Scroll",
    "scroll_reveal_animation": "Scroll Reveal Animation",
    "sticky_scroll": "Sticky Scroll",
    "hover": "Hover Interaction",
    "page_load": "Page Load",
}

DEFAULT_CATEGORY = "Button / CTA"


def _synthetic_id(seed: str, *, offset: int = 0) -> int:
    digest = abs(zlib.crc32(f"{seed}|{offset}".encode("utf-8"))) % 900_000
    return -(digest + 100_000)


def _contract_label(contract: TrackingContract) -> str:
    key = str(contract.interaction_filter_key or "").strip()
    return FILTER_KEY_LABELS.get(key, key.replace("_", " ").title() or "Interaction")


def _category_name(contract: TrackingContract) -> str:
    for issue_type in contract.issue_types or []:
        text = str(issue_type or "").strip()
        if text:
            return text
    coarse = str(contract.coarse_interaction or "").strip()
    if coarse:
        return coarse
    return DEFAULT_CATEGORY


def _trigger_label(contract: TrackingContract) -> str:
    root = str(contract.datalayer_root or "").strip().lower()
    if root:
        label = PATH_ROOT_DEFAULT_TRIGGER_LABEL.get(root)
        if label:
            return label
    canonical = canonicalize_trigger_type(contract.event_trigger_type)
    if canonical == "pageload":
        return "Page Load"
    if canonical == "scroll":
        return "Scroll"
    if canonical in {"focus", "submit", "blur", "change"}:
        return canonical.capitalize()
    if canonical == "click":
        return "Click"
    return "Click"


def _event_paths(contract: TrackingContract) -> List[str]:
    paths: List[str] = []
    seen: Set[str] = set()
    for path in contract.required_field_paths or []:
        text = str(path or "").strip()
        if text and text not in seen:
            seen.add(text)
            paths.append(text)
    for mapping in contract.dimension_mappings or []:
        if not isinstance(mapping, dict):
            continue
        text = str(mapping.get("data_layer_path") or "").strip()
        if text and text not in seen:
            seen.add(text)
            paths.append(text)
    root = str(contract.datalayer_root or "").strip()
    if root and root not in seen:
        paths.insert(0, root)
    return paths


def _dedupe_key(contract: TrackingContract) -> Tuple[str, str, str, str, str]:
    paths = tuple(sorted(_event_paths(contract)))
    return (
        str(contract.interaction_filter_key or "").strip().lower(),
        str(contract.datalayer_event_name or "").strip().lower(),
        "|".join(paths),
        str(contract.discovery_id or "").strip().lower(),
        str(contract.scenario_id or "").strip().lower(),
    )


def dedupe_contracts(contracts: List[TrackingContract]) -> List[TrackingContract]:
    """Keep one contract per subtype/event/paths, or per-element identity when present."""
    seen: Set[Tuple[str, str, str, str, str]] = set()
    deduped: List[TrackingContract] = []
    for contract in contracts:
        key = _dedupe_key(contract)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(contract)
    return deduped


def contract_from_dict(payload: Dict[str, Any]) -> Optional[TrackingContract]:
    if not isinstance(payload, dict):
        return None
    key = str(payload.get("interaction_filter_key") or "").strip()
    if not key:
        return None
    from core.contract.provenance import normalize_provenance

    return TrackingContract(
        discovery_id=payload.get("discovery_id"),
        interaction_filter_key=key,
        platform=str(payload.get("platform") or "adobe_launch"),
        expected_datalayer_push=dict(payload.get("expected_datalayer_push") or {}),
        datalayer_event_name=str(payload.get("datalayer_event_name") or ""),
        datalayer_root=str(payload.get("datalayer_root") or ""),
        event_trigger_type=str(payload.get("event_trigger_type") or ""),
        beacon_type=payload.get("beacon_type"),
        dimension_mappings=list(payload.get("dimension_mappings") or []),
        required_field_paths=list(payload.get("required_field_paths") or []),
        scenario_id=payload.get("scenario_id"),
        coarse_interaction=payload.get("coarse_interaction"),
        issue_types=list(payload.get("issue_types") or []),
        provenance=normalize_provenance(payload.get("provenance")),
    )


def generate_metric_from_contract(contract: TrackingContract) -> Dict[str, Any]:
    """Build one Define Goals metric dict from a tracking contract."""
    label = _contract_label(contract)
    identity = (
        str(contract.discovery_id or "").strip()
        or str(contract.scenario_id or "").strip()
    )
    metric_id = _synthetic_id(
        f"{contract.interaction_filter_key}|{contract.datalayer_event_name}|{identity}"
    )
    event_paths = _event_paths(contract)
    trigger_label = _trigger_label(contract)

    dimensions: List[Dict[str, Any]] = []
    evar_index = 0
    for mapping in contract.dimension_mappings or []:
        if not isinstance(mapping, dict):
            continue
        name = str(mapping.get("name") or "").strip()
        path = str(mapping.get("data_layer_path") or "").strip()
        if not name or not path:
            continue
        evar_index += 1
        dim_seed = f"{contract.interaction_filter_key}|dim|{name}"
        evar_seed = f"{contract.interaction_filter_key}|evar|{name}|{path}"
        dimensions.append(
            {
                "dimension_id": _synthetic_id(dim_seed, offset=evar_index),
                "dimension_name": name,
                "evars": [
                    {
                        "evar_id": _synthetic_id(evar_seed, offset=evar_index),
                        "evar_name": f"eVar{evar_index}",
                        "data_layer_path": [path],
                    }
                ],
            }
        )

    return {
        "metric_id": metric_id,
        "metric_name": label,
        "events": [
            {
                "event_id": _synthetic_id(f"event|{metric_id}", offset=1),
                "event_name": label,
                "event_scope": "Global",
                "event_trigger_type": trigger_label,
                "datalayer_path": event_paths,
                "datalayer_event_name": contract.datalayer_event_name,
            }
        ],
        "metadata": {
            "source": SOURCE_BLUEPRINT_GENERATED,
            "discovery_id": contract.discovery_id,
            "interaction_filter_key": contract.interaction_filter_key,
            "scenario_id": contract.scenario_id,
            "platform": contract.platform,
            "contract_provenance": dict(contract.provenance),
            "push_target": (
                "dataLayer"
                if str(contract.platform or "").strip().lower() == "gtm"
                else (
                    "alloy"
                    if str(contract.platform or "").strip().lower() == "aep_websdk"
                    else "adobeDataLayer"
                )
            ),
        },
        "dimensions": dimensions,
    }


def generate_metrics_from_contracts(
    contracts: List[TrackingContract],
    *,
    dedupe: bool = True,
) -> List[Dict[str, Any]]:
    items = dedupe_contracts(contracts) if dedupe else list(contracts)
    return [generate_metric_from_contract(contract) for contract in items]


def generate_goal_tree_from_contracts(
    contracts: List[TrackingContract],
    *,
    dedupe: bool = True,
) -> List[Dict[str, Any]]:
    """Build a complete-details goals[] tree from tracking contracts."""
    metrics = generate_metrics_from_contracts(contracts, dedupe=dedupe)
    if not metrics:
        return []

    grouped: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    contract_list = dedupe_contracts(contracts) if dedupe else list(contracts)
    for contract, metric in zip(contract_list, metrics):
        category = _category_name(contract)
        kpi_name = _contract_label(contract)
        grouped.setdefault(category, {}).setdefault(kpi_name, []).append(metric)

    kpi_categories: List[Dict[str, Any]] = []
    category_index = 0
    for category_name, kpis in grouped.items():
        category_index += 1
        kpi_rows: List[Dict[str, Any]] = []
        kpi_index = 0
        for kpi_name, kpi_metrics in kpis.items():
            kpi_index += 1
            dimensions: List[Dict[str, Any]] = []
            for metric in kpi_metrics:
                for dimension in metric.get("dimensions") or []:
                    if isinstance(dimension, dict):
                        dimensions.append(dimension)
            metric_payloads = []
            for metric in kpi_metrics:
                payload = dict(metric)
                payload.pop("dimensions", None)
                metric_payloads.append(payload)
            kpi_rows.append(
                {
                    "kpi_id": _synthetic_id(f"kpi|{category_name}|{kpi_name}", offset=kpi_index),
                    "kpi_name": kpi_name,
                    "metrics": metric_payloads,
                    "dimensions": dimensions,
                }
            )
        kpi_categories.append(
            {
                "kpi_category_id": _synthetic_id(f"category|{category_name}", offset=category_index),
                "kpi_category_name": category_name,
                "kpis": kpi_rows,
            }
        )

    return [
        {
            "goal_id": _synthetic_id(GOAL_NAME),
            "goal_name": GOAL_NAME,
            "kpi_categories": kpi_categories,
        }
    ]


def generate_from_contract_dicts(
    contract_dicts: List[Dict[str, Any]],
    *,
    dedupe: bool = True,
) -> Dict[str, Any]:
    contracts = [
        parsed
        for item in contract_dicts
        if (parsed := contract_from_dict(item)) is not None
    ]
    metrics = generate_metrics_from_contracts(contracts, dedupe=dedupe)
    goals = generate_goal_tree_from_contracts(contracts, dedupe=dedupe)
    return {
        "metrics": metrics,
        "goals": goals,
        "source": SOURCE_BLUEPRINT_GENERATED,
        "metric_count": len(metrics),
    }
