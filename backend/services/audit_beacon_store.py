"""Structured Adobe /b/ss/ beacon storage helpers for the main audit pipeline."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from services.adobe_analytics_beacon import build_structured_beacon_record
from services.audit_step_tracker import trim_payload_sample


def record_parsed_ss_beacon(
    store: List[Dict[str, Any]],
    url: str,
    post_data: str = "",
    *,
    captured_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Append a structured beacon record and return it."""
    record = build_structured_beacon_record(url, post_data or None, captured_at=captured_at)
    store.append(record)
    return record


def merge_parsed_beacons_for_urls(
    parsed_beacons: List[Dict[str, Any]],
    urls: List[str],
    *,
    post_data_by_url: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """Ensure every URL has a parsed record; reuse existing matches when present."""
    post_data_by_url = post_data_by_url or {}
    by_url: Dict[str, Dict[str, Any]] = {}
    ordered: List[Dict[str, Any]] = []

    for record in parsed_beacons or []:
        if not isinstance(record, dict):
            continue
        raw_url = str(record.get("raw_url") or "")
        if raw_url and raw_url not in by_url:
            by_url[raw_url] = record
            ordered.append(record)

    for url in urls or []:
        url_text = str(url or "").strip()
        if not url_text or url_text in by_url:
            continue
        record = build_structured_beacon_record(
            url_text,
            post_data_by_url.get(url_text) or None,
        )
        by_url[url_text] = record
        ordered.append(record)

    return ordered


def sample_parsed_beacons(
    parsed_beacons: Optional[List[Dict[str, Any]]],
    *,
    max_items: int = 3,
) -> List[Dict[str, Any]]:
    """Trim structured beacon records for audit step logging."""
    samples: List[Dict[str, Any]] = []
    for record in parsed_beacons or []:
        if not isinstance(record, dict):
            continue
        samples.append(trim_payload_sample(record))
        if len(samples) >= max_items:
            break
    return samples


def build_beacon_step_payload(
    *,
    beacon_urls: Optional[List[str]] = None,
    parsed_beacons: Optional[List[Dict[str, Any]]] = None,
    max_samples: int = 3,
) -> Dict[str, Any]:
    """Build payload_samples for the beacon_capture audit step."""
    structured = sample_parsed_beacons(parsed_beacons, max_items=max_samples)
    payload: Dict[str, Any] = {
        "beacon_count": len(beacon_urls or parsed_beacons or []),
        "parsed_beacon_count": len(parsed_beacons or []),
    }
    if structured:
        payload["parsed_beacons"] = structured
        payload["beacon_samples"] = structured
    else:
        from services.audit_step_tracker import sample_beacon_urls

        payload["beacon_samples"] = sample_beacon_urls(beacon_urls, max_items=max_samples)
    return payload
