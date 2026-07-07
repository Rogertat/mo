"""Fix 2 — the AEP CTA loop is bounded (cap) and time-bounded (preset wrapper), like Launch.

The AEP CTA stage previously clicked EVERY discovered CTA with no cap and ran with no stage
timeout, so a large/stalled page could hang the audit. These tests pin the cap logic, the env
override, and that the AEP preset now wraps the stage in the same timeout as Launch.
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

from services import cta_tracking_engine as cte
from services.audit_pipeline.models import StageContext
from services.audit_pipeline.presets import _run_cta_with_timeout, build_aep_interaction_specs


# ---- the cap ------------------------------------------------------------------------------- #

def test_env_default_cap(monkeypatch):
    monkeypatch.delenv("AUDIT_MAX_AEP_CTA_CLICKS", raising=False)
    assert cte._env_max_aep_cta_clicks() == cte.DEFAULT_MAX_AEP_CTA_CLICKS


def test_env_override_cap(monkeypatch):
    monkeypatch.setenv("AUDIT_MAX_AEP_CTA_CLICKS", "3")
    assert cte._env_max_aep_cta_clicks() == 3


def test_env_invalid_cap_falls_back(monkeypatch):
    monkeypatch.setenv("AUDIT_MAX_AEP_CTA_CLICKS", "not-a-number")
    assert cte._env_max_aep_cta_clicks() == cte.DEFAULT_MAX_AEP_CTA_CLICKS


def test_apply_cap_trims_and_preserves_main_content_first_order():
    buttons = list(range(50))  # 0..49 already ordered main-content-first
    out = cte._apply_cta_cap(buttons, 10)
    assert out == list(range(10))  # keeps the first (most important) 10


def test_apply_cap_zero_disables():
    buttons = list(range(50))
    assert cte._apply_cta_cap(buttons, 0) is buttons  # unchanged, no cap


def test_apply_cap_under_limit_is_noop():
    buttons = [1, 2, 3]
    assert cte._apply_cta_cap(buttons, 10) == [1, 2, 3]


def test_apply_cap_logs_when_trimming():
    logged = []

    class _Logger:
        def info(self, *args, **_kw):
            logged.append(args)

    cte._apply_cta_cap(list(range(20)), 5, _Logger())
    assert logged, "capping must be logged (no silent truncation)"


# ---- the time bound ------------------------------------------------------------------------ #

class _FastEngine:
    CTA_ANALYSIS_TIMEOUT_SECONDS = 5

    async def _run_cta_tracking_analysis(self, _url):
        return {"ok": True}


class _SlowEngine:
    CTA_ANALYSIS_TIMEOUT_SECONDS = 0.05

    async def _run_cta_tracking_analysis(self, _url):
        await asyncio.sleep(1.0)  # exceeds the tiny timeout
        return {"ok": True}


async def test_timeout_wrapper_returns_value_when_fast():
    ctx = StageContext(url="https://x.com", engine=_FastEngine(), audit_logger=None)
    assert await _run_cta_with_timeout(ctx) == {"ok": True}


async def test_timeout_wrapper_returns_none_on_timeout():
    ctx = StageContext(url="https://x.com", engine=_SlowEngine(), audit_logger=None)
    # Must return promptly (not wait 1s) and yield None instead of hanging the audit.
    assert await _run_cta_with_timeout(ctx) is None


# ---- the wiring ---------------------------------------------------------------------------- #

def test_aep_preset_wraps_cta_stage_in_timeout():
    specs = build_aep_interaction_specs(MagicMock())
    cta = next(s for s in specs if s.name == "cta_tracking")
    assert cta.run is _run_cta_with_timeout
