"""Tag Scan container evidence → validation adapter (TS-4)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.audit.tag_scan.schemas import (
    AepParseResult,
    GtmParseResult,
    LaunchParseResult,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.verification_contract import TagScanValidationResult
from core.audit.tag_scan.xdr_mapper import (
    CLASSIFICATION_AMBIGUOUS,
    CLASSIFICATION_MAPPED,
    CLASSIFICATION_MISSING,
    CLASSIFICATION_NOT_APPLICABLE,
    CLASSIFICATION_OBSERVED,
    CLASSIFICATION_UNSUPPORTED,
    REASON_NO_XDR_EXPECTATIONS,
)

logger = logging.getLogger(__name__)

_GLOBAL_CONTAINER_URL = "__container__"
_FAILED_PARSE_STATUSES = frozenset({"failed"})


def tag_scan_validation_not_run() -> TagScanValidationResult:
    """Validation skipped — inventory-only, parse failure, or pipeline failure."""
    return TagScanValidationResult(
        validation_status="not_run",
        exact_validation_run=False,
        issues=[],
    )


def _primary_parse_unavailable(
    platform: str,
    *,
    launch_parse: Optional[LaunchParseResult] = None,
    gtm_parse: Optional[GtmParseResult] = None,
    aep_parse: Optional[AepParseResult] = None,
) -> bool:
    normalized = str(platform or "launch").strip().lower()
    if normalized == "gtm":
        return gtm_parse is None or str(gtm_parse.parse_status or "").lower() in _FAILED_PARSE_STATUSES
    if normalized == "aep":
        return aep_parse is None or str(aep_parse.parse_status or "").lower() in _FAILED_PARSE_STATUSES
    return launch_parse is None or str(launch_parse.parse_status or "").lower() in _FAILED_PARSE_STATUSES


def resolve_tag_scan_validation(
    mapping: XdrMappingResult,
    *,
    tag_scan_status: str,
    platform: str,
    launch_parse: Optional[LaunchParseResult] = None,
    gtm_parse: Optional[GtmParseResult] = None,
    aep_parse: Optional[AepParseResult] = None,
    audit_session_id: Optional[str] = None,
) -> TagScanValidationResult:
    """Run container validation when pipeline preconditions are met."""
    if str(tag_scan_status or "").endswith("_assessment_failed"):
        return tag_scan_validation_not_run()
    if _primary_parse_unavailable(
        platform,
        launch_parse=launch_parse,
        gtm_parse=gtm_parse,
        aep_parse=aep_parse,
    ):
        return tag_scan_validation_not_run()
    return run_tag_scan_exact_validation(
        mapping,
        platform=platform,
        launch_parse=launch_parse,
        gtm_parse=gtm_parse,
        aep_parse=aep_parse,
        audit_session_id=audit_session_id,
    )


def build_container_evidence_payload(
    mapping: XdrMappingResult,
    *,
    platform: str,
    launch_parse: Optional[LaunchParseResult] = None,
    gtm_parse: Optional[GtmParseResult] = None,
    aep_parse: Optional[AepParseResult] = None,
) -> Dict[str, Any]:
    """Summarize recoverable container evidence used for Tag Scan validation."""
    mapped_items = [
        {
            "item_id": item.item_id,
            "tracking_event": item.tracking_event,
            "interaction_type": item.interaction_type,
            "classification": item.classification,
            "confidence": item.confidence,
            "reason_code": item.reason_code,
            "expected": item.expected,
            "observed": item.observed,
            "source_refs": item.source_refs,
        }
        for item in mapping.items or []
    ]
    return {
        "scan_type": "tag_scan",
        "platform": platform or mapping.platform,
        "evidence_mode": "container_artifact",
        "mapped_items": mapped_items,
        "container_artifacts": {
            "adobe_launch": launch_parse.artifact_url if launch_parse else None,
            "gtm": gtm_parse.artifact_url if gtm_parse else None,
            "aep_websdk": (
                (aep_parse.artifact_urls[0] if aep_parse and aep_parse.artifact_urls else None)
            ),
        },
        "parse_status": {
            "adobe_launch": launch_parse.parse_status if launch_parse else None,
            "gtm": gtm_parse.parse_status if gtm_parse else None,
            "aep_websdk": aep_parse.parse_status if aep_parse else None,
        },
    }


def _is_inventory_only_mapping(mapping: XdrMappingResult) -> bool:
    items = list(mapping.items or [])
    if not items:
        return False
    return all(
        item.classification == CLASSIFICATION_OBSERVED
        or item.reason_code == REASON_NO_XDR_EXPECTATIONS
        for item in items
    )


def _issue(
    item: XdrMappingItem,
    *,
    code: str,
    message: str,
) -> Dict[str, Any]:
    return {
        "item_id": item.item_id,
        "tracking_event": item.tracking_event,
        "interaction_type": item.interaction_type,
        "classification": item.classification,
        "code": code,
        "message": message,
        "url": _GLOBAL_CONTAINER_URL,
    }


def _validate_mapped_item(item: XdrMappingItem) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    observed = dict(item.observed or {})
    matched_id = (
        observed.get("matched_rule_id")
        or observed.get("matched_tag_id")
        or item.matched_rule_id
    )
    if not str(matched_id or "").strip():
        issues.append(
            _issue(
                item,
                code="mapped_without_container_reference",
                message="Mapped XDR item lacks a recoverable container rule/tag reference.",
            )
        )
    confidence = str(item.confidence or "").strip().lower()
    if confidence == "low":
        issues.append(
            _issue(
                item,
                code="low_confidence_mapping",
                message="Mapped XDR item only has low-confidence container evidence.",
            )
        )
    if not list(item.source_refs or []):
        issues.append(
            _issue(
                item,
                code="missing_source_ref",
                message="Mapped XDR item has no parser source reference.",
            )
        )
    return issues


def validate_tag_scan_mapping(mapping: XdrMappingResult) -> TagScanValidationResult:
    """Validate container evidence vs XDR without runtime browser capture."""
    items = list(mapping.items or [])
    if not items or _is_inventory_only_mapping(mapping):
        return TagScanValidationResult(
            validation_status="not_run",
            exact_validation_run=False,
            issues=[],
        )

    issues: List[Dict[str, Any]] = []
    for item in items:
        classification = str(item.classification or "").strip().lower()
        reason = str(item.reason_code or "").strip().lower()

        if reason == REASON_NO_XDR_EXPECTATIONS:
            continue
        if classification == CLASSIFICATION_NOT_APPLICABLE:
            continue
        if classification == CLASSIFICATION_OBSERVED:
            continue

        if classification == CLASSIFICATION_MISSING:
            issues.append(
                _issue(
                    item,
                    code="xdr_missing_in_container",
                    message="Expected XDR item was not recovered from the deployed container.",
                )
            )
            continue

        if classification == CLASSIFICATION_AMBIGUOUS:
            issues.append(
                _issue(
                    item,
                    code="ambiguous_container_mapping",
                    message="Container evidence for this XDR item is ambiguous.",
                )
            )
            continue

        if classification == CLASSIFICATION_UNSUPPORTED:
            issues.append(
                _issue(
                    item,
                    code="unsupported_container_construct",
                    message="Container construct is unsupported for confident XDR validation.",
                )
            )
            continue

        if classification == CLASSIFICATION_MAPPED:
            issues.extend(_validate_mapped_item(item))

    passed = len(issues) == 0
    return TagScanValidationResult(
        validation_status="no_issues" if passed else "issues_found",
        exact_validation_run=True,
        exact_validation_pass=passed,
        issues=issues,
    )


def run_tag_scan_exact_validation(
    mapping: XdrMappingResult,
    *,
    platform: str,
    launch_parse: Optional[LaunchParseResult] = None,
    gtm_parse: Optional[GtmParseResult] = None,
    aep_parse: Optional[AepParseResult] = None,
    audit_session_id: Optional[str] = None,
) -> TagScanValidationResult:
    """Run Tag Scan container validation and return contract validation status."""
    _ = audit_session_id
    try:
        payload = build_container_evidence_payload(
            mapping,
            platform=platform,
            launch_parse=launch_parse,
            gtm_parse=gtm_parse,
            aep_parse=aep_parse,
        )
        result = validate_tag_scan_mapping(mapping)
        result.issues = list(result.issues)
        if result.exact_validation_run:
            logger.info(
                "Tag Scan exact validation complete platform=%s items=%s issues=%s",
                platform,
                len(payload.get("mapped_items") or []),
                len(result.issues),
            )
        return result
    except Exception as exc:
        logger.exception("Tag Scan exact validation failed: %s", exc)
        return TagScanValidationResult(
            validation_status="failed",
            exact_validation_run=True,
            exact_validation_pass=False,
            issues=[
                {
                    "url": _GLOBAL_CONTAINER_URL,
                    "code": "validation_engine_error",
                    "message": str(exc),
                }
            ],
        )


def apply_validation_to_coverage_summary(
    coverage_summary: Dict[str, Any],
    validation: TagScanValidationResult,
) -> Dict[str, Any]:
    """Merge validation fields into coverage_summary."""
    updated = dict(coverage_summary)
    updated["exact_validation_run"] = validation.exact_validation_run
    updated["exact_validation_pass"] = validation.exact_validation_pass
    if validation.issues:
        updated["validation_issue_count"] = len(validation.issues)
    return updated
