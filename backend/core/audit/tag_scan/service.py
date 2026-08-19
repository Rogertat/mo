"""Tag Scan orchestration service."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from core.audit.scan_types import resolve_target_url
from core.audit.coverage.completeness_gate import CompletenessGate
from core.audit.coverage.tag_scan_ledger import TagScanCoverageLedger
from core.audit.tag_scan.adobe_parser import parse_launch_build
from core.audit.tag_scan.aep_parser import parse_aep_deployment
from core.audit.tag_scan.artifact_fetcher import (
    fetch_additional_artifacts,
    fetch_discovered_artifacts,
)
from core.audit.tag_scan.chunk_discovery import discover_referenced_chunks
from core.audit.tag_scan.container_discovery import discover_deployments
from core.audit.tag_scan.gtm_parser import parse_gtm_container
from core.audit.tag_scan.parse_merge import (
    merge_gtm_parse_results,
    merge_launch_parse_results,
)
from core.audit.tag_scan.schemas import (
    AepParseResult,
    DiscoveredArtifact,
    FetchResult,
    GtmParseResult,
    LaunchParseResult,
    TagScanResultPayload,
    XdrMappingResult,
)
from core.audit.tag_scan.exact_validation_adapter import (
    apply_validation_to_coverage_summary,
    resolve_tag_scan_validation,
)
from core.audit.tag_scan.xdr_mapper import (
    build_draft_blueprint_from_parse,
    calculate_tag_scan_health_score,
    load_project_xdr_expectations,
    map_aep_parse_to_xdr,
    map_gtm_parse_to_xdr,
    map_launch_parse_to_xdr,
)
from core.platform.display_labels import (
    format_platforms_for_log,
    parser_platform_label,
    platforms_for_user_display,
)
from core.audit.tag_scan.verification_contract import TagScanGateResult, TagScanValidationResult
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)

_LAUNCH_PLATFORMS = frozenset({"adobe_launch", "adobe_dtm"})
_GTM_PLATFORMS = frozenset({"gtm"})
_AEP_PLATFORMS = frozenset({"aep_launch_hosted", "aep_standalone"})
_EMPTY_COUNTS = {
    "mapped": 0,
    "missing": 0,
    "ambiguous": 0,
    "unsupported": 0,
    "not_applicable": 0,
    "observed": 0,
}


def _new_successful_fetches(
    before: FetchResult,
    after: FetchResult,
) -> List[str]:
    prior = {item.url for item in before.artifacts if item.status == "fetched"}
    return [
        item.url
        for item in after.artifacts
        if item.status == "fetched" and item.url not in prior
    ]


def _log_referenced_chunks(
    audit_logger: Any,
    target_url: str,
    extra: List[DiscoveredArtifact],
    merged_fetch: FetchResult,
    new_ok: List[str],
) -> None:
    from core.audit.deep_scan.durable_crawl_log import log_durable_event

    log_durable_event(
        audit_logger,
        (
            f"Tag Scan referenced chunks fetched={len(new_ok)}/"
            f"{len(extra)}"
        ),
        data={
            "phase": "tag_scan_referenced_chunks",
            "attempted": len(extra),
            "fetched": len(new_ok),
            "urls": list(new_ok)[:20],
            "skipped": list(merged_fetch.skipped_urls or [])[:20],
        },
        url=target_url,
    )


class TagScanService:
    """Tag Scan execution path (Launch, GTM, and AEP Web SDK platform slices)."""

    async def run_tag_scan(
        self,
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        *,
        actor_user_id: Optional[int] = None,
        actor_email: Optional[str] = None,
        interaction_scope: Optional[List[str]] = None,
        show_infrastructure_issues: bool = False,
        enable_cdp_fallback: bool = True,
        crawl_log: Optional[Any] = None,
    ) -> TagScanResultPayload:
        _ = (
            actor_user_id,
            actor_email,
            interaction_scope,
            show_infrastructure_issues,
        )
        target_url = resolve_target_url(request)
        logger.info(
            "Tag Scan starting for audit_session_id=%s url=%s",
            audit_session_id,
            target_url,
        )

        # Prefer the orchestrator crawl logger (one file per session under
        # logs/main/<adobe|gtm|aep>_crawl/). Fall back for in-process runs.
        from core.audit.deep_scan.durable_crawl_log import log_durable_event
        from core.audit.logger import AuditLogger
        from core.platform.ids import normalize_platform_id

        audit_type_normalized = normalize_platform_id(
            getattr(request, "audit_type", None) or "launch"
        )
        audit_logger = crawl_log or AuditLogger(
            audit_session_id,
            getattr(request, "project_id", None),
            audit_type=audit_type_normalized,
        )
        log_durable_event(
            audit_logger,
            f"Tag Scan starting url={target_url} audit_type={audit_type_normalized}",
            data={
                "phase": "tag_scan_start",
                "audit_id": audit_id,
                "entry_url": target_url,
                "audit_type": audit_type_normalized,
                "cdp_fallback": bool(enable_cdp_fallback),
            },
            url=target_url,
        )

        from core.audit.workflow_timing import STAGE_AUDIT, AuditWorkflowTiming

        timing = AuditWorkflowTiming(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
        )
        timing.start_workflow()
        timing.start_stage(STAGE_AUDIT)

        try:
            preferred_platform = self._normalize_requested_platform(
                getattr(request, "audit_type", None)
            )
            required_platforms = self._required_discovery_platforms(preferred_platform)
            discovery = await discover_deployments(
                target_url,
                enable_cdp_fallback=enable_cdp_fallback,
                required_platforms=required_platforms,
            )
            ledger = TagScanCoverageLedger(discovery.source_page_url)
            ledger.record_discovery(discovery)
            log_durable_event(
                audit_logger,
                (
                    f"Tag Scan discovery done platforms="
                    f"{format_platforms_for_log(discovery.platforms_detected, audit_context=preferred_platform)} "
                    f"artifacts={len(discovery.artifacts or [])} "
                    f"source={discovery.source_page_url}"
                ),
                data={
                    "phase": "tag_scan_discovery",
                    "platforms_detected": list(discovery.platforms_detected or []),
                    "artifact_count": len(discovery.artifacts or []),
                    "artifact_urls": [
                        getattr(a, "url", None) for a in (discovery.artifacts or [])[:20]
                    ],
                    "source_page_url": discovery.source_page_url,
                    "discovery_method": discovery.discovery_method,
                },
                url=target_url,
            )

            fetch_result = await fetch_discovered_artifacts(discovery)
            ledger.record_fetch(fetch_result)
            fetched_ok = [
                a
                for a in (fetch_result.artifacts or [])
                if getattr(a, "status", None) == "fetched"
            ]
            log_durable_event(
                audit_logger,
                (
                    f"Tag Scan fetch done fetched={len(fetched_ok)}/"
                    f"{len(fetch_result.artifacts or [])}"
                ),
                data={
                    "phase": "tag_scan_fetch",
                    "fetched": len(fetched_ok),
                    "total": len(fetch_result.artifacts or []),
                    "statuses": [
                        {
                            "platform": getattr(a, "platform", None),
                            "status": getattr(a, "status", None),
                            "url": getattr(a, "url", None),
                        }
                        for a in (fetch_result.artifacts or [])[:20]
                    ],
                },
                url=target_url,
            )
            parser_platform = self._select_parser_platform(
                discovery,
                preferred=preferred_platform,
            )
            display_context = preferred_platform or parser_platform
            discovery = discovery.model_copy(
                update={
                    "platforms_detected_display": platforms_for_user_display(
                        discovery.platforms_detected,
                        audit_context=display_context,
                    ),
                }
            )
            logger.info(
                "Tag Scan platform selected=%s preferred=%s discovered=%s",
                parser_platform_label(parser_platform),
                parser_platform_label(preferred_platform)
                if preferred_platform
                else preferred_platform,
                format_platforms_for_log(
                    discovery.platforms_detected,
                    audit_context=display_context,
                ),
            )
            log_durable_event(
                audit_logger,
                (
                    f"Tag Scan platform selected="
                    f"{parser_platform_label(parser_platform)} "
                    f"preferred={parser_platform_label(preferred_platform) if preferred_platform else preferred_platform} "
                    f"discovered={format_platforms_for_log(discovery.platforms_detected, audit_context=display_context)}"
                ),
                data={
                    "phase": "tag_scan_platform_selected",
                    "parser_platform": parser_platform,
                    "preferred_platform": preferred_platform,
                    "platforms_detected": list(discovery.platforms_detected or []),
                },
                url=target_url,
            )
            launch_parse, gtm_parse, aep_parse = self._parse_platform_artifacts(
                discovery,
                fetch_result,
                parser_platform,
            )
            fetch_result, launch_parse, gtm_parse, aep_parse = (
                await self._enrich_with_referenced_chunks(
                    discovery,
                    fetch_result,
                    parser_platform,
                    launch_parse,
                    gtm_parse,
                    aep_parse,
                    ledger,
                    audit_logger,
                    target_url,
                )
            )
            ledger.record_parse(
                parser_platform=parser_platform,
                launch_parse=launch_parse,
                gtm_parse=gtm_parse,
                aep_parse=aep_parse,
            )
            try:
                from core.jobs.audit_worker_trace import (
                    log_platform_scan_result,
                    summarize_tag_parse,
                )

                canonical = {
                    "launch": "launch",
                    "gtm": "gtm",
                    "aep": "aep_websdk",
                }.get(str(parser_platform or ""), str(parser_platform or "launch"))
                parse_summary = summarize_tag_parse(
                    platform=str(parser_platform or "launch"),
                    launch_parse=launch_parse,
                    gtm_parse=gtm_parse,
                    aep_parse=aep_parse,
                )
                parse_status = str(parse_summary.get("parse_status") or "missing")
                log_platform_scan_result(
                    platform=canonical,
                    status="ok" if parse_status not in {"failed", "missing"} else "failed",
                    audit_session_id=audit_session_id,
                    audit_id=audit_id,
                    scan_type="tag_scan",
                    summary=parse_summary,
                )
            except Exception as platform_log_exc:
                logger.debug(
                    "tag platform_scan_result log skipped: %s", platform_log_exc
                )
            log_durable_event(
                audit_logger,
                f"Tag Scan parse done platform={parser_platform_label(parser_platform)}",
                data={
                    "phase": "tag_scan_parse",
                    "parser_platform": parser_platform,
                    "launch_parsed": launch_parse is not None,
                    "gtm_parsed": gtm_parse is not None,
                    "aep_parsed": aep_parse is not None,
                },
                url=target_url,
            )

            from database import get_db_session

            with get_db_session() as session:
                expectations = load_project_xdr_expectations(
                    session,
                    request.project_id,
                    platform=parser_platform or "launch",
                )

            mapping, tag_scan_status = self._build_mapping(
                parser_platform,
                launch_parse,
                gtm_parse,
                aep_parse,
                expectations,
            )
            ledger.record_mapping(mapping)
            log_durable_event(
                audit_logger,
                (
                    f"Tag Scan mapping done status={tag_scan_status} "
                    f"mapped={mapping.counts.get('mapped', 0)} "
                    f"missing={mapping.counts.get('missing', 0)} "
                    f"observed={mapping.counts.get('observed', 0)}"
                ),
                data={
                    "phase": "tag_scan_mapping",
                    "tag_scan_status": tag_scan_status,
                    "counts": dict(mapping.counts or {}),
                    "item_count": len(mapping.items or []),
                },
                url=target_url,
            )

            draft_blueprint = None
            draft_blueprint_available = None
            draft_metric_count = None
            no_xdr = any(
                item.reason_code == "no_xdr_expectations" for item in mapping.items
            )
            if no_xdr:
                draft_blueprint = build_draft_blueprint_from_parse(
                    platform=parser_platform or "launch",
                    launch_parse=launch_parse,
                    gtm_parse=gtm_parse,
                    aep_parse=aep_parse,
                    project_title=str(getattr(request, "project_name", "") or ""),
                    project_domain=str(target_url or ""),
                )
                if draft_blueprint is not None:
                    draft_blueprint_available = True
                    draft_metric_count = int(
                        (draft_blueprint.get("draft_meta") or {}).get("metric_count")
                        or 0
                    )

            (
                coverage_summary,
                validation_result,
                gate_result,
                completeness_status,
                validation_status,
                ledger_snapshot,
            ) = self._build_verification_outcomes(
                ledger=ledger,
                discovery=discovery,
                fetch_result=fetch_result,
                mapping=mapping,
                tag_scan_status=tag_scan_status,
                parser_platform=parser_platform,
                launch_parse=launch_parse,
                gtm_parse=gtm_parse,
                aep_parse=aep_parse,
                audit_session_id=audit_session_id,
                display_context=display_context,
                draft_blueprint_available=draft_blueprint_available,
                draft_metric_count=draft_metric_count,
            )

            payload = TagScanResultPayload(
                discovery=discovery,
                fetch=self._strip_fetch_bodies(fetch_result),
                tag_scan_status=tag_scan_status,
                parse={
                    "adobe_launch": (
                        launch_parse.model_dump() if launch_parse is not None else None
                    ),
                    "gtm": gtm_parse.model_dump() if gtm_parse is not None else None,
                    "aep_websdk": aep_parse.model_dump() if aep_parse is not None else None,
                },
                mapping=mapping,
                coverage_summary=coverage_summary,
                completeness_status=completeness_status,
                validation_status=validation_status,
                draft_blueprint=draft_blueprint,
                ledger=ledger_snapshot,
                completeness_gate=gate_result,
                validation=validation_result,
            )

            self._persist_result(
                audit_id,
                payload,
                mapping=mapping,
                coverage_summary=coverage_summary,
                completeness_status=completeness_status,
                validation_status=validation_status,
                parser_platform=parser_platform,
                validation_result=validation_result,
                gate_result=gate_result,
            )
            log_durable_event(
                audit_logger,
                (
                    f"Tag Scan completed status={tag_scan_status} "
                    f"completeness={completeness_status} "
                    f"validation={validation_status}"
                ),
                data={
                    "phase": "tag_scan_completed",
                    "tag_scan_status": tag_scan_status,
                    "completeness_status": completeness_status,
                    "validation_status": validation_status,
                    "parser_platform": parser_platform,
                    "mapping_counts": dict(mapping.counts or {}),
                },
                url=target_url,
            )
            return payload
        finally:
            if timing.is_stage_open():
                timing.end_stage(timing.open_stage_name())
            timing.finalize_total(includes_auto_heal=False)
            try:
                timing.persist()
                timing.log_metrics(logger)
            except Exception as timing_error:
                logger.warning(
                    "Failed to persist tag scan timing metrics: %s",
                    timing_error,
                )

    def _normalize_requested_platform(self, audit_type: Optional[str]) -> Optional[str]:
        value = str(audit_type or "").strip().lower().replace("-", "_").replace(" ", "_")
        if not value:
            return None
        if value in {"gtm", "google_tag_manager"}:
            return "gtm"
        if value in {
            "aep",
            "aep_websdk",
            "adobe_aep",
            "adobe_experience_platform",
            "experience_platform",
        }:
            return "aep"
        if value in {
            "launch",
            "adobe_launch",
            "adobe_dtm",
            "adobe_analytics",
            "aa",
        }:
            return "launch"
        return None

    def _required_discovery_platforms(
        self, preferred: Optional[str]
    ) -> Optional[set[str]]:
        if preferred == "gtm":
            return {"gtm"}
        if preferred == "aep":
            return {"aep_launch_hosted", "aep_standalone"}
        return None

    def _select_parser_platform(
        self,
        discovery,
        *,
        preferred: Optional[str] = None,
    ) -> Optional[str]:
        platforms = set(discovery.platforms_detected or [])
        artifact_platforms = {artifact.platform for artifact in discovery.artifacts}
        platforms.update(artifact_platforms)

        if preferred == "gtm" and (platforms & _GTM_PLATFORMS):
            return "gtm"
        if preferred == "aep":
            if platforms & _AEP_PLATFORMS or platforms & _LAUNCH_PLATFORMS:
                return "aep"

        if platforms & _AEP_PLATFORMS:
            return "aep"

        if preferred == "launch" and (platforms & _LAUNCH_PLATFORMS):
            return "launch"
        if platforms & _LAUNCH_PLATFORMS:
            return "launch"
        if platforms & _GTM_PLATFORMS:
            return "gtm"
        return preferred

    def _build_verification_outcomes(
        self,
        *,
        ledger: TagScanCoverageLedger,
        discovery,
        fetch_result,
        mapping: XdrMappingResult,
        tag_scan_status: str,
        parser_platform: Optional[str],
        launch_parse: Optional[LaunchParseResult],
        gtm_parse: Optional[GtmParseResult],
        aep_parse: Optional[AepParseResult],
        audit_session_id: str,
        display_context: Optional[str],
        draft_blueprint_available: Optional[bool],
        draft_metric_count: Optional[int],
    ) -> Tuple[Dict[str, Any], TagScanValidationResult, TagScanGateResult, str, str, Any]:
        """Assemble coverage summary, validation, and completeness gate (TS-5)."""
        platform = parser_platform or "launch"
        coverage_summary = ledger.build_coverage_summary(
            discovery,
            launch_parse=launch_parse,
            gtm_parse=gtm_parse,
            aep_parse=aep_parse,
            audit_context=display_context,
            draft_blueprint_available=draft_blueprint_available,
            draft_metric_count=draft_metric_count,
        )
        validation_result = resolve_tag_scan_validation(
            mapping,
            tag_scan_status=tag_scan_status,
            platform=platform,
            launch_parse=launch_parse,
            gtm_parse=gtm_parse,
            aep_parse=aep_parse,
            audit_session_id=audit_session_id,
        )
        coverage_summary = apply_validation_to_coverage_summary(
            coverage_summary,
            validation_result,
        )
        ledger_snapshot = ledger.snapshot()
        gate_result = CompletenessGate.evaluate_tag_scan(
            ledger_snapshot,
            discovery,
            fetch_result,
            mapping,
            platform=platform,
            launch_parse=launch_parse,
            gtm_parse=gtm_parse,
            aep_parse=aep_parse,
        )
        return (
            coverage_summary,
            validation_result,
            gate_result,
            gate_result.status,
            validation_result.validation_status,
            ledger_snapshot,
        )

    def _parse_platform_artifacts(
        self,
        discovery,
        fetch_result,
        parser_platform: Optional[str],
    ) -> Tuple[Optional[LaunchParseResult], Optional[GtmParseResult], Optional[AepParseResult]]:
        launch_parse: Optional[LaunchParseResult] = None
        gtm_parse: Optional[GtmParseResult] = None
        aep_parse: Optional[AepParseResult] = None

        if parser_platform == "aep":
            launch_parse = self._parse_launch_artifacts(fetch_result)
            aep_parse = parse_aep_deployment(
                discovery=discovery,
                fetch_result=fetch_result,
                launch_parse=launch_parse,
            )
        elif parser_platform == "launch":
            launch_parse = self._parse_launch_artifacts(fetch_result)
        elif parser_platform == "gtm":
            gtm_parse = self._parse_gtm_artifacts(fetch_result)
        return launch_parse, gtm_parse, aep_parse

    async def _enrich_with_referenced_chunks(
        self,
        discovery,
        fetch_result,
        parser_platform: Optional[str],
        launch_parse: Optional[LaunchParseResult],
        gtm_parse: Optional[GtmParseResult],
        aep_parse: Optional[AepParseResult],
        ledger: TagScanCoverageLedger,
        audit_logger: Any,
        target_url: str,
    ) -> Tuple[
        FetchResult,
        Optional[LaunchParseResult],
        Optional[GtmParseResult],
        Optional[AepParseResult],
    ]:
        extra = discover_referenced_chunks(discovery, fetch_result)
        if not extra:
            return fetch_result, launch_parse, gtm_parse, aep_parse

        merged_fetch = await fetch_additional_artifacts(extra, fetch_result)
        new_ok = _new_successful_fetches(fetch_result, merged_fetch)
        _log_referenced_chunks(
            audit_logger,
            target_url,
            extra,
            merged_fetch,
            new_ok,
        )
        if not new_ok:
            return fetch_result, launch_parse, gtm_parse, aep_parse

        ledger.record_fetch(merged_fetch)
        launch_parse, gtm_parse, aep_parse = self._parse_platform_artifacts(
            discovery,
            merged_fetch,
            parser_platform,
        )
        return merged_fetch, launch_parse, gtm_parse, aep_parse

    def _build_mapping(
        self,
        parser_platform: Optional[str],
        launch_parse: Optional[LaunchParseResult],
        gtm_parse: Optional[GtmParseResult],
        aep_parse: Optional[AepParseResult],
        expectations: list[dict],
    ) -> Tuple[XdrMappingResult, str]:
        if parser_platform == "aep" and aep_parse is not None:
            mapping = map_aep_parse_to_xdr(aep_parse, expectations, platform="aep")
            return mapping, "aep_assessment_complete"
        if parser_platform == "gtm" and gtm_parse is not None:
            mapping = map_gtm_parse_to_xdr(gtm_parse, expectations, platform="gtm")
            return mapping, "gtm_assessment_complete"
        if parser_platform == "launch" and launch_parse is not None:
            mapping = map_launch_parse_to_xdr(launch_parse, expectations, platform="launch")
            return mapping, "launch_assessment_complete"

        empty_platform = parser_platform or "launch"
        return (
            XdrMappingResult(platform=empty_platform, items=[], counts=dict(_EMPTY_COUNTS)),
            f"{empty_platform}_assessment_failed",
        )

    def _parse_launch_artifacts(self, fetch_result) -> Optional[LaunchParseResult]:
        results: List[LaunchParseResult] = []
        for artifact in fetch_result.artifacts:
            if artifact.platform not in _LAUNCH_PLATFORMS:
                continue
            if artifact.status != "fetched" or not artifact.body:
                continue
            results.append(parse_launch_build(artifact.body, artifact_url=artifact.url))
        if not results:
            return None
        return merge_launch_parse_results(results)

    def _parse_gtm_artifacts(self, fetch_result) -> Optional[GtmParseResult]:
        results: List[GtmParseResult] = []
        for artifact in fetch_result.artifacts:
            if artifact.platform not in _GTM_PLATFORMS:
                continue
            if artifact.status != "fetched" or not artifact.body:
                continue
            results.append(parse_gtm_container(artifact.body, artifact_url=artifact.url))
        if not results:
            return None
        return merge_gtm_parse_results(results)

    def _strip_fetch_bodies(self, fetch_result):
        sanitized = fetch_result.model_copy(deep=True)
        for artifact in sanitized.artifacts:
            artifact.body = None
        return sanitized

    def _payload_for_persistence(self, payload: TagScanResultPayload) -> Dict[str, Any]:
        data = payload.model_dump()
        for artifact in data.get("fetch", {}).get("artifacts", []):
            artifact.pop("body", None)
        if payload.ledger is not None:
            data["ledger"] = payload.ledger.model_dump()
        if payload.completeness_gate is not None:
            data["completeness_gate"] = payload.completeness_gate.model_dump()
        if payload.validation is not None:
            data["validation"] = payload.validation.model_dump()
        return data

    def _persist_result(
        self,
        audit_id: int,
        payload: TagScanResultPayload,
        *,
        mapping: XdrMappingResult,
        coverage_summary: Dict[str, Any],
        completeness_status: str,
        validation_status: str,
        parser_platform: Optional[str],
        validation_result: Optional[TagScanValidationResult] = None,
        gate_result: Optional[TagScanGateResult] = None,
    ) -> None:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                return

            from sqlalchemy.orm.attributes import flag_modified

            from core.platform.ids import (
                ensure_platform_fields_on_technical_details,
                normalize_platform_id,
            )

            technical_details = dict(audit.technical_details or {})
            technical_details["scan_type"] = "tag_scan"
            technical_details["tag_scan"] = self._payload_for_persistence(payload)
            technical_details["tag_scan_status"] = payload.tag_scan_status
            # Same platform ids as Manual Diagnose (launch | gtm | aep_websdk).
            # Prefer parser/mapping first so scheduled in-process runs never look like Launch.
            persisted_platform = normalize_platform_id(
                parser_platform
                or getattr(payload.mapping, "platform", None)
                or technical_details.get("audit_type")
                or "launch"
            )
            technical_details["audit_type"] = persisted_platform
            technical_details["platforms"] = [persisted_platform]
            technical_details = ensure_platform_fields_on_technical_details(
                technical_details, default=persisted_platform
            )

            evidence_summary = dict(audit.evidence_summary or {})
            evidence_summary["scan_type"] = "tag_scan"
            evidence_summary["completeness_status"] = completeness_status
            evidence_summary["validation_status"] = validation_status
            evidence_summary["coverage_summary"] = coverage_summary
            if validation_result is not None:
                evidence_summary["exact_validation_run"] = validation_result.exact_validation_run
                evidence_summary["exact_validation_pass"] = validation_result.exact_validation_pass
                if validation_result.issues:
                    evidence_summary["validation_issue_count"] = len(validation_result.issues)
            if gate_result is not None:
                evidence_summary["completeness_reason_codes"] = list(gate_result.reason_codes or [])

            mapped = mapping.counts.get("mapped", 0)
            missing = mapping.counts.get("missing", 0)
            unsupported = mapping.counts.get("unsupported", 0)
            observed = mapping.counts.get("observed", 0)
            platform_label = parser_platform_label(parser_platform)
            no_xdr = any(
                item.reason_code == "no_xdr_expectations" for item in mapping.items
            )
            draft_available = bool(
                isinstance(payload.draft_blueprint, dict)
                and payload.draft_blueprint.get("goals")
            )
            if no_xdr:
                evidence_summary["tag_scan_disclaimer"] = (
                    "No XDR blueprint is configured for this project. "
                    "Showing deployed container inventory only — not mapping errors. "
                    "Save the draft blueprint from Tag Scan (or Define Goals), then "
                    "re-run Tag Scan to classify mapped vs missing items."
                )
                observed_count = observed or unsupported
                draft_hint = (
                    f" A draft blueprint with "
                    f"{int((payload.draft_blueprint or {}).get('draft_meta', {}).get('metric_count') or observed_count)} "
                    "metric(s) is available to review and save."
                    if draft_available
                    else ""
                )
                audit.recommendations = [
                    (
                        f"Tag Scan {platform_label} recovered "
                        f"{observed_count} observed configuration item(s) without XDR "
                        f"expectations.{draft_hint} Configure or save project complete "
                        "details, then re-run Tag Scan for mapped vs missing classification."
                    )
                ]
            else:
                evidence_summary["tag_scan_disclaimer"] = (
                    "Configuration assessment only — does not prove tags fired on live pages."
                )
                recommendations = [
                    (
                        f"Tag Scan {platform_label} assessment complete: "
                        f"{mapped} XDR item(s) mapped, {missing} missing. "
                        "This is a deployed-container configuration assessment, "
                        "not runtime firing proof."
                    )
                ]
                if validation_result is not None and validation_result.validation_status == "issues_found":
                    issue_count = len(validation_result.issues)
                    recommendations.append(
                        (
                            f"Tag Scan validation found {issue_count} configuration issue(s) "
                            "against XDR expectations. Review missing, ambiguous, or weakly "
                            "supported mappings in the configuration assessment."
                        )
                    )
                elif validation_result is not None and validation_result.validation_status == "failed":
                    recommendations.append(
                        "Tag Scan validation could not be completed due to an internal error. "
                        "Re-run Tag Scan or contact support if this persists."
                    )
                audit.recommendations = recommendations

            score_snapshot = calculate_tag_scan_health_score(mapping)
            health_score = int(score_snapshot.get("health_score", 0) or 0)
            evidence_summary["coverage_rate"] = health_score
            evidence_summary["data_quality"] = health_score
            category_scores = score_snapshot.get("category_scores") or {}
            if isinstance(category_scores, dict) and category_scores:
                evidence_summary["category_scores"] = category_scores
            else:
                evidence_summary["category_scores"] = {
                    "Tag Presence Audit": health_score,
                }

            audit.evidence_summary = evidence_summary
            if isinstance(score_snapshot.get("category_breakdown"), dict):
                technical_details["category_breakdown"] = score_snapshot[
                    "category_breakdown"
                ]
            audit.technical_details = technical_details
            flag_modified(audit, "technical_details")
            flag_modified(audit, "evidence_summary")
            audit.health_score = health_score
            audit.total_scenarios = int(score_snapshot.get("total_scenarios", 0) or 0)
            audit.passed_scenarios = int(score_snapshot.get("passed_scenarios", 0) or 0)
            audit.failed_scenarios = int(score_snapshot.get("failed_scenarios", 0) or 0)
            audit.warning_scenarios = int(score_snapshot.get("warning_scenarios", 0) or 0)

            # Pipeline failure stays FAIL; otherwise use Page/Deep score bands.
            if completeness_status == "failed":
                audit.overall_status = "FAIL"
            else:
                from core.audit.scoring import overall_status_from_weighted_score

                audit.overall_status = overall_status_from_weighted_score(health_score)

            session.add(audit)
            session.commit()
            try:
                from core.audit.aggregation.runtime_finish import after_terminal_persist

                after_terminal_persist(
                    audit,
                    status=str(audit.overall_status or ""),
                    extra={"scan_type": "tag_scan", "completeness_status": completeness_status},
                )
            except Exception as log_exc:
                logger.debug("tag_scan result_persisted log skipped: %s", log_exc)
