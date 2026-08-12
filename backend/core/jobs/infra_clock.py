"""Infrastructure clock skew checks (local host vs Redis broker)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict

from core.jobs.audit_task_config import audit_broker_url, load_backend_dotenv
from util.utc_time import utc_now

logger = logging.getLogger(__name__)

# Celery gossip emits "Substantial drift" above ~30s; broker skew above this is
# real NTP drift.
DEFAULT_MAX_SKEW_S = 2.0


def _utc_now() -> datetime:
    return utc_now()


def _redis_utc_from_time_reply(reply: tuple[int, int]) -> datetime:
    seconds, micro = reply
    return datetime.fromtimestamp(seconds + micro / 1_000_000, tz=timezone.utc)


def check_infra_clock_skew(
    *, max_skew_s: float = DEFAULT_MAX_SKEW_S
) -> Dict[str, Any]:
    """Compare local UTC clock to Redis ``TIME`` on the audit broker.

    Returns a dict with ``ok``, ``skew_s``, timestamps, and operator hints.
    """
    load_backend_dotenv()
    broker = audit_broker_url()
    local = _utc_now()
    result: Dict[str, Any] = {
        "ok": True,
        "local_utc": local.isoformat(),
        "redis_utc": "",
        "broker_url": broker,
        "skew_s": None,
        "max_skew_s": max_skew_s,
        "warnings": [],
        "hints": [],
    }

    if not broker:
        result["ok"] = False
        result["warnings"].append("broker_not_configured")
        result["hints"].append(
            "Set REDIS_URL or AUDIT_CELERY_BROKER_URL in backend/.env"
        )
        return result

    try:
        import redis

        client = redis.from_url(broker, socket_connect_timeout=3, protocol=2)
        if not client.ping():
            raise RuntimeError("redis_ping_failed")
        redis_utc = _redis_utc_from_time_reply(client.time())
    except Exception as exc:
        logger.warning("Redis TIME probe failed: %s", exc)
        result["ok"] = False
        result["warnings"].append(f"redis_time_probe_failed: {exc}")
        result["hints"].append(
            "Ensure the Redis host is reachable and NTP-synced "
            "(scripts/check-clock-sync.ps1)."
        )
        return result

    skew = (local - redis_utc).total_seconds()
    result["redis_utc"] = redis_utc.isoformat()
    result["skew_s"] = round(skew, 3)

    if abs(skew) > max_skew_s:
        result["ok"] = False
        result["warnings"].append(
            f"clock_skew_s={skew:.1f}: local host and Redis broker clocks "
            f"differ by more than {max_skew_s}s."
        )
        result["hints"].extend(
            [
                "Windows (admin): scripts/fix-windows-clock-sync.ps1",
                "Verify NTP on the Redis host "
                "(10.100.21.224 or your broker IP).",
                "After sync, restart Celery workers and Beat.",
            ]
        )
    return result


if __name__ == "__main__":
    import json

    print(json.dumps(check_infra_clock_skew(), indent=2))
