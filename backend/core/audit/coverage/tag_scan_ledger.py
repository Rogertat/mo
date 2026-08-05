"""Tag Scan coverage ledger — records artifact and XDR evidence disposition."""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from core.audit.tag_scan.schemas import (
    AepParseResult,
    DiscoveryResult,
    FetchResult,
    GtmParseResult,
    LaunchParseResult,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.verification_contract import (
    TagScanCoverageSummary,
    TagScanLedgerItem,
    TagScanLedgerItemType,
    TagScanLedgerSnapshot,
    TagScanParseStatus,
    TagScanSkippedItem,
)

_FETCH_FAILED_STATUSES = frozenset({"missing", "auth_required", "inaccessible"})
_ARTIFACT_ITEM_TYPES = frozenset({"container_artifact", "referenced_chunk"})


def _artifact_item_id(url: str) -> str:
    return f"artifact:{url}"


def _xdr_item_id(item: XdrMappingItem, index: int) -> str:
    base = str(item.item_id or item.tracking_event or item.interaction_type or "row").strip()
    if base:
        return f"xdr:{base}:{index}"
    return f"xdr:row:{index}"


def _parse_item_id(platform: str) -> str:
    return f"parse:{platform}"


def _fetch_disposition(status: str) -> tuple[str, str, str]:
    """Map fetch status to ledger disposition, reason_code, reason_message."""
    normalized = str(status or "").strip().lower()
    if normalized == "fetched":
        return "observed", "", ""
    if normalized in _FETCH_FAILED_STATUSES:
        return "failed", normalized, f"Artifact fetch returned status {normalized}"
    if normalized == "skipped":
        return "skipped", "fetch_skipped", "Artifact fetch was skipped"
    return "failed", normalized or "unknown", f"Unknown fetch status: {status!r}"


def _worst_parse_status(*statuses: Optional[str]) -> TagScanParseStatus:
    values = [str(s or "").strip().lower() for s in statuses if s]
    if not values:
        return "failed"
    if any(s == "failed" for s in values):
        return "failed"
    if any(s == "partial" for s in values):
        return "partial"
    return "complete"


class TagScanCoverageLedger:
    """In-memory Tag Scan ledger; persisted as technical_details.tag_scan.ledger."""

    def __init__(self, source_page_url: str) -> None:
        self.source_page_url = str(source_page_url or "").strip()
        self._items: Dict[str, TagScanLedgerItem] = {}
        self._discovered_urls: Set[str] = set()

    @property
    def items(self) -> List[TagScanLedgerItem]:
        return list(self._items.values())

    def _upsert(self, item: TagScanLedgerItem) -> None:
        self._items[item.item_id] = item

    def record_discovery(self, discovery: DiscoveryResult) -> None:
        """Record container artifacts discovered before fetch."""
        for artifact in discovery.artifacts:
            url = str(artifact.artifact_url or "").strip()
            if not url:
                continue
            self._discovered_urls.add(url)
            item_type: TagScanLedgerItemType = "container_artifact"
            if artifact.status in {"signal_only", "ambiguous"}:
                disposition = "skipped"
                reason_code = artifact.status
                reason_message = f"Discovery status: {artifact.status}"
            else:
                disposition = "skipped"
                reason_code = "awaiting_fetch"
                reason_message = "Discovered; fetch not yet attempted"
            self._upsert(
                TagScanLedgerItem(
                    item_id=_artifact_item_id(url),
                    item_type=item_type,
                    platform=str(artifact.platform or ""),
                    source_url=self.source_page_url,
                    artifact_url=url,
                    disposition=disposition,
                    reason_code=reason_code,
                    reason_message=reason_message,
                    metadata={
                        "discovery_method": artifact.discovery_method,
                        "deployment_pattern": artifact.deployment_pattern,
                        "discovery_status": artifact.status,
                    },
                )
            )

    def record_fetch(self, fetch: FetchResult) -> None:
        """Update artifact rows with terminal fetch disposition."""
        fetched_urls = {str(a.url or "").strip() for a in fetch.artifacts}

        for artifact in fetch.artifacts:
            url = str(artifact.url or "").strip()
            if not url:
                continue
            item_type: TagScanLedgerItemType = (
                "container_artifact"
                if url in self._discovered_urls
                else "referenced_chunk"
            )
            disposition, reason_code, reason_message = _fetch_disposition(artifact.status)
            self._upsert(
                TagScanLedgerItem(
                    item_id=_artifact_item_id(url),
                    item_type=item_type,
                    platform=str(artifact.platform or ""),
                    source_url=self.source_page_url,
                    artifact_url=url,
                    disposition=disposition,
                    reason_code=reason_code,
                    reason_message=reason_message or str(artifact.error or ""),
                    metadata={
                        "http_status": artifact.http_status,
                        "content_type": artifact.content_type,
                        "sha256": artifact.sha256,
                        "bytes_length": artifact.bytes_length,
                        "fetched_at": artifact.fetched_at,
                    },
                )
            )

        for url in fetch.skipped_urls:
            normalized = str(url or "").strip()
            if not normalized or normalized in fetched_urls:
                continue
            item_type = (
                "container_artifact"
                if normalized in self._discovered_urls
                else "referenced_chunk"
            )
            self._upsert(
                TagScanLedgerItem(
                    item_id=_artifact_item_id(normalized),
                    item_type=item_type,
                    platform="",
                    source_url=self.source_page_url,
                    artifact_url=normalized,
                    disposition="skipped",
                    reason_code="fetch_limit",
                    reason_message="Artifact fetch skipped due to configured limits",
                )
            )

        for url in self._discovered_urls - fetched_urls - {
            str(u or "").strip() for u in fetch.skipped_urls
        }:
            existing = self._items.get(_artifact_item_id(url))
            if existing is not None and existing.reason_code != "awaiting_fetch":
                continue
            self._upsert(
                TagScanLedgerItem(
                    item_id=_artifact_item_id(url),
                    item_type="container_artifact",
                    platform=existing.platform if existing else "",
                    source_url=self.source_page_url,
                    artifact_url=url,
                    disposition="failed",
                    reason_code="not_fetched",
                    reason_message="Discovered artifact was not fetched",
                    metadata=dict(existing.metadata) if existing else {},
                )
            )

    def record_parse(
        self,
        *,
        parser_platform: Optional[str],
        launch_parse: Optional[LaunchParseResult] = None,
        gtm_parse: Optional[GtmParseResult] = None,
        aep_parse: Optional[AepParseResult] = None,
    ) -> None:
        """Record parser completion rows for the active platform slice."""
        if parser_platform == "launch" and launch_parse is not None:
            self._record_single_parse("launch", launch_parse.parse_status, launch_parse.artifact_url)
        elif parser_platform == "gtm" and gtm_parse is not None:
            self._record_single_parse("gtm", gtm_parse.parse_status, gtm_parse.artifact_url)
        elif parser_platform == "aep" and aep_parse is not None:
            self._record_single_parse(
                "aep",
                aep_parse.parse_status,
                (aep_parse.artifact_urls[0] if aep_parse.artifact_urls else ""),
            )
            if launch_parse is not None:
                self._record_single_parse(
                    "launch",
                    launch_parse.parse_status,
                    launch_parse.artifact_url,
                    metadata={"reused_for_aep": True},
                )

    def _record_single_parse(
        self,
        platform: str,
        parse_status: str,
        artifact_url: str,
        *,
        metadata: Optional[dict] = None,
    ) -> None:
        normalized = str(parse_status or "").strip().lower()
        if normalized == "failed":
            disposition = "failed"
            reason_code = "parse_failed"
            reason_message = f"{platform} parser failed"
        elif normalized == "partial":
            disposition = "observed"
            reason_code = "parse_partial"
            reason_message = f"{platform} parser completed with warnings"
        else:
            disposition = "observed"
            reason_code = ""
            reason_message = ""
        self._upsert(
            TagScanLedgerItem(
                item_id=_parse_item_id(platform),
                item_type="parse_item",
                platform=platform,
                source_url=self.source_page_url,
                artifact_url=str(artifact_url or ""),
                disposition=disposition,
                reason_code=reason_code,
                reason_message=reason_message,
                metadata={"parse_status": normalized, **(metadata or {})},
            )
        )

    def record_mapping(self, mapping: XdrMappingResult) -> None:
        """Record one ledger row per XDR mapping item."""
        for index, item in enumerate(mapping.items or []):
            classification = str(item.classification or "").strip().lower()
            if classification not in {
                "mapped",
                "missing",
                "ambiguous",
                "unsupported",
                "not_applicable",
                "observed",
            }:
                classification = "ambiguous"
            self._upsert(
                TagScanLedgerItem(
                    item_id=_xdr_item_id(item, index),
                    item_type="xdr_expectation",
                    platform=str(item.platform or mapping.platform or ""),
                    source_url=self.source_page_url,
                    disposition=classification,  # type: ignore[arg-type]
                    reason_code=str(item.reason_code or ""),
                    reason_message=str(item.tracking_event or ""),
                    metadata={
                        "interaction_type": item.interaction_type,
                        "tracking_event": item.tracking_event,
                        "confidence": item.confidence,
                        "xdr_item": item.xdr_item,
                    },
                )
            )

    def snapshot(self) -> TagScanLedgerSnapshot:
        return TagScanLedgerSnapshot(items=self.items)

    def build_coverage_summary(
        self,
        discovery: DiscoveryResult,
        *,
        launch_parse: Optional[LaunchParseResult] = None,
        gtm_parse: Optional[GtmParseResult] = None,
        aep_parse: Optional[AepParseResult] = None,
        audit_context: Optional[str] = None,
        draft_blueprint_available: Optional[bool] = None,
        draft_metric_count: Optional[int] = None,
    ) -> dict:
        """Derive contract coverage_summary from ledger rows."""
        from core.platform.display_labels import platforms_for_user_display

        artifact_rows = [
            item for item in self.items if item.item_type in _ARTIFACT_ITEM_TYPES
        ]
        checked = len(artifact_rows) or len(
            [
                artifact
                for artifact in (discovery.artifacts or [])
                if str(artifact.artifact_url or "").strip()
            ]
        )
        fetched = sum(1 for item in artifact_rows if item.disposition == "observed")
        failed = sum(1 for item in artifact_rows if item.disposition == "failed")

        xdr_rows = [item for item in self.items if item.item_type == "xdr_expectation"]
        xdr_counts = {
            "mapped": 0,
            "missing": 0,
            "ambiguous": 0,
            "unsupported": 0,
            "not_applicable": 0,
            "observed": 0,
        }
        for row in xdr_rows:
            key = str(row.disposition or "")
            if key in xdr_counts:
                xdr_counts[key] += 1

        launch_parse = launch_parse or LaunchParseResult(parse_status="failed")
        launch_rules_count = len(launch_parse.rule_details)
        gtm_tags = len(gtm_parse.tag_details) if gtm_parse is not None else None
        aep_signals = len(aep_parse.config_signals) if aep_parse is not None else None
        if gtm_parse is not None or aep_parse is not None:
            launch_rules_found = launch_rules_count if launch_rules_count > 0 else None
        else:
            launch_rules_found = launch_rules_count

        platforms_display = list(discovery.platforms_detected_display or [])
        if not platforms_display:
            platforms_display = platforms_for_user_display(
                discovery.platforms_detected,
                audit_context=audit_context,
            )

        parse_status = _worst_parse_status(
            launch_parse.parse_status if launch_parse else None,
            gtm_parse.parse_status if gtm_parse else None,
            aep_parse.parse_status if aep_parse else None,
        )

        skipped_items: List[TagScanSkippedItem] = []
        for item in artifact_rows:
            if item.disposition not in {"failed", "skipped"}:
                continue
            if item.reason_code == "awaiting_fetch":
                continue
            skipped_items.append(
                TagScanSkippedItem(
                    type=item.item_type,
                    url=item.artifact_url,
                    reason=item.reason_code or item.disposition,
                    message=item.reason_message,
                )
            )

        summary = TagScanCoverageSummary(
            scan_type="tag_scan",
            container_files_checked=checked,
            container_files_fetched=fetched,
            container_files_failed=failed,
            platforms_detected=list(discovery.platforms_detected),
            platforms_detected_display=platforms_display,
            launch_rules_found=launch_rules_found,
            gtm_tags_found=gtm_tags,
            aep_config_signals_found=aep_signals,
            parse_status=parse_status,
            xdr_items_total=len(xdr_rows),
            xdr_items_mapped=xdr_counts["mapped"],
            xdr_items_missing=xdr_counts["missing"],
            xdr_items_ambiguous=xdr_counts["ambiguous"],
            xdr_items_unsupported=xdr_counts["unsupported"],
            xdr_items_observed=xdr_counts["observed"],
            exact_validation_run=False,
            ledger_row_count=len(self.items),
            skipped_items=skipped_items,
            draft_blueprint_available=draft_blueprint_available,
            draft_metric_count=draft_metric_count,
        )
        payload = summary.model_dump()
        # Preserve legacy key used before TS-1 for not_applicable (not in contract model).
        if xdr_counts["not_applicable"]:
            payload["xdr_items_not_applicable"] = xdr_counts["not_applicable"]
        return payload

    @classmethod
    def from_pipeline(
        cls,
        discovery: DiscoveryResult,
        fetch: FetchResult,
        mapping: XdrMappingResult,
        *,
        parser_platform: Optional[str] = None,
        launch_parse: Optional[LaunchParseResult] = None,
        gtm_parse: Optional[GtmParseResult] = None,
        aep_parse: Optional[AepParseResult] = None,
    ) -> TagScanCoverageLedger:
        """Build a ledger from completed pipeline stages (for tests and xdr_mapper)."""
        ledger = cls(discovery.source_page_url)
        ledger.record_discovery(discovery)
        ledger.record_fetch(fetch)
        ledger.record_parse(
            parser_platform=parser_platform,
            launch_parse=launch_parse,
            gtm_parse=gtm_parse,
            aep_parse=aep_parse,
        )
        ledger.record_mapping(mapping)
        return ledger
