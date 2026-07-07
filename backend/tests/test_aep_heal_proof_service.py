"""Phase 5 — the shared read-only AEP heal proof service (used by the endpoint + the re-check).

Exercised with a fake page-factory + fake verify: no Chromium, no DB. Covers the graceful guards
(no fixes / no correlation id / no URL) and the happy path threading the stored inputs into verify.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from services.aep_heal_proof_service import run_aep_heal_proof_for_config


@asynccontextmanager
async def _fake_factory():
    yield object()  # a stand-in page; verify is stubbed so the page is never really used


def _cd(*, fixes=True, correlation="heal-1", url="https://site.com"):
    plan = {"fixes": ([{"scenario_id": "aep_button_click_tracking", "recipe_id": "aep_button_click_tracking",
                        "event_type": "web.webinteraction.linkClicks", "trigger": "click"}] if fixes else [])}
    cd = {"flow": "aep_websdk_heal", "heal_plan": plan}
    if correlation is not None:
        cd["correlation_id"] = correlation
    if url is not None:
        cd["heal_url"] = url
    return cd


async def test_skipped_when_no_fixes():
    res = await run_aep_heal_proof_for_config(_cd(fixes=False), page_factory=_fake_factory)
    assert res["status"] == "skipped"


async def test_skipped_when_completion_none():
    res = await run_aep_heal_proof_for_config(None, page_factory=_fake_factory)
    assert res["status"] == "skipped"


async def test_unverifiable_without_correlation_id():
    res = await run_aep_heal_proof_for_config(_cd(correlation=None), page_factory=_fake_factory)
    assert res["status"] == "unverifiable"
    assert "correlation" in res["reason"]


async def test_unverifiable_without_url():
    res = await run_aep_heal_proof_for_config(_cd(url=None), page_factory=_fake_factory)
    assert res["status"] == "unverifiable"
    assert "URL" in res["reason"]


async def test_ok_threads_stored_inputs_into_verify():
    verify = AsyncMock(return_value={"proof": {"all_pass": True}, "negative_control": {"ok": True}})
    res = await run_aep_heal_proof_for_config(
        _cd(), page_factory=_fake_factory, verify=verify, settle_seconds=0, retry_delay_s=0
    )
    assert res["status"] == "ok"
    assert res["proof"]["all_pass"] is True
    _args, kwargs = verify.await_args
    assert kwargs["url"] == "https://site.com"
    assert kwargs["correlation_id"] == "heal-1"
