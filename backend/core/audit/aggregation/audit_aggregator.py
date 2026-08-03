"""Deep/Page runtime audit aggregation helpers (Phase 6 / E6-S1 foundation).

CDP slice scenarios can be mapped toward engine-shaped page buckets via
``cdp_evidence_to_engine_shape`` (see ``exact_validation_adapter``) before ExactValidation.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from core.audit.coverage.completeness import build_runtime_coverage_summary

TERMINAL_SCENARIO_STATUSES = {"PASS", "FAIL", "WARN", "INFO"}


def _norm_key(value: Any) -> str:
    return str(value or "").strip().lower()


def _terminal_interaction_rows(
    scenario_results: Sequence[Mapping[str, Any]],
) -> List[Mapping[str, Any]]:
    rows: List[Mapping[str, Any]] = []
    for row in scenario_results or []:
        if not isinstance(row, Mapping):
            continue
        filter_key = _norm_key(row.get("interaction_filter_key"))
        if not filter_key or filter_key == "page_load":
            continue
        status = str(row.get("status") or "").strip().upper()
        if status in TERMINAL_SCENARIO_STATUSES:
            rows.append(row)
    return rows


def _dedupe_scenarios(
    scenario_results: Sequence[Mapping[str, Any]],
) -> List[Mapping[str, Any]]:
    seen = set()
    rows: List[Mapping[str, Any]] = []
    for row in scenario_results or []:
        if not isinstance(row, Mapping):
            continue
        key = (
            _norm_key(row.get("scenario_id")),
            _norm_key(row.get("page_url") or row.get("url")),
            _norm_key(row.get("interaction_filter_key")),
            _norm_key(row.get("status")),
            _norm_key(row.get("title")),
        )
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    return rows


def mandatory_work_is_non_terminal(
    *,
    discovered_interactions: Optional[Sequence[Mapping[str, Any]]] = None,
    scenario_results: Optional[Sequence[Mapping[str, Any]]] = None,
    journey_results: Optional[Sequence[Mapping[str, Any]]] = None,
) -> bool:
    """True when discovered interactions/journeys lack a terminal disposition."""
    discovered = list(discovered_interactions or [])
    scenarios = _dedupe_scenarios(scenario_results or [])
    journeys = list(journey_results or [])
    terminal_count = len(_terminal_interaction_rows(scenarios))
    if discovered and terminal_count < len(discovered):
        return True
    journeys_terminal = sum(
        1
        for row in journeys
        if _norm_key(row.get("status")) in {"completed", "failed", "blocked", "skipped"}
    )
    if journeys and journeys_terminal < len(journeys):
        return True
    return False


def build_audit_coverage_summary(
    *,
    scan_type: str,
    requested_urls: Optional[Sequence[str]] = None,
    successful_urls: Optional[Sequence[str]] = None,
    failed_urls: Optional[Sequence[str]] = None,
    discovered_interactions: Optional[Sequence[Mapping[str, Any]]] = None,
    scenario_results: Optional[Sequence[Mapping[str, Any]]] = None,
    journey_results: Optional[Sequence[Mapping[str, Any]]] = None,
    validation_status: str = "not_run",
    exact_validation_run: bool = False,
) -> Dict[str, Any]:
    """Build one deterministic coverage summary from runtime audit artifacts."""
    requested = list(requested_urls or [])
    successful = list(successful_urls or [])
    failed = list(failed_urls or [])
    discovered = list(discovered_interactions or [])
    scenarios = _dedupe_scenarios(scenario_results or [])
    journeys = list(journey_results or [])

    declared = len(requested) if requested else max(1, len(successful) + len(failed) or 1)
    checked = len(successful) if successful else max(0, declared - len(failed))
    failed_count = len(failed)
    skipped = max(0, declared - checked - failed_count)

    interaction_rows = _terminal_interaction_rows(scenarios)
    discovered_count = len(discovered)
    terminal_count = len(interaction_rows)
    attempted_count = sum(
        1
        for row in interaction_rows
        if str(row.get("status") or "").strip().upper() in {"PASS", "FAIL", "WARN"}
    )
    skipped_count = sum(
        1
        for row in interaction_rows
        if str(row.get("status") or "").strip().upper() == "INFO"
    )
    passed_count = sum(
        1
        for row in interaction_rows
        if str(row.get("status") or "").strip().upper() == "PASS"
    )
    failed_interaction_count = sum(
        1
        for row in interaction_rows
        if str(row.get("status") or "").strip().upper() == "FAIL"
    )
    warn_count = sum(
        1
        for row in interaction_rows
        if str(row.get("status") or "").strip().upper() == "WARN"
    )

    summary = build_runtime_coverage_summary(
        scan_type=scan_type,
        total_urls=declared,
        completed_urls=checked,
        failed_urls=failed_count,
        skipped_urls=skipped,
        extra={
            "interactions_discovered": discovered_count,
            "interactions_eligible": discovered_count,
            "interactions_attempted": attempted_count,
            "interactions_observed": passed_count + warn_count,
            "interactions_terminal": terminal_count,
            "interactions_skipped": skipped_count,
            "interaction_failures": failed_interaction_count,
            "journeys_total": len(journeys),
            "journeys_terminal": sum(
                1
                for row in journeys
                if _norm_key(row.get("status")) in {"completed", "failed", "blocked", "skipped"}
            ),
            "validation_status": validation_status,
            "exact_validation_run": bool(exact_validation_run),
        },
    )
    non_terminal = mandatory_work_is_non_terminal(
        discovered_interactions=discovered,
        scenario_results=scenarios,
        journey_results=journeys,
    )
    if non_terminal:
        # Reject complete aggregation while mandatory work is non-terminal (Phase 6).
        summary["completeness_status"] = "partial"
        summary["mandatory_work_non_terminal"] = True
        summary["aggregation_accepted"] = False
        summary["aggregation_reject_reason"] = "mandatory_work_non_terminal"
    else:
        summary["mandatory_work_non_terminal"] = False
        summary["aggregation_accepted"] = True
        summary["aggregation_reject_reason"] = ""
    return summary


def aggregate_runtime_audit_result(
    audit_data: Mapping[str, Any],
    *,
    scan_type: str,
    validation_status: str = "not_run",
    exact_validation_run: bool = False,
    validation_summary: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Return an updated audit payload with coverage + validation summary fields.

    When mandatory work is non-terminal, aggregation is marked rejected
    (``aggregation_accepted=False``) and ``completeness_status`` cannot be
    ``complete``. ExactValidation should be skipped by finish callers in that case.
    """
    result = dict(audit_data or {})
    technical = dict(result.get("technical_details") or {})
    evidence = dict(result.get("evidence_summary") or {})
    coverage = build_audit_coverage_summary(
        scan_type=scan_type,
        requested_urls=technical.get("requested_urls") or result.get("requested_urls"),
        successful_urls=technical.get("successful_urls") or result.get("successful_urls"),
        failed_urls=technical.get("failed_urls") or result.get("failed_urls"),
        discovered_interactions=result.get("discovered_interactions") or (),
        scenario_results=result.get("scenario_results") or (),
        journey_results=result.get("journey_results") or (),
        validation_status=validation_status,
        exact_validation_run=exact_validation_run,
    )
    technical["coverage_summary"] = coverage
    technical["validation_summary"] = {
        "status": validation_status,
        "exact_validation_run": bool(exact_validation_run),
        **dict(validation_summary or {}),
    }
    if coverage.get("aggregation_accepted") is False:
        technical["aggregation_rejected"] = True
        technical["aggregation_reject_reason"] = coverage.get("aggregation_reject_reason")
    else:
        technical["aggregation_rejected"] = False
    evidence["coverage_summary"] = coverage
    evidence["completeness_status"] = str(coverage.get("completeness_status") or "partial")
    evidence["validation_status"] = validation_status
    from core.audit.coverage.stamp import apply_classic_page_count_fields

    apply_classic_page_count_fields(
        evidence,
        declared=int(coverage.get("urls_declared") or 0),
        checked=int(coverage.get("urls_checked") or coverage.get("urls_completed") or 0),
        failed=int(coverage.get("urls_failed") or 0),
    )
    result["technical_details"] = technical
    result["evidence_summary"] = evidence
    return result
