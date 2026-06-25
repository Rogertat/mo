"""Compare expected tracking contracts against observed beacons and data layer pushes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

from services.adobe_analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
    classify_ss_beacon,
)
from services.adobe_heal_runtime_proof import push_matches_event_key, resolve_data_layer_path
from services.tracking_contract_generator import TrackingContract

GAP_MISSING_TRACKING = "missing_tracking"
GAP_MISSING_DATALAYER = "missing_datalayer"
GAP_WRONG_EVENT = "wrong_event"
GAP_WRONG_BEACON_TYPE = "wrong_beacon_type"
GAP_MISSING_FIELD = "missing_field"
GAP_DUPLICATE_TRACKING = "duplicate_tracking"
GAP_UNCLASSIFIED_ELEMENT = "unclassified_element"
GAP_NO_BLUEPRINT = "no_blueprint"


@dataclass
class ObservedTracking:
    beacons: List[Dict[str, Any]] = field(default_factory=list)
    datalayer_pushes: List[Dict[str, Any]] = field(default_factory=list)
    tracking_count: int = 0

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "beacons": list(self.beacons),
            "datalayer_pushes": list(self.datalayer_pushes),
            "tracking_count": self.tracking_count,
            "events": _observed_event_names(self.datalayer_pushes),
        }


@dataclass
class ComparisonResult:
    status: str
    gap_code: Optional[str]
    gap_details: List[str]
    observed_contract: Dict[str, Any]
    matched: bool

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "gap_code": self.gap_code,
            "gap_details": list(self.gap_details),
            "observed_contract": dict(self.observed_contract),
            "matched": self.matched,
        }


def _observed_event_names(pushes: List[Dict[str, Any]]) -> List[str]:
    observed: List[str] = []
    for push in pushes:
        if not isinstance(push, dict):
            continue
        for key in ("event", "eventKey", "eventName"):
            value = str(push.get(key) or "").strip()
            if value and value not in observed:
                observed.append(value)
    return observed


def _path_segments(path: str) -> List[str]:
    return [segment for segment in str(path or "").split(".") if segment]


def _matching_dl_pushes(
    pushes: List[Dict[str, Any]],
    event_name: str,
) -> List[Dict[str, Any]]:
    expected = str(event_name or "").strip()
    if not expected:
        return list(pushes)
    return [push for push in pushes if push_matches_event_key(push, expected)]


def _classify_beacon(url: str, post_data: str = "") -> Dict[str, Any]:
    if "/b/ss/" not in str(url or ""):
        return {"kind": "UNKNOWN", "url": url}
    classification = classify_ss_beacon(url, post_data or None)
    return {
        "url": url,
        "kind": classification.get("kind"),
        "method": classification.get("method"),
        "pe": classification.get("pe"),
        "link_type": classification.get("link_type"),
        "events": classification.get("events"),
        "interaction": classification.get("interaction"),
    }


def parse_observed_from_beacons(
    beacons: List[Union[Dict[str, Any], str]],
) -> List[Dict[str, Any]]:
    parsed: List[Dict[str, Any]] = []
    for item in beacons or []:
        if isinstance(item, str):
            parsed.append(_classify_beacon(item))
            continue
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        post_data = str(item.get("post_data") or "")
        row = _classify_beacon(url, post_data)
        if item.get("classification"):
            row["classification"] = item["classification"]
        parsed.append(row)
    return parsed


def parse_observed_from_dl(pushes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [dict(push) for push in pushes if isinstance(push, dict)]


def build_observed_tracking(
    *,
    beacons: Optional[List[Union[Dict[str, Any], str]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
) -> ObservedTracking:
    parsed_beacons = parse_observed_from_beacons(beacons or [])
    parsed_pushes = parse_observed_from_dl(datalayer_pushes or [])
    return ObservedTracking(
        beacons=parsed_beacons,
        datalayer_pushes=parsed_pushes,
        tracking_count=len(parsed_beacons),
    )


def _expected_beacon_kind(beacon_type: Optional[str]) -> Optional[str]:
    normalized = str(beacon_type or "").strip().lower()
    if normalized == "link":
        return BEACON_KIND_INTERACTION
    if normalized == "page":
        return BEACON_KIND_PAGE_VIEW
    return None


def _beacon_kind_counts(beacons: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for beacon in beacons:
        kind = str(beacon.get("kind") or "UNKNOWN")
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def _missing_required_fields(
    pushes: List[Dict[str, Any]],
    required_paths: List[str],
) -> List[str]:
    missing: List[str] = []
    if not required_paths:
        return missing

    for path in required_paths:
        segments = _path_segments(path)
        if not segments:
            continue
        found = False
        for push in pushes:
            value = resolve_data_layer_path(push, segments)
            if value is not None and str(value).strip():
                found = True
                break
        if not found:
            missing.append(path)
    return missing


def _prescriptive_recommendation(
    gap_code: Optional[str],
    contract: TrackingContract,
) -> str:
    event_name = contract.datalayer_event_name
    if gap_code == GAP_MISSING_TRACKING:
        return (
            f"Add adobeDataLayer.push on interaction per expected contract "
            f"(event: {event_name})"
        )
    if gap_code == GAP_MISSING_DATALAYER:
        return (
            f"Data layer push for '{event_name}' did not fire after interaction; "
            "wire Launch rule to the expected push payload"
        )
    if gap_code == GAP_WRONG_EVENT:
        return f"Data layer event must be '{event_name}' per tracking blueprint"
    if gap_code == GAP_WRONG_BEACON_TYPE:
        expected = contract.beacon_type or "link"
        return f"Interaction must send an Adobe {expected} beacon (s.tl for clicks), not a page view"
    if gap_code == GAP_MISSING_FIELD:
        paths = ", ".join(contract.required_field_paths or [])
        return f"Expected data layer fields missing: {paths}"
    if gap_code == GAP_DUPLICATE_TRACKING:
        return "Multiple tracking hits fired for one interaction; dedupe rules or double-firing handler"
    if gap_code == GAP_NO_BLUEPRINT:
        return "No tracking blueprint configured for this interaction subtype"
    return "Implement analytics tracking for this interaction per expected contract"


def compare(
    expected: TrackingContract,
    observed: ObservedTracking,
) -> ComparisonResult:
    """Compare expected contract against observed beacons and data layer pushes."""
    gap_details: List[str] = []
    beacons = list(observed.beacons or [])
    pushes = list(observed.datalayer_pushes or [])
    event_name = str(expected.datalayer_event_name or "").strip()
    matching_pushes = _matching_dl_pushes(pushes, event_name)
    ss_beacons = [b for b in beacons if str(b.get("kind") not in ("UNKNOWN", ""))]
    has_beacon_activity = bool(beacons)
    has_dl_activity = bool(pushes)
    has_any_activity = has_beacon_activity or has_dl_activity

    observed_contract = observed.to_api_dict()

    if not has_any_activity:
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            gap_details=["No analytics beacons or data layer pushes captured after interaction"],
            observed_contract=observed_contract,
            matched=False,
        )

    expected_kind = _expected_beacon_kind(expected.beacon_type)
    if expected_kind and has_beacon_activity:
        interaction_beacons = [
            b for b in beacons if b.get("kind") == BEACON_KIND_INTERACTION
        ]
        page_beacons = [b for b in beacons if b.get("kind") == BEACON_KIND_PAGE_VIEW]

        if expected_kind == BEACON_KIND_INTERACTION and not interaction_beacons:
            if page_beacons:
                gap_details.append("Only page view beacon(s) observed; expected link tracking (s.tl)")
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_WRONG_BEACON_TYPE,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )

    if event_name:
        if not matching_pushes:
            if has_dl_activity:
                observed_events = _observed_event_names(pushes)
                gap_details.append(
                    f"Expected data layer event '{event_name}'"
                    + (f"; observed: {', '.join(observed_events[:5])}" if observed_events else "")
                )
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_WRONG_EVENT if has_dl_activity else GAP_MISSING_DATALAYER,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )
            if has_beacon_activity and not has_dl_activity:
                gap_details.append(f"No data layer push for '{event_name}' after interaction")
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_MISSING_DATALAYER,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )

    missing_fields = _missing_required_fields(matching_pushes, expected.required_field_paths or [])
    if missing_fields:
        gap_details.append(f"Missing required data layer fields: {', '.join(missing_fields)}")
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_FIELD,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    if expected_kind == BEACON_KIND_INTERACTION:
        interaction_beacons = [
            b for b in beacons if b.get("kind") == BEACON_KIND_INTERACTION
        ]
        if not interaction_beacons:
            gap_details.append("Expected Adobe link tracking beacon (s.tl) was not captured")
            return ComparisonResult(
                status="FAIL",
                gap_code=GAP_WRONG_BEACON_TYPE if beacons else GAP_MISSING_TRACKING,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=False,
            )

    duplicate_hits = 0
    if expected_kind == BEACON_KIND_INTERACTION:
        duplicate_hits += len([b for b in beacons if b.get("kind") == BEACON_KIND_INTERACTION])
    duplicate_hits = max(duplicate_hits, len(matching_pushes))
    if duplicate_hits > 1:
        gap_details.append("Multiple matching tracking hits observed for single interaction")
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_DUPLICATE_TRACKING,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=True,
        )

    return ComparisonResult(
        status="PASS",
        gap_code=None,
        gap_details=[],
        observed_contract=observed_contract,
        matched=True,
    )


def apply_comparison_to_scenario(
    scenario: Dict[str, Any],
    *,
    expected: TrackingContract,
    result: ComparisonResult,
    prescriptive_mode: bool = True,
) -> Dict[str, Any]:
    """Merge comparator output onto a probe scenario row."""
    scenario["status"] = result.status
    scenario["prescriptive_mode"] = prescriptive_mode
    scenario["expected_contract"] = expected.to_api_dict()
    scenario["observed_contract"] = result.observed_contract
    scenario["gap_code"] = result.gap_code
    scenario["interaction_filter_key"] = expected.interaction_filter_key
    if expected.discovery_id:
        scenario["discovery_id"] = expected.discovery_id
    if result.gap_details:
        scenario["gap_details"] = list(result.gap_details)
    scenario["recommendation"] = (
        "Interaction tracking matches expected contract"
        if result.status == "PASS"
        else _prescriptive_recommendation(result.gap_code, expected)
    )
    scenario["details"] = (
        f"Prescriptive audit: {result.status}"
        + (f" ({result.gap_code})" if result.gap_code else "")
    )
    return scenario
