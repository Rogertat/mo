"""Crawl logging for /api/run_audit celery consumer (all platforms)."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def crawl_env(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    # Force crawl root under tmp so tests never touch real logs/.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "logs" / "main").mkdir(parents=True)
    return tmp_path


def test_resolve_audit_type_maps_all_platforms():
    from core.celery_audit_consumer import _resolve_audit_type

    assert _resolve_audit_type("aep_websdk") == "aep_websdk"
    assert _resolve_audit_type("aep") == "aep_websdk"
    assert _resolve_audit_type("gtm") == "gtm"
    assert _resolve_audit_type("ga4") == "gtm"
    assert _resolve_audit_type("launch") == "launch"
    assert _resolve_audit_type("adobe_launch") == "launch"


def test_start_crawl_logging_writes_aep_gtm_launch_folders(crawl_env, monkeypatch):
    from core.celery_audit_consumer import (
        _end_crawl_logging,
        _log_interaction_result,
        _log_page_done,
        _log_page_start,
        _start_crawl_logging,
    )
    from core.interaction.detection_logger import get_interaction_detection_run
    from monitoring.logging_config import get_crawl_logs_dir

    monkeypatch.setattr(
        "core.celery_audit_consumer._stamp_crawl_log_paths",
        lambda *_a, **_k: None,
    )

    cases = [
        ("aep_websdk", "aep_crawl"),
        ("gtm", "gtm_crawl"),
        ("launch", "adobe_crawl"),
    ]
    for platform, folder in cases:
        session = f"audit_test_{platform}"
        _start_crawl_logging(
            audit_session_id=session,
            audit_type=platform,
            project_id=1,
            initial_url="https://example.com/",
            audit_id=None,
        )
        run = get_interaction_detection_run(session)
        assert run is not None
        assert run.file_path is not None
        assert folder in str(run.file_path).replace("\\", "/")

        _log_page_start(session, "https://example.com/", audit_type=platform)
        _log_interaction_result(
            session,
            url="https://example.com/",
            key="page_load",
            action="page_load",
            label="Page View",
            index=1,
            status="PASS",
            hits=["https://adobedc.demdex.net/ee/v1/interact?configId=x"],
        )
        _log_page_done(
            session,
            "https://example.com/",
            scenarios=[
                {
                    "scenario_id": "scenario_1",
                    "scenario_title": "Page View",
                    "status": "PASS",
                    "interaction_filter_key": "page_load",
                    "evidence": ["https://example.com/beacon"],
                }
            ],
            attempted=1,
            passed=1,
        )
        _end_crawl_logging(
            session,
            overall_status="PASS",
            total_scenarios=1,
            passed=1,
            failed=0,
        )

        crawl_dir = get_crawl_logs_dir(platform)
        files = list(crawl_dir.glob(f"*{platform.split('_')[0]}*")) or list(
            crawl_dir.glob("*.txt")
        )
        assert files, f"expected crawl files under {crawl_dir}"
        detail = list(crawl_dir.glob("*_details.txt"))
        assert detail, f"expected details file under {crawl_dir}"
        text = detail[0].read_text(encoding="utf-8")
        assert "ATTEMPT" in text
        assert "page_load" in text
        assert "BEACONS" in text or "tracking:" in text


def test_log_interaction_miss_records_none_tracking(crawl_env, monkeypatch):
    from core.celery_audit_consumer import (
        _end_crawl_logging,
        _log_interaction_result,
        _start_crawl_logging,
    )
    from monitoring.logging_config import get_crawl_logs_dir

    monkeypatch.setattr(
        "core.celery_audit_consumer._stamp_crawl_log_paths",
        lambda *_a, **_k: None,
    )
    session = "audit_test_miss"
    _start_crawl_logging(
        audit_session_id=session,
        audit_type="aep_websdk",
        initial_url="https://example.com/",
    )
    _log_interaction_result(
        session,
        url="https://example.com/",
        key="button_click",
        action="click",
        label="Apply Now",
        index=2,
        status="FAIL",
        hits=[],
    )
    _end_crawl_logging(session, overall_status="WARN", passed=0, failed=1)
    detail = list(get_crawl_logs_dir("aep_websdk").glob("*_details.txt"))
    assert detail
    text = detail[0].read_text(encoding="utf-8")
    assert "button_click" in text
    assert "MISS" in text.upper() or "NONE" in text


_AEP_PV_URL = "https://adobedc.demdex.net/ee/v1/interact?configId=d74aaa85"
_AEP_PV_BODY = (
    '{"events":[{"xdm":{"eventType":"web.webpagedetails.pageViews",'
    '"web":{"webPageDetails":{"pageViews":{"value":1},"name":"sg:public:aem:homepage"}}}}]}'
)
_AEP_CLICK_BODY = (
    '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
    '"web":{"webInteraction":{"name":"Apply Now","type":"other",'
    '"linkClicks":{"value":1}}}}}]}'
)


def test_ordered_scope_puts_page_load_first():
    from core.celery_audit_consumer import _ordered_scope

    assert _ordered_scope(["cta", "page_load", "logo"]) == [
        "page_load",
        "cta",
        "logo",
    ]
    assert _ordered_scope(["cta", "logo"]) == ["cta", "logo"]


def test_prefer_kind_for_key():
    from core.celery_audit_consumer import _prefer_kind_for_key

    assert _prefer_kind_for_key("page_load", "page_load") == "page_view"
    assert _prefer_kind_for_key("cta_click", "click") == "click"
    assert _prefer_kind_for_key("scroll_25", "scroll") == "scroll"


def test_filter_hits_page_view_not_used_for_click():
    from core.celery_audit_consumer import _beacon_record, _filter_hits_for_prefer
    from core.platform.ids import PLATFORM_AEP_WEBSDK

    pv = _beacon_record(_AEP_PV_URL, _AEP_PV_BODY)
    click = _beacon_record(_AEP_PV_URL, _AEP_CLICK_BODY)

    assert _filter_hits_for_prefer(PLATFORM_AEP_WEBSDK, [pv], "page_view")
    assert not _filter_hits_for_prefer(PLATFORM_AEP_WEBSDK, [pv], "click")
    assert _filter_hits_for_prefer(PLATFORM_AEP_WEBSDK, [click], "click")
    assert not _filter_hits_for_prefer(PLATFORM_AEP_WEBSDK, [click], "page_view")


def test_select_preferred_hits_finds_delayed_page_view():
    """Page View that arrives after the initial wait still binds to page_load."""
    from core.celery_audit_consumer import _beacon_record, _select_preferred_hits
    from core.platform.ids import PLATFORM_AEP_WEBSDK
    from core.tag_platforms.base import platform_slice

    platform = platform_slice(PLATFORM_AEP_WEBSDK)
    bucket = [
        _beacon_record("https://example.com/favicon.ico", ""),
        _beacon_record(_AEP_PV_URL, _AEP_CLICK_BODY),
        _beacon_record(_AEP_PV_URL + "&requestId=pv-late", _AEP_PV_BODY),
    ]
    hits = _select_preferred_hits(
        platform, PLATFORM_AEP_WEBSDK, bucket, since=0, prefer="page_view"
    )
    assert hits
    assert "pv-late" in hits[0]["url"]
    assert not _select_preferred_hits(
        platform, PLATFORM_AEP_WEBSDK, bucket[:2], since=0, prefer="page_view"
    )


@pytest.mark.asyncio
async def test_wait_for_tracking_prefers_page_view_kind():
    from core.celery_audit_consumer import _beacon_record, _wait_for_tracking
    from core.platform.ids import PLATFORM_AEP_WEBSDK
    from core.tag_platforms.base import platform_slice

    platform = platform_slice(PLATFORM_AEP_WEBSDK)
    bucket = [
        _beacon_record("https://example.com/favicon.ico", ""),
        _beacon_record(_AEP_PV_URL, _AEP_PV_BODY),
    ]
    hits = await _wait_for_tracking(
        platform,
        PLATFORM_AEP_WEBSDK,
        bucket,
        before=0,
        prefer="page_view",
        wait_s=0.2,
        miss_s=0.2,
    )
    assert hits
    assert "demdex.net" in hits[0]["url"]


@pytest.mark.asyncio
async def test_wait_for_tracking_click_ignores_destination_page_view():
    from core.celery_audit_consumer import _beacon_record, _wait_for_tracking
    from core.platform.ids import PLATFORM_AEP_WEBSDK
    from core.tag_platforms.base import platform_slice

    platform = platform_slice(PLATFORM_AEP_WEBSDK)
    bucket = [_beacon_record(_AEP_PV_URL, _AEP_PV_BODY)]
    hits = await _wait_for_tracking(
        platform,
        PLATFORM_AEP_WEBSDK,
        bucket,
        before=0,
        prefer="click",
        wait_s=0.15,
        miss_s=0.15,
    )
    assert hits == []
