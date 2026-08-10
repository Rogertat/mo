"""Runtime Deep/Page scan session: ledger, DB persistence, and gated finish (Phase 1)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.audit.coverage.completeness_gate import (
    evaluate_deep_scan_gate,
    evaluate_page_scan_gate,
)
from core.audit.coverage.ledger import CoverageLedger
from core.audit.coverage.ledger_repository import (
    LedgerRepository,
    ledger_snapshot_as_dict,
    sync_ledger_from_audit,
)
from core.audit.coverage.stamp import coverage_counts_from_audit
from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE

logger = logging.getLogger(__name__)


class RuntimeScanSession:
    """In-memory coverage ledger with optional DB persistence for Deep/Page scans."""

    def __init__(
        self,
        *,
        audit_id: int,
        audit_session_id: str,
        scan_type: str,
        persist_db: bool = True,
    ) -> None:
        self.audit_id = int(audit_id)
        self.audit_session_id = str(audit_session_id)
        self.scan_type = scan_type
        self.ledger = CoverageLedger(scan_type=scan_type)
        self.repository = (
            LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
            if persist_db
            else None
        )

    def record_declared_urls(
        self,
        urls: List[str],
        *,
        discovery_source: str = "request",
    ) -> None:
        for url in urls:
            if not str(url).strip():
                continue
            self.ledger.record_url_discovered(url, discovery_source=discovery_source)
            if self.repository is not None:
                try:
                    from database import get_db_session

                    with get_db_session() as session:
                        self.repository.persist_url_discovered(
                            session,
                            normalized_url=url,
                            discovery_sources=[discovery_source],
                        )
                except Exception as exc:
                    logger.warning("Failed to persist declared URL %s: %s", url, exc)

    def stamp_request_metadata(
        self,
        *,
        journeys: Optional[List[dict]] = None,
        inventory_seeds: Optional[List[str]] = None,
        discovery_source: Optional[str] = None,
    ) -> None:
        try:
            from sqlalchemy.orm.attributes import flag_modified
            from sqlmodel import select

            from database import get_db_session
            from models import AnalyticsPresenceAuditDB

            with get_db_session() as session:
                audit = session.get(AnalyticsPresenceAuditDB, self.audit_id)
                if audit is None:
                    audit = session.exec(
                        select(AnalyticsPresenceAuditDB).where(
                            AnalyticsPresenceAuditDB.audit_session_id == self.audit_session_id
                        )
                    ).first()
                if audit is None:
                    return
                technical = dict(audit.technical_details or {})
                technical["scan_type"] = self.scan_type
                if journeys is not None:
                    technical["journeys"] = list(journeys)
                if inventory_seeds is not None:
                    technical["inventory_seeds"] = list(inventory_seeds)
                if discovery_source:
                    technical["discovery_source"] = discovery_source
                audit.technical_details = technical
                flag_modified(audit, "technical_details")
                session.add(audit)
                session.commit()
        except Exception as exc:
            logger.warning("Failed to stamp request metadata: %s", exc)

    def finish(
        self,
        *,
        project_id: Optional[int] = None,
        run_verification: bool = False,
        emit_websocket: bool = True,
        frontier_empty: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """Sync ledger, optionally run Phase 6 verification spine, apply gate, persist."""
        if run_verification:
            try:
                from core.audit.aggregation.runtime_finish import (
                    run_finish_runtime_verification,
                )

                # Keep ledger DB sync before verification.
                self._sync_ledger_only()
                return run_finish_runtime_verification(
                    audit_id=self.audit_id,
                    audit_session_id=self.audit_session_id,
                    scan_type=self.scan_type,
                    project_id=int(project_id or 0),
                    run_ev=True,
                    emit_websocket=emit_websocket,
                    frontier_empty=frontier_empty,
                )
            except Exception as exc:
                logger.warning(
                    "Verification finish failed for %s; falling back to coverage-only: %s",
                    self.audit_session_id,
                    exc,
                )

        try:
            from sqlalchemy.orm.attributes import flag_modified
            from sqlmodel import select

            from database import get_db_session
            from models import AnalyticsPresenceAuditDB

            with get_db_session() as session:
                audit = session.get(AnalyticsPresenceAuditDB, self.audit_id)
                if audit is None:
                    audit = session.exec(
                        select(AnalyticsPresenceAuditDB).where(
                            AnalyticsPresenceAuditDB.audit_session_id == self.audit_session_id
                        )
                    ).first()
                if audit is None:
                    return None

                sync_ledger_from_audit(self.ledger, audit)
                if self.repository is not None:
                    self.repository.sync_from_ledger(session, self.ledger)

                coverage = self._build_coverage_summary(audit)
                gate = self._evaluate_gate(coverage)
                completeness_status = str(gate.get("status") or coverage.get("completeness_status"))

                coverage["completeness_status"] = completeness_status
                coverage["completeness_gate"] = {
                    "reason_code": gate.get("reason_code"),
                    "user_message": gate.get("user_message"),
                    "technical_details": gate.get("technical_details") or {},
                }

                technical_details = dict(audit.technical_details or {})
                technical_details["scan_type"] = self.scan_type
                technical_details["coverage_summary"] = coverage
                technical_details["coverage_ledger"] = ledger_snapshot_as_dict(self.ledger)
                audit.technical_details = technical_details
                flag_modified(audit, "technical_details")

                evidence_summary = dict(audit.evidence_summary or {})
                evidence_summary["scan_type"] = self.scan_type
                evidence_summary["coverage_summary"] = coverage
                evidence_summary["completeness_status"] = completeness_status
                evidence_summary.setdefault(
                    "validation_status",
                    coverage.get("validation_status") or "not_run",
                )
                evidence_summary.setdefault(
                    "exact_validation_run",
                    bool(coverage.get("exact_validation_run")),
                )
                evidence_summary.setdefault("exact_validation_pass", None)
                from core.audit.coverage.stamp import apply_classic_page_count_fields

                apply_classic_page_count_fields(
                    evidence_summary,
                    declared=int(coverage.get("urls_declared") or 0),
                    checked=int(coverage.get("urls_checked") or coverage.get("urls_completed") or 0),
                    failed=int(coverage.get("urls_failed") or 0),
                )
                evidence_summary.pop("live_partial", None)
                audit.evidence_summary = evidence_summary
                flag_modified(audit, "evidence_summary")
                technical_details = dict(getattr(audit, "technical_details", None) or {})
                if technical_details.pop("live_partial", None) is not None:
                    audit.technical_details = technical_details
                    flag_modified(audit, "technical_details")

                from core.audit.aggregation.runtime_finish import (
                    apply_terminal_audit_fields,
                    build_audit_data_from_row,
                    persist_finish_scenario_rows,
                )

                finish_data = build_audit_data_from_row(audit, session=session)
                terminal = apply_terminal_audit_fields(
                    audit,
                    scenarios=finish_data.get("scenario_results") or [],
                    completeness_status=completeness_status,
                )
                if getattr(audit, "technical_details", None):
                    flag_modified(audit, "technical_details")
                if getattr(audit, "evidence_summary", None):
                    flag_modified(audit, "evidence_summary")
                if not terminal.get("skipped"):
                    try:
                        persist_finish_scenario_rows(
                            session,
                            audit_id=int(audit.id),
                            scenarios=finish_data.get("scenario_results") or [],
                        )
                    except Exception as scenario_exc:
                        logger.warning(
                            "Coverage-only finish failed to persist scenarios for %s: %s",
                            self.audit_session_id,
                            scenario_exc,
                        )

                session.add(audit)
                session.commit()
                try:
                    from core.audit.aggregation.runtime_finish import (
                        after_terminal_persist,
                    )

                    if not terminal.get("skipped"):
                        after_terminal_persist(
                            audit,
                            status=str(terminal.get("overall_status") or ""),
                            extra={"completeness_status": completeness_status},
                        )
                except Exception as log_exc:
                    logger.debug("coverage finish result log skipped: %s", log_exc)
                return {
                    "ok": True,
                    "completeness_status": completeness_status,
                    "validation_status": evidence_summary.get("validation_status"),
                    "coverage_summary": coverage,
                    "overall_status": terminal.get("overall_status"),
                    "health_score": terminal.get("health_score"),
                }
        except Exception as exc:
            logger.warning(
                "Failed to finish runtime scan session for %s: %s",
                self.audit_session_id,
                exc,
            )
            return None

    def _sync_ledger_only(self) -> None:
        try:
            from sqlmodel import select

            from database import get_db_session
            from models import AnalyticsPresenceAuditDB

            with get_db_session() as session:
                audit = session.get(AnalyticsPresenceAuditDB, self.audit_id)
                if audit is None:
                    audit = session.exec(
                        select(AnalyticsPresenceAuditDB).where(
                            AnalyticsPresenceAuditDB.audit_session_id == self.audit_session_id
                        )
                    ).first()
                if audit is None:
                    return
                sync_ledger_from_audit(self.ledger, audit)
                if self.repository is not None:
                    self.repository.sync_from_ledger(session, self.ledger)
        except Exception as exc:
            logger.warning("Ledger sync before verification failed: %s", exc)

    def _build_coverage_summary(self, audit: Any) -> Dict[str, Any]:
        coverage = self.ledger.coverage_summary()
        declared, checked, failed_count, skipped = coverage_counts_from_audit(audit)
        if int(coverage.get("urls_declared") or 0) <= 0 and declared > 0:
            coverage["urls_declared"] = declared
            coverage["urls_checked"] = checked
            coverage["urls_failed"] = failed_count
            coverage["urls_skipped"] = skipped

        cancelled = str(getattr(audit, "overall_status", "") or "").upper() == "CANCELLED"
        if cancelled:
            coverage["completeness_status"] = "failed"
            coverage["cancelled"] = True

        technical = dict(getattr(audit, "technical_details", None) or {})
        if self.scan_type == SCAN_TYPE_DEEP:
            coverage.setdefault("frontier_empty", True)
            coverage.setdefault("bfs_frontier_empty", True)
            if technical.get("inventory_reconciliation"):
                coverage["inventory_reconciliation"] = technical.get("inventory_reconciliation")
        coverage.setdefault("validation_status", "not_run")
        coverage.setdefault("exact_validation_run", False)
        return coverage

    def _evaluate_gate(self, coverage: Dict[str, Any]) -> Dict[str, Any]:
        if self.scan_type == SCAN_TYPE_DEEP:
            return evaluate_deep_scan_gate(coverage)
        if self.scan_type == SCAN_TYPE_PAGE:
            return evaluate_page_scan_gate(coverage)
        return {
            "status": coverage.get("completeness_status", "partial"),
            "reason_code": "unsupported_scan_type",
            "user_message": "Completeness gate not defined for this scan type.",
            "technical_details": {},
        }
