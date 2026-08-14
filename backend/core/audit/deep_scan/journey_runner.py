"""Approved multi-step journey runner for durable Deep Scan."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from models.journey_schemas import JourneyDefinition


async def run_journey(
    journey: JourneyDefinition,
    *,
    current_url: str,
    execute_step: Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]],
    observe_evidence: Callable[[Optional[Dict[str, Any]]], Awaitable[bool]],
    check_page_state: Callable[[Optional[Dict[str, Any]]], Awaitable[bool]],
    cleanup: Optional[Callable[[Iterable[Dict[str, Any]]], Awaitable[None]]] = None,
) -> Dict[str, Any]:
    host = urlparse(current_url).netloc.lower()
    allowed = {str(item).strip().lower() for item in journey.allowed_domains if str(item).strip()}
    if allowed and host not in allowed:
        return {
            "journey_key": f"{journey.name}:{journey.version}",
            "status": "blocked",
            "reason": "domain_not_allowed",
            "steps": [],
        }

    results: List[Dict[str, Any]] = []
    status = "completed"
    reason = ""
    try:
        for step in journey.actions:
            payload = step.model_dump()
            step_result = await execute_step(payload)
            step_ok = bool(step_result.get("ok", True))
            page_state_ok = await check_page_state(step.expected_page_state)
            evidence_ok = await observe_evidence(step.expected_evidence)
            row = {
                "action": step.action,
                "target": step.target,
                "ok": step_ok,
                "page_state_ok": page_state_ok,
                "evidence_ok": evidence_ok,
                "details": dict(step_result or {}),
            }
            results.append(row)
            if not step_ok or not page_state_ok or not evidence_ok:
                status = "failed"
                reason = step_result.get("reason") or (
                    "page_state_mismatch" if not page_state_ok else "evidence_not_observed"
                )
                break

        if status == "completed" and journey.expected_page_state:
            if not await check_page_state(journey.expected_page_state):
                status = "failed"
                reason = "final_page_state_mismatch"
        if status == "completed" and journey.expected_analytics_evidence:
            if not await observe_evidence(journey.expected_analytics_evidence):
                status = "failed"
                reason = "final_evidence_not_observed"
    finally:
        if cleanup is not None and journey.cleanup:
            await cleanup(journey.cleanup)

    return {
        "journey_key": f"{journey.name}:{journey.version}",
        "name": journey.name,
        "version": journey.version,
        "status": status,
        "reason": reason,
        "steps": results,
        "identity_reference": journey.test_identity_reference,
    }
