"""Tests for interaction crawl structured logging helpers."""

from services.interaction_crawl_logging import (
    element_crawl_sample,
    log_discovery_crawl_summary,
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
