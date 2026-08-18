"""Diagnose Deep Scan page parallel — flag default ON."""

from __future__ import annotations

import asyncio

from core.audit.cdp_slice.page_parallel import (
    SCENARIO_SLOT,
    page_parallel_enabled,
    page_parallel_n,
    scenario_offset_for_page,
)


def test_flag_on_is_default(monkeypatch):
    monkeypatch.delenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL", raising=False)
    monkeypatch.delenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N", raising=False)
    assert page_parallel_enabled() is True
    assert page_parallel_n() == 5


def test_flag_off_when_explicitly_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL", "false")
    assert page_parallel_enabled() is False


def test_flag_on_reads_n(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL", "true")
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N", "5")
    assert page_parallel_enabled() is True
    assert page_parallel_n() == 5


def test_n_clamped_to_eight(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N", "99")
    assert page_parallel_n() == 8
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N", "0")
    assert page_parallel_n() == 1


def test_scenario_offsets_do_not_overlap():
    assert scenario_offset_for_page(1) == 0
    assert scenario_offset_for_page(2) == SCENARIO_SLOT
    assert scenario_offset_for_page(3) == SCENARIO_SLOT * 2
    # 67 keys + siblings stay inside one slot
    assert 500 < SCENARIO_SLOT


def test_consumer_cap_follows_flag(monkeypatch):
    from core.celery_audit_consumer import _page_parallel_cap

    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL", "false")
    assert _page_parallel_cap() == 1
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL", "true")
    monkeypatch.setenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N", "5")
    assert _page_parallel_cap() == 5


def test_semaphore_never_exceeds_five():
    inflight = {"n": 0, "max": 0}

    async def _one(sem):
        async with sem:
            inflight["n"] += 1
            inflight["max"] = max(inflight["max"], inflight["n"])
            await asyncio.sleep(0.02)
            inflight["n"] -= 1

    async def _run():
        sem = asyncio.Semaphore(5)
        await asyncio.gather(*[_one(sem) for _ in range(12)])

    asyncio.run(_run())
    assert inflight["max"] == 5
    assert inflight["n"] == 0
