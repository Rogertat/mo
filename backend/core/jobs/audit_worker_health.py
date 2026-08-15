"""Audit Celery worker health helpers (Phase 4 / E4-S1 + P1 topology)."""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional

from core.jobs.audit_task_config import (
    AUDIT_QUEUES,
    audit_broker_url,
    durable_orchestration_enabled,
    load_audit_task_limits,
    load_backend_dotenv,
    resolve_optional_redis_url,
    schedule_api_loop_enabled,
    schedule_beat_enabled,
)
from core.jobs.infra_clock import check_infra_clock_skew

logger = logging.getLogger(__name__)

# Expected local durable worker name prefixes from run-audit-worker.bat.
_KNOWN_WORKER_PREFIXES = (
    "audit-control@",
    "audit-discovery@",
    "audit-page-",
)

# Hostname-style ids (e.g. celery@1c2d308a5d2c) often mean a foreign container.
_FOREIGN_HEX_HOST = re.compile(r"^celery@[0-9a-f]{8,}$", re.IGNORECASE)

NO_PAGE_WORKER_REASON = (
    "no_audit_page_worker: start run-audit-worker.bat "
    "(audit-page-N consumes audit-page). Page/Deep scan cannot run."
)


def classify_audit_workers(worker_names: List[str]) -> Dict[str, List[str]]:
    """Split inspect worker names into known audit topology vs foreign."""
    known: List[str] = []
    foreign: List[str] = []
    for raw in worker_names:
        name = str(raw or "").strip()
        if not name:
            continue
        if any(name.startswith(prefix) for prefix in _KNOWN_WORKER_PREFIXES):
            known.append(name)
        else:
            foreign.append(name)
    return {"known": known, "foreign": foreign}


def _probe_celery_workers(*, timeout: float = 2.0) -> Dict[str, Any]:
    """Best-effort Celery inspect ping / active queues (no raise)."""
    try:
        from core.jobs.audit_celery_app import audit_celery_app

        insp = audit_celery_app.control.inspect(timeout=timeout)
        pinged = insp.ping() or {}
        active_queues = insp.active_queues() or {}
        names = sorted({*pinged.keys(), *active_queues.keys()})
        classified = classify_audit_workers(names)
        queue_map: Dict[str, List[str]] = {}
        for worker, entries in active_queues.items():
            queue_map[worker] = [
                str(e.get("name") or "")
                for e in (entries or [])
                if isinstance(e, dict)
            ]
        return {
            "ok": True,
            "workers": names,
            "known_workers": classified["known"],
            "foreign_workers": classified["foreign"],
            "active_queues": queue_map,
            "error": "",
        }
    except Exception as exc:
        logger.warning("Celery worker inspect failed: %s", exc)
        return {
            "ok": False,
            "workers": [],
            "known_workers": [],
            "foreign_workers": [],
            "active_queues": {},
            "error": str(exc),
        }


def _foreign_worker_warnings(foreign: List[str]) -> List[str]:
    warnings: List[str] = []
    if not foreign:
        return warnings
    warnings.append(
        "Foreign Celery worker(s) share this broker: "
        + ", ".join(foreign)
        + ". They can steal audit tasks / hold unacked messages and cause "
        "clock-drift gossip. Stop them or use a dedicated Redis DB "
        "(AUDIT_CELERY_BROKER_URL / REDIS_URL)."
    )
    for name in foreign:
        if _FOREIGN_HEX_HOST.match(name):
            warnings.append(
                f"{name} looks like a container hostname — likely not this "
                "repo's run-audit-worker.bat topology."
            )
            break
    return warnings


def audit_worker_health(*, inspect_workers: bool = True) -> Dict[str, Any]:
    """Return a health snapshot operators can print from the worker process."""
    load_backend_dotenv()
    limits = load_audit_task_limits()
    redis_url = resolve_optional_redis_url()
    broker = audit_broker_url()
    broker_ok = False
    broker_error = ""
    if redis_url or broker:
        try:
            import redis

            client = redis.from_url(
                redis_url or broker, socket_connect_timeout=2, protocol=2
            )
            broker_ok = bool(client.ping())
        except Exception as exc:
            broker_error = str(exc)
            logger.warning("Redis/Celery broker ping failed: %s", exc)

    probe: Dict[str, Any] = {
        "ok": False,
        "workers": [],
        "known_workers": [],
        "foreign_workers": [],
        "active_queues": {},
        "error": "inspect_skipped",
    }
    if inspect_workers and broker_ok:
        probe = _probe_celery_workers()

    foreign = list(probe.get("foreign_workers") or [])
    warnings = _foreign_worker_warnings(foreign)
    clock = check_infra_clock_skew()
    warnings.extend(clock.get("warnings") or [])
    if schedule_beat_enabled() is False and schedule_api_loop_enabled():
        # Informational — not a failure; ops often run FastAPI schedule loop.
        pass
    if not schedule_beat_enabled() and not schedule_api_loop_enabled():
        warnings.append(
            "no_schedule_timer: both AUDIT_SCHEDULE_BEAT_ENABLED and "
            "AUDIT_SCHEDULE_API_LOOP_ENABLED are off."
        )

    degraded = bool(
        (durable_orchestration_enabled() and not broker_ok)
        or foreign
        or not clock.get("ok", True)
    )
    status = "ok"
    if degraded:
        status = "degraded"
    elif not durable_orchestration_enabled():
        status = "ok"

    return {
        "app": "audit_deep_scan",
        "durable_orchestration_enabled": durable_orchestration_enabled(),
        "schedule_beat_enabled": schedule_beat_enabled(),
        "schedule_api_loop_enabled": schedule_api_loop_enabled(),
        "broker_url": broker,
        "broker_url_configured": bool(broker),
        "broker_reachable": broker_ok,
        "broker_error": broker_error,
        "queues": list(AUDIT_QUEUES),
        "worker_topology": {
            "control_queues": ["audit-orchestrator", "audit-aggregate"],
            "discovery_queues": ["audit-discovery"],
            "page_queues": ["audit-page"],
            "expected_name_prefixes": list(_KNOWN_WORKER_PREFIXES),
        },
        "workers": {
            "inspect_ok": bool(probe.get("ok")),
            "inspect_error": probe.get("error") or "",
            "all": list(probe.get("workers") or []),
            "known": list(probe.get("known_workers") or []),
            "foreign": foreign,
            "active_queues": probe.get("active_queues") or {},
        },
        "warnings": warnings,
        "clock": clock,
        "limits": {
            "discovery_soft": limits.discovery_soft,
            "discovery_hard": limits.discovery_hard,
            "orchestrator_soft": limits.orchestrator_soft,
            "orchestrator_hard": limits.orchestrator_hard,
            "page_soft": limits.page_soft,
            "page_hard": limits.page_hard,
            "page_max_retries": limits.page_max_retries,
            "per_domain_concurrency": limits.per_domain_concurrency,
            "worker_prefetch": limits.worker_prefetch,
            "visibility_timeout": limits.visibility_timeout,
        },
        "deep_scan_timeouts": _deep_scan_timeout_health(),
        "status": status,
    }


def _deep_scan_timeout_health() -> Dict[str, Any]:
    try:
        from core.jobs.audit_task_config import aligned_deep_scan_timeouts

        return aligned_deep_scan_timeouts()
    except Exception as exc:
        return {"aligned": False, "error": str(exc)[:200]}


def block_foreign_workers_on_enqueue() -> bool:
    """When true, refuse Celery enqueue if foreign workers share the broker.

    Default ON while durable orchestration is enabled. Set
    ``AUDIT_BLOCK_FOREIGN_WORKERS=0`` only for deliberate multi-tenant brokers.
    """
    raw = (os.getenv("AUDIT_BLOCK_FOREIGN_WORKERS") or "").strip()
    if not raw:
        return durable_orchestration_enabled()
    return raw.lower() in ("1", "true", "yes", "on")


def require_control_worker_on_enqueue() -> bool:
    """When true, refuse Celery enqueue if no ``audit-control@*`` worker is up."""
    raw = (os.getenv("AUDIT_REQUIRE_CONTROL_WORKER") or "").strip()
    if not raw:
        return durable_orchestration_enabled()
    return raw.lower() in ("1", "true", "yes", "on")


def require_page_worker_on_enqueue() -> bool:
    """When true, refuse Page/Deep enqueue if no ``audit-page`` consumer is up."""
    raw = (os.getenv("AUDIT_REQUIRE_PAGE_WORKER") or "").strip()
    if not raw:
        return durable_orchestration_enabled()
    return raw.lower() in ("1", "true", "yes", "on")


def scan_type_requires_page_worker(scan_type: str) -> bool:
    """Page and Deep scans dispatch ``audit.scan_page``; Tag Scan does not."""
    from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE

    return str(scan_type or "").strip() in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}


def collect_page_consumers(
    known_workers: List[str],
    active_queues: Dict[str, List[str]],
) -> List[str]:
    """Workers named ``audit-page-*`` or consuming the ``audit-page`` queue."""
    ordered: List[str] = []
    seen = set()
    for worker, queues in (active_queues or {}).items():
        if "audit-page" not in (queues or []):
            continue
        name = str(worker or "").strip()
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)
    for raw in known_workers or []:
        name = str(raw or "").strip()
        if name.startswith("audit-page-") and name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def page_workers_available(
    health: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Inspect snapshot: whether any worker can consume ``audit.scan_page``."""
    snapshot = health if health is not None else audit_worker_health(
        inspect_workers=True
    )
    workers = snapshot.get("workers") or {}
    known = list(workers.get("known") or [])
    queues = workers.get("active_queues") or {}
    consumers = collect_page_consumers(known, queues)
    return {
        "inspect_ok": bool(workers.get("inspect_ok")),
        "has_page_worker": bool(consumers),
        "page_consumers": consumers,
    }


def check_enqueue_preflight(
    *,
    inspect_timeout: float = 2.0,
    scan_type: str = "",
) -> Dict[str, Any]:
    """Decide whether it is safe to put work on shared audit-* Celery queues.

    Foreign workers (e.g. ``celery@1c2d308a5d2c``) can steal ``audit.orchestrate_*``
    tasks, fail them with NotRegistered / signature skew, and leave the UI in
    RUNNING until the watchdog aborts — exactly the first-tag-scan failure mode.
    """
    _ = inspect_timeout  # reserved for future probe tuning
    health = audit_worker_health(inspect_workers=True)
    foreign = list((health.get("workers") or {}).get("foreign") or [])
    known = list((health.get("workers") or {}).get("known") or [])
    inspect_ok = bool((health.get("workers") or {}).get("inspect_ok"))
    has_control = any(str(n).startswith("audit-control@") for n in known)
    orchestrator_consumers = [
        worker
        for worker, queues in ((health.get("workers") or {}).get("active_queues") or {}).items()
        if "audit-orchestrator" in (queues or [])
    ]
    foreign_on_orchestrator = [
        w for w in orchestrator_consumers if w in foreign or not any(
            str(w).startswith(p) for p in _KNOWN_WORKER_PREFIXES
        )
    ]
    active_queues = (health.get("workers") or {}).get("active_queues") or {}
    page_consumers = collect_page_consumers(known, active_queues)
    has_page = bool(page_consumers)

    result: Dict[str, Any] = {
        "ok": True,
        "reason": "",
        "broker_url": health.get("broker_url"),
        "broker_reachable": bool(health.get("broker_reachable")),
        "inspect_ok": inspect_ok,
        "known_workers": known,
        "foreign_workers": foreign,
        "orchestrator_consumers": orchestrator_consumers,
        "foreign_on_orchestrator": foreign_on_orchestrator,
        "has_control_worker": has_control,
        "has_page_worker": has_page,
        "page_consumers": page_consumers,
        "warnings": list(health.get("warnings") or []),
    }

    if not health.get("broker_reachable"):
        result["ok"] = False
        result["reason"] = "broker_unreachable"
        return result

    if block_foreign_workers_on_enqueue() and (foreign or foreign_on_orchestrator):
        names = foreign_on_orchestrator or foreign
        result["ok"] = False
        result["reason"] = (
            "foreign_workers_on_broker: "
            + ", ".join(names)
            + ". Stop them or set AUDIT_CELERY_BROKER_URL to a dedicated Redis DB."
        )
        return result

    if require_control_worker_on_enqueue() and inspect_ok and not has_control:
        result["ok"] = False
        result["reason"] = (
            "no_audit_control_worker: start run-audit-worker.bat "
            "(audit-control consumes audit-orchestrator)."
        )
        return result

    if (
        scan_type_requires_page_worker(scan_type)
        and require_page_worker_on_enqueue()
        and inspect_ok
        and not has_page
    ):
        result["ok"] = False
        result["reason"] = NO_PAGE_WORKER_REASON
        return result

    return result


def print_audit_worker_health() -> None:
    import json

    print(json.dumps(audit_worker_health(), indent=2))


if __name__ == "__main__":
    print_audit_worker_health()
