"""TS-7 Tag Scan verification exit gate.

Maps to docs/v2/cdp-scan-contract.md §11. Each test class documents the exit
criterion it proves. Run the full gate via:

    backend/scripts/run_tag_scan_verification_test_gate.ps1
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
)
from core.audit.tag_scan.service import TagScanService
from core.audit.tag_scan.verification_contract import check_tag_scan_ledger_invariants
from core.validate.contract_checker import ExactValidationService
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "tag_scan"
    / "launch-ENDEMO123456-development.min.js"
)
LAUNCH_URL = "https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js"

_PROJECT_WITH_XDR = {
    "goals": [
        {
            "goal_id": 1,
            "goal_name": "Demo",
            "kpi_categories": [
                {
                    "kpi_category_id": 1,
                    "kpi_category_name": "Engagement",
                    "kpis": [
                        {
                            "kpi_id": 1,
                            "kpi_name": "Page Load",
                            "metrics": [
                                {
                                    "metric_id": 1,
                                    "metric_name": "Page Load",
                                    "events": [
                                        {
                                            "event_id": 1,
                                            "event_name": "event1",
                                            "event_trigger_type": "Pageload",
                                            "datalayer_event_name": "pageLoad",
                                        },
                                        {
                                            "event_id": 2,
                                            "event_name": "eventCheckout",
                                            "event_trigger_type": "Pageload",
                                            "datalayer_event_name": "checkoutCompleteUniqueXYZ",
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    ]
}


def _launch_discovery() -> DiscoveryResult:
    return DiscoveryResult(
        source_page_url="https://example.com",
        discovery_method="static_html",
        platforms_detected=["adobe_launch"],
        artifacts=[
            DiscoveredArtifact(
                platform="adobe_launch",
                deployment_pattern="launch_hosted",
                artifact_url=LAUNCH_URL,
                source_page_url="https://example.com",
                discovery_method="static_html",
            )
        ],
        static_html_available=True,
    )


def _launch_fetch(body: str) -> FetchResult:
    return FetchResult(
        artifacts=[
            FetchedArtifact(
                url=LAUNCH_URL,
                status="fetched",
                http_status=200,
                platform="adobe_launch",
                body=body,
            )
        ]
    )


async def _run_tag_scan(project_data: dict, *, audit_id: int = 501) -> tuple:
    launch_body = FIXTURE.read_text(encoding="utf-8")
    discovery = _launch_discovery()
    fetch_result = _launch_fetch(launch_body)

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    row = MagicMock()
    row.project_data = project_data

    service = TagScanService()
    request = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="tag_scan",
    )

    with patch("database.get_db_session") as mock_db:
        mock_db.return_value.__enter__.return_value = session
        with patch(
            "db.query.project_queries.get_complete_details_by_project",
            return_value=row,
        ):
            with patch(
                "core.audit.tag_scan.service.discover_deployments",
                new=AsyncMock(return_value=discovery),
            ):
                with patch(
                    "core.audit.tag_scan.service.fetch_discovered_artifacts",
                    new=AsyncMock(return_value=fetch_result),
                ):
                    payload = await service.run_tag_scan(
                        request,
                        f"audit_exit_gate_{audit_id}",
                        audit_id,
                        enable_cdp_fallback=False,
                    )

    saved = None
    for call in session.add.call_args_list:
        obj = call[0][0]
        if hasattr(obj, "technical_details") and hasattr(obj, "evidence_summary"):
            saved = obj
            break
    assert saved is not None, "expected Tag Scan to persist an audit row via session.add"
    return payload, saved


@pytest.mark.asyncio
class TestExitCriterion1ExactValidationRun:
    """Criterion 1: exact_validation_run is true when XDR exists and EV ran."""

    async def test_xdr_scan_sets_exact_validation_run(self):
        payload, saved = await _run_tag_scan(_PROJECT_WITH_XDR)
        assert payload.coverage_summary["exact_validation_run"] is True
        assert saved.evidence_summary["coverage_summary"]["exact_validation_run"] is True
        assert saved.technical_details["tag_scan"]["validation"]["exact_validation_run"] is True


@pytest.mark.asyncio
class TestExitCriterion2NoPendingValidation:
    """Criterion 2: validation_status is never pending on completed scans."""

    async def test_xdr_scan_never_persists_pending_validation(self):
        payload, saved = await _run_tag_scan(_PROJECT_WITH_XDR)
        assert payload.validation_status != "pending"
        assert saved.evidence_summary["validation_status"] != "pending"

    async def test_inventory_scan_never_persists_pending_validation(self):
        payload, saved = await _run_tag_scan({"goals": []}, audit_id=502)
        assert payload.validation_status == "not_run"
        assert saved.evidence_summary["validation_status"] == "not_run"


@pytest.mark.asyncio
class TestExitCriterion3CompletenessFromGate:
    """Criterion 3: completeness_status comes from shared CompletenessGate."""

    async def test_gate_result_matches_persisted_completeness(self):
        payload, saved = await _run_tag_scan(_PROJECT_WITH_XDR)
        gate = payload.completeness_gate
        assert gate is not None
        assert payload.completeness_status == gate.status
        assert (
            saved.technical_details["tag_scan"]["completeness_gate"]["status"]
            == gate.status
        )
        assert saved.evidence_summary["completeness_status"] == gate.status
        assert isinstance(gate.reason_codes, list)
        assert gate.user_message


@pytest.mark.asyncio
class TestExitCriterion4CoverageFetchDisposition:
    """Criterion 4: coverage summary includes artifact fetch disposition."""

    async def test_coverage_summary_reports_container_fetch_counts(self):
        payload, _saved = await _run_tag_scan(_PROJECT_WITH_XDR)
        summary = payload.coverage_summary
        assert summary["container_files_checked"] >= 1
        assert summary["container_files_fetched"] >= 1
        assert "container_files_failed" in summary
        assert payload.ledger is not None
        assert payload.ledger.row_count > 0
        assert check_tag_scan_ledger_invariants(payload.ledger) == []


@pytest.mark.asyncio
class TestExitCriterion5CompleteWithValidationIssues:
    """Criterion 5: complete scan + missing/ambiguous XDR → validation issues_found."""

    async def test_complete_completeness_with_validation_issues(self):
        payload, saved = await _run_tag_scan(_PROJECT_WITH_XDR)
        assert payload.completeness_status in {"complete", "partial"}
        assert payload.validation_status == "issues_found"
        assert payload.coverage_summary["exact_validation_pass"] is False
        assert saved.overall_status != "FAIL"


@pytest.mark.asyncio
class TestExitCriterion6InventoryNotRun:
    """Criterion 6: no-XDR inventory → validation not_run, exact_validation_run false."""

    async def test_inventory_only_scan(self):
        payload, saved = await _run_tag_scan({"goals": []}, audit_id=503)
        assert payload.validation_status == "not_run"
        assert payload.coverage_summary["exact_validation_run"] is False
        assert payload.coverage_summary["exact_validation_pass"] is None
        assert payload.completeness_status == "awaiting_blueprint"
        assert saved.evidence_summary["exact_validation_run"] is False


class TestExitCriterion8ExactValidationConcurrency:
    """Criterion 8: concurrent ExactValidation runs do not corrupt shared output."""

    def test_audit_scoped_output_directories_do_not_collide(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        barrier = threading.Barrier(2)
        results: dict[str, int] = {}

        def _run(session_id: str, issue_count: int) -> None:
            service = ExactValidationService(
                audit_session_id=session_id,
                write_output_files=True,
            )
            service.negative_log = [
                {"url": f"https://{session_id}.example", "issue": "test"}
                for _ in range(issue_count)
            ]
            barrier.wait()
            service._generate_exact_summary(issue_count, 0, issue_count)
            results[session_id] = service.last_result.issues_count

        threads = [
            threading.Thread(target=_run, args=("audit-exit-a", 2)),
            threading.Thread(target=_run, args=("audit-exit-b", 5)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert results["audit-exit-a"] == 2
        assert results["audit-exit-b"] == 5
        assert (tmp_path / "output" / "audit-exit-a" / "summary_report.json").exists()
        assert (tmp_path / "output" / "audit-exit-b" / "summary_report.json").exists()
        report_a = json.loads(
            (tmp_path / "output" / "audit-exit-a" / "summary_report.json").read_text()
        )
        report_b = json.loads(
            (tmp_path / "output" / "audit-exit-b" / "summary_report.json").read_text()
        )
        assert report_a != report_b
