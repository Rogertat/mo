"""Phase 4 — honest pick_evidence_beacon selection (no wrong-kind fallback)."""

from __future__ import annotations

from core.audit.cdp_slice.beacon import (
    is_click_beacon,
    is_page_view_beacon,
    pick_evidence_beacon,
)
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_LAUNCH
from tests.support.detection_fixtures import load_beacon


def _item(fixture: dict) -> dict:
    return {
        "url": fixture["url"],
        "body": fixture.get("body") or "",
        "platform": fixture["platform"],
        "source": "test",
    }


def test_no_click_candidate_returns_none():
    pageview = _item(load_beacon("launch_get_pageview"))
    beacons = [pageview]
    evidence = pick_evidence_beacon(beacons, PLATFORM_LAUNCH, prefer="click")
    assert evidence is None
    # Sanity: same window still yields page_view when asked.
    assert pick_evidence_beacon(beacons, PLATFORM_LAUNCH, prefer="page_view") is pageview


def test_aep_identity_call_never_selected():
    identity = _item(load_beacon("aep_interact_identity"))
    pageview = _item(load_beacon("aep_interact_pageview"))
    # Identity alone must never be click/page_view/any evidence.
    assert pick_evidence_beacon([identity], PLATFORM_AEP_WEBSDK, prefer="click") is None
    assert pick_evidence_beacon([identity], PLATFORM_AEP_WEBSDK, prefer="page_view") is None
    assert pick_evidence_beacon([identity], PLATFORM_AEP_WEBSDK, prefer="any") is None
    # Identity first must not win over a real page view.
    chosen = pick_evidence_beacon(
        [identity, pageview], PLATFORM_AEP_WEBSDK, prefer="page_view"
    )
    assert chosen is pageview
    assert is_page_view_beacon(
        PLATFORM_AEP_WEBSDK,
        str(chosen.get("url") or ""),
        str(chosen.get("body") or ""),
    )


def test_aep_prefers_matching_event_type():
    identity = _item(load_beacon("aep_interact_identity"))
    pageview = _item(load_beacon("aep_interact_pageview"))
    linkclick = _item(load_beacon("aep_interact_linkclick"))
    chosen = pick_evidence_beacon(
        [identity, pageview, linkclick],
        PLATFORM_AEP_WEBSDK,
        prefer="click",
    )
    assert chosen is linkclick
    assert is_click_beacon(
        PLATFORM_AEP_WEBSDK,
        str(chosen.get("url") or ""),
        str(chosen.get("body") or ""),
    )
    assert pick_evidence_beacon(
        [identity, pageview], PLATFORM_AEP_WEBSDK, prefer="click"
    ) is None
