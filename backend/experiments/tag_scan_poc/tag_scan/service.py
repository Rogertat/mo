"""Tag Scan orchestration - Phase 9-aligned AEP/Launch demo.

discover -> fetch -> parse -> interaction inventory -> evidence
-> coverage ledger -> completeness gate -> report
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from .adobe_parser import ParseResult, parse_adobe_container
from .coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from .coverage.schemas import LedgerItem
from .discovery import (
    ContainerRef,
    discover_containers_in_html,
    parse_dtm_url,
    parse_launch_url,
    resolve_input_target,
)
from .evidence import correlate_evidence
from .fetch import FetchedResource, fetch_url, read_local_file
from .inventory import build_interaction_inventory, inventory_counts

DISCLAIMER = (
    "Configuration assessment - this scan checks deployed container files. "
    "It does not prove tags fired on every live page."
)


@dataclass
class ScanReport:
    status: str
    mode: str
    entry: str
    scan_type: str = "tag_scan"
    disclaimer: str = DISCLAIMER
    property_info: Optional[Dict[str, Any]] = None
    containers: List[Dict[str, Any]] = field(default_factory=list)
    primary_container: Optional[Dict[str, Any]] = None
    fetch_meta: Optional[Dict[str, Any]] = None
    parse: Optional[Dict[str, Any]] = None
    interactions: List[Dict[str, Any]] = field(default_factory=list)
    evidence: Optional[Dict[str, Any]] = None
    ledger: List[Dict[str, Any]] = field(default_factory=list)
    coverage_summary: Optional[Dict[str, Any]] = None
    completeness: Optional[Dict[str, Any]] = None
    summary: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _fetch_meta(resource: FetchedResource) -> Dict[str, Any]:
    return {
        "url": resource.url,
        "content_type": resource.content_type,
        "sha256": resource.sha256,
        "fetched_at": resource.fetched_at,
        "bytes_length": resource.bytes_length,
        "from_file": resource.from_file,
    }


def _resolve_split_url(primary_url: str, ref: str) -> str:
    if ref.startswith("http://") or ref.startswith("https://"):
        return ref
    if ref.startswith("//"):
        return "https:" + ref
    return urljoin(primary_url, ref)


def _build_summary(
    parse: ParseResult,
    containers: List[ContainerRef],
    interaction_stats: Dict[str, int],
    evidence_links: int,
) -> Dict[str, Any]:
    send_events = sum(
        1
        for d in parse.delegates
        if d.kind == "send_event_action" or "send-event" in d.value
    )
    xdm_des = sum(
        1
        for d in parse.delegates
        if d.kind == "xdm_data_element" or "xdm" in d.value.lower()
    )
    return {
        "scan_type": "tag_scan",
        "containers_found": len(containers),
        "platform_guess": parse.platform_guess,
        "extensions_found": len(parse.extensions),
        "datastream_ids_found": len(parse.datastream_ids),
        "org_ids_found": len(parse.org_ids),
        "rules_recovered": len(parse.rule_details) or len(parse.rules),
        "data_elements_recovered": len(parse.data_element_details)
        or len(parse.data_elements),
        "send_event_actions": send_events,
        "xdm_data_elements": xdm_des,
        "event_types_found": len(parse.event_types),
        "interactions_discovered": interaction_stats.get("discovered", 0),
        "interactions_eligible": interaction_stats.get("eligible", 0),
        "evidence_links": evidence_links,
        "custom_code_indicators": len(parse.custom_code_indicators),
        "has_aep_websdk_signals": parse.platform_guess in {"aep_websdk", "mixed"},
        "click_collection_enabled": (
            parse.alloy_config.click_collection_enabled
            if parse.alloy_config
            else None
        ),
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


def _validation_ok(parse: ParseResult) -> bool:
    return bool(
        parse.has_satellite_markers
        or parse.has_alloy_markers
        or parse.extensions
        or parse.datastream_ids
    )


def _property_info(
    parse: ParseResult,
    container: Optional[ContainerRef],
    *,
    entry: str = "",
) -> Dict[str, Any]:
    pm = parse.property_metadata
    info: Dict[str, Any] = {
        "property_name": pm.property_name if pm and pm.property_name else None,
        "property_id": pm.property_id if pm and pm.property_id else None,
        "domains": list(pm.domains) if pm and pm.domains else [],
        "company_org_id": pm.company_org_id if pm and pm.company_org_id else None,
        "confidence": pm.confidence if pm else "low",
        "source_hint": pm.source_hint if pm else "not_found",
        "cdn_company_hint": container.org_hint if container else None,
        "cdn_property_hint": container.property_hint if container else None,
        "entry_url": entry or None,
        "notes": (
            "Property name and domains are recovered from the deployed Launch build "
            "(turbine.property). They are not fetched from authenticated Reactor API."
        ),
    }
    return info


def run_tag_scan(
    target: str,
    *,
    timeout: float = 30.0,
    follow_splits: bool = True,
    max_splits: int = 3,
) -> ScanReport:
    report = ScanReport(
        status="failed",
        mode="",
        entry=target,
        notes=[
            "Standalone AEP/Launch Tag Scan demo - Phase 9-aligned, not integrated with TrueMeasure.",
            "Configured interactions include Launch rules, alloy clickCollection, and XDM DE templates.",
            "Not CDP runtime page execution - configuration assessment only.",
        ],
    )

    try:
        kind, value = resolve_input_target(target)
    except ValueError as exc:
        report.errors.append(str(exc))
        return report

    report.mode = kind
    containers: List[ContainerRef] = []
    container_body: Optional[FetchedResource] = None
    split_failures = 0

    try:
        if kind == "local_file":
            container_body = read_local_file(value)
            path_name = Path(value).name
            fake_url = f"file:///{path_name}"
            ref = parse_launch_url(fake_url, source="local_file") or parse_dtm_url(
                fake_url, source="local_file"
            )
            if ref is None:
                ref = ContainerRef(
                    url=container_body.url,
                    library_id="",
                    environment=None,
                    container_type="unknown",
                    source="local_file",
                )
            else:
                ref.url = container_body.url
            containers = [ref]

        elif kind == "container_url":
            ref = parse_launch_url(value) or parse_dtm_url(value)
            if ref is None:
                report.errors.append(
                    f"Not recognized as Launch/DTM container URL: {value}"
                )
                return report
            containers = [ref]
            container_body = fetch_url(value, timeout=timeout)

        else:
            page = fetch_url(value, timeout=timeout)
            containers = discover_containers_in_html(page.body, base_url=page.url)
            if not containers:
                report.errors.append(
                    "No Adobe Launch / DTM container script found in page HTML. "
                    "Pass a direct launch-*.min.js URL or a local container file."
                )
                report.fetch_meta = _fetch_meta(page)
                empty = ParseResult()
                ledger = build_ledger_from_parse(empty, container_ok=False)
                coverage = summarize_coverage(
                    ledger,
                    empty,
                    container_files_checked=0,
                    container_files_failed=1,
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
            primary = containers[0]
            container_body = fetch_url(primary.url, timeout=timeout)

    except Exception as exc:
        report.errors.append(str(exc))
        report.containers = [c.to_dict() for c in containers]
        report.status = "failed"
        return report

    assert container_body is not None
    report.containers = [c.to_dict() for c in containers]
    report.primary_container = containers[0].to_dict() if containers else None
    report.fetch_meta = _fetch_meta(container_body)

    parse_fatal = False
    try:
        parse = parse_adobe_container(container_body.body)
    except Exception as exc:
        parse_fatal = True
        report.errors.append(str(exc))
        parse = ParseResult()

    if follow_splits and parse.split_file_refs and not parse_fatal:
        primary_url = container_body.url
        base_dir = (
            Path(value).expanduser().resolve().parent if kind == "local_file" else None
        )
        merged_body = container_body.body
        fetched_splits = 0
        for ref_finding in parse.split_file_refs[:max_splits]:
            ref = ref_finding.value
            try:
                if base_dir is not None:
                    candidate = base_dir / Path(ref).name
                    if candidate.is_file():
                        chunk = read_local_file(str(candidate))
                    else:
                        continue
                else:
                    chunk_url = _resolve_split_url(primary_url, ref)
                    if urlparse(chunk_url).path == urlparse(primary_url).path:
                        continue
                    chunk = fetch_url(chunk_url, timeout=timeout)
                merged_body += "\n" + chunk.body
                fetched_splits += 1
                report.notes.append(
                    f"Fetched split chunk: {chunk.url} ({chunk.bytes_length} bytes)"
                )
            except Exception as exc:
                split_failures += 1
                report.notes.append(f"Could not fetch split ref '{ref}': {exc}")

        if fetched_splits:
            parse = parse_adobe_container(merged_body)
            parse.limitations.append(
                f"Merged {fetched_splits} referenced chunk(s) into parse input."
            )

    interactions = build_interaction_inventory(parse)
    evidence = correlate_evidence(parse, interactions)
    stats = inventory_counts(interactions)

    ledger = build_ledger_from_parse(parse, container_ok=True)
    for interaction in interactions:
        item = ledger.items.get(interaction.interaction_id)
        if item is not None:
            item.evidence_ids = list(interaction.evidence_ids)
            item.disposition = interaction.disposition
            if interaction.reason_code:
                item.reason_code = interaction.reason_code
        else:
            ledger.record(
                LedgerItem(
                    item_id=interaction.interaction_id,
                    item_type="interaction",
                    label=f"{interaction.rule_name or interaction.interaction_type} [{interaction.subtype}]",
                    disposition=interaction.disposition,
                    confidence=interaction.confidence,
                    reason_code=interaction.reason_code,
                    source_hint=interaction.event_delegate
                    or interaction.event_module
                    or interaction.event_type,
                    evidence_ids=list(interaction.evidence_ids),
                    metadata={
                        "interaction_type": interaction.interaction_type,
                        "event_type": interaction.event_type,
                        "eligible": interaction.eligible,
                    },
                )
            )

    coverage = summarize_coverage(
        ledger,
        parse,
        interactions_discovered=stats["discovered"],
        interactions_eligible=stats["eligible"],
        interactions_skipped=stats["skipped"],
        interactions_ambiguous=stats["ambiguous"],
        interactions_unsupported=stats["unsupported"],
        evidence_links=len(evidence.links),
        container_files_checked=1,
        container_files_failed=split_failures,
    )
    completeness = evaluate_tag_scan_completeness(
        container_found=True,
        parse_fatal=parse_fatal,
        ledger=ledger,
        coverage=coverage,
        validation_ok=_validation_ok(parse),
    )

    report.parse = parse.to_dict()
    primary = containers[0] if containers else None
    report.property_info = _property_info(parse, primary, entry=target)
    report.interactions = [i.to_dict() for i in interactions]
    report.evidence = evidence.to_dict()
    report.ledger = [item.to_dict() for item in ledger.all_items()]
    report.coverage_summary = coverage.to_dict()
    report.completeness = completeness.to_dict()
    report.summary = _build_summary(parse, containers, stats, len(evidence.links))
    report.status = completeness.status

    if evidence.orphan_data_element_refs:
        report.notes.append(
            "Unresolved data-element refs: "
            + ", ".join(f"%{r}%" for r in evidence.orphan_data_element_refs[:10])
        )
    if parse.alloy_config and parse.alloy_config.click_collection_enabled is False:
        report.notes.append(
            "Alloy clickCollectionEnabled is false - automatic linkClicks collection is off."
        )
    if not parse.rule_details and parse.platform_guess in {"aep_websdk", "mixed"}:
        report.notes.append(
            "rules[] is empty - interactions come from alloy auto-collection and/or XDM DE templates."
        )

    return report
