"""Adaptive post-action wait for analytics beacons (platform-agnostic).

Callers supply a predicate over already-captured traffic. This helper never
imports Launch / GTM / AEP scoring — only polls until evidence exists or the
max window elapses.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Awaitable, Callable, Union

Predicate = Callable[[], Union[bool, Awaitable[bool]]]


class AttemptDeadlineExceeded(TimeoutError):
    """Raised by ``attempt_deadline`` when the absolute attempt wall is hit."""


@dataclass(frozen=True)
class WaitResult:
    timed_out: bool
    elapsed_s: float
    satisfied: bool


async def _eval_predicate(predicate: Predicate) -> bool:
    result = predicate()
    if asyncio.iscoroutine(result) or asyncio.isfuture(result):
        return bool(await result)
    return bool(result)


async def wait_until_tracking(
    predicate: Predicate,
    *,
    max_seconds: float,
    step_seconds: float = 0.2,
    min_seconds: float = 0.0,
) -> WaitResult:
    """Poll ``predicate`` until true or ``max_seconds`` elapses.

    Optional ``min_seconds`` delays the first check (tiny settle). Max wait is
    unchanged from today's fixed sleeps when the predicate never fires.
    """
    max_seconds = max(0.0, float(max_seconds))
    step_seconds = max(0.05, float(step_seconds))
    min_seconds = max(0.0, float(min_seconds))
    started = time.monotonic()

    if min_seconds > 0:
        await asyncio.sleep(min(min_seconds, max_seconds))

    while True:
        elapsed = time.monotonic() - started
        if await _eval_predicate(predicate):
            return WaitResult(timed_out=False, elapsed_s=elapsed, satisfied=True)
        if elapsed >= max_seconds:
            return WaitResult(timed_out=True, elapsed_s=elapsed, satisfied=False)
        remaining = max_seconds - elapsed
        await asyncio.sleep(min(step_seconds, remaining))


@asynccontextmanager
async def attempt_deadline(max_seconds: float):
    """Hard wall around a single click/phase attempt (Phase 4+).

    Raises ``AttemptDeadlineExceeded`` only when this wall expires. Playwright
    (or other) ``TimeoutError`` raised inside the body is re-raised unchanged
    when the wall has remaining time.
    """
    max_seconds = max(0.0, float(max_seconds))
    deadline = time.monotonic() + max_seconds
    try:
        async with asyncio.timeout(max_seconds):
            yield
    except TimeoutError as exc:
        if isinstance(exc, AttemptDeadlineExceeded):
            raise
        # Wall hit → typed deadline. Inner action timeouts keep their type.
        if time.monotonic() >= deadline - 0.05:
            raise AttemptDeadlineExceeded(
                f"attempt deadline exceeded after {max_seconds:.1f}s"
            ) from exc
        raise
