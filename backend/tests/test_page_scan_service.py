"""Tests for PageScanService (Phase 8 CDP pipeline — no AuditOrchestrator)."""

from __future__ import annotations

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

