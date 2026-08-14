"""Per Launch property deploy lock — prevents concurrent Adobe heal/deploy races."""

from __future__ import annotations

import logging
import os
import threading
from typing import Dict, Optional

logger = logging.getLogger(__name__)

LAUNCH_DEPLOY_LOCK_TTL_SEC = 1800
_REDIS_KEY_PREFIX = "xdr:adobe_launch_deploy:lock:"

_in_process_holders: Dict[str, str] = {}
_in_process_guard = threading.Lock()


def _normalize_property_id(property_id: str) -> str:
    return str(property_id or "").strip()


def _normalize_implementation_id(implementation_id: str) -> str:
    return str(implementation_id or "").strip()


def _redis_url() -> Optional[str]:
    for var in ("REDIS_URL", "CELERY_BROKER_URL", "BROKER_URL"):
        value = (os.environ.get(var) or "").strip()
        if value.startswith("redis://"):
            return value.split("?", 1)[0]
    return None


def launch_deploy_lock_key(property_id: str) -> str:
    return f"{_REDIS_KEY_PREFIX}{_normalize_property_id(property_id)}"


def _try_acquire_redis_lock(property_id: str, implementation_id: str) -> Optional[bool]:
    """
    Attempt a Redis lock. Returns True/False when Redis is used, or None when unavailable.
    """
    url = _redis_url()
    if not url:
        return None
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    if not property_id or not implementation_id:
        return None
    try:
        import redis as redis_mod

        client = redis_mod.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=5,
        )
        acquired = bool(
            client.set(
                launch_deploy_lock_key(property_id),
                implementation_id,
                nx=True,
                ex=LAUNCH_DEPLOY_LOCK_TTL_SEC,
            )
        )
        if acquired:
            logger.info(
                "Launch deploy Redis lock acquired property=%s implementation=%s",
                property_id,
                implementation_id,
            )
        else:
            holder = client.get(launch_deploy_lock_key(property_id)) or ""
            logger.warning(
                "Launch deploy Redis lock denied property=%s requested=%s holder=%s",
                property_id,
                implementation_id,
                holder,
            )
        return acquired
    except Exception as exc:
        logger.warning(
            "Launch deploy Redis lock unavailable; falling back to in-process lock: %s",
            exc,
        )
        return None


def _release_redis_lock(property_id: str, implementation_id: str) -> bool:
    url = _redis_url()
    if not url:
        return False
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    if not property_id or not implementation_id:
        return False
    try:
        import redis as redis_mod

        client = redis_mod.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=5,
        )
        lua = (
            "if redis.call('get', KEYS[1]) == ARGV[1] then "
            "return redis.call('del', KEYS[1]) else return 0 end"
        )
        released = bool(
            client.eval(lua, 1, launch_deploy_lock_key(property_id), implementation_id)
        )
        if released:
            logger.info(
                "Launch deploy Redis lock released property=%s implementation=%s",
                property_id,
                implementation_id,
            )
        return released
    except Exception as exc:
        logger.warning(
            "Launch deploy Redis lock release failed property=%s: %s",
            property_id,
            exc,
        )
        return False


def _acquire_in_process_lock(property_id: str, implementation_id: str) -> bool:
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    with _in_process_guard:
        holder = _in_process_holders.get(property_id)
        if holder and holder != implementation_id:
            logger.warning(
                "Launch deploy in-process lock denied property=%s requested=%s holder=%s",
                property_id,
                implementation_id,
                holder,
            )
            return False
        _in_process_holders[property_id] = implementation_id
        logger.info(
            "Launch deploy in-process lock acquired property=%s implementation=%s",
            property_id,
            implementation_id,
        )
        return True


def _release_in_process_lock(property_id: str, implementation_id: str) -> bool:
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    with _in_process_guard:
        holder = _in_process_holders.get(property_id)
        if holder != implementation_id:
            return False
        _in_process_holders.pop(property_id, None)
        logger.info(
            "Launch deploy in-process lock released property=%s implementation=%s",
            property_id,
            implementation_id,
        )
        return True


def get_launch_property_deploy_lock_holder(property_id: str) -> Optional[str]:
    """Return the implementation_id holding the deploy lock, if any."""
    property_id = _normalize_property_id(property_id)
    if not property_id:
        return None

    url = _redis_url()
    if url:
        try:
            import redis as redis_mod

            client = redis_mod.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=5,
            )
            holder = str(client.get(launch_deploy_lock_key(property_id)) or "").strip()
            if holder:
                return holder
        except Exception:
            pass

    with _in_process_guard:
        return _in_process_holders.get(property_id)


def acquire_launch_property_deploy_lock(property_id: str, implementation_id: str) -> bool:
    """Acquire an exclusive deploy lock for a Launch property."""
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    if not property_id or not implementation_id:
        return True

    redis_result = _try_acquire_redis_lock(property_id, implementation_id)
    if redis_result is not None:
        if redis_result:
            _acquire_in_process_lock(property_id, implementation_id)
        return redis_result

    return _acquire_in_process_lock(property_id, implementation_id)


def release_launch_property_deploy_lock(property_id: str, implementation_id: str) -> None:
    """Release the deploy lock when held by the given implementation."""
    property_id = _normalize_property_id(property_id)
    implementation_id = _normalize_implementation_id(implementation_id)
    if not property_id or not implementation_id:
        return

    _release_in_process_lock(property_id, implementation_id)
    _release_redis_lock(property_id, implementation_id)


def reset_launch_deploy_locks_for_tests() -> None:
    """Clear in-process lock state (unit tests only)."""
    with _in_process_guard:
        _in_process_holders.clear()


def launch_deploy_lock_conflict_message(property_id: str) -> str:
    holder = get_launch_property_deploy_lock_holder(property_id) or "unknown"
    return (
        "Another Adobe Launch deployment is already in progress for this property. "
        f"Active implementation: {holder}. "
        "Wait for it to finish before starting a new Auto Heal."
    )
