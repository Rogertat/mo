"""Orchestrate Google Tag Manager Tag Scan (Phase 9-aligned demo)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .container_metadata import ContainerMetadata
from .coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from .discovery import (
    ContainerRef,
    discover_containers_in_html,
    parse_gtm_url,
    resolve_input_target,
)
from .errors import (
    AuthRequiredError,
    ContainerNotFoundError,
    GtmTagScanError,
    InvalidInputError,
    NotGtmContainerError,
    ResourceInaccessibleError,
)
from .evidence import correlate_evidence
from .fetch import FetchedResource, fetch_url, read_local_file
from .inventory import build_interaction_inventory, inventory_counts
from .parser import GtmParseResult, parse_gtm_container
from .validator import ValidationResult, validate_gtm_container

DISCLAIMER = (
    "GTM configuration assessment - checks deployed public gtm.js container files. "
    "Does not prove tags fired on live pages."
)


@dataclass
class ScanReport:
    status: str
    mode: str
    entry: str
    scan_type: str = "tag_scan"
    platform: str = "gtm"
    disclaimer: str = DISCLAIMER
    validation: Optional[Dict[str, Any]] = None
    container_info: Optional[Dict[str, Any]] = None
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
    if isinstance(exc, GtmTagScanError):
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


def _container_info(ref: ContainerRef, parse: GtmParseResult) -> Dict[str, Any]:
    cm: Optional[ContainerMetadata] = parse.container_metadata
    return {
        "container_id": cm.container_id if cm and cm.container_id else ref.container_id or None,
        "container_version": cm.container_version if cm else None,
        "measurement_ids": list(cm.measurement_ids) if cm else [],
        "ua_ids": list(cm.ua_ids) if cm else [],
        "data_layer_name": cm.data_layer_name if cm else "dataLayer",
        "confidence": cm.confidence if cm else "low",
        "source_hint": cm.source_hint if cm else "not_found",
        "cdn_host": ref.host or None,
        "url": ref.url,
        "notes": (
            "Container id and measurement ids are recovered from the deployed gtm.js build. "
            "Human-readable GTM workspace names are not available in public files."
        ),
    }


def _summary(
    ref: ContainerRef,
    validation: ValidationResult,
    parse: GtmParseResult,
    interaction_stats: Dict[str, int],
    evidence_link_count: int,
) -> Dict[str, Any]:
    cm = parse.container_metadata
    return {
        "scan_type": "tag_scan",
        "platform": "gtm",
        "gtm_validated": validation.is_gtm,
        "validation_confidence": validation.confidence,
        "container_id": cm.container_id if cm else ref.container_id,
        "container_version": cm.container_version if cm else None,
        "measurement_ids": len(cm.measurement_ids) if cm else 0,
        "macros_recovered": len(parse.macros),
        "tags_recovered": len(parse.tags),
        "predicates_recovered": len(parse.predicates),
        "firing_rules_recovered": len(parse.firing_rules),
        "tag_types": len(parse.tag_types),
        "event_names": len(parse.event_names),
        "interactions_discovered": interaction_stats.get("discovered", 0),
        "interactions_eligible": interaction_stats.get("eligible", 0),
        "evidence_links": evidence_link_count,
        "custom_code_tags": len(parse.custom_code_indicators),
    }


def run_gtm_tag_scan(target: str, *, timeout: float = 30.0) -> ScanReport:
    report = ScanReport(
        status="failed",
        mode="",
        entry=target,
        notes=[
            "Standalone Google Tag Manager Tag Scan demo - Phase 9-aligned, not integrated with TrueMeasure.",
            "Configured interactions are recovered from public gtm.js (not CDP runtime execution).",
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
            ledger=build_ledger_from_parse(GtmParseResult(), container_ok=False),
            coverage=summarize_coverage(
                build_ledger_from_parse(GtmParseResult(), container_ok=False),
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
            ref = parse_gtm_url(f"file:///{path_name}", source="local_file")
            if ref is None:
                raise ContainerNotFoundError(
                    f"Filename is not a gtm.js archive: {path_name}",
                    hint="Use a gtm.js file or name containing GTM-XXXX.",
                )
            ref.url = resource.url
            containers = [ref]

        elif kind == "container_url":
            ref = parse_gtm_url(value)
            if ref is None:
                raise InvalidInputError(
                    f"Not a GTM container URL: {value}",
                    hint="Expected gtm.js?id=GTM-XXXX on googletagmanager.com.",
                )
            containers = [ref]
            resource = fetch_url(value, timeout=timeout)

        else:
            page = fetch_url(value, timeout=timeout)
            containers = discover_containers_in_html(page.body, base_url=page.url)
            if not containers:
                raise ContainerNotFoundError(
                    "No GTM gtm.js script found in page HTML.",
                    hint=(
                        "Pass the direct gtm.js?id=GTM-XXXX URL, or ensure the embed "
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
        empty = GtmParseResult()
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
    except Exception as exc:
        report.errors.append(_err(exc))
        report.containers = [c.to_dict() for c in containers]
        report.status = "failed"
        return report

    assert resource is not None
    primary = containers[0]
    report.containers = [c.to_dict() for c in containers]
    report.fetch_meta = _fetch_meta(resource)

    try:
        validation = validate_gtm_container(resource.body, container_type_hint="gtm")
    except NotGtmContainerError as exc:
        report.errors.append(_err(exc))
        empty = GtmParseResult()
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

    parse_fatal = False
    try:
        parse = parse_gtm_container(resource.body, url=primary.url)
    except Exception as exc:
        parse_fatal = True
        report.errors.append(_err(exc))
        parse = GtmParseResult()

    report.parse = parse.to_dict()
    report.container_info = _container_info(primary, parse)

    interactions = build_interaction_inventory(parse)
    evidence = correlate_evidence(parse, interactions)
    report.interactions = [i.to_dict() for i in interactions]
    report.evidence = evidence.to_dict()

    ledger = build_ledger_from_parse(parse, container_ok=True)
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
                    label=interaction.trigger_event or interaction.subtype,
                    disposition=interaction.disposition,
                    confidence=interaction.confidence,
                    reason_code=interaction.reason_code,
                    evidence_ids=list(interaction.evidence_ids),
                    metadata={
                        "tag_labels": interaction.tag_labels,
                        "tag_functions": interaction.tag_functions,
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
        events_collected=len(parse.event_names),
        tag_types_found=len(parse.tag_types),
    )
    completeness = evaluate_tag_scan_completeness(
        container_found=True,
        parse_fatal=parse_fatal,
        ledger=ledger,
        coverage=coverage,
        validation_ok=validation.is_gtm,
    )

    report.ledger = [item.to_dict() for item in ledger.all_items()]
    report.coverage_summary = coverage.to_dict()
    report.completeness = completeness.to_dict()
    report.summary = _summary(
        primary, validation, parse, stats, len(evidence.links)
    )
    report.status = completeness.status

    if validation.warnings:
        report.notes.extend(f"Validation: {w}" for w in validation.warnings)
    if parse.custom_code_indicators:
        report.notes.append(
            f"{len(parse.custom_code_indicators)} custom HTML tag(s) - bodies are opaque in public gtm.js."
        )
    if parse.limitations:
        report.notes.extend(parse.limitations)

    return report
