"""Completeness gates for runtime scans and Tag Scan."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from core.audit.tag_scan.schemas import (
    AepParseResult,
    DiscoveryResult,
    FetchResult,
    GtmParseResult,
    LaunchParseResult,
    XdrMappingResult,
)
from core.audit.tag_scan.verification_contract import (
    TagScanCompletenessStatus,
    TagScanGateResult,
    TagScanLedgerSnapshot,
    check_tag_scan_ledger_invariants,
)

COMPLETE = "complete"
PARTIAL = "partial"
FAILED = "failed"
COMPLETENESS_AWAITING_BLUEPRINT: TagScanCompletenessStatus = "awaiting_blueprint"

_LAUNCH_PLATFORMS = frozenset({"adobe_launch", "adobe_dtm", "launch"})
_GTM_PLATFORMS = frozenset({"gtm"})
_AEP_PLATFORMS = frozenset({"aep", "aep_websdk", "aep_launch_hosted", "aep_standalone"})
_CLASSIFICATION_AMBIGUOUS = "ambiguous"
_CLASSIFICATION_UNSUPPORTED = "unsupported"
_CLASSIFICATION_OBSERVED = "observed"
_REASON_NO_XDR_EXPECTATIONS = "no_xdr_expectations"

_USER_MESSAGES = {
    "complete": "Scan complete",
    "partial": "Scan completed with gaps",
    "failed": "Scan could not be completed",
    "awaiting_blueprint": (
        "Container inventory recovered. Configure or save XDR blueprint to classify "
        "mapped vs missing items."
    ),
    "pending": "Scan in progress",
}


def evaluate_deep_scan_gate(summary: Mapping[str, Any]) -> Dict[str, Any]:
    eligible_urls = int(summary.get("urls_checked", 0)) + int(summary.get("urls_failed", 0))
    failed_urls = int(summary.get("urls_failed", 0))
    discovered = int(summary.get("interactions_discovered", 0))
    terminal = int(summary.get("interactions_terminal", 0))
    validation_status = str(summary.get("validation_status", "not_run"))
    exact_validation_run = bool(summary.get("exact_validation_run", False))
    mandatory_non_terminal = bool(summary.get("mandatory_work_non_terminal", False))
    frontier_empty = bool(summary.get("frontier_empty", True))
    inventory_truncated = bool(summary.get("inventory_truncated", False))
    deadline_exceeded = bool(summary.get("deadline_exceeded", False))

    if inventory_truncated or deadline_exceeded:
        reason_code = (
            "discovery_deadline_exceeded"
            if deadline_exceeded
            else "inventory_truncated"
        )
        return {
            "status": PARTIAL,
            "reason_code": reason_code,
            "user_message": (
                "Discovery hit a budget or page cap with more URLs remaining; "
                "results cover the declared inventory only, not the whole site."
            ),
            "technical_details": {
                "inventory_truncated": bool(inventory_truncated or deadline_exceeded),
                "deadline_exceeded": deadline_exceeded,
                "frontier_empty": frontier_empty,
                "discovery_max_pages": summary.get("discovery_max_pages"),
            },
        }
    if not frontier_empty or mandatory_non_terminal:
        return {
            "status": FAILED,
            "reason_code": "incomplete_ledger",
            "user_message": "Deep Scan did not finish all required work.",
            "technical_details": {"frontier_empty": frontier_empty},
        }
    if validation_status == "failed":
        return {
            "status": FAILED,
            "reason_code": "validation_failed_global",
            "user_message": "Validation failed globally.",
            "technical_details": {"validation_status": validation_status},
        }
    # Finished with gaps: prefer PARTIAL over FAILED so operators see coverage reasons.
    if eligible_urls > 0 and failed_urls / max(eligible_urls, 1) > 0.05:
        return {
            "status": PARTIAL,
            "reason_code": "page_failure_threshold",
            "user_message": (
                "More than 5% of mandatory pages were unaudited; "
                "results are partial for the pages that completed."
            ),
            "technical_details": {
                "eligible_urls": eligible_urls,
                "failed_urls": failed_urls,
            },
        }
    if discovered > 0 and terminal < discovered:
        return {
            "status": PARTIAL,
            "reason_code": "interaction_terminal_gap",
            "user_message": "Some discovered interactions did not reach a terminal result.",
            "technical_details": {"discovered": discovered, "terminal": terminal},
        }
    if eligible_urls > 0 and failed_urls > 0:
        return {
            "status": PARTIAL,
            "reason_code": "page_failures_reported",
            "user_message": "Some pages failed but remained within the allowed threshold.",
            "technical_details": {"eligible_urls": eligible_urls, "failed_urls": failed_urls},
        }
    if not exact_validation_run:
        return {
            "status": PARTIAL,
            "reason_code": "validation_not_run",
            "user_message": "Evidence collection completed but validation has not run yet.",
            "technical_details": {"validation_status": validation_status},
        }
    return {
        "status": COMPLETE,
        "reason_code": "complete",
        "user_message": "Deep Scan completed the declared scope.",
        "technical_details": {},
    }


def evaluate_page_scan_gate(summary: Mapping[str, Any]) -> Dict[str, Any]:
    declared = int(summary.get("urls_declared", 0))
    failed_urls = int(summary.get("urls_failed", 0))
    eligible = int(summary.get("interactions_eligible", 0))
    attempted = int(summary.get("interactions_attempted", 0))
    validation_status = str(summary.get("validation_status", "not_run"))
    exact_validation_run = bool(summary.get("exact_validation_run", False))

    if declared > 0 and failed_urls * 2 > declared:
        return {
            "status": FAILED,
            "reason_code": "too_many_failed_urls",
            "user_message": "More than half the requested URLs failed.",
            "technical_details": {"urls_declared": declared, "urls_failed": failed_urls},
        }
    if validation_status == "failed":
        return {
            "status": FAILED,
            "reason_code": "validation_failed_global",
            "user_message": "Validation failed globally.",
            "technical_details": {"validation_status": validation_status},
        }
    if eligible > attempted or failed_urls > 0:
        return {
            "status": PARTIAL,
            "reason_code": "interaction_or_url_failure",
            "user_message": "At least one URL or eligible interaction failed after retry.",
            "technical_details": {"eligible": eligible, "attempted": attempted},
        }
    if not exact_validation_run:
        return {
            "status": PARTIAL,
            "reason_code": "validation_not_run",
            "user_message": "Page Scan finished collection but validation has not run yet.",
            "technical_details": {"validation_status": validation_status},
        }
    return {
        "status": COMPLETE,
        "reason_code": "complete",
        "user_message": "Page Scan completed the declared scope.",
        "technical_details": {},
    }


def _normalize_platform(platform: str) -> str:
    value = str(platform or "launch").strip().lower()
    if value in {"adobe_launch", "adobe_dtm"}:
        return value
    if value == "launch":
        return "launch"
    if value == "gtm":
        return "gtm"
    if value in {"aep", "aep_websdk", "aep_launch_hosted", "aep_standalone"}:
        return "aep"
    return value


def _is_inventory_only_mapping(mapping: XdrMappingResult) -> bool:
    items = list(mapping.items or [])
    if not items:
        return False
    return all(
        item.classification == _CLASSIFICATION_OBSERVED
        or item.reason_code == _REASON_NO_XDR_EXPECTATIONS
        for item in items
    )


def _true_unresolved_count(mapping: XdrMappingResult) -> int:
    count = int(mapping.counts.get(_CLASSIFICATION_AMBIGUOUS, 0) or 0)
    for item in mapping.items or []:
        if item.classification != _CLASSIFICATION_UNSUPPORTED:
            continue
        if item.reason_code == _REASON_NO_XDR_EXPECTATIONS:
            continue
        count += 1
    return count


def _gate_result(
    status: TagScanCompletenessStatus,
    reason_codes: List[str],
    *,
    technical_details: Optional[dict] = None,
) -> TagScanGateResult:
    return TagScanGateResult(
        status=status,
        reason_codes=reason_codes,
        user_message=_USER_MESSAGES.get(status, status),
        technical_details=dict(technical_details or {}),
    )


class CompletenessGate:
    """Shared completeness gate; Tag Scan rules implemented in TS-2."""

    @staticmethod
    def evaluate_tag_scan(
        ledger: TagScanLedgerSnapshot | None,
        discovery: DiscoveryResult,
        fetch: FetchResult,
        mapping: XdrMappingResult,
        *,
        platform: str,
        launch_parse: LaunchParseResult | None = None,
        gtm_parse: GtmParseResult | None = None,
        aep_parse: AepParseResult | None = None,
    ) -> TagScanGateResult:
        normalized = _normalize_platform(platform)
        if normalized in _GTM_PLATFORMS:
            result = _evaluate_gtm(discovery, fetch, mapping, gtm_parse)
        elif normalized in _AEP_PLATFORMS:
            result = _evaluate_aep(discovery, fetch, mapping, aep_parse)
        else:
            result = _evaluate_launch(discovery, fetch, mapping, launch_parse)

        if ledger is not None:
            result = _apply_ledger_invariants(ledger, result)
        return result


def _apply_ledger_invariants(
    ledger: TagScanLedgerSnapshot,
    result: TagScanGateResult,
) -> TagScanGateResult:
    violations = check_tag_scan_ledger_invariants(ledger)
    if not violations:
        return result
    if result.status == "complete":
        reason_codes = list(result.reason_codes) + ["ledger_invariant_violation"]
        return _gate_result(
            "partial",
            reason_codes,
            technical_details={
                **result.technical_details,
                "ledger_invariant_violations": violations,
            },
        )
    return TagScanGateResult(
        status=result.status,
        reason_codes=list(result.reason_codes) + ["ledger_invariant_violation"],
        user_message=result.user_message,
        technical_details={
            **result.technical_details,
            "ledger_invariant_violations": violations,
        },
    )


def _evaluate_launch(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: LaunchParseResult | None,
) -> TagScanGateResult:
    launch_parse = parse or LaunchParseResult(parse_status="failed")
    reason_codes: List[str] = []
    launch_detected = any(
        platform in _LAUNCH_PLATFORMS or platform in {"adobe_launch", "adobe_dtm"}
        for platform in discovery.platforms_detected
    )
    launch_artifacts = [
        artifact
        for artifact in discovery.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
    ]
    if not launch_detected and not launch_artifacts:
        return _gate_result("failed", ["container_not_found"])

    fetched_launch = [
        artifact
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
        and artifact.status == "fetched"
    ]
    if not fetched_launch:
        return _gate_result("failed", ["primary_fetch_failed"])

    if launch_parse.parse_status == "failed":
        return _gate_result("failed", ["parse_failed"])

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm"}
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if launch_parse.parse_status == "partial":
        reason_codes.append("parse_partial")
    if launch_parse.warnings:
        reason_codes.append("parse_warnings")
    if fetch_warnings:
        reason_codes.append("fetch_warnings")
    if missing_refs:
        reason_codes.append("missing_referenced_chunk")
    if unresolved > 0:
        reason_codes.append("unresolved_mapping")

    if reason_codes:
        return _gate_result(
            "partial",
            reason_codes,
            technical_details={"unresolved_mapping_count": unresolved},
        )

    if inventory_only:
        return _gate_result("awaiting_blueprint", ["no_xdr_expectations"])

    return _gate_result("complete", [])


def _evaluate_gtm(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: GtmParseResult | None,
) -> TagScanGateResult:
    gtm_parse = parse or GtmParseResult(parse_status="failed")
    reason_codes: List[str] = []
    gtm_detected = "gtm" in set(discovery.platforms_detected)
    gtm_artifacts = [artifact for artifact in discovery.artifacts if artifact.platform == "gtm"]
    if not gtm_detected and not gtm_artifacts:
        return _gate_result("failed", ["container_not_found"])

    fetched_gtm = [
        artifact
        for artifact in fetch.artifacts
        if artifact.platform == "gtm" and artifact.status == "fetched"
    ]
    if not fetched_gtm:
        return _gate_result("failed", ["primary_fetch_failed"])

    if gtm_parse.parse_status == "failed":
        return _gate_result("failed", ["parse_failed"])

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform == "gtm"
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if gtm_parse.parse_status == "partial":
        reason_codes.append("parse_partial")
    if gtm_parse.warnings:
        reason_codes.append("parse_warnings")
    if fetch_warnings:
        reason_codes.append("fetch_warnings")
    if missing_refs:
        reason_codes.append("missing_referenced_chunk")
    if unresolved > 0:
        reason_codes.append("unresolved_mapping")

    if reason_codes:
        return _gate_result(
            "partial",
            reason_codes,
            technical_details={"unresolved_mapping_count": unresolved},
        )

    if inventory_only:
        return _gate_result("awaiting_blueprint", ["no_xdr_expectations"])

    return _gate_result("complete", [])


def _evaluate_aep(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    parse: AepParseResult | None,
) -> TagScanGateResult:
    aep_parse = parse or AepParseResult(parse_status="failed")
    reason_codes: List[str] = []
    aep_detected = bool(
        {"aep_launch_hosted", "aep_standalone"} & set(discovery.platforms_detected)
    )
    aep_artifacts = [
        artifact
        for artifact in discovery.artifacts
        if artifact.platform in {"aep_launch_hosted", "aep_standalone"}
    ]
    if not aep_detected and not aep_artifacts:
        return _gate_result("failed", ["container_not_found"])

    has_launch_fetch = any(
        artifact.platform in {"adobe_launch", "adobe_dtm"} and artifact.status == "fetched"
        for artifact in fetch.artifacts
    )
    has_alloy_fetch = any(
        artifact.platform == "aep_standalone" and artifact.status == "fetched"
        for artifact in fetch.artifacts
    )
    if aep_parse.deployment_pattern == "standalone" and not has_alloy_fetch:
        return _gate_result("failed", ["primary_fetch_failed"])
    if aep_parse.deployment_pattern in {"launch_hosted", "hybrid"} and not (
        has_launch_fetch or has_alloy_fetch
    ):
        if not aep_parse.config_signals:
            return _gate_result("failed", ["primary_fetch_failed"])

    if aep_parse.parse_status == "failed":
        return _gate_result("failed", ["parse_failed"])

    fetch_warnings = list(fetch.warnings)
    missing_refs = any(
        artifact.status in {"missing", "auth_required", "inaccessible"}
        for artifact in fetch.artifacts
        if artifact.platform in {"adobe_launch", "adobe_dtm", "aep_standalone"}
    )
    unresolved = _true_unresolved_count(mapping)
    inventory_only = _is_inventory_only_mapping(mapping)

    if aep_parse.parse_status == "partial":
        reason_codes.append("parse_partial")
    if aep_parse.warnings:
        reason_codes.append("parse_warnings")
    if fetch_warnings:
        reason_codes.append("fetch_warnings")
    if missing_refs:
        reason_codes.append("missing_referenced_chunk")
    if unresolved > 0:
        reason_codes.append("unresolved_mapping")

    if reason_codes:
        return _gate_result(
            "partial",
            reason_codes,
            technical_details={"unresolved_mapping_count": unresolved},
        )

    if inventory_only:
        return _gate_result("awaiting_blueprint", ["no_xdr_expectations"])

    return _gate_result("complete", [])


def determine_tag_scan_completeness_status(
    discovery: DiscoveryResult,
    fetch: FetchResult,
    mapping: XdrMappingResult,
    *,
    platform: str,
    launch_parse: LaunchParseResult | None = None,
    gtm_parse: GtmParseResult | None = None,
    aep_parse: AepParseResult | None = None,
    ledger: TagScanLedgerSnapshot | None = None,
) -> str:
    """Backward-compatible status string wrapper around the completeness gate."""
    return CompletenessGate.evaluate_tag_scan(
        ledger,
        discovery,
        fetch,
        mapping,
        platform=platform,
        launch_parse=launch_parse,
        gtm_parse=gtm_parse,
        aep_parse=aep_parse,
    ).status
