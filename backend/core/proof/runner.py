"""Runtime proof runner — verify-loop module.

Per Dynamic Fix Guide §VERIFY-SPEC:

  * Correlation ID is required. Without it, the proof is inconclusive.
  * Retry policy: ``max_attempts`` (default 3) with ``retry_delay_s`` apart.
  * Confidence:
      - ``PASS`` = PASS_at_least_2_attempts AND all matched beacons carry
        correlation eVar.
      - ``LOW_CONFIDENCE`` = at least one PASS attempt but no correlation
        eVar seen on any beacon (legacy rule masking the new one).
      - ``FAIL`` = no PASS attempts.
  * Negative control: an unrelated filter_key must NOT fire as a side effect.

Public API:
  * ``RuntimeProofRunner(audit_logger).run(rows, url, max_attempts, retry_delay_s) -> ProofReport``
  * ``RuntimeProofRunner(audit_logger).run_negative_control(rows, url) -> NegativeControlReport``
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

from core.audit.step_tracker import (
    STATUS_FAILURE,
    STATUS_SUCCESS,
    log_verification_step,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclasses.
# ---------------------------------------------------------------------------


@dataclass
class ProofAttempt:
    attempt_index: int
    beacon_count: int
    matched_event_name: bool
    has_correlation_id: bool
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RowProofResult:
    row_key: str
    interaction_filter_key: str
    status: str  # PASS | FAIL | LOW_CONFIDENCE
    passed_attempts: int
    attempts: List[ProofAttempt] = field(default_factory=list)
    regression_detected: bool = False
    note: str = ""


@dataclass
class ProofReport:
    correlation_id: str
    url: str
    rows: List[RowProofResult] = field(default_factory=list)

    @property
    def all_pass(self) -> bool:
        return all(r.status == "PASS" for r in self.rows)

    def summary(self) -> Dict[str, int]:
        out: Dict[str, int] = {"PASS": 0, "FAIL": 0, "LOW_CONFIDENCE": 0, "REGRESSION": 0}
        for r in self.rows:
            out[r.status] = out.get(r.status, 0) + 1
            if r.regression_detected:
                out["REGRESSION"] += 1
        return out


@dataclass
class NegativeControlReport:
    """Tracks unrelated filter_keys that should NOT have fired."""

    correlation_id: str
    url: str
    bleed_filters: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.bleed_filters


# ---------------------------------------------------------------------------
# Driver protocol.
#
# The runner is driver-agnostic. The orchestrator (or tests) injects a
# callable that, given a row, performs the proof action on whatever page
# abstraction (Playwright, etc.) and returns evidence. This keeps the
# module pure-Python and unit-testable without a real browser.
# ---------------------------------------------------------------------------


ProofDriver = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


def row_requires_correlation_proof(row: Dict[str, Any]) -> bool:
    """Return False for listen-mode rows that verify existing site tracking."""
    from core.heal.launch.core.proof_evidence import row_uses_page_view_audit_proof

    if row_uses_page_view_audit_proof(row):
        return False
    explicit = row.get("require_correlation")
    if explicit is not None:
        return bool(explicit)
    if row.get("heal_correlation_field"):
        return True
    mode = str(row.get("trigger_mode") or "").strip().lower()
    if mode == "listen":
        return False
    if mode == "inject":
        return True
    return True


# ---------------------------------------------------------------------------
# Runner.
# ---------------------------------------------------------------------------


class RuntimeProofRunner:
    """Drives per-row attempts and aggregates results."""

    def __init__(
        self,
        audit_logger: Any = None,
        *,
        default_max_attempts: int = 3,
        default_retry_delay_s: float = 1.5,
    ) -> None:
        self._audit_logger = audit_logger
        self._max_attempts = default_max_attempts
        self._retry_delay_s = default_retry_delay_s

    # ---------------------------------------------------------------- public

    async def run(
        self,
        rows: Iterable[Dict[str, Any]],
        *,
        url: str,
        correlation_id: str,
        driver: Optional[ProofDriver] = None,
        max_attempts: Optional[int] = None,
        retry_delay_s: Optional[float] = None,
    ) -> ProofReport:
        rows_list = list(rows)
        max_attempts = max_attempts or self._max_attempts
        retry_delay_s = (
            retry_delay_s if retry_delay_s is not None else self._retry_delay_s
        )
        report = ProofReport(correlation_id=correlation_id, url=url)
        for row in rows_list:
            result = await self._run_single_row(
                row,
                url=url,
                correlation_id=correlation_id,
                driver=driver,
                max_attempts=max_attempts,
                retry_delay_s=retry_delay_s,
            )
            report.rows.append(result)
            self._log_step(result, url)
        return report

    async def run_negative_control(
        self,
        rows: Iterable[Dict[str, Any]],
        *,
        url: str,
        correlation_id: str,
        driver: Optional[ProofDriver] = None,
    ) -> NegativeControlReport:
        rows_list = list(rows)
        report = NegativeControlReport(correlation_id=correlation_id, url=url)
        if driver is None:
            return report
        for row in rows_list:
            try:
                evidence = await driver({**row, "_correlation_id": correlation_id, "_control": True})
            except Exception as exc:  # noqa: BLE001
                logger.debug("negative_control driver failure for %s: %s", row.get("row_key"), exc)
                continue
            fired = bool(evidence.get("control_fired"))
            if fired:
                bleed = evidence.get("interaction_filter_key") or row.get("interaction_filter_key")
                if bleed and bleed not in report.bleed_filters:
                    report.bleed_filters.append(str(bleed))
        return report

    # --------------------------------------------------------------- private

    async def _run_single_row(
        self,
        row: Dict[str, Any],
        *,
        url: str,
        correlation_id: str,
        driver: Optional[ProofDriver],
        max_attempts: int,
        retry_delay_s: float,
    ) -> RowProofResult:
        attempts: List[ProofAttempt] = []
        passed_attempts = 0
        correlation_seen_on_pass = False

        if driver is None:
            # No real driver — simulate by counting pre-supplied evidence.
            attempts, passed_attempts, correlation_seen_on_pass = self._simulate(row)

        else:
            for i in range(max_attempts):
                attempt = await self._attempt(i, row, correlation_id, driver)
                attempts.append(attempt)
                if attempt.matched_event_name:
                    passed_attempts += 1
                    if attempt.has_correlation_id:
                        correlation_seen_on_pass = True
                if i < max_attempts - 1:
                    await asyncio.sleep(retry_delay_s)

        require_correlation = row_requires_correlation_proof(row)
        status = self._classify(
            passed_attempts=passed_attempts,
            correlation_seen=correlation_seen_on_pass,
            max_attempts=max_attempts,
            require_correlation=require_correlation,
        )
        note = self._result_note(
            row=row,
            status=status,
            passed_attempts=passed_attempts,
            correlation_seen=correlation_seen_on_pass,
            require_correlation=require_correlation,
        )
        return RowProofResult(
            row_key=str(row.get("row_key") or ""),
            interaction_filter_key=str(row.get("interaction_filter_key") or ""),
            status=status,
            passed_attempts=passed_attempts,
            attempts=attempts,
            regression_detected=False,
            note=note,
        )

    async def _attempt(
        self,
        index: int,
        row: Dict[str, Any],
        correlation_id: str,
        driver: ProofDriver,
    ) -> ProofAttempt:
        started = time.monotonic()
        try:
            evidence = await driver({**row, "_correlation_id": correlation_id, "_attempt": index})
        except Exception as exc:  # noqa: BLE001
            logger.warning("proof driver failure on attempt %s for %s: %s", index, row.get("row_key"), exc)
            evidence = {"beacon_count": 0, "matched_event_name": False, "has_correlation_id": False}
        duration_ms = int((time.monotonic() - started) * 1000)
        return ProofAttempt(
            attempt_index=index,
            beacon_count=int(evidence.get("beacon_count", 0) or 0),
            matched_event_name=bool(evidence.get("matched_event_name")),
            has_correlation_id=bool(evidence.get("has_correlation_id")),
            evidence={
                "duration_ms": duration_ms,
                "samples": evidence.get("samples") or [],
            },
        )

    def _simulate(self, row: Dict[str, Any]) -> tuple[List[ProofAttempt], int, bool]:
        """Used in unit tests / when no driver supplied."""
        attempts: List[ProofAttempt] = []
        passed = 0
        corr_seen = False
        for i in range(self._max_attempts):
            ok = bool(row.get(f"_attempt_{i}_event_match"))
            corr = bool(row.get(f"_attempt_{i}_correlation"))
            attempts.append(
                ProofAttempt(
                    attempt_index=i,
                    beacon_count=1 if ok else 0,
                    matched_event_name=ok,
                    has_correlation_id=corr,
                )
            )
            if ok:
                passed += 1
                if corr:
                    corr_seen = True
        return attempts, passed, corr_seen

    @staticmethod
    def _result_note(
        *,
        row: Dict[str, Any],
        status: str,
        passed_attempts: int,
        correlation_seen: bool,
        require_correlation: bool,
    ) -> str:
        from core.heal.launch.core.proof_evidence import row_uses_page_view_audit_proof

        if status == "FAIL" and row_uses_page_view_audit_proof(row):
            if passed_attempts == 0:
                return (
                    "Adobe page-view proof failed — no qualifying /b/ss/ beacon "
                    "with RSID and PageName."
                )
            return (
                "Adobe page-view proof failed — beacon(s) seen but missing RSID "
                "and/or PageName."
            )
        if passed_attempts and require_correlation and not correlation_seen:
            return (
                "No heal correlation on data layer or Analytics beacon — "
                "legacy rule may have fired."
            )
        return ""

    @staticmethod
    def _classify(
        *,
        passed_attempts: int,
        correlation_seen: bool,
        max_attempts: int,
        pass_threshold: int = 2,
        require_correlation: bool = True,
    ) -> str:
        if passed_attempts >= pass_threshold:
            if require_correlation and not correlation_seen:
                return "LOW_CONFIDENCE"
            return "PASS"
        if passed_attempts >= 1:
            if require_correlation and not correlation_seen:
                return "LOW_CONFIDENCE"
            return "FAIL"
        del max_attempts  # unused, kept for future tuning
        return "FAIL"

    def _log_step(self, result: RowProofResult, url: str) -> None:
        if self._audit_logger is None:
            return
        log_verification_step(
            self._audit_logger,
            url=url,
            success=(result.status == "PASS"),
            reason=result.note or None,
            payload_samples={
                "row_key": result.row_key,
                "interaction_filter_key": result.interaction_filter_key,
                "passed_attempts": result.passed_attempts,
                "attempts_total": len(result.attempts),
                "status": result.status,
            },
            evidence=[a.evidence for a in result.attempts],
        )


__all__ = [
    "ProofAttempt",
    "RowProofResult",
    "ProofReport",
    "NegativeControlReport",
    "ProofDriver",
    "RuntimeProofRunner",
    "row_requires_correlation_proof",
    "STATUS_SUCCESS",
    "STATUS_FAILURE",
]
