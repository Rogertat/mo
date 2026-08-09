"""Dead-letter / failed-terminal handling for durable page tasks (Phase 4).

When a page task exhausts retries (or fails non-retryably), record a DLQ entry
so operators can inspect and optionally requeue work.

Redis key (list): ``xdr:audit:dlq:{audit_session_id}``
In-memory fallback is used when Redis is unavailable (tests / local).

See also ``core/jobs/README.md`` § Dead-letter queue.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DLQ_KEY_PREFIX = "xdr:audit:dlq"
DEFAULT_DLQ_MAX_ENTRIES = 500

_MEMORY_DLQ: Dict[str, List[str]] = {}
_MEMORY_LOCK = threading.Lock()


def dlq_key(audit_session_id: str) -> str:
    return f"{DLQ_KEY_PREFIX}:{audit_session_id}"


def _dlq_max_entries() -> int:
    raw = os.getenv("AUDIT_DLQ_MAX_ENTRIES", "").strip()
    if not raw:
        return DEFAULT_DLQ_MAX_ENTRIES
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_DLQ_MAX_ENTRIES


@dataclass
class DeadLetterEntry:
    """Serializable terminal-failure record for a page task."""

    audit_session_id: str
    audit_id: int
    page_id: str
    url: str
    attempt: int
    reason: str
    error: str = ""
    task_id: str = ""
    recorded_at: float = field(default_factory=time.time)
    terminal: bool = True

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), separators=(",", ":"), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> "DeadLetterEntry":
        data = json.loads(raw)
        return cls(
            audit_session_id=str(data.get("audit_session_id") or ""),
            audit_id=int(data.get("audit_id") or 0),
            page_id=str(data.get("page_id") or ""),
            url=str(data.get("url") or ""),
            attempt=int(data.get("attempt") or 0),
            reason=str(data.get("reason") or ""),
            error=str(data.get("error") or ""),
            task_id=str(data.get("task_id") or ""),
            recorded_at=float(data.get("recorded_at") or time.time()),
            terminal=bool(data.get("terminal", True)),
        )


def _redis_client():
    """Best-effort Redis client; returns None when unavailable."""
    try:
        from core.jobs.audit_task_config import audit_broker_url

        import redis

        url = audit_broker_url()
        client = redis.Redis.from_url(url, decode_responses=True)
        client.ping()
        return client
    except Exception:
        return None


def record_dead_letter(
    *,
    audit_session_id: str,
    audit_id: int,
    page_id: str,
    url: str,
    attempt: int,
    reason: str,
    error: str = "",
    task_id: str = "",
    client: Any = None,
) -> DeadLetterEntry:
    """Append a terminal failure to the session DLQ (Redis list or memory)."""
    entry = DeadLetterEntry(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id or 0),
        page_id=str(page_id or ""),
        url=str(url or ""),
        attempt=int(attempt or 0),
        reason=str(reason or "terminal_failure"),
        error=str(error or ""),
        task_id=str(task_id or ""),
    )
    payload = entry.to_json()
    key = dlq_key(audit_session_id)
    max_entries = _dlq_max_entries()

    redis_client = client if client is not None else _redis_client()
    stored_in_redis = False
    if redis_client is not None:
        try:
            redis_client.rpush(key, payload)
            # Trim oldest when over capacity (keep newest max_entries).
            redis_client.ltrim(key, -max_entries, -1)
            stored_in_redis = True
            logger.info(
                "audit DLQ recorded session=%s page_id=%s url=%s reason=%s",
                audit_session_id,
                page_id,
                url,
                reason,
            )
        except Exception as exc:
            logger.warning("audit DLQ Redis write failed, using memory: %s", exc)

    if not stored_in_redis:
        with _MEMORY_LOCK:
            bucket = _MEMORY_DLQ.setdefault(audit_session_id, [])
            bucket.append(payload)
            if len(bucket) > max_entries:
                del bucket[: len(bucket) - max_entries]
        logger.info(
            "audit DLQ (memory) recorded session=%s page_id=%s url=%s reason=%s",
            audit_session_id,
            page_id,
            url,
            reason,
        )
    return entry


def list_dead_letters(
    audit_session_id: str,
    *,
    client: Any = None,
    limit: int = 100,
) -> List[DeadLetterEntry]:
    """Return DLQ entries for a session (oldest first)."""
    key = dlq_key(audit_session_id)
    limit = max(1, int(limit))
    redis_client = client if client is not None else _redis_client()
    raw_items: List[str] = []
    if redis_client is not None:
        try:
            raw_items = list(redis_client.lrange(key, 0, limit - 1) or [])
        except Exception as exc:
            logger.warning("audit DLQ Redis read failed: %s", exc)
            raw_items = []
    if not raw_items:
        with _MEMORY_LOCK:
            raw_items = list(_MEMORY_DLQ.get(audit_session_id, [])[:limit])

    out: List[DeadLetterEntry] = []
    for raw in raw_items:
        try:
            out.append(DeadLetterEntry.from_json(raw))
        except Exception:
            continue
    return out


def clear_dead_letters(audit_session_id: str, *, client: Any = None) -> int:
    """Clear DLQ entries for a session; returns previous count."""
    key = dlq_key(audit_session_id)
    count = 0
    redis_client = client if client is not None else _redis_client()
    if redis_client is not None:
        try:
            count = int(redis_client.llen(key) or 0)
            redis_client.delete(key)
        except Exception:
            pass
    with _MEMORY_LOCK:
        mem = _MEMORY_DLQ.pop(audit_session_id, [])
        count = max(count, len(mem))
    return count


def route_dead_letter_queue_name() -> str:
    """Celery/routing helper: dedicated DLQ queue name for operator tooling."""
    return os.getenv("AUDIT_DLQ_QUEUE", "audit-dead-letter").strip() or "audit-dead-letter"


__all__ = [
    "DEFAULT_DLQ_MAX_ENTRIES",
    "DLQ_KEY_PREFIX",
    "DeadLetterEntry",
    "clear_dead_letters",
    "dlq_key",
    "list_dead_letters",
    "record_dead_letter",
    "route_dead_letter_queue_name",
]
