"""Phase 6 validation matrix — contracts for audit timing + fail reasons.

Asserts that the Phase 0–5 implementation surface stays wired without
changing PASS/FAIL thresholds or interaction scope behavior.
"""

from __future__ import annotations

import asyncio
import os
import time

import pytest

from core.interaction.form_engine import (
    FORM_PHASE_ATTEMPT_MAX_SECS,
    WINDOW_SECS,
    describe_form_phase_miss_reason,
)
from core.interaction.cta_engine import (
    CTA_ATTEMPT_MAX_SECS,
    LAUNCH_CTA_POST_CLICK_MAX_SECS,
    _cta_adaptive_wait_enabled,
    _wait_for_cta_tracking,
)
from core.interaction.probes.internal_search_probe import (
    SEARCH_ATTEMPT_MAX_SECS,
    SEARCH_POST_ENTER_WAIT_MS,
)
from core.interaction.probes.tracking_wait import wait_until_tracking
from core.platform.gtm.form_audit import (
    FORM_GA4_WAIT_MS,
    build_gtm_form_phase_scenario,
    gtm_wait_for_ga4,
)
from core.platform.gtm.form_events import GTM_FORM_PHASE_START
from core.platform.launch.miss_reason import (
    REASON_NO_TRACKING_REQUEST,
    REASON_TRACKING_NOT_INTERACTION,
    describe_launch_cta_miss_reason,
)
from env_defaults import (
    env_audit_attempt_max_secs,
    env_audit_cta_adaptive_wait_enabled,
)


# ---------------------------------------------------------------------------
# Rollout / env contracts
# ---------------------------------------------------------------------------


def test_adaptive_wait_flag_defaults_on(monkeypatch):
    monkeypatch.delenv("AUDIT_CTA_ADAPTIVE_WAIT", raising=False)
    assert env_audit_cta_adaptive_wait_enabled() is True
    assert _cta_adaptive_wait_enabled() is True


def test_adaptive_wait_flag_can_disable(monkeypatch):
    monkeypatch.setenv("AUDIT_CTA_ADAPTIVE_WAIT", "0")
    assert env_audit_cta_adaptive_wait_enabled() is False
    assert _cta_adaptive_wait_enabled() is False


def test_attempt_caps_are_bounded():
    assert LAUNCH_CTA_POST_CLICK_MAX_SECS == 3.0
    assert WINDOW_SECS <= 7.0
    assert CTA_ATTEMPT_MAX_SECS <= 30.0
    assert SEARCH_ATTEMPT_MAX_SECS <= 30.0
    assert FORM_PHASE_ATTEMPT_MAX_SECS <= 30.0
    assert SEARCH_POST_ENTER_WAIT_MS <= 500
    assert FORM_GA4_WAIT_MS <= 10000
    assert env_audit_attempt_max_secs() >= 1.0


# ---------------------------------------------------------------------------
# Per-platform reason contracts
# ---------------------------------------------------------------------------


def test_launch_cta_miss_reasons_distinguish_empty_vs_pageview():
    empty_code, empty_msg = describe_launch_cta_miss_reason([])
    assert empty_code == REASON_NO_TRACKING_REQUEST
    assert "`/b/ss/`" in empty_msg

    pv_code, pv_msg = describe_launch_cta_miss_reason(
        [
            {
                "url": "https://example.com/b/ss/rsid/1/",
                "post_data": "pageName=home",
                "classification": {"kind": "PAGE_VIEW", "pe": ""},
            }
        ]
    )
    assert pv_code == REASON_TRACKING_NOT_INTERACTION
    assert "page-view" in pv_msg.lower() or "s.tl()" in pv_msg


def test_form_and_gtm_fail_reasons_present():
    code, msg = describe_form_phase_miss_reason([], "formStart")
    assert code == "no_tracking_request"
    assert "formStart" in msg

    row = build_gtm_form_phase_scenario(
        phase=GTM_FORM_PHASE_START,
        page_label="Home",
        detected=False,
        evidence=["Forms detected: 1"],
        forms_detected=1,
    )
    assert row["status"] == "FAIL"
    assert row["reason_code"] == "no_tracking_request"
    assert row.get("miss_reason")


# ---------------------------------------------------------------------------
# Early-exit behavior (speed without skipping interactions)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cta_adaptive_wait_exits_early(monkeypatch):
    monkeypatch.setenv("AUDIT_CTA_ADAPTIVE_WAIT", "1")
    state = {"n": 0}

    def predicate():
        state["n"] += 1
        return state["n"] >= 2

    t0 = time.monotonic()
    result = await _wait_for_cta_tracking(
        predicate, max_seconds=3.0, step_seconds=0.08
    )
    assert result.satisfied is True
    assert time.monotonic() - t0 < 1.0


@pytest.mark.asyncio
async def test_cta_adaptive_wait_fixed_when_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_CTA_ADAPTIVE_WAIT", "0")
    t0 = time.monotonic()
    result = await _wait_for_cta_tracking(
        lambda: True, max_seconds=0.35, step_seconds=0.05
    )
    elapsed = time.monotonic() - t0
    # Fixed path ignores predicate and burns the full max window.
    assert result.satisfied is False
    assert elapsed >= 0.3


@pytest.mark.asyncio
async def test_form_style_predicate_and_gtm_wait_early_exit():
    beacons = []
    t0 = time.time()

    async def inject():
        await asyncio.sleep(0.1)
        beacons.append({"ts": time.time(), "etype": "formStart", "platform": "AA"})

    task = asyncio.create_task(inject())
    wait_result = await wait_until_tracking(
        lambda: any(
            b.get("etype") == "formStart" and float(b.get("ts") or 0) >= t0
            for b in beacons
        ),
        max_seconds=3.0,
        step_seconds=0.05,
    )
    await task
    assert wait_result.satisfied is True

    hits = []

    class _FakePage:
        async def wait_for_load_state(self, *_a, **_k):
            return None

    async def inject_ga4():
        await asyncio.sleep(0.1)
        hits.append({"eventName": "form_start"})

    ga4_task = asyncio.create_task(inject_ga4())
    t1 = time.monotonic()
    await gtm_wait_for_ga4(
        _FakePage(),
        wait_ms=FORM_GA4_WAIT_MS,
        hits_accessor=lambda: hits,
        phase=GTM_FORM_PHASE_START,
        step_ms=50,
    )
    await ga4_task
    assert time.monotonic() - t1 < 2.0


def test_scope_caps_do_not_reduce_planned_defaults():
    """Sanity: attempt caps exist as walls, not as interaction-count reducers.

    Candidate/plan caps (AUDIT_MAX_SCOPED_CTA_CLICKS etc.) are out of scope for
    this plan — only verify our timing walls stay above typical settle windows.
    """
    assert CTA_ATTEMPT_MAX_SECS >= LAUNCH_CTA_POST_CLICK_MAX_SECS
    assert FORM_PHASE_ATTEMPT_MAX_SECS >= WINDOW_SECS
    assert SEARCH_ATTEMPT_MAX_SECS >= 5.0
