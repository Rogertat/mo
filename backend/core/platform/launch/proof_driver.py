"""Launch proof driver — wraps RuntimeProofRunner + proof_runner_bridge (Step 2.3).

Does not rewrite proof runner bodies; adapts IProofDriver.verify(url, expected_contract).
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from core.proof.runner import RuntimeProofRunner


class LaunchProofDriver:
    """IProofDriver concrete for Adobe Launch."""

    def __init__(
        self,
        *,
        runner: Optional["RuntimeProofRunner"] = None,
        page: Any = None,
        page_factory: Any = None,
        audit_logger: Any = None,
    ) -> None:
        self._runner = runner
        self._page = page
        self._page_factory = page_factory
        self._audit_logger = audit_logger

    def _get_runner(self) -> "RuntimeProofRunner":
        if self._runner is not None:
            return self._runner
        from core.proof.runner import RuntimeProofRunner

        self._runner = RuntimeProofRunner(audit_logger=self._audit_logger)
        return self._runner

    async def verify(self, url: str, expected_contract: Any) -> dict:
        """Verify tracking on ``url``.

        ``expected_contract`` may be:
          - a list of proof row dicts
          - a dict with ``rows`` / ``correlation_id`` / ``driver`` / ``page``
          - a single row dict
        """
        from core.heal.launch.core.proof_runner_bridge import create_profile_proof_driver

        rows: List[Dict[str, Any]]
        correlation_id = str(uuid.uuid4())
        driver = None
        max_attempts = None
        retry_delay_s = None

        if isinstance(expected_contract, dict) and (
            "rows" in expected_contract or "correlation_id" in expected_contract
        ):
            cfg = expected_contract
            rows = list(cfg.get("rows") or [])
            correlation_id = str(
                cfg.get("correlation_id")
                or correlation_id
            ).strip() or correlation_id
            driver = cfg.get("driver")
            max_attempts = cfg.get("max_attempts")
            retry_delay_s = cfg.get("retry_delay_s")
            page = cfg.get("page", self._page)
            page_factory = cfg.get("page_factory", self._page_factory)
        elif isinstance(expected_contract, list):
            rows = list(expected_contract)
            page = self._page
            page_factory = self._page_factory
        elif isinstance(expected_contract, dict):
            rows = [expected_contract]
            page = self._page
            page_factory = self._page_factory
        else:
            return {
                "status": "unverifiable",
                "reason": "expected_contract must be row dict, list, or config dict",
                "url": url,
            }

        if driver is None:
            if page is None and page_factory is None:
                from core.heal.launch.proof_service import real_audit_page_factory

                async with real_audit_page_factory() as leased_page:
                    driver = create_profile_proof_driver(page=leased_page)
                    return await self._run_proof_report(
                        rows=rows,
                        url=url,
                        correlation_id=correlation_id,
                        driver=driver,
                        max_attempts=max_attempts,
                        retry_delay_s=retry_delay_s,
                    )
            driver = create_profile_proof_driver(page=page, page_factory=page_factory)

        return await self._run_proof_report(
            rows=rows,
            url=url,
            correlation_id=correlation_id,
            driver=driver,
            max_attempts=max_attempts,
            retry_delay_s=retry_delay_s,
        )

    async def _run_proof_report(
        self,
        *,
        rows: List[Dict[str, Any]],
        url: str,
        correlation_id: str,
        driver: Any,
        max_attempts: Any,
        retry_delay_s: Any,
    ) -> dict:
        report = await self._get_runner().run(
            rows,
            url=url,
            correlation_id=correlation_id,
            driver=driver,
            max_attempts=max_attempts,
            retry_delay_s=retry_delay_s,
        )
        summary = report.summary()
        fail_count = int(summary.get("FAIL") or 0)
        low_conf = int(summary.get("LOW_CONFIDENCE") or 0)
        if report.all_pass:
            status = "passed"
        elif fail_count > 0:
            status = "failed"
        elif low_conf > 0:
            # Beacon matched without Analytics eVar correlation — inconclusive, not failed.
            # Launch inject stamps healCorrelationId on the data layer only.
            status = "inconclusive"
        else:
            status = "failed"
        reason = self._proof_failure_reason(report) if status != "passed" else None
        return {
            "status": status,
            "reason": reason,
            "url": report.url,
            "correlation_id": report.correlation_id,
            "summary": summary,
            "rows": [
                {
                    "row_key": r.row_key,
                    "interaction_filter_key": r.interaction_filter_key,
                    "status": r.status,
                    "passed_attempts": r.passed_attempts,
                    "regression_detected": r.regression_detected,
                    "note": r.note,
                }
                for r in report.rows
            ],
            "evidence": {"summary": summary},
        }

    @staticmethod
    def _proof_failure_reason(report: Any) -> str:
        summary = report.summary()
        parts: List[str] = []
        fail_count = int(summary.get("FAIL") or 0)
        low_conf = int(summary.get("LOW_CONFIDENCE") or 0)
        if fail_count:
            parts.append(f"{fail_count} row(s) failed proof")
        if low_conf:
            parts.append(
                f"{low_conf} row(s) low confidence (beacon matched without heal correlation)"
            )
        for row in report.rows:
            if row.status == "PASS":
                continue
            label = row.row_key or row.interaction_filter_key or "row"
            detail = row.note or row.status
            parts.append(f"{label}: {detail}")
            break
        return "; ".join(parts) if parts else "proof verification failed"
