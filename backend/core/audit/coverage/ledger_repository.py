"""Persist runtime coverage ledger rows to audit_scan_* tables (Phase 1 / E1-S2–S3)."""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from core.audit.coverage.ledger import CoverageLedger
from db.query.scan_execution_queries import (
    create_or_get_interaction,
    create_or_get_page,
    update_interaction_result,
    update_page_state,
)
from models.scan_execution import AuditScanJourneyDB

logger = logging.getLogger(__name__)


def url_hash(normalized_url: str) -> str:
    return hashlib.sha256(str(normalized_url or "").encode("utf-8")).hexdigest()


class LedgerRepository:
    """Idempotent DB writes backing ``CoverageLedger`` for Deep/Page runtime scans."""

    def __init__(self, *, audit_id: int, audit_session_id: str) -> None:
        self.audit_id = int(audit_id)
        self.audit_session_id = str(audit_session_id)

    def persist_url_discovered(
        self,
        db: Session,
        *,
        normalized_url: str,
        discovery_sources: Optional[List[str]] = None,
    ) -> None:
        create_or_get_page(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            normalized_url=normalized_url,
            url_hash=url_hash(normalized_url),
            discovery_sources=list(discovery_sources or []),
        )

    def persist_discovery_inventory(
        self,
        db: Session,
        *,
        urls: List[str],
        discovery_source: str = "cdp_bfs",
        orphan_candidates: Optional[List[str]] = None,
        failed_urls: Optional[Dict[str, str]] = None,
        excluded_urls: Optional[Dict[str, str]] = None,
    ) -> Dict[str, int]:
        """Write discovery dispositions to ``audit_scan_pages`` (Phase 3 / G-033)."""
        orphans = {str(u) for u in (orphan_candidates or []) if str(u).strip()}
        failed = {str(k): str(v) for k, v in (failed_urls or {}).items()}
        excluded = {str(k): str(v) for k, v in (excluded_urls or {}).items()}
        written = 0
        for raw in urls:
            url = str(raw or "").strip()
            if not url:
                continue
            sources = [discovery_source]
            if url in orphans:
                sources.append("inventory_seed_orphan")
            self.persist_url_discovered(
                db,
                normalized_url=url,
                discovery_sources=sources,
            )
            if url in failed:
                self.persist_page_result(
                    db,
                    normalized_url=url,
                    state="inaccessible",
                    error_code="discovery_failed",
                    error_message=failed.get(url) or "discovery_failed",
                )
            elif url in excluded:
                self.persist_page_result(
                    db,
                    normalized_url=url,
                    state="policy_excluded",
                    error_code="discovery_excluded",
                    error_message=excluded.get(url) or "excluded",
                )
            written += 1
        return {"pages_written": written, "orphans": len(orphans), "failed": len(failed)}

    def persist_page_result(
        self,
        db: Session,
        *,
        normalized_url: str,
        state: str,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        page = create_or_get_page(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            normalized_url=normalized_url,
            url_hash=url_hash(normalized_url),
        )
        update_page_state(
            db,
            page,
            state=state,
            attempt_count=max(int(page.attempt_count or 0), 1),
            error_code=error_code,
            error_message=error_message,
        )

    def persist_journey_result(
        self,
        db: Session,
        *,
        journey_key: str,
        state: str,
        failure_reason: Optional[str] = None,
    ) -> None:
        statement = select(AuditScanJourneyDB).where(
            AuditScanJourneyDB.audit_id == self.audit_id,
            AuditScanJourneyDB.journey_key == journey_key,
        )
        row = db.exec(statement).first()
        if row is None:
            row = AuditScanJourneyDB(
                audit_id=self.audit_id,
                audit_session_id=self.audit_session_id,
                journey_key=journey_key,
                state=state,
                failure_reason=failure_reason,
            )
        else:
            row.state = state
            row.failure_reason = failure_reason
        db.add(row)
        db.commit()
        db.refresh(row)

    def persist_interaction_discovered(
        self,
        db: Session,
        *,
        page_url: str,
        interaction_filter_key: str,
        locator_fingerprint: str,
        safety_classification: Optional[str] = None,
    ) -> None:
        page = create_or_get_page(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            normalized_url=page_url,
            url_hash=url_hash(page_url),
        )
        create_or_get_interaction(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            page_id=int(page.id),
            interaction_filter_key=interaction_filter_key,
            locator_fingerprint=locator_fingerprint,
            safety_classification=safety_classification,
        )

    def persist_interaction_result(
        self,
        db: Session,
        *,
        page_url: str,
        interaction_filter_key: str,
        locator_fingerprint: str,
        state: str,
        safety_classification: Optional[str] = None,
        skip_reason: Optional[str] = None,
        failure_reason: Optional[str] = None,
        attempted: bool = False,
        executed: bool = False,
        observed: bool = False,
        eligible: bool = True,
        correlated_beacon_ids: Optional[List[str]] = None,
    ) -> None:
        page = create_or_get_page(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            normalized_url=page_url,
            url_hash=url_hash(page_url),
        )
        row = create_or_get_interaction(
            db,
            audit_id=self.audit_id,
            audit_session_id=self.audit_session_id,
            page_id=int(page.id),
            interaction_filter_key=interaction_filter_key,
            locator_fingerprint=locator_fingerprint,
            safety_classification=safety_classification,
        )
        update_interaction_result(
            db,
            row,
            state=state,
            safety_classification=safety_classification,
            skip_reason=skip_reason,
            failure_reason=failure_reason,
            attempted=attempted,
            executed=executed,
            observed=observed,
            eligible=eligible,
            correlated_beacon_ids=correlated_beacon_ids,
        )

    def sync_from_ledger(self, db: Session, ledger: CoverageLedger) -> None:
        snapshot = ledger.snapshot()
        for row in snapshot.urls.values():
            self.persist_url_discovered(
                db,
                normalized_url=row.url,
                discovery_sources=list(row.discovery_sources or []),
            )
            if row.state in {"audited", "failed", "policy_excluded", "inaccessible", "duplicate"}:
                self.persist_page_result(
                    db,
                    normalized_url=row.url,
                    state=row.state,
                    error_code=row.state if row.state != "audited" else None,
                    error_message=row.reason or None,
                )
        for interaction in snapshot.interactions.values():
            page_url = str(getattr(interaction, "page_url", None) or "").strip()
            fingerprint = str(interaction.interaction_id or "").strip()
            if not fingerprint:
                continue
            if not page_url:
                # Skip rows without a page context — slice recorder always supplies page_url.
                continue
            self.persist_interaction_result(
                db,
                page_url=page_url,
                interaction_filter_key=str(interaction.interaction_filter_key or ""),
                locator_fingerprint=fingerprint[:128],
                state=str(interaction.state or "discovered"),
                safety_classification=getattr(interaction, "safety_classification", None),
                skip_reason=interaction.reason
                if interaction.state in {"skipped", "policy_excluded"}
                else None,
                failure_reason=interaction.reason if interaction.state == "failed" else None,
                attempted=bool(interaction.attempted),
                executed=bool(interaction.attempted),
                observed=bool(interaction.observed),
                eligible=bool(interaction.eligible),
                correlated_beacon_ids=list(getattr(interaction, "correlated_beacon_ids", None) or []),
            )
        for journey in snapshot.journeys.values():
            self.persist_journey_result(
                db,
                journey_key=journey.journey_key,
                state=journey.state,
                failure_reason=journey.reason or None,
            )


def sync_ledger_from_audit(ledger: CoverageLedger, audit: Any) -> None:
    """Populate an in-memory ledger from orchestrator technical_details."""
    technical = dict(getattr(audit, "technical_details", None) or {})
    requested = list(technical.get("requested_urls") or [])
    successful = {
        str(url)
        for url in (technical.get("successful_urls") or [])
        if str(url).strip()
    }
    failed = {
        str(url)
        for url in (technical.get("failed_urls") or [])
        if str(url).strip()
    }
    discovery_source = str(technical.get("discovery_source") or "orchestrator")

    if not requested and technical.get("initial_url"):
        requested = [str(technical.get("initial_url"))]

    for url in requested:
        ledger.record_url_discovered(url, discovery_source=discovery_source)
        if url in successful:
            ledger.record_page_result(url, state="audited")
        elif url in failed:
            ledger.record_page_result(
                url,
                state="failed",
                reason=str(technical.get("failed_url_details") or "page_audit_failed"),
            )

    journeys = list(technical.get("journeys") or [])
    for index, journey in enumerate(journeys):
        if not isinstance(journey, dict):
            continue
        key = str(
            journey.get("journey_key")
            or journey.get("name")
            or f"journey-{index + 1}"
        )
        if journey.get("version") and ":" not in key and journey.get("name"):
            key = f"{journey.get('name')}:{journey.get('version')}"
        state = str(journey.get("state") or "").strip().lower()
        reason = str(journey.get("reason") or "").strip()
        if not state:
            if journey.get("executed"):
                status = str(journey.get("status") or "").strip().lower()
                if status == "completed":
                    state = "completed"
                elif status == "failed":
                    state = "failed"
                elif status == "blocked":
                    state = "skipped"
                    reason = reason or "domain_not_allowed"
                else:
                    state = "skipped"
                    reason = reason or "journey_not_executed"
            else:
                state = "skipped"
                reason = reason or "journey_not_executed_phase1"
        ledger.record_journey_result(key, state=state, reason=reason)


def ledger_snapshot_as_dict(ledger: CoverageLedger) -> Dict[str, Any]:
    snap = ledger.snapshot()
    return {
        "urls": [
            {
                "url": row.url,
                "state": row.state,
                "reason": row.reason,
                "discovery_sources": list(row.discovery_sources or []),
            }
            for row in snap.urls.values()
        ],
        "interactions": [
            {
                "interaction_id": row.interaction_id,
                "interaction_filter_key": row.interaction_filter_key,
                "state": row.state,
                "reason": row.reason,
                "eligible": row.eligible,
                "attempted": row.attempted,
                "observed": row.observed,
            }
            for row in snap.interactions.values()
        ],
        "journeys": [
            {
                "journey_key": row.journey_key,
                "state": row.state,
                "reason": row.reason,
            }
            for row in snap.journeys.values()
        ],
    }
