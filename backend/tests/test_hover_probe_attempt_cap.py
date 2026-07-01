"""Regression: the hover subtype probe must bound its hover ATTEMPTS, not just its successes.

Root cause of a multi-minute AEP audit hang (found live on lenovo.com and homedepot.com, 2026-07-01):
`_run_from_dom` iterated every element its broad selector matched (a/button/img/[class*=animate]…) and
only stopped once it had MAX_PER_SUBTYPE *successful* hovers. On a page where hovers are intercepted by
an overlay and every `.hover()` times out (5s each), `tested` never advanced, so the loop ran the full
match set — 166 elements on lenovo behind a bluecoreOverlay → ~12-15 min stuck in the hover stage, which
starved the cta/form/search probes that run afterwards. The fix caps hover ATTEMPTS via
MAX_ATTEMPTS_PER_SUBTYPE so the phase stays bounded even when nothing hovers cleanly.
"""

import asyncio

import services.interaction_probes.hover_subtype_probes as hsp
import services.interaction_probes.hover_probe as hp


class _FakeControl:
    async def is_visible(self):
        return True

    async def is_enabled(self):
        return True

    async def inner_text(self):
        return "el"

    async def get_attribute(self, _name):
        return ""


class _FakeLocator:
    def __init__(self, n):
        self._n = n

    async def count(self):
        return self._n

    def nth(self, i):
        return _FakeControl()


class _FakePage:
    def __init__(self, n):
        self._n = n

    def locator(self, selector):
        return _FakeLocator(self._n)


def _run(page):
    return asyncio.run(
        hsp._run_from_dom(
            page,
            "hover_animation",
            prescriptive_mode=False,
            platform="aep_websdk",
            session=None,
            audit_logger=None,
        )
    )


def test_dom_hover_probe_bounds_attempts_when_all_hovers_fail(monkeypatch):
    calls = {"n": 0}

    async def _boom(*args, **kwargs):
        calls["n"] += 1
        raise Exception("Locator.hover: Timeout 5000ms exceeded")  # overlay-stalled hover

    monkeypatch.setattr(hsp, "_probe_hover_subtype_control", _boom)

    out = _run(_FakePage(166))  # 166 matched elements, all stalled

    assert out == []  # every hover failed -> no scenarios
    # The critical assertion: it tried at most the attempt budget, NOT all 166 elements.
    assert 1 <= calls["n"] <= hsp.MAX_ATTEMPTS_PER_SUBTYPE, (
        f"probed {calls['n']} elements; must be <= MAX_ATTEMPTS_PER_SUBTYPE={hsp.MAX_ATTEMPTS_PER_SUBTYPE}"
    )


def test_dom_hover_probe_stops_after_enough_successes(monkeypatch):
    calls = {"n": 0}

    async def _ok(*args, **kwargs):
        calls["n"] += 1
        return {"scenario_id": "hover_animation_tracking", "status": "FAIL"}

    monkeypatch.setattr(hsp, "_probe_hover_subtype_control", _ok)

    out = _run(_FakePage(166))

    # On a healthy page it collects exactly MAX_PER_SUBTYPE and stops (no over-probing / no regression).
    assert len(out) == hsp.MAX_PER_SUBTYPE
    assert calls["n"] == hsp.MAX_PER_SUBTYPE


def test_attempt_budget_is_at_least_success_budget():
    # A sanity invariant: we must allow at least enough attempts to reach the success target.
    assert hsp.MAX_ATTEMPTS_PER_SUBTYPE >= hsp.MAX_PER_SUBTYPE


# --- The generic hover probe (hover_probe.py, emits aep_hover_tracking) had the identical bug. ---

def _run_generic(page):
    return asyncio.run(
        hp._run_hover_from_dom(
            page,
            scenario_id="aep_hover_tracking",
            prescriptive_mode=False,
            platform="aep_websdk",
            session=None,
            audit_logger=None,
        )
    )


def test_generic_hover_probe_bounds_attempts_when_all_hovers_fail(monkeypatch):
    calls = {"n": 0}

    async def _boom(*args, **kwargs):
        calls["n"] += 1
        raise Exception("Locator.hover: Timeout 5000ms exceeded")

    monkeypatch.setattr(hp, "_probe_hover_control", _boom)

    out = _run_generic(_FakePage(166))

    assert out == []
    assert 1 <= calls["n"] <= hp.MAX_HOVER_ATTEMPTS, (
        f"probed {calls['n']} elements; must be <= MAX_HOVER_ATTEMPTS={hp.MAX_HOVER_ATTEMPTS}"
    )


def test_generic_hover_probe_stops_after_enough_successes(monkeypatch):
    calls = {"n": 0}

    async def _ok(*args, **kwargs):
        calls["n"] += 1
        return {"scenario_id": "aep_hover_tracking", "status": "FAIL"}

    monkeypatch.setattr(hp, "_probe_hover_control", _ok)

    out = _run_generic(_FakePage(166))

    assert len(out) == hp.MAX_HOVER_PROBES
    assert calls["n"] == hp.MAX_HOVER_PROBES
