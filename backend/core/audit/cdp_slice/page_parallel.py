"""Opt-in Diagnose Deep Scan: up to N pages in flight in one /run_audit task.

Default OFF (``AUDIT_RUN_AUDIT_PAGE_PARALLEL``). One solo ``run-audit``
worker cannot run N Celery tasks at once, so this overlaps Chromiums
inside ``run_multi`` (semaphore). Does not change 0.7 / 0.35 wait defaults.
"""

from __future__ import annotations

DEFAULT_INFLIGHT = 5
MAX_INFLIGHT = 8
# Exclusive scenario_id block per page so parallel inserts cannot collide
# even when sibling INFO rows are on (Phase 3b off).
SCENARIO_SLOT = 2000


def page_parallel_enabled() -> bool:
    try:
        from env_defaults import env_audit_run_audit_page_parallel

        return bool(env_audit_run_audit_page_parallel())
    except Exception:
        return False


def page_parallel_n() -> int:
    """In-flight page cap when the flag is on. 1..8, default 5."""
    try:
        from env_defaults import env_audit_run_audit_page_parallel_n

        n = int(env_audit_run_audit_page_parallel_n())
    except Exception:
        n = DEFAULT_INFLIGHT
    if n < 1:
        return 1
    return min(n, MAX_INFLIGHT)


def scenario_offset_for_page(page_index: int) -> int:
    """1-based page index → starting scenario_id offset."""
    try:
        idx = int(page_index)
    except (TypeError, ValueError):
        idx = 1
    if idx < 1:
        idx = 1
    return (idx - 1) * SCENARIO_SLOT
