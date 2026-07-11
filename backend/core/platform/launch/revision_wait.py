"""Retry helpers for Adobe Reactor revision propagation after PATCH revise."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

LAUNCH_REVISION_POLL_ATTEMPTS = 5
LAUNCH_REVISION_POLL_INITIAL_DELAY_SEC = 0.4
LAUNCH_REVISION_POLL_BACKOFF_FACTOR = 1.5


def select_latest_clean_launch_revision_id(revisions: List[Dict[str, Any]]) -> str:
    """Pick the newest non-dirty Launch revision id from a Reactor revisions list."""
    best_number = -1
    best_id = ""
    for item in revisions:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        if attrs.get("dirty") is True:
            continue
        revision_id = str(item.get("id") or "").strip()
        if not revision_id:
            continue
        try:
            revision_number = int(attrs.get("revision_number") or 0)
        except (TypeError, ValueError):
            revision_number = 0
        if revision_number > best_number:
            best_number = revision_number
            best_id = revision_id
    return best_id


def launch_revision_number_for_id(
    revisions: List[Dict[str, Any]],
    revision_id: str,
) -> int:
    revision_id = str(revision_id or "").strip()
    if not revision_id:
        return -1
    for item in revisions:
        if str(item.get("id") or "").strip() != revision_id:
            continue
        attrs = item.get("attributes") or {}
        try:
            return int(attrs.get("revision_number") or 0)
        except (TypeError, ValueError):
            return 0
    return -1


def pick_library_ready_revision_id(
    revisions: List[Dict[str, Any]],
    *,
    patched_revision_id: str = "",
    prior_revision_id: str = "",
    min_revision_number: int = -1,
) -> str:
    """
  Return a library-ready revision id when Reactor has propagated the revise snapshot.

  Empty string means the revision is not visible yet or does not satisfy bump criteria.
    """
    patched_revision_id = str(patched_revision_id or "").strip()
    prior_revision_id = str(prior_revision_id or "").strip()

    if patched_revision_id:
        for item in revisions:
            if str(item.get("id") or "").strip() != patched_revision_id:
                continue
            attrs = item.get("attributes") or {}
            if attrs.get("dirty") is not True:
                return patched_revision_id

    latest_revision_id = select_latest_clean_launch_revision_id(revisions)
    if not latest_revision_id:
        return ""

    if prior_revision_id and latest_revision_id == prior_revision_id:
        return ""

    if min_revision_number >= 0:
        latest_number = launch_revision_number_for_id(revisions, latest_revision_id)
        if latest_number <= min_revision_number:
            return ""

    return latest_revision_id


async def wait_for_launch_library_ready_revision(
    fetch_revisions: Callable[[], Awaitable[List[Dict[str, Any]]]],
    *,
    patched_revision_id: str = "",
    prior_revision_id: str = "",
    min_revision_number: int = -1,
    attempts: int = LAUNCH_REVISION_POLL_ATTEMPTS,
    initial_delay_sec: float = LAUNCH_REVISION_POLL_INITIAL_DELAY_SEC,
    backoff_factor: float = LAUNCH_REVISION_POLL_BACKOFF_FACTOR,
) -> str:
    """Poll Reactor until a library-ready revision is visible after revise."""
    delay = max(0.0, float(initial_delay_sec))
    max_attempts = max(1, int(attempts))

    for attempt in range(max_attempts):
        revisions = await fetch_revisions()
        revision_id = pick_library_ready_revision_id(
            revisions,
            patched_revision_id=patched_revision_id,
            prior_revision_id=prior_revision_id,
            min_revision_number=min_revision_number,
        )
        if revision_id:
            if attempt > 0:
                logger.info(
                    "Launch revision %s visible after %d propagation retry(ies)",
                    revision_id,
                    attempt,
                )
            return revision_id
        if attempt < max_attempts - 1:
            await asyncio.sleep(delay)
            delay *= max(1.0, float(backoff_factor))

    return ""
