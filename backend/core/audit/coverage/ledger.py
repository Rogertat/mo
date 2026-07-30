"""Idempotent runtime coverage ledger service (Phase 1 / E1-S3)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from core.audit.coverage.completeness import build_runtime_coverage_summary
from core.audit.coverage.schemas import (
    CoverageLedgerSnapshot,
    InteractionLedgerRow,
    JourneyLedgerRow,
    UrlLedgerRow,
)

_TERMINAL_URL_STATES = {"audited", "failed", "policy_excluded", "inaccessible", "duplicate"}
_TERMINAL_INTERACTION_STATES = {"observed", "failed", "policy_excluded", "unsupported", "skipped"}
_TERMINAL_JOURNEY_STATES = {"completed", "failed", "skipped"}


class CoverageLedger:
    def __init__(self, *, scan_type: str) -> None:
        self.scan_type = scan_type
        self._snapshot = CoverageLedgerSnapshot(scan_type=scan_type)

    def record_url_discovered(
        self,
        url: str,
        *,
        discovery_source: Optional[str] = None,
        state: str = "discovered",
    ) -> None:
        row = self._snapshot.urls.get(url)
        if row is None:
            row = UrlLedgerRow(url=url, state=state)
            self._snapshot.urls[url] = row
        if discovery_source and discovery_source not in row.discovery_sources:
            row.discovery_sources.append(discovery_source)
        if row.state not in _TERMINAL_URL_STATES:
            row.state = state

    def record_page_result(self, url: str, *, state: str, reason: str = "") -> None:
        if state in {"failed", "policy_excluded", "inaccessible", "duplicate"} and not reason:
            raise ValueError("terminal page failures/exclusions require a reason")
        row = self._snapshot.urls.get(url) or UrlLedgerRow(url=url, state="discovered")
        row.state = state
        row.reason = reason
        self._snapshot.urls[url] = row

    def record_interaction_discovered(
        self,
        interaction_id: str,
        *,
        interaction_filter_key: str,
        safety_classification: Optional[str] = None,
        eligible: bool = True,
        page_url: str = "",
    ) -> None:
        row = self._snapshot.interactions.get(interaction_id)
        if row is None:
            row = InteractionLedgerRow(
                interaction_id=interaction_id,
                interaction_filter_key=interaction_filter_key,
                state="discovered",
                eligible=eligible,
                safety_classification=safety_classification,
                page_url=str(page_url or ""),
            )
            self._snapshot.interactions[interaction_id] = row
        elif page_url and not row.page_url:
            row.page_url = str(page_url)

    def record_interaction_result(
        self,
        interaction_id: str,
        *,
        state: str,
        reason: str = "",
        attempted: bool = False,
        observed: bool = False,
        correlated_beacon_ids: Optional[list] = None,
    ) -> None:
        if state in {"failed", "policy_excluded", "unsupported", "skipped"} and not reason:
            raise ValueError("terminal interaction failures/exclusions require a reason")
        row = self._snapshot.interactions.get(interaction_id)
        if row is None:
            raise KeyError(f"unknown interaction {interaction_id}")
        row.state = state
        row.reason = reason
        row.attempted = row.attempted or attempted
        row.observed = row.observed or observed
        if correlated_beacon_ids:
            row.correlated_beacon_ids = list(correlated_beacon_ids)

    def record_journey_result(self, journey_key: str, *, state: str, reason: str = "") -> None:
        if state in {"failed", "skipped"} and not reason:
            raise ValueError("terminal journey failures/exclusions require a reason")
        self._snapshot.journeys[journey_key] = JourneyLedgerRow(
            journey_key=journey_key,
            state=state,
            reason=reason,
        )

    def coverage_summary(self, *, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        urls = list(self._snapshot.urls.values())
        interactions = list(self._snapshot.interactions.values())
        journeys = list(self._snapshot.journeys.values())

        declared = len(urls)
        checked = sum(1 for row in urls if row.state == "audited")
        failed = sum(1 for row in urls if row.state == "failed")
        skipped = sum(
            1 for row in urls if row.state in {"policy_excluded", "inaccessible", "duplicate"}
        )
        summary = build_runtime_coverage_summary(
            scan_type=self.scan_type,
            total_urls=declared,
            completed_urls=checked,
            failed_urls=failed,
            skipped_urls=skipped,
            extra={
                "interactions_discovered": len(interactions),
                "interactions_eligible": sum(1 for row in interactions if row.eligible),
                "interactions_attempted": sum(1 for row in interactions if row.attempted),
                "interactions_observed": sum(1 for row in interactions if row.observed),
                "interactions_terminal": sum(
                    1 for row in interactions if row.state in _TERMINAL_INTERACTION_STATES
                ),
                "journeys_total": len(journeys),
                "journeys_terminal": sum(
                    1 for row in journeys if row.state in _TERMINAL_JOURNEY_STATES
                ),
            },
        )
        if extra:
            summary.update(dict(extra))
        return summary

    def snapshot(self) -> CoverageLedgerSnapshot:
        return self._snapshot
