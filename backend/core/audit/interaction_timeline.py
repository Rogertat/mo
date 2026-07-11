"""Build a per-page interaction timeline from audit evidence."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.platform.launch.analytics_beacon import BEACON_KIND_INTERACTION, BEACON_KIND_PAGE_VIEW


def _trim_beacon(beacon: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: beacon.get(key)
        for key in (
            "pageName",
            "events",
            "pe",
            "pev2",
            "interaction",
            "kind",
            "reportSuite",
            "g",
        )
        if beacon.get(key) not in (None, "")
    }


def _scenario_timeline_type(scenario: Dict[str, Any]) -> str:
    scenario_id = str(scenario.get("scenario_id") or "").lower()
    category = str(scenario.get("category") or "").lower()
    if "form" in scenario_id or "form" in category:
        return "form_interaction"
    if "scroll" in scenario_id or "scroll" in category:
        return "scroll"
    if "search" in scenario_id or "search" in category:
        return "search"
    if "404" in scenario_id or "page404" in scenario_id:
        return "page404"
    if "cta" in scenario_id or "button" in category or "click" in category:
        return "cta_click"
    if "hover" in scenario_id or "hover" in category:
        return "hover"
    if "page_load" in scenario_id or "page load" in category:
        return "page_load"
    return "interaction"


def build_page_interaction_timeline(
    *,
    page_url: str,
    parsed_beacons: Optional[List[Dict[str, Any]]] = None,
    scenario_results: Optional[List[Dict[str, Any]]] = None,
    data_layer_pushes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Assemble ordered timeline steps for diagnosis and heal evidence."""
    timeline: List[Dict[str, Any]] = []
    step = 1

    page_load_logged = False
    for beacon in parsed_beacons or []:
        if not isinstance(beacon, dict):
            continue
        kind = str(beacon.get("kind") or "")
        if kind == BEACON_KIND_PAGE_VIEW and page_load_logged:
            continue
        if kind == BEACON_KIND_PAGE_VIEW:
            page_load_logged = True
            timeline.append(
                {
                    "step": step,
                    "type": "page_load",
                    "beacon": _trim_beacon(beacon),
                    "gap": None,
                }
            )
            step += 1
            continue
        if kind == BEACON_KIND_INTERACTION:
            timeline.append(
                {
                    "step": step,
                    "type": "beacon_interaction",
                    "beacon": _trim_beacon(beacon),
                    "gap": None,
                }
            )
            step += 1

    for push in data_layer_pushes or []:
        if not isinstance(push, dict):
            continue
        event_name = str(push.get("event") or push.get("eventName") or "").strip()
        if not event_name:
            continue
        timeline.append(
            {
                "step": step,
                "type": "data_layer_push",
                "dataLayer": dict(push),
                "beacon": None,
                "gap": None,
            }
        )
        step += 1

    for scenario in scenario_results or []:
        if not isinstance(scenario, dict):
            continue
        status = str(scenario.get("status") or "").upper()
        observed = scenario.get("observed_contract")
        if not isinstance(observed, dict):
            meta = scenario.get("element_metadata")
            if isinstance(meta, dict):
                observed = meta.get("observed_contract")
        observed_beacons = []
        observed_pushes = []
        if isinstance(observed, dict):
            observed_beacons = [
                item for item in (observed.get("beacons") or []) if isinstance(item, dict)
            ]
            observed_pushes = [
                item for item in (observed.get("datalayer_pushes") or []) if isinstance(item, dict)
            ]

        gap = None
        if status in {"FAIL", "WARN"}:
            gap = str(scenario.get("gap_code") or "missing_tracking")

        timeline.append(
            {
                "step": step,
                "type": _scenario_timeline_type(scenario),
                "scenario_id": scenario.get("scenario_id"),
                "status": status,
                "selector": (
                    (scenario.get("element_metadata") or {}).get("selector")
                    if isinstance(scenario.get("element_metadata"), dict)
                    else None
                ),
                "dataLayer": observed_pushes[0] if observed_pushes else None,
                "beacon": observed_beacons[0] if observed_beacons else None,
                "gap": gap,
            }
        )
        step += 1

    return {
        "page": page_url,
        "timeline": timeline,
        "step_count": len(timeline),
    }
