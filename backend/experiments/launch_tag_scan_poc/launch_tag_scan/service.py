"""Orchestrate Adobe Launch Tag Scan (Phase 9-aligned demo).

Flow (mirrors CDP Scan verification shape where applicable):
  discover container -> fetch -> validate -> parse inventory
  -> interaction inventory -> evidence correlation -> coverage ledger -> completeness gate
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from .discovery import (
    ContainerRef,
    discover_containers_in_html,
    parse_dtm_url,
    parse_launch_url,
    resolve_input_target,
)
from .environment import EnvironmentInfo, classify_environment
from .errors import (
    AuthRequiredError,
    ContainerNotFoundError,
    InvalidInputError,
    LaunchTagScanError,
    NotLaunchContainerError,
    ResourceInaccessibleError,
)
from .evidence import correlate_evidence
from .fetch import FetchedResource, fetch_url, read_local_file
from .inventory import build_interaction_inventory, inventory_counts
from .parser import LaunchParseResult, parse_launch_container
from .property_metadata import PropertyMetadata
from .validator import ValidationResult, validate_launch_container

DISCLAIMER = (
    "Adobe Launch configuration assessment - checks deployed public container files. "
    "Does not prove tags fired on live pages."
)


@dataclass
class ScanReport:
    status: str  # complete | partial | failed
    mode: str
    entry: str
    scan_type: str = "tag_scan"
    disclaimer: str = DISCLAIMER
    validation: Optional[Dict[str, Any]] = None
    environment: Optional[Dict[str, Any]] = None
    library: Optional[Dict[str, Any]] = None
    property_info: Optional[Dict[str, Any]] = None
    containers: List[Dict[str, Any]] = field(default_factory=list)
    fetch_meta: Optional[Dict[str, Any]] = None
    parse: Optional[Dict[str, Any]] = None
    interactions: List[Dict[str, Any]] = field(default_factory=list)
    evidence: Optional[Dict[str, Any]] = None
    ledger: List[Dict[str, Any]] = field(default_factory=list)
    coverage_summary: Optional[Dict[str, Any]] = None
    completeness: Optional[Dict[str, Any]] = None
    summary: Dict[str, Any] = field(default_factory=dict)
    errors: List[Dict[str, str]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _err(exc: Exception) -> Dict[str, str]:
    if isinstance(exc, LaunchTagScanError):
        payload = {"message": exc.message, "type": type(exc).__name__}
        if exc.hint:
            payload["hint"] = exc.hint
        return payload
    return {"message": str(exc), "type": type(exc).__name__}


def _fetch_meta(resource: FetchedResource) -> Dict[str, Any]:
    return {
        "url": resource.url,
        "content_type": resource.content_type,
        "sha256": resource.sha256,
        "fetched_at": resource.fetched_at,
        "bytes_length": resource.bytes_length,
        "status_code": resource.status_code,
        "from_file": resource.from_file,
    }


def _property_info(ref: ContainerRef, parse: LaunchParseResult) -> Dict[str, Any]:
    pm: Optional[PropertyMetadata] = parse.property_metadata
    return {
        "property_name": pm.property_name if pm and pm.property_name else None,
        "property_id": pm.property_id if pm and pm.property_id else None,
        "domains": list(pm.domains) if pm and pm.domains else [],
        "company_org_id": (
            pm.company_org_id
            if pm and pm.company_org_id
            else None
        ),
        "confidence": pm.confidence if pm else "low",
        "source_hint": pm.source_hint if pm else "not_found",
        "company_or_org_hint": ref.company_hint or None,
        "property_hint": ref.property_hint or None,
        "cdn_host": ref.host or None,
        "notes": (
            "Property name and domains are recovered from the deployed Launch build "
            "(turbine.property). CDN path hints are not authenticated Reactor names."
        ),
    }


def _library_info(
    ref: ContainerRef,
    env: EnvironmentInfo,
    resource: FetchedResource,
    parse: LaunchParseResult,
) -> Dict[str, Any]:
    archive_name = Path(ref.url).name if ref.url else ""
    return {
        "container_type": ref.container_type,
        "archive_name": archive_name,
        "library_id": ref.library_id or None,
        "environment": env.to_dict(),
        "url": ref.url,
        "source": ref.source,
        "build_metadata": parse.build_metadata,
        "bytes": resource.bytes_length,
        "sha256": resource.sha256,
    }


def _summary(
    ref: ContainerRef,
    env: EnvironmentInfo,
    validation: ValidationResult,
    parse: LaunchParseResult,
    interaction_stats: Dict[str, int],
    evidence_link_count: int,
) -> Dict[str, Any]:
    return {
        "scan_type": "tag_scan",
        "launch_validated": validation.is_launch or validation.is_dtm,
        "validation_confidence": validation.confidence,
        "environment": env.label,
        "environment_confidence": env.confidence,
        "library_id": ref.library_id,
        "extensions": len(parse.extensions),
        "delegates": len(parse.delegates),
        "rules_recovered": len(parse.rules),
        "rule_details": len(parse.rule_details),
        "data_elements_recovered": len(parse.data_elements),
        "interactions_discovered": interaction_stats.get("discovered", 0),
        "interactions_eligible": interaction_stats.get("eligible", 0),
        "evidence_links": evidence_link_count,
        "event_types": len(parse.event_types),
        "org_ids": len(parse.org_ids),
        "build_fields": len(parse.build_metadata),
        "property_name": (
            parse.property_metadata.property_name
            if parse.property_metadata and parse.property_metadata.property_name
            else None
        ),
        "property_domains": (
            len(parse.property_metadata.domains)
            if parse.property_metadata and parse.property_metadata.domains
            else 0
        ),
    }


def run_launch_tag_scan(target: str, *, timeout: float = 30.0) -> ScanReport:
    report = ScanReport(
        status="failed",
        mode="",
        entry=target,
        notes=[
            "Standalone Adobe Launch Tag Scan demo - Phase 9-aligned, not integrated with TrueMeasure.",
            "Configured interactions are recovered from the public container (not CDP runtime execution).",
            "Designed for later extension: XDR mapping, Auto-Heal, Deep Scan config/runtime compare.",
        ],
    )

    try:
        kind, value = resolve_input_target(target)
    except InvalidInputError as exc:
        report.errors.append(_err(exc))
        report.completeness = evaluate_tag_scan_completeness(
            container_found=False,
            parse_fatal=False,
            ledger=build_ledger_from_parse(LaunchParseResult(), container_ok=False),
            coverage=summarize_coverage(
                build_ledger_from_parse(LaunchParseResult(), container_ok=False),
                container_files_checked=0,
                container_files_failed=1,
            ),
            validation_ok=False,
        ).to_dict()
        return report

    report.mode = kind
    containers: List[ContainerRef] = []
    resource: Optional[FetchedResource] = None

    try:
        if kind == "local_file":
            resource = read_local_file(value)
            path_name = Path(value).name
            ref = parse_launch_url(f"file:///{path_name}", source="local_file") or parse_dtm_url(
                f"file:///{path_name}", source="local_file"
            )
            if ref is None:
                raise ContainerNotFoundError(
                    f"Filename is not a Launch/DTM archive: {path_name}",
                    hint="Use a launch-*.min.js or satelliteLib-*.js file.",
                )
            ref.url = resource.url
            containers = [ref]

        elif kind == "container_url":
            ref = parse_launch_url(value) or parse_dtm_url(value)
            if ref is None:
                raise InvalidInputError(
                    f"Not a Launch/DTM container URL: {value}",
                    hint="Expected launch-*.min.js or satelliteLib-*.js.",
                )
            containers = [ref]
            resource = fetch_url(value, timeout=timeout)

        else:  # page_url
            page = fetch_url(value, timeout=timeout)
            containers = discover_containers_in_html(page.body, base_url=page.url)
            if not containers:
                raise ContainerNotFoundError(
                    "No Adobe Launch / DTM script found in page HTML.",
                    hint=(
                        "Pass the direct launch-*.min.js URL, or ensure the embed "
                        "is present in the initial HTML response."
                    ),
                )
            resource = fetch_url(containers[0].url, timeout=timeout)

    except (
        InvalidInputError,
        ContainerNotFoundError,
        ResourceInaccessibleError,
        AuthRequiredError,
    ) as exc:
        report.errors.append(_err(exc))
        report.containers = [c.to_dict() for c in containers]
        empty = LaunchParseResult()
        ledger = build_ledger_from_parse(empty, container_ok=False)
        coverage = summarize_coverage(
            ledger, container_files_checked=0, container_files_failed=1
        )
        report.coverage_summary = coverage.to_dict()
        report.completeness = evaluate_tag_scan_completeness(
            container_found=False,
            parse_fatal=False,
            ledger=ledger,
            coverage=coverage,
            validation_ok=False,
        ).to_dict()
        report.status = "failed"
        return report
    except Exception as exc:  # unexpected
        report.errors.append(_err(exc))
        report.containers = [c.to_dict() for c in containers]
        report.status = "failed"
        return report

    assert resource is not None
    primary = containers[0]
    report.containers = [c.to_dict() for c in containers]
    report.fetch_meta = _fetch_meta(resource)

    try:
        validation = validate_launch_container(
            resource.body, container_type_hint=primary.container_type
        )
    except NotLaunchContainerError as exc:
        report.errors.append(_err(exc))
        empty = LaunchParseResult()
        ledger = build_ledger_from_parse(empty, container_ok=True)
        coverage = summarize_coverage(ledger)
        report.coverage_summary = coverage.to_dict()
        report.completeness = evaluate_tag_scan_completeness(
            container_found=True,
            parse_fatal=False,
            ledger=ledger,
            coverage=coverage,
            validation_ok=False,
        ).to_dict()
        report.status = "failed"
        return report

    report.validation = validation.to_dict()
    env = classify_environment(primary.environment_token, build_body=resource.body)
    report.environment = env.to_dict()

    parse_fatal = False
    try:
        parse = parse_launch_container(resource.body)
    except Exception as exc:
        parse_fatal = True
        report.errors.append(_err(exc))
        parse = LaunchParseResult()

    report.parse = parse.to_dict()
    report.property_info = _property_info(primary, parse)
    report.library = _library_info(primary, env, resource, parse)

    interactions = build_interaction_inventory(parse)
    evidence = correlate_evidence(parse, interactions)
    report.interactions = [i.to_dict() for i in interactions]
    report.evidence = evidence.to_dict()

    ledger = build_ledger_from_parse(parse, container_ok=True)
    # Attach evidence ids onto matching ledger interaction/event rows
    for interaction in interactions:
        item = ledger.items.get(interaction.interaction_id)
        if item is not None:
            item.evidence_ids = list(interaction.evidence_ids)
            item.disposition = interaction.disposition
            if interaction.reason_code:
                item.reason_code = interaction.reason_code
        else:
            from .coverage.schemas import LedgerItem

            ledger.record(
                LedgerItem(
                    item_id=interaction.interaction_id,
                    item_type="interaction",
                    label=f"{interaction.rule_name} [{interaction.subtype}]",
                    disposition=interaction.disposition,
                    confidence=interaction.confidence,
                    reason_code=interaction.reason_code,
                    source_hint=interaction.event_delegate or interaction.event_module,
                    evidence_ids=list(interaction.evidence_ids),
                    metadata={
                        "rule_id": interaction.rule_id,
                        "actions": interaction.actions,
                        "data_element_refs": interaction.data_element_refs,
                    },
                )
            )

    stats = inventory_counts(interactions)
    coverage = summarize_coverage(
        ledger,
        interactions_discovered=stats["discovered"],
        interactions_eligible=stats["eligible"],
        interactions_skipped=stats["skipped"],
        interactions_ambiguous=stats["ambiguous"],
        interactions_unsupported=stats["unsupported"],
        evidence_links=len(evidence.links),
        container_files_checked=1,
        container_files_failed=0,
    )
    completeness = evaluate_tag_scan_completeness(
        container_found=True,
        parse_fatal=parse_fatal,
        ledger=ledger,
        coverage=coverage,
        validation_ok=validation.is_launch or validation.is_dtm,
    )

    report.ledger = [item.to_dict() for item in ledger.all_items()]
    report.coverage_summary = coverage.to_dict()
    report.completeness = completeness.to_dict()
    report.summary = _summary(
        primary, env, validation, parse, stats, len(evidence.links)
    )
    report.status = completeness.status

    if validation.warnings:
        report.notes.extend(f"Validation: {w}" for w in validation.warnings)
    if evidence.orphan_data_element_refs:
        report.notes.append(
            "Unresolved data-element refs: "
            + ", ".join(f"%{r}%" for r in evidence.orphan_data_element_refs[:10])
        )

    return report
