"""Unit tests for adaptive tracking wait helper."""

import asyncio
import time

import pytest

from core.interaction.probes.tracking_wait import (
    WaitResult,
    attempt_deadline,
    wait_until_tracking,
)


@pytest.mark.asyncio
async def test_wait_until_tracking_exits_early_when_predicate_satisfied():
    state = {"n": 0}

    def predicate():
        state["n"] += 1
        return state["n"] >= 2  # true on second poll (~0.2s+)

    t0 = time.monotonic()
    result = await wait_until_tracking(predicate, max_seconds=3.0, step_seconds=0.1)
    elapsed = time.monotonic() - t0

    assert isinstance(result, WaitResult)
    assert result.satisfied is True
    assert result.timed_out is False
    assert elapsed < 1.0


@pytest.mark.asyncio
async def test_wait_until_tracking_waits_full_max_when_never_satisfied():
    t0 = time.monotonic()
    result = await wait_until_tracking(
        lambda: False,
        max_seconds=0.45,
        step_seconds=0.1,
    )
    elapsed = time.monotonic() - t0

    assert result.satisfied is False
    assert result.timed_out is True
    assert elapsed >= 0.4
    assert elapsed < 1.0


@pytest.mark.asyncio
async def test_wait_until_tracking_respects_min_seconds():
    calls = {"n": 0}

    def predicate():
        calls["n"] += 1
        return True

    result = await wait_until_tracking(
        predicate,
        max_seconds=1.0,
        step_seconds=0.1,
        min_seconds=0.2,
    )
    assert result.satisfied is True
    assert result.elapsed_s >= 0.15
    assert calls["n"] >= 1


@pytest.mark.asyncio
async def test_attempt_deadline_raises_typed_error():
    from core.interaction.probes.tracking_wait import AttemptDeadlineExceeded, attempt_deadline

    with pytest.raises(AttemptDeadlineExceeded):
        async with attempt_deadline(0.12):
            await asyncio.sleep(1.0)


@pytest.mark.asyncio
async def test_attempt_deadline_preserves_inner_timeout_error():
    from core.interaction.probes.tracking_wait import attempt_deadline

    with pytest.raises(TimeoutError) as caught:
        async with attempt_deadline(2.0):
            raise TimeoutError("playwright click timed out")
    assert "playwright" in str(caught.value).lower()
    assert type(caught.value) is TimeoutError
