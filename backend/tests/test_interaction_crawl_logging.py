"""Tests for interaction crawl structured logging helpers."""

from services.interaction_crawl_logging import (
    element_crawl_sample,
    log_cta_click_completion_crawls,
    log_discovery_crawl_summary,
    log_page_load_crawl,
    log_scroll_depth_crawl,
)


class _FakeLogger:
    def __init__(self):
        self.entries = []

    def info(self, message, *args, data=None):
        self.entries.append({"message": message, "data": data})


def test_element_crawl_sample_trims_text():
    sample = element_crawl_sample(
        {
            "interaction_filter_key": "cta",
            "discovery_source": "button_collector",
            "element": {
                "tag": "button",
                "selector": "#apply",
                "text": "x" * 100,
            },
            "element_metadata": {"placement_id": "hero_banner"},
        },
        max_text_len=20,
    )
    assert sample["tag"] == "button"
    assert sample["discovery_source"] == "button_collector"
    assert len(sample["text"]) <= 20


def test_log_discovery_crawl_summary_groups_by_subtype():
    logger = _FakeLogger()
    discoveries = [
        {
            "interaction_filter_key": "cta",
            "discovery_source": "button_collector",
            "element": {"tag": "button", "selector": "#a", "text": "Apply"},
        },
        {
            "interaction_filter_key": "click_phone",
            "discovery_source": "link_collector",
            "element": {"tag": "a", "href": "tel:123", "text": "Call"},
            "element_metadata": {"link_kind": "tel"},
        },
        {
            "discovery_source": "link_collector",
            "element": {"tag": "a", "href": "#", "text": "Unknown"},
        },
    ]
    log_discovery_crawl_summary(
        logger,
        url="https://example.com",
        discoveries=discoveries,
        interaction_scope=["cta", "click_phone"],
        discovery_mode="inventory_only",
    )
    assert len(logger.entries) == 1
    data = logger.entries[0]["data"]
    assert data["event"] == "discovery_summary"
    assert data["total"] == 3
    assert data["unclassified"] == 1
    assert "button_collector" in data["by_collector"]
    subtype_keys = {row["subtype_key"] for row in data["by_subtype"]}
    assert "cta" in subtype_keys
    assert "click_phone" in subtype_keys
    assert None in subtype_keys


def test_log_page_load_crawl_emits_probe_crawl():
    logger = _FakeLogger()
    log_page_load_crawl(
        logger,
        url="https://example.com",
        tags_detected={"adobe_launch": True},
        beacon_count=2,
    )
    assert len(logger.entries) == 1
    data = logger.entries[0]["data"]
    assert data["event"] == "probe_crawl"
    assert data["subtype_key"] == "page_load"
    assert data["stage"] == "infrastructure_audit"
    assert data["probed_count"] == 1


def test_log_scroll_depth_crawl_emits_milestones():
    logger = _FakeLogger()
    log_scroll_depth_crawl(
        logger,
        url="https://example.com",
        scroll_result={"result": "PASS", "scroll_events_count": 4},
    )
    data = logger.entries[0]["data"]
    assert data["subtype_key"] == "scroll"
    assert data["probed_count"] == 4


def test_log_cta_click_completion_per_subtype():
    logger = _FakeLogger()
    log_cta_click_completion_crawls(
        logger,
        url="https://example.com",
        matched_by_subtype={"text_link": 3, "button_click": 2},
        probed_count=2,
    )
    assert len(logger.entries) == 2
    by_key = {entry["data"]["subtype_key"]: entry["data"] for entry in logger.entries}
    assert by_key["button_click"]["probed_count"] == 2
    assert by_key["text_link"]["probed_count"] == 2
