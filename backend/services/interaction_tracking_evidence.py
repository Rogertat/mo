"""Attach observed beacon / data-layer evidence to audit scenario rows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from services.tracking_contract_comparator import build_observed_tracking


def _normalize_beacon_rows(
    beacons: Optional[List[Union[Dict[str, Any], str]]],
) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    for item in beacons or []:
        if isinstance(item, str):
            url = item.strip()
            if url:
                rows.append({"url": url, "post_data": ""})
            continue
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("raw_url") or "").strip()
        if not url:
            continue
        rows.append(
            {
                "url": url,
                "post_data": str(item.get("post_data") or ""),
            }
        )
    return rows


def attach_observed_tracking_evidence(
    scenario: Dict[str, Any],
    *,
    beacons: Optional[List[Union[Dict[str, Any], str]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Merge observed_contract onto a scenario from captured beacons and DL pushes."""
    result = dict(scenario)
    observed = build_observed_tracking(
        beacons=_normalize_beacon_rows(beacons),
        datalayer_pushes=[dict(p) for p in (datalayer_pushes or []) if isinstance(p, dict)],
    )
    contract = observed.to_api_dict()
    result["observed_contract"] = contract

    meta = dict(result.get("element_metadata") or {})
    meta["observed_contract"] = contract
    result["element_metadata"] = meta
    return result
