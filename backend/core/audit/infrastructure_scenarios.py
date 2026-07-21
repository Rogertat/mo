"""Infrastructure / page-load scenario classification for interaction scope gating."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

INFRASTRUCTURE_SCENARIO_IDS = frozenset(
    {
        "adobe_page_view",
        "adobe_launch",
        "aep_alloy_launch",
        "adobe_analytics_beacons",
        "adobe_analytics_js",
        "adobe_dtm",
        "rsid_detection",
        "pagename_detection",
        "multiple_report_suite",
        "multiple_server_calls",
        "aep_config_id",
        "aep_interact_ee",
        "aep_page_view",
        "gtm_tag_presence",
        "gtm_library_validation",
        "gtm_error_detection",
        "page404_error_tagging",
        "404_tracking",
        "ga4_page_view_coverage",
        "ga4_duplicate_events",
        "ga4_business_events_presence",
        "ga4_events_without_parameters",
        "ga4_multiple_properties",
    }
)

INFRASTRUCTURE_SCENARIO_PREFIXES = (
    "ga4_",
    "gtm_tag_",
    "gtm_library_",
    "gtm_error_",
)

# Core AEP Web SDK platform checks — always emitted for aep_websdk audits even when
# page_load / infrastructure is not in interaction_scope.
AEP_BASELINE_SCENARIO_IDS = frozenset(
    {
        "aep_alloy_launch",
        "aep_interact_ee",
        "aep_config_id",
        "aep_page_view",
        "aep_ee_interact_active",
        "aep_ee_events_present",
    }
)


def is_aep_baseline_scenario_id(scenario_id: str) -> bool:
    sid = str(scenario_id or "").strip().lower()
    return sid in AEP_BASELINE_SCENARIO_IDS


def is_infrastructure_scenario_id(scenario_id: str) -> bool:
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return False
    if sid in INFRASTRUCTURE_SCENARIO_IDS:
        return True
    return any(sid.startswith(prefix) for prefix in INFRASTRUCTURE_SCENARIO_PREFIXES)


def filter_out_infrastructure_scenarios(
    scenarios: Sequence[Dict[str, Any]],
    *,
    preserve_ids: frozenset[str] | None = None,
) -> List[Dict[str, Any]]:
    keep = preserve_ids or frozenset()
    filtered: List[Dict[str, Any]] = []
    for scenario in scenarios:
        sid = str(scenario.get("scenario_id") or "")
        if is_infrastructure_scenario_id(sid) and sid.lower() not in keep:
            continue
        filtered.append(scenario)
    return filtered
