"""Adapt aggregated Deep Scan runtime evidence into ExactValidation inputs."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, Mapping, MutableMapping, Optional, Sequence, Type

from core.validate.contract_checker import ExactValidationService, log_capture
from core.validate.sync_run import (
    _begin_redis_validation_lock,
    _begin_validation_run,
    _end_validation_run,
    _release_redis_validation_lock,
)


def _page_bucket() -> Dict[str, Any]:
    return {
        "console_data": [],
        "event_name_tracking": {"event": []},
        "formtype": [{"Form": "No"}],
        "internal_campaign_clicks": [],
        "no_interaction_clicks": [],
    }


def adapt_runtime_evidence_to_validation_input(
    audit_data: Mapping[str, Any],
) -> Dict[str, Dict[str, Any]]:
    pages: MutableMapping[str, Dict[str, Any]] = {}
    for row in audit_data.get("scenario_results") or []:
        if not isinstance(row, Mapping):
            continue
        url = str(row.get("page_url") or row.get("url") or "").strip()
        if not url:
            continue
        bucket = pages.setdefault(url, _page_bucket())
        filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
        title = str(row.get("title") or filter_key or "event").strip()
        if filter_key == "page_load":
            bucket["console_data"].append({"event": "Page Load", "pageInfo": {"title": title}})
        elif "form" in filter_key:
            bucket["formtype"] = [{"Form": "Yes"}]
            event_name = "formStart" if "start" in filter_key else "formLoad"
            bucket["console_data"].append({"event": event_name, "form": {"name": title}})
        elif row.get("status") == "PASS":
            bucket["event_name_tracking"]["event"].append(title)

    scenario_ids = {
        str(row.get("discovery_id") or "")
        for row in (audit_data.get("scenario_results") or [])
        if isinstance(row, Mapping)
    }
    for item in audit_data.get("discovered_interactions") or []:
        if not isinstance(item, Mapping):
            continue
        if str(item.get("discovery_id") or "") in scenario_ids:
            continue
        url = str(item.get("page_url") or "").strip()
        if not url:
            continue
        element = item.get("element") if isinstance(item.get("element"), Mapping) else {}
        href = str(element.get("href") or "").strip()
        text = str(element.get("text") or item.get("title") or "").strip()
        if href:
            pages.setdefault(url, _page_bucket())["no_interaction_clicks"].append(
                {"href": href, "txt": text}
            )
    return dict(pages)


def cdp_evidence_to_engine_shape(audit_data: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Map CDP slice / runtime audit scenarios into engine-shaped page buckets.

    Thin adapter used by aggregator docs and ExactValidation wiring. Prefer this
    name at the CDP→engine boundary; implementation delegates to
    ``adapt_runtime_evidence_to_validation_input`` so EV inputs stay consistent.
    """
    return adapt_runtime_evidence_to_validation_input(audit_data)


async def run_exact_validation_from_runtime(
    *,
    project_id: int,
    audit_data: Mapping[str, Any],
    service_cls: Type[ExactValidationService] = ExactValidationService,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    if not _begin_redis_validation_lock():
        return {"status": "failed", "exact_validation_run": False, "reason": "validation_lock_denied"}
    if not _begin_validation_run():
        _release_redis_validation_lock()
        return {"status": "failed", "exact_validation_run": False, "reason": "validation_singleflight_denied"}

    temp_dir = output_dir or tempfile.mkdtemp(prefix="xdr-validation-")
    try:
        payload = cdp_evidence_to_engine_shape(audit_data)
        service = service_cls(log_capture=log_capture, output_dir=temp_dir)
        result = await service.validate_data(
            max(1, len(payload)),
            max(1, len(payload)),
            json.dumps(payload, ensure_ascii=False),
            project_id,
        )
        failed_pages = int((result or {}).get("failed_pages") or 0)
        status = "passed" if failed_pages == 0 else "failed"
        return {
            "status": status,
            "exact_validation_run": True,
            "result": dict(result or {}),
            "output_dir": str(Path(temp_dir)),
        }
    finally:
        _end_validation_run()
        _release_redis_validation_lock()
