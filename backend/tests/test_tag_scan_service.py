"""Service-level tests for Launch Tag Scan result assembly."""

from __future__ import annotations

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
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "tag_scan"
    / "launch-ENDEMO123456-development.min.js"
)
LAUNCH_URL = "https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js"


def _saved_audit_from_session(session: MagicMock):
    """Prefer the audit row among session.add calls (crawl logs may be added first)."""
    for call in session.add.call_args_list:
        obj = call[0][0]
        if hasattr(obj, "technical_details") and hasattr(obj, "evidence_summary"):
            return obj
    raise AssertionError("expected Tag Scan to persist an audit row via session.add")


@pytest.mark.asyncio
class TestTagScanService:
    async def test_end_to_end_launch_slice(self):
        launch_body = FIXTURE.read_text(encoding="utf-8")
        project_data = {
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
                                                }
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

        discovery = DiscoveryResult(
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
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=LAUNCH_URL,
                    status="fetched",
                    http_status=200,
                    content_type="application/javascript",
                    bytes_length=len(launch_body.encode("utf-8")),
                    fetched_at="2026-07-28T10:00:00+00:00",
                    platform="adobe_launch",
                    body=launch_body,
                )
            ]
        )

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
                            "audit_test_session",
                            99,
                            enable_cdp_fallback=False,
                        )

        assert payload.tag_scan_status == "launch_assessment_complete"
        assert payload.parse["adobe_launch"] is not None
        assert payload.mapping is not None
        assert payload.coverage_summary["scan_type"] == "tag_scan"
        assert payload.coverage_summary["launch_rules_found"] >= 4
        assert payload.coverage_summary["exact_validation_run"] is True
        assert payload.coverage_summary["exact_validation_pass"] is True
        assert payload.coverage_summary["container_files_fetched"] >= 1
        assert payload.coverage_summary["ledger_row_count"] > 0
        assert payload.ledger is not None
        assert payload.ledger.row_count > 0
        assert payload.completeness_status in {"complete", "partial", "failed"}

        mapped_items = [
            item
            for item in payload.mapping.items
            if item.classification == "mapped"
        ]
        assert mapped_items, "expected at least one mapped XDR item from fixture"

        session.add.assert_called()
        saved = _saved_audit_from_session(session)
        assert saved.evidence_summary["scan_type"] == "tag_scan"
        assert saved.evidence_summary["completeness_status"] == payload.completeness_status
        assert saved.evidence_summary["validation_status"] == payload.validation_status
        assert saved.evidence_summary["validation_status"] in {"no_issues", "issues_found"}
        assert saved.technical_details["tag_scan"]["validation"]["exact_validation_run"] is True
        assert "coverage_summary" in saved.evidence_summary
        assert "tag_scan_disclaimer" in saved.evidence_summary
        if payload.completeness_status == "complete":
            assert saved.overall_status == "COMPLETED"
        elif payload.completeness_status == "partial":
            assert saved.overall_status == "WARN"
        else:
            assert saved.overall_status == "FAIL"
        assert isinstance(saved.health_score, int)
        assert saved.total_scenarios == len(payload.mapping.items)
        assert saved.technical_details["scan_type"] == "tag_scan"
        assert saved.technical_details["tag_scan"]["mapping"] is not None
        assert saved.technical_details["tag_scan"]["ledger"]["schema_version"] == "tag-scan-ledger-1"
        assert saved.technical_details["tag_scan"]["ledger"]["items"]
        assert saved.technical_details["tag_scan"]["completeness_gate"]["status"] == payload.completeness_status
        fetch_artifacts = saved.technical_details["tag_scan"]["fetch"]["artifacts"]
        assert all("body" not in artifact for artifact in fetch_artifacts)

    async def test_inventory_only_sets_validation_not_run(self):
        launch_body = FIXTURE.read_text(encoding="utf-8")
        discovery = DiscoveryResult(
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
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=LAUNCH_URL,
                    status="fetched",
                    http_status=200,
                    platform="adobe_launch",
                    body=launch_body,
                )
            ]
        )

        audit = MagicMock()
        audit.technical_details = {}
        audit.evidence_summary = {}
        session = MagicMock()
        session.get.return_value = audit
        row = MagicMock()
        row.project_data = {"goals": []}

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
                            "audit_inventory_only",
                            200,
                            enable_cdp_fallback=False,
                        )

        assert payload.validation_status == "not_run"
        assert payload.coverage_summary["exact_validation_run"] is False
        assert payload.coverage_summary["exact_validation_pass"] is None
        assert payload.completeness_status == "awaiting_blueprint"
        saved = _saved_audit_from_session(session)
        assert saved.evidence_summary["validation_status"] == "not_run"
        assert saved.evidence_summary["exact_validation_run"] is False

    async def test_validation_issues_do_not_force_overall_fail_when_complete(self):
        launch_body = FIXTURE.read_text(encoding="utf-8")
        project_data = {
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

        discovery = DiscoveryResult(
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
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=LAUNCH_URL,
                    status="fetched",
                    http_status=200,
                    platform="adobe_launch",
                    body=launch_body,
                )
            ]
        )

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
                            "audit_validation_issues",
                            201,
                            enable_cdp_fallback=False,
                        )

        issue_items = [
            item
            for item in payload.mapping.items
            if item.classification in {"missing", "ambiguous", "unsupported"}
        ]
        assert issue_items, "expected at least one non-mapped XDR item for validation issues"
        assert payload.validation_status == "issues_found"
        assert payload.coverage_summary["exact_validation_run"] is True
        assert payload.coverage_summary["exact_validation_pass"] is False
        assert payload.completeness_status in {"complete", "partial"}

        saved = _saved_audit_from_session(session)
        assert saved.evidence_summary["validation_issue_count"] >= 1
        assert saved.overall_status != "FAIL"
        assert len(saved.recommendations) >= 2

    async def test_no_launch_artifact_still_persists_summary(self):
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-ABC",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
            static_html_available=True,
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://www.googletagmanager.com/gtm.js?id=GTM-ABC",
                    status="fetched",
                    http_status=200,
                    platform="gtm",
                    body="/* gtm stub */",
                )
            ]
        )

        audit = MagicMock()
        audit.technical_details = {}
        audit.evidence_summary = {}
        session = MagicMock()
        session.get.return_value = audit
        row = MagicMock()
        row.project_data = {"goals": []}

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
                            "audit_gtm_only",
                            100,
                        )

        assert payload.parse["adobe_launch"] is None
        assert payload.mapping.counts["mapped"] == 0
        assert payload.coverage_summary["gtm_tags_found"] in {0, None}
        assert payload.coverage_summary["launch_rules_found"] is None
        session.add.assert_called()

    async def test_end_to_end_gtm_slice(self):
        gtm_body = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "tag_scan"
            / "gtm-GTM-DEMO123.js"
        ).read_text(encoding="utf-8")
        gtm_url = "https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"
        project_data = {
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
                                                    "event_name": "pageLoad",
                                                    "event_trigger_type": "Pageload",
                                                    "datalayer_event_name": "pageLoad",
                                                }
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

        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url=gtm_url,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
            static_html_available=True,
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=gtm_url,
                    status="fetched",
                    http_status=200,
                    content_type="application/javascript",
                    bytes_length=len(gtm_body.encode("utf-8")),
                    fetched_at="2026-07-28T10:00:00+00:00",
                    platform="gtm",
                    body=gtm_body,
                )
            ]
        )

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
                            "audit_gtm_session",
                            101,
                            enable_cdp_fallback=False,
                        )

        assert payload.tag_scan_status == "gtm_assessment_complete"
        assert payload.parse["adobe_launch"] is None
        assert payload.parse["gtm"] is not None
        assert payload.parse["gtm"]["container_id"] == "GTM-DEMO123"
        assert payload.mapping.platform == "gtm"
        assert payload.coverage_summary["gtm_tags_found"] == 3
        assert payload.coverage_summary["launch_rules_found"] is None
        assert payload.completeness_status in {"complete", "partial", "failed"}

        session.add.assert_called()
        saved = _saved_audit_from_session(session)
        assert saved.technical_details["tag_scan"]["parse"]["gtm"] is not None
        assert isinstance(saved.health_score, int)
        fetch_artifacts = saved.technical_details["tag_scan"]["fetch"]["artifacts"]
        assert all("body" not in artifact for artifact in fetch_artifacts)

    async def test_end_to_end_aep_launch_hosted_slice(self):
        launch_body = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "tag_scan"
            / "launch-AEPDEMO123456-production.min.js"
        ).read_text(encoding="utf-8")
        launch_url = "https://assets.adobedtm.com/launch-AEPDEMO123456-production.min.js"
        project_data = {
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
                                                    "event_name": "pageLoad",
                                                    "event_trigger_type": "Pageload",
                                                    "datalayer_event_name": "pageLoad",
                                                }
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

        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch", "aep_launch_hosted"],
            signals={"datastream_id": "11111111-2222-3333-4444-555555555555"},
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url=launch_url,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="aep_launch_hosted",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://example.com",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                    metadata={"datastream_id": "11111111-2222-3333-4444-555555555555"},
                ),
            ],
            static_html_available=True,
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=launch_url,
                    status="fetched",
                    http_status=200,
                    platform="adobe_launch",
                    body=launch_body,
                )
            ]
        )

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
                            "audit_aep_launch_session",
                            102,
                            enable_cdp_fallback=False,
                        )

        assert payload.tag_scan_status == "aep_assessment_complete"
        assert payload.parse["aep_websdk"] is not None
        assert payload.parse["adobe_launch"] is not None
        assert payload.parse["gtm"] is None
        assert payload.mapping.platform == "aep"
        assert payload.parse["aep_websdk"]["deployment_pattern"] == "launch_hosted"
        assert payload.parse["aep_websdk"]["launch_reused"] is True
        assert payload.coverage_summary["aep_config_signals_found"] >= 1
        assert payload.completeness_status in {"complete", "partial", "failed"}

        mapped_items = [
            item for item in payload.mapping.items if item.classification == "mapped"
        ]
        assert mapped_items, "expected at least one mapped XDR item from AEP fixture"

    async def test_end_to_end_aep_standalone_slice(self):
        alloy_body = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "tag_scan"
            / "alloy-2.19.0.min.js"
        ).read_text(encoding="utf-8")
        alloy_url = "https://cdn1.adoberesources.net/alloy/2.19.0/alloy.min.js"
        project_data = {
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
                                                    "event_name": "pageLoad",
                                                    "event_trigger_type": "Pageload",
                                                    "datalayer_event_name": "pageLoad",
                                                }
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

        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_standalone"],
            signals={
                "datastream_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                "alloy_global_marker": True,
            },
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=alloy_url,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
            static_html_available=True,
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=alloy_url,
                    status="fetched",
                    http_status=200,
                    platform="aep_standalone",
                    body=alloy_body,
                )
            ]
        )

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
                            "audit_aep_standalone_session",
                            103,
                            enable_cdp_fallback=False,
                        )

        assert payload.tag_scan_status == "aep_assessment_complete"
        assert payload.parse["aep_websdk"] is not None
        assert payload.parse["adobe_launch"] is None
        assert payload.parse["aep_websdk"]["deployment_pattern"] == "standalone"
        assert payload.coverage_summary["aep_config_signals_found"] >= 3
        assert payload.coverage_summary["launch_rules_found"] is None

    async def test_referenced_chunk_is_fetched_and_merged_into_parse(self):
        gtm_body = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "tag_scan"
            / "gtm-GTM-DEMO123.js"
        ).read_text(encoding="utf-8")
        loader_url = "https://example.com/gtm-loader.js"
        container_url = "https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"
        loader_body = f'j.src="{container_url}";'

        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url=loader_url,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
            static_html_available=True,
        )
        first_fetch = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=loader_url,
                    status="fetched",
                    http_status=200,
                    platform="gtm",
                    body=loader_body,
                    bytes_length=len(loader_body.encode("utf-8")),
                )
            ],
            limits_applied={
                "max_artifacts": 5,
                "max_total_bytes": 10 * 1024 * 1024,
                "artifacts_fetched": 1,
                "total_bytes_fetched": len(loader_body.encode("utf-8")),
            },
        )

        async def _fake_additional(artifacts, existing, **_kwargs):
            extra = FetchedArtifact(
                url=container_url,
                status="fetched",
                http_status=200,
                platform="gtm",
                body=gtm_body,
                bytes_length=len(gtm_body.encode("utf-8")),
            )
            return existing.model_copy(
                update={"artifacts": list(existing.artifacts) + [extra]}
            )

        audit = MagicMock()
        audit.technical_details = {}
        audit.evidence_summary = {}
        session = MagicMock()
        session.get.return_value = audit
        row = MagicMock()
        row.project_data = {"goals": []}

        service = TagScanService()
        request = AnalyticsPresenceAuditRequest(
            project_id=1,
            url="https://example.com",
            scan_type="tag_scan",
            audit_type="gtm",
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
                        new=AsyncMock(return_value=first_fetch),
                    ):
                        with patch(
                            "core.audit.tag_scan.service.fetch_additional_artifacts",
                            new=AsyncMock(side_effect=_fake_additional),
                        ):
                            payload = await service.run_tag_scan(
                                request,
                                "audit_referenced_chunk",
                                301,
                                enable_cdp_fallback=False,
                            )

        assert payload.parse["gtm"] is not None
        assert payload.parse["gtm"]["container_id"] == "GTM-DEMO123"
        assert payload.parse["gtm"]["counts"]["tags"] == 3
        fetched_urls = [item.url for item in payload.fetch.artifacts]
        assert loader_url in fetched_urls
        assert container_url in fetched_urls
        assert all(item.body is None for item in payload.fetch.artifacts)


class TestTagScanPlatformSelection:
    def test_prefers_requested_gtm_when_discovered(self):
        service = TagScanService()
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch", "gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url=LAUNCH_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-ABC",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
            ],
        )
        assert service._select_parser_platform(discovery, preferred="gtm") == "gtm"
        assert service._select_parser_platform(discovery, preferred="launch") == "launch"

    def test_prefers_aep_when_requested_even_if_only_launch_discovered(self):
        service = TagScanService()
        discovery = DiscoveryResult(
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
        )
        assert service._normalize_requested_platform("aep_websdk") == "aep"
        assert service._select_parser_platform(discovery, preferred="aep") == "aep"
