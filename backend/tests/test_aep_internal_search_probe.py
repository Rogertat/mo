"""Tests for AEP internal search probe parity with Launch/GTM."""

from __future__ import annotations

import asyncio

from services.audit_interaction_scope import InteractionScopeRunner, internal_search_enabled
from services.interaction_probes.internal_search_probe import (
    aep_payload_looks_like_search,
    count_search_aep_ee_hits,
    run_internal_search_probe,
)


def test_aep_payload_looks_like_search_event_type():
    payload = {
        "events": [
            {
                "xdm": {
                    "eventType": "web.webinteraction.internal_search",
                }
            }
        ]
    }
    assert aep_payload_looks_like_search(payload) is True


def test_aep_payload_looks_like_search_site_search_field():
    payload = {"events": [{"xdm": {"eventType": "commerce.purchases", "siteSearch": {"term": "test"}}}]}
    assert aep_payload_looks_like_search(payload) is True


def test_aep_payload_ignores_non_search_events():
    payload = {
        "events": [
            {
                "xdm": {
                    "eventType": "web.webPageDetails.pageViews",
                }
            }
        ]
    }
    assert aep_payload_looks_like_search(payload) is False


def test_count_search_aep_ee_hits_after_index():
    payloads = [
        {"events": [{"xdm": {"eventType": "web.webPageDetails.pageViews"}}]},
        {"events": [{"xdm": {"eventType": "search", "siteSearch": {"term": "a"}}}]},
        {"events": [{"xdm": {"eventType": "search", "siteSearch": {"term": "b"}}}]},
    ]
    assert count_search_aep_ee_hits(payloads) == 2
    assert count_search_aep_ee_hits(payloads, after_index=2) == 1


def test_run_internal_search_probe_emits_search_filter_key_when_no_control():
    class _Logger:
        def info(self, *_args, **_kwargs):
            return None

    class _Locator:
        first = None

        async def count(self):
            return 0

        async def is_visible(self, **_kwargs):
            return False

    _Locator.first = _Locator()

    class _Page:
        def locator(self, _selector):
            return _Locator()

        def on(self, _event, _handler):
            return None

        def remove_listener(self, _event, _handler):
            return None

    scenarios = asyncio.run(
        run_internal_search_probe(
            _Page(),
            audit_logger=_Logger(),
            audit_type="aep_websdk",
        )
    )
    assert scenarios == []


def test_internal_search_enabled_respects_scope():
    runner = InteractionScopeRunner(interaction_scope=["search"])
    assert internal_search_enabled(runner, None) is True
    runner_cta = InteractionScopeRunner(interaction_scope=["cta"])
    assert internal_search_enabled(runner_cta, None) is False
