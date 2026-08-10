"""Audit Celery / durable Deep Scan task configuration (Phase 4 / E4-S1).

Default is OFF. Enable with ``AUDIT_DEEP_DURABLE_ORCHESTRATION=1``.
Does not collide with deploy-recheck Celery in ``core.deploy.recheck_tasks``.

Loads ``backend/.env`` on import so Celery worker/beat pick up ``REDIS_URL``
without requiring the operator to export variables in the shell.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_ENV_LOADED = False


def load_backend_dotenv(*, override: bool = False) -> Path:
    """Load ``backend/.env`` into ``os.environ`` (idempotent).

    ``override=False`` keeps explicitly exported shell vars winning over .env.
    """
    global _ENV_LOADED
    env_path = _BACKEND_ROOT / ".env"
    try:
        from dotenv import load_dotenv

        if env_path.is_file():
            load_dotenv(dotenv_path=env_path, override=override)
        else:
            load_dotenv(override=override)
    except Exception:
        pass
    _ENV_LOADED = True
    return env_path


# Ensure Celery app / health / tasks see REDIS_URL and durable flags from .env.
load_backend_dotenv()


QUEUE_ORCHESTRATOR = "audit-orchestrator"
QUEUE_DISCOVERY = "audit-discovery"
QUEUE_PAGE = "audit-page"
QUEUE_AGGREGATE = "audit-aggregate"

AUDIT_QUEUES = (
    QUEUE_ORCHESTRATOR,
    QUEUE_DISCOVERY,
    QUEUE_PAGE,
    QUEUE_AGGREGATE,
)

# Match docs/v2 + backend/env.example (avoid split-brain vs historical /1 default).
DEFAULT_AUDIT_BROKER_URL = "redis://localhost:6379/0"


def _truthy(name: str, default: str = "") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def durable_orchestration_enabled() -> bool:
    """Feature flag — safe default keeps in-process Deep Scan."""
    return _truthy("AUDIT_DEEP_DURABLE_ORCHESTRATION")


def schedule_use_inprocess_executor() -> bool:
    """Prefer in-process execution for scheduled Tag Scan (FastAPI-only recipe).

    Default OFF — scheduled scans enqueue via Celery durable tasks when durable
    orchestration is on. Set ``AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1`` only for
    the FastAPI-only recipe (see ``OPERATOR_FASTAPI_ONLY_AUDITS.md``).

    Even when this flag is on, **Page Scan** and **Deep Scan** still enqueue
    Celery when durable orchestration is enabled so results match Manual Diagnose.
    """

    return _truthy("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "false")


def schedule_beat_enabled() -> bool:
    """When true, Celery Beat may run ``audit.sweep_due_schedules`` (default ON).

    FastAPI-only recipe sets this to ``0`` and relies on the API loop instead.
    """
    return _truthy("AUDIT_SCHEDULE_BEAT_ENABLED", "1")


def schedule_api_loop_enabled() -> bool:
    """FastAPI in-process schedule poller.

    Default OFF — Celery Beat is the sole production timer when durable workers
    are deployed. FastAPI-only recipe sets ``AUDIT_SCHEDULE_API_LOOP_ENABLED=1``
    and ``AUDIT_SCHEDULE_BEAT_ENABLED=0``. Both timers off fails loud
    (``no_schedule_timer``).
    """
    return _truthy("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")


def schedule_beat_interval_seconds() -> int:
    """How often Beat enqueues a due-schedule sweep (default 30s)."""
    return _int_env("AUDIT_SCHEDULE_BEAT_SECONDS", 30)


def audit_broker_url() -> str:
    """Resolve Celery broker URL; default Redis DB 0 (aligned with docs / env.example)."""
    return (
        (os.getenv("AUDIT_CELERY_BROKER_URL") or "").strip()
        or (os.getenv("CELERY_BROKER_URL") or "").strip()
        or (os.getenv("REDIS_URL") or "").strip()
        or DEFAULT_AUDIT_BROKER_URL
    )


def audit_result_backend() -> str:
    return (
        (os.getenv("AUDIT_CELERY_RESULT_BACKEND") or "").strip()
        or audit_broker_url()
    )


@dataclass(frozen=True)
class AuditTaskLimits:
    orchestrator_soft: int = 3300
    orchestrator_hard: int = 3600
    discovery_soft: int = 2400
    discovery_hard: int = 2700
    # Soft/hard above CDP page budget so Celery does not kill heavy Deep Scan pages.
    # Defaults allow ~6–7 minutes per page (was ~195/210s).
    page_soft: int = 360
    page_hard: int = 420
    aggregate_soft: int = 300
    aggregate_hard: int = 360
    visibility_timeout: int = 420
    worker_prefetch: int = 1
    page_max_retries: int = 1
    # Size to page-worker count for single-domain audits (Phase 13.2/13.3).
    per_domain_concurrency: int = 2
    # Cap number of page scan tasks that may be "in flight" per audit session.
    # This prevents one large audit from flooding the global `audit-page` queue.
    max_inflight_pages_per_audit: int = 5


def load_audit_task_limits() -> AuditTaskLimits:
    orchestrator_soft = _int_env("AUDIT_TASK_ORCHESTRATOR_SOFT", 3300)
    orchestrator_hard = _int_env("AUDIT_TASK_ORCHESTRATOR_HARD", 3600)
    discovery_soft = _int_env("AUDIT_TASK_DISCOVERY_SOFT", 2400)
    discovery_hard = _int_env("AUDIT_TASK_DISCOVERY_HARD", 2700)
    page_soft = _int_env("AUDIT_TASK_PAGE_SOFT", 360)
    page_hard = _int_env("AUDIT_TASK_PAGE_HARD", 420)
    aggregate_soft = _int_env("AUDIT_TASK_AGGREGATE_SOFT", 300)
    aggregate_hard = _int_env("AUDIT_TASK_AGGREGATE_HARD", 360)
    # Visibility must exceed the longest running task or Redis reclaims an
    # in-flight discover_urls into unacked/ghost state while Chrome still runs.
    visibility_default = max(
        discovery_hard,
        orchestrator_hard,
        page_hard,
        aggregate_hard,
        900,
    )
    # Never allow an explicit low visibility timeout to reclaim in-flight
    # discover_urls (common misconfig: AUDIT_TASK_VISIBILITY_TIMEOUT=600 while
    # discovery_hard is hours). Clamp up to the longest hard limit.
    configured_visibility = _int_env(
        "AUDIT_TASK_VISIBILITY_TIMEOUT", visibility_default
    )
    visibility_timeout = max(int(configured_visibility), int(visibility_default))
    return AuditTaskLimits(
        orchestrator_soft=orchestrator_soft,
        orchestrator_hard=orchestrator_hard,
        discovery_soft=discovery_soft,
        discovery_hard=discovery_hard,
        page_soft=page_soft,
        page_hard=page_hard,
        aggregate_soft=aggregate_soft,
        aggregate_hard=aggregate_hard,
        visibility_timeout=visibility_timeout,
        worker_prefetch=_int_env("AUDIT_TASK_WORKER_PREFETCH", 1),
        page_max_retries=_int_env("AUDIT_TASK_PAGE_MAX_RETRIES", 1),
        per_domain_concurrency=_int_env("AUDIT_TASK_PER_DOMAIN_CONCURRENCY", 2),
        max_inflight_pages_per_audit=_int_env(
            "AUDIT_TASK_MAX_INFLIGHT_PAGES_PER_AUDIT", 5
        ),
    )


def discovering_stuck_threshold_seconds(
    *, discovery_budget_s: Optional[int] = None
) -> int:
    """Age after which DISCOVERING+0 pages is redispatched / failed-loud.

    Default is discovery budget + 180s (floor 1080). Pass the per-run scaled
    ``discovery_budget_s`` when known so large sites are not cancelled early.
    """
    if discovery_budget_s is not None:
        try:
            budget = max(1, int(discovery_budget_s))
        except (TypeError, ValueError):
            budget = discovery_budget_seconds()
    else:
        budget = discovery_budget_seconds()
    default = max(budget + 180, 1080)
    explicit = (os.getenv("AUDIT_DISCOVERING_STUCK_SECONDS") or "").strip()
    if explicit and discovery_budget_s is None:
        return _int_env("AUDIT_DISCOVERING_STUCK_SECONDS", default)
    if explicit and discovery_budget_s is not None:
        # Explicit global floor still applies, but never below this run's budget+180.
        try:
            configured = max(1, int(explicit))
        except ValueError:
            configured = default
        return max(configured, default)
    return default


def discovery_budget_seconds(
    *,
    requested_page_target: Optional[int] = None,
    estimated_pages: Optional[int] = None,
    entry_url: Optional[str] = None,
) -> int:
    """CDP BFS discovery wall-clock budget (scaled when page hints provided)."""
    try:
        from env_defaults import (
            env_audit_deep_cdp_discovery_budget_s,
            scaled_deep_cdp_discovery_budget_s,
        )

        if (
            requested_page_target is not None
            or estimated_pages is not None
            or entry_url
        ):
            return int(
                scaled_deep_cdp_discovery_budget_s(
                    requested_page_target=requested_page_target,
                    estimated_pages=estimated_pages,
                    entry_url=entry_url,
                )
            )
        return int(env_audit_deep_cdp_discovery_budget_s())
    except Exception:
        return 900


def resolve_stamped_discovery_budget_s(
    tech: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
) -> Optional[int]:
    """Read per-run scaled discovery budget from audit maps when present."""
    tech_map = dict(tech or {})
    evidence_map = dict(evidence or {})
    sources = (
        tech_map,
        evidence_map,
        dict(tech_map.get("discovery_meta") or {}),
        dict(tech_map.get("inventory_reconciliation") or {}),
        dict(evidence_map.get("coverage_summary") or {}),
    )
    for source in sources:
        raw = source.get("discovery_budget_s")
        if raw is None:
            continue
        try:
            value = int(float(raw))
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


_DEFAULT_SCHEDULE_STUCK_S = 420
_DEFAULT_DURABLE_STUCK_FLOOR_S = 1800


def schedule_stuck_threshold_seconds() -> int:
    """Age for scheduled zero-scenario cancel (default 420s).

    Intentionally shorter than discovery budget. Deep/durable discovering is
    protected by ``should_skip_stuck_cancel_for_durable`` / discovering recovery
    — do not raise this to “cover” discovery; raise
    ``AUDIT_DISCOVERING_STUCK_SECONDS`` / discovery budget instead.
    """
    return _int_env("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", _DEFAULT_SCHEDULE_STUCK_S)


def durable_stuck_threshold_seconds() -> int:
    """Zero-progress durable fail-loud threshold (default floor 1800s).

    Always clamped to at least ``discovering_stuck_threshold_seconds()`` so a
    mis-set ``AUDIT_DURABLE_STUCK_AUDIT_SECONDS`` cannot cancel healthy
    discovery before discovering recovery runs.
    """
    discovering = discovering_stuck_threshold_seconds()
    floor = max(_DEFAULT_DURABLE_STUCK_FLOOR_S, discovering)
    raw = (os.getenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS") or "").strip()
    if not raw:
        return int(floor)
    try:
        configured = max(1, int(raw))
    except ValueError:
        return int(floor)
    return max(int(configured), int(discovering))


def defer_max_attempts() -> int:
    """Lease attempts that may defer-to-end before terminal page fail.

    Default ``1``: first fail → end of queue → one retry → fail that item only.
    """
    return _int_env("AUDIT_DEFER_MAX_ATTEMPTS", 1)


def aligned_deep_scan_timeouts() -> Dict[str, Any]:
    """Operator-facing snapshot of phase-aligned Deep Scan timeouts."""
    budget = discovery_budget_seconds()
    discovering = discovering_stuck_threshold_seconds()
    schedule = schedule_stuck_threshold_seconds()
    durable = durable_stuck_threshold_seconds()
    defer_n = defer_max_attempts()
    notes: List[str] = []
    if schedule < budget:
        notes.append(
            "schedule_stuck_lt_discovery_budget_ok_deep_discovering_is_skipped"
        )
    if durable < discovering:
        notes.append("durable_stuck_lt_discovering_unexpected")
    if discovering < budget + 60:
        notes.append("discovering_stuck_too_close_to_discovery_budget")
    return {
        "discovery_budget_s": budget,
        "schedule_stuck_s": schedule,
        "discovering_stuck_s": discovering,
        "durable_stuck_s": durable,
        "defer_max_attempts": defer_n,
        "aligned": durable >= discovering >= budget,
        "notes": notes,
    }


def audit_page_workers() -> int:
    """Parallel page-worker processes / prefork concurrency (Phase 13.3)."""
    return _int_env("AUDIT_PAGE_WORKERS", 2)


def audit_watchdog_interval_seconds() -> int:
    """Celery Beat interval for ``audit.watchdog`` (default 15s)."""
    return _int_env("AUDIT_WATCHDOG_INTERVAL_S", 15)


def audit_run_deadline_seconds(*, page_count: int = 0) -> int:
    """Whole-run deadline for durable audits (Phase 13.1).

    Explicit ``AUDIT_RUN_DEADLINE_S`` wins. Otherwise scales with page count
    using page hard limit (min 1h).
    """
    explicit = (os.getenv("AUDIT_RUN_DEADLINE_S") or "").strip()
    if explicit:
        try:
            return max(60, int(explicit))
        except ValueError:
            pass
    limits = load_audit_task_limits()
    pages = max(1, int(page_count or 0))
    return max(3600, int(pages * limits.page_hard * 1.5))


def audit_orphan_reaper_stale_seconds() -> int:
    """RUNNING audits older than this without heartbeat are reaped (Phase 13.5)."""
    return _int_env("AUDIT_ORPHAN_REAPER_STALE_S", 900)


def domain_busy_retry_countdown_seconds() -> float:
    """Jittered backoff for domain-concurrency Celery retries."""
    import random

    base = float(_int_env("AUDIT_DOMAIN_BUSY_RETRY_BASE_S", 3))
    return round(base + random.uniform(0.0, base), 2)


def celery_eager_mode() -> bool:
    """Use Celery eager mode for unit tests / local without workers."""
    return _truthy("AUDIT_CELERY_TASK_ALWAYS_EAGER", "0") or _truthy(
        "CELERY_TASK_ALWAYS_EAGER", "0"
    )


def progress_channel(session_id: str) -> str:
    return f"xdr:audit:progress:{session_id}"


def cancel_key(session_id: str) -> str:
    return f"xdr:audit:cancel:{session_id}"


def frontier_key_prefix(session_id: str) -> str:
    return f"xdr:deep_frontier:{session_id}"


def page_ledger_key_prefix(session_id: str) -> str:
    return f"xdr:deep_page_ledger:{session_id}"


def progress_snapshot_key(session_id: str) -> str:
    return f"xdr:audit:progress_snapshot:{session_id}"


def schedule_sweep_heartbeat_key() -> str:
    """Redis key written by ``audit.sweep_due_schedules`` (Celery Beat + worker)."""
    return "xdr:audit:schedule_beat:last_sweep"


def record_schedule_sweep_heartbeat() -> bool:
    """Stamp last successful schedule sweep (used to detect a missing Beat/worker)."""
    client = _redis_client()
    if client is None:
        return False
    try:
        from datetime import datetime, timezone

        client.set(
            schedule_sweep_heartbeat_key(),
            datetime.now(timezone.utc).isoformat(),
            ex=86400 * 7,
        )
        return True
    except Exception as exc:
        logger.warning("Redis schedule sweep heartbeat write failed: %s", exc)
        return False


def read_schedule_sweep_heartbeat_age_seconds() -> Optional[float]:
    """Seconds since last sweep heartbeat, or ``None`` when unknown / missing."""
    client = _redis_client()
    if client is None:
        return None
    try:
        from datetime import datetime, timezone

        raw = client.get(schedule_sweep_heartbeat_key())
        if not raw:
            return None
        text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - parsed).total_seconds())
    except Exception as exc:
        logger.warning("Redis schedule sweep heartbeat read failed: %s", exc)
        return None


def resolve_optional_redis_url() -> Optional[str]:
    for var in (
        "AUDIT_CELERY_BROKER_URL",
        "REDIS_URL",
        "CELERY_BROKER_URL",
        "BROKER_URL",
    ):
        value = (os.getenv(var) or "").strip()
        if value.startswith("redis://"):
            return value
    return None


def make_redis_client(
    url: Optional[str] = None,
    *,
    decode_responses: bool = True,
    socket_connect_timeout: float = 2.0,
):
    """Create a Redis client.

    Forces RESP2 (``protocol=2``) so redis-py 5+/8 can talk to older Windows
    Redis builds (e.g. 3.0.x) that reject the HELLO handshake.
    """
    resolved = (url or resolve_optional_redis_url() or "").strip()
    if not resolved:
        return None
    import redis

    return redis.from_url(
        resolved,
        decode_responses=decode_responses,
        socket_connect_timeout=socket_connect_timeout,
        protocol=2,
    )


def _redis_client():
    return make_redis_client()


def set_cancel_requested(session_id: str, *, ttl_seconds: int = 86400) -> bool:
    client = _redis_client()
    if client is None:
        return False
    try:
        client.set(cancel_key(session_id), "1", ex=max(60, int(ttl_seconds)))
        return True
    except Exception as exc:
        logger.warning("Redis set_cancel_requested failed session=%s: %s", session_id, exc)
        return False


def clear_cancel_requested(session_id: str) -> bool:
    client = _redis_client()
    if client is None:
        return False
    try:
        client.delete(cancel_key(session_id))
        return True
    except Exception as exc:
        logger.warning("Redis clear_cancel_requested failed session=%s: %s", session_id, exc)
        return False


def is_cancel_requested(session_id: str) -> bool:
    client = _redis_client()
    if client is None:
        return False
    try:
        return bool(client.exists(cancel_key(session_id)))
    except Exception as exc:
        logger.warning("Redis is_cancel_requested failed session=%s: %s", session_id, exc)
        return False


def persist_progress_snapshot(
    session_id: str,
    event: Dict[str, Any],
    *,
    ttl_seconds: int = 86400,
) -> bool:
    client = _redis_client()
    if client is None:
        return False
    try:
        client.set(
            progress_snapshot_key(session_id),
            json.dumps(event),
            ex=max(60, int(ttl_seconds)),
        )
        return True
    except Exception as exc:
        logger.warning("Redis persist_progress_snapshot failed session=%s: %s", session_id, exc)
        return False
