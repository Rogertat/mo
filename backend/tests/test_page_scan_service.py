"""Tests for PageScanService (Phase 8 CDP pipeline — no AuditOrchestrator)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.page_scan.service import PageScanService
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
        "scan_type": "page_scan",
        "audit_depth": "single",
        "audit_type": "launch",
        "urls": ["https://example.com", "https://example.com/about"],
    }
    payload.update(overrides)
    return AnalyticsPresenceAuditRequest(**payload)


@pytest.fixture(autouse=True)
def _page_scan_isolated_logs(monkeypatch):
    """Keep crawl log writers from polluting the real backend/logs tree."""
    temp_dir = Path(tempfile.mkdtemp())
    monkeypatch.chdir(temp_dir)
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


class TestPageScanService:
    @pytest.mark.asyncio
    async def test_run_page_scan_uses_cdp_not_orchestrator(self):
        service = PageScanService()
        request = _request(
            urls=[
                "https://example.com",
                "https://example.com/",
                "https://example.com/about?ref=1",
            ]
        )

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                new_callable=AsyncMock,
            ) as mock_audit:
                with patch(
                    "core.audit.page_scan.service.RuntimeScanSession"
                ) as mock_session_cls:
                    mock_session = MagicMock()
                    mock_ledger = MagicMock()
                    mock_session.ledger = mock_ledger
                    mock_session_cls.return_value = mock_session
                    with patch(
                        "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                        new_callable=AsyncMock,
                    ) as mock_collect:
                        mock_collect.return_value = {
                            "ok": True,
                            "mode": "stub_no_browser",
                            "url": "https://example.com/",
                            "scenario_count": 0,
                            "scenarios": [],
                            "inventory": [],
                        }
                        with patch(
                            "core.audit.page_scan.cdp_runner.persist_page_result_to_db"
                        ):
                            with patch(
                                "core.audit.page_scan.cdp_runner.persist_page_collection_to_audit"
                            ):
                                with patch.object(
                                    PageScanService, "_stamp_page_scan_meta"
                                ):
                                    await service.run_page_scan(
                                        request,
                                        "audit_page",
                                        55,
                                        interaction_scope=["page_load", "button_click"],
                                    )

        mock_audit.assert_not_awaited()
        assert mock_collect.await_count == 2
        first_kwargs = mock_collect.await_args_list[0].kwargs
        assert first_kwargs["interaction_scope"] == ["page_load", "button_click"]
        assert first_kwargs["platforms"] == ["launch"]
        assert callable(first_kwargs.get("on_progress"))
        mock_session.record_declared_urls.assert_called_once()
        mock_session.finish.assert_called_once()
        finish_kwargs = mock_session.finish.call_args.kwargs
        assert finish_kwargs["run_verification"] is True
        assert finish_kwargs["frontier_empty"] is True

    @pytest.mark.asyncio
    async def test_run_page_scan_skips_when_cancelled(self):
        service = PageScanService()
        request = _request()

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=True,
        ):
            with patch(
                "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                new_callable=AsyncMock,
            ) as mock_collect:
                with patch(
                    "core.audit.page_scan.service.RuntimeScanSession"
                ) as mock_session_cls:
                    await service.run_page_scan(request, "audit_cancelled", 1)

        mock_collect.assert_not_awaited()
        mock_session_cls.assert_not_called()

    @pytest.mark.asyncio
    async def test_one_failed_url_records_failed_disposition(self):
        service = PageScanService()
        request = _request(urls=["https://example.com/a", "https://example.com/b"])

        async def _collect(url, **_kwargs):
            ok = url.endswith("/a")
            return {
                "ok": ok,
                "mode": "stub_no_browser",
                "url": url,
                "scenario_count": 0,
                "scenarios": [],
                "inventory": [],
                "error": "" if ok else "boom",
            }

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.page_scan.service.RuntimeScanSession"
            ) as mock_session_cls:
                mock_session = MagicMock()
                mock_ledger = MagicMock()
                mock_session.ledger = mock_ledger
                mock_session_cls.return_value = mock_session
                with patch(
                    "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                    new_callable=AsyncMock,
                    side_effect=_collect,
                ):
                    with patch("core.audit.page_scan.cdp_runner.persist_page_result_to_db"):
                        with patch(
                            "core.audit.page_scan.cdp_runner.persist_page_collection_to_audit"
                        ):
                            with patch.object(PageScanService, "_stamp_page_scan_meta"):
                                await service.run_page_scan(
                                    request, "audit_partial", 9
                                )

        recorded = [
            (c.args[0], c.kwargs.get("state"))
            for c in mock_ledger.record_page_result.call_args_list
        ]
        assert ("https://example.com/a", "audited") in recorded
        assert ("https://example.com/b", "failed") in recorded

    @pytest.mark.asyncio
    async def test_five_urls_no_bfs_discovery_import(self):
        service = PageScanService()
        urls = [f"https://example.com/p{i}" for i in range(5)]
        request = _request(urls=urls)

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.page_scan.service.RuntimeScanSession"
            ) as mock_session_cls:
                mock_session = MagicMock()
                mock_session.ledger = MagicMock()
                mock_session_cls.return_value = mock_session
                with patch(
                    "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                    new_callable=AsyncMock,
                    return_value={
                        "ok": True,
                        "mode": "stub_no_browser",
                        "scenarios": [],
                        "inventory": [],
                    },
                ) as mock_collect:
                    with patch("core.audit.page_scan.cdp_runner.persist_page_result_to_db"):
                        with patch(
                            "core.audit.page_scan.cdp_runner.persist_page_collection_to_audit"
                        ):
                            with patch.object(
                                PageScanService,
                                "_stamp_page_scan_meta",
                            ) as mock_stamp:
                                with patch(
                                    "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery",
                                    new_callable=AsyncMock,
                                ) as mock_bfs:
                                    await service.run_page_scan(
                                        request, "audit_five", 10
                                    )

        assert mock_collect.await_count == 5
        mock_bfs.assert_not_called()
        assert mock_stamp.call_count >= 1

    @pytest.mark.asyncio
    async def test_bounded_concurrency_preserves_outcome_order(self):
        """Pages run under Semaphore(min(5, n)) but outcomes stay request-ordered."""
        service = PageScanService()
        urls = [f"https://example.com/p{i}" for i in range(4)]
        request = _request(urls=urls)
        started: list[str] = []
        release_order = {"https://example.com/p0": 0.05, "https://example.com/p1": 0.01}

        async def _collect(url, **_kwargs):
            import asyncio

            started.append(url)
            await asyncio.sleep(release_order.get(url, 0.02))
            return {
                "ok": True,
                "mode": "stub_no_browser",
                "url": url,
                "scenario_count": 0,
                "scenarios": [],
                "inventory": [],
            }

        stamped_outcomes = {}

        def _stamp(**kwargs):
            if kwargs.get("page_outcomes") is not None:
                stamped_outcomes["urls"] = [o["url"] for o in kwargs["page_outcomes"]]

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.page_scan.service.RuntimeScanSession"
            ) as mock_session_cls:
                mock_session = MagicMock()
                mock_session.ledger = MagicMock()
                mock_session_cls.return_value = mock_session
                with patch(
                    "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                    new_callable=AsyncMock,
                    side_effect=_collect,
                ):
                    with patch("core.audit.page_scan.cdp_runner.persist_page_result_to_db"):
                        with patch(
                            "core.audit.page_scan.cdp_runner.persist_page_collection_to_audit"
                        ):
                            with patch.object(
                                PageScanService,
                                "_stamp_page_scan_meta",
                                side_effect=_stamp,
                            ):
                                await service.run_page_scan(
                                    request, "audit_concurrent", 11
                                )

        assert stamped_outcomes["urls"] == urls
        recorded = [c.args[0] for c in mock_session.ledger.record_page_result.call_args_list]
        assert recorded == urls

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "audit_type,folder",
        [
            ("launch", "adobe_crawl"),
            ("gtm", "gtm_crawl"),
            ("aep_websdk", "aep_crawl"),
        ],
    )
    async def test_page_scan_writes_platform_crawl_log_files(
        self, _page_scan_isolated_logs, audit_type, folder
    ):
        """Page Scan must create crawl folder files (not only empty dirs)."""
        service = PageScanService()
        request = _request(audit_type=audit_type, urls=["https://example.com/"])
        session_id = f"audit_page_log_{audit_type}"

        with patch(
            "core.audit.page_scan.service._is_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.page_scan.service.RuntimeScanSession"
            ) as mock_session_cls:
                mock_session = MagicMock()
                mock_session.ledger = MagicMock()
                mock_session_cls.return_value = mock_session
                with patch(
                    "core.audit.page_scan.cdp_runner.collect_page_via_cdp",
                    new_callable=AsyncMock,
                    return_value={
                        "ok": True,
                        "mode": "stub_no_browser",
                        "url": "https://example.com/",
                        "scenario_count": 3,
                        "passed_count": 1,
                        "failed_count": 1,
                        "warn_count": 0,
                        "info_count": 1,
                        "scenarios": [
                            {
                                "scenario_id": "cdp_launch_button_click",
                                "scenario_title": "Adobe Launch Button Click Tracking",
                                "status": "PASS",
                                "interaction_filter_key": "button_click",
                                "element_metadata": {"control_label": "Sign up"},
                                "evidence_window": {
                                    "matched": True,
                                    "observed_reason": "matched_platform_beacon",
                                },
                                "details": "Beacon observed.",
                            },
                            {
                                "scenario_id": "cdp_launch_hamburger_menu",
                                "scenario_title": "Adobe Launch Hamburger menu Tracking",
                                "status": "INFO",
                                "interaction_filter_key": "hamburger_menu",
                                "gap_code": "interaction_not_on_page",
                                "details": "No matching control on this page.",
                            },
                            {
                                "scenario_id": "cdp_launch_card_click",
                                "scenario_title": "Adobe Launch Card Click Tracking",
                                "status": "FAIL",
                                "interaction_filter_key": "card_click",
                                "element_metadata": {"control_label": "Apply Now"},
                                "gap_code": "missing_datalayer",
                                "evidence_window": {
                                    "matched": False,
                                    "not_observed_reason": "no_qualifying_beacon",
                                },
                                "details": "Expected tracking not observed.",
                            },
                        ],
                        "inventory": [
                            {
                                "discovery_id": "abc123",
                                "interaction_filter_key": "button_click",
                                "title": "Sign up",
                                "discovery_source": "cdp_catalog",
                                "element_metadata": {
                                    "control_label": "Sign up",
                                    "selector": "#signup",
                                },
                                "classification_signals": {
                                    "rule": "cdp_catalog_inventory"
                                },
                            },
                            {
                                "discovery_id": "def456",
                                "interaction_filter_key": "card_click",
                                "title": "Apply Now",
                                "discovery_source": "cdp_catalog",
                                "element_metadata": {
                                    "control_label": "Apply Now",
                                    "selector": ".card-apply",
                                    "detected_interaction_filter_key": "text_link",
                                    "final_interaction_filter_key": "card_click",
                                    "classification_source": "runtime_beacon_override",
                                },
                            },
                        ],
                    },
                ):
                    with patch("core.audit.page_scan.cdp_runner.persist_page_result_to_db"):
                        with patch(
                            "core.audit.page_scan.cdp_runner.persist_page_collection_to_audit"
                        ):
                            with patch.object(PageScanService, "_stamp_page_scan_meta"):
                                with patch(
                                    "core.audit.logger.AuditLogger.log_to_database"
                                ):
                                    await service.run_page_scan(
                                        request, session_id, 42
                                    )

        crawl_dir = _page_scan_isolated_logs / "logs" / "main" / folder
        assert crawl_dir.is_dir()
        audit_files = list(crawl_dir.glob(f"audit_*_{session_id}.txt"))
        run_files = list(crawl_dir.glob(f"*_{audit_type}_*.txt"))
        run_files = [p for p in run_files if not p.name.startswith("audit_")]
        assert audit_files, f"expected AuditLogger file under {crawl_dir}"
        assert run_files, f"expected interaction-detection run file under {crawl_dir}"
        run_text = run_files[0].read_text(encoding="utf-8")
        assert "INTERACTION DETECTION RUN" in run_text
        assert "page_scan_cdp" in run_text
        assert "INTERACTION ROLLUP" in run_text
        assert "UI INTERACTIONS" in run_text
        assert "RUN FINISHED" in run_text
        detail_files = list(crawl_dir.glob("*_details.txt"))
        assert detail_files
        detail_text = detail_files[0].read_text(encoding="utf-8")
        assert "DISCOVERED INTERACTIONS" in detail_text
        assert "MAPPING TO SUPPORTED INTERACTIONS" in detail_text
        assert "BEACON + OUTCOME" in detail_text
        assert "button_click" in detail_text
        assert "beacon=YES" in detail_text
        assert "MAPPED" in detail_text
        assert "SKIPPED" in detail_text
        assert "FAILED" in detail_text

