"""Tests for internal search probe helpers."""

from __future__ import annotations

from services.interaction_probes.internal_search_probe import (
    count_search_ga4_hits,
    ga4_hit_looks_like_search,
)


def test_ga4_hit_looks_like_search_event_name():
    assert ga4_hit_looks_like_search({"eventName": "search"})
    assert not ga4_hit_looks_like_search({"eventName": "page_view"})


def test_ga4_hit_looks_like_search_parameters():
    assert ga4_hit_looks_like_search(
        {"eventName": "custom", "parameters": {"ep.search_term": "shoes"}}
    )


def test_count_search_ga4_hits_after_index():
    hits = [
        {"eventName": "page_view"},
        {"eventName": "search"},
        {"eventName": "view_search_results"},
    ]
    assert count_search_ga4_hits(hits, after_index=1) == 2
    assert count_search_ga4_hits(hits, after_index=0) == 2
