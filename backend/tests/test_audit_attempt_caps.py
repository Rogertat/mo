"""Phase 4: form/search/GTM wait caps and early-exit."""

import asyncio
import time
from typing import Any, Dict, List

import pytest

from core.interaction.probes.tracking_wait import wait_until_tracking
from core.platform.gtm.form_audit import (
    FORM_GA4_WAIT_MS,
    build_gtm_form_phase_scenario,
    gtm_wait_for_ga4,
)
from core.platform.gtm.form_events import GTM_FORM_PHASE_START
from core.interaction.form_engine import FORM_PHASE_ATTEMPT_MAX_SECS, WINDOW_SECS
from core.interaction.probes.internal_search_probe import (
    SEARCH_ATTEMPT_MAX_SECS,
    SEARCH_POST_ENTER_WAIT_MS,
)


def test_form_phase_caps_are_bounded():
    assert WINDOW_SECS <= 7.0
    assert FORM_PHASE_ATTEMPT_MAX_SECS <= 30.0
    assert FORM_PHASE_ATTEMPT_MAX_SECS >= WINDOW_SECS


def test_search_caps_are_bounded():
    assert SEARCH_POST_ENTER_WAIT_MS <= 500
    assert SEARCH_ATTEMPT_MAX_SECS <= 30.0


def test_gtm_form_fail_scenario_has_reason_code():
    row = build_gtm_form_phase_scenario(
        phase=GTM_FORM_PHASE_START,
        page_label="Home",
        detected=False,
        evidence=["Forms detected: 1"],
        forms_detected=1,
    )
    assert row["status"] == "FAIL"
    assert row["reason_code"] == "no_tracking_request"


@pytest.mark.asyncio
async def test_gtm_wait_for_ga4_early_exits_on_phase_hit():
    hits: List[Dict[str, Any]] = []

    class _FakePage:
        async def wait_for_load_state(self, *_a, **_k):
            return None

    async def _inject():
        await asyncio.sleep(0.15)
        hits.append({"eventName": "form_start", "en": "form_start"})

    inject_task = asyncio.create_task(_inject())
    t0 = time.monotonic()
    await gtm_wait_for_ga4(
        _FakePage(),
        wait_ms=FORM_GA4_WAIT_MS,
        hits_accessor=lambda: hits,
        phase=GTM_FORM_PHASE_START,
        step_ms=50,
    )
    elapsed = time.monotonic() - t0
    await inject_task
    assert elapsed < 2.0


@pytest.mark.asyncio
async def test_gtm_wait_blind_path_still_respects_max():
    class _FakePage:
        async def wait_for_load_state(self, *_a, **_k):
            return None

    t0 = time.monotonic()
    await gtm_wait_for_ga4(_FakePage(), wait_ms=350, step_ms=80)
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.3
    assert elapsed < 1.5


@pytest.mark.asyncio
async def test_phase_beacon_predicate_pattern_early_exit():
    """Mirrors form_engine adaptive wait predicate over a shared list."""
    beacons: List[Dict[str, Any]] = []
    t0 = time.time()

    def _seen() -> bool:
        return any(
            b.get("etype") == "formStart" and float(b.get("ts") or 0) >= t0
            for b in beacons
        )

    async def _inject():
        await asyncio.sleep(0.12)
        beacons.append({"ts": time.time(), "etype": "formStart", "platform": "AA"})

    task = asyncio.create_task(_inject())
    result = await wait_until_tracking(_seen, max_seconds=3.0, step_seconds=0.05)
    await task
    assert result.satisfied is True
    assert result.elapsed_s < 1.0
