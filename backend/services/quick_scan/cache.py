"""In-memory TTL cache for quick scan results by normalized URL."""

from __future__ import annotations

import copy
import logging
import threading
import time
from typing import Any, Dict, Optional, Tuple

from services.quick_scan.url_utils import normalize_url

logger = logging.getLogger(__name__)

_CacheEntry = Tuple[Dict[str, Any], float]


class QuickScanResultCache:
    """Thread-safe domain cache to skip duplicate onboarding scans."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: Dict[str, _CacheEntry] = {}

    def _cache_key(self, url: str) -> str:
        return normalize_url(url).rstrip("/").lower()

    def get(self, url: str) -> Optional[Dict[str, Any]]:
        from services.quick_scan.config import QUICK_SCAN_CACHE_ENABLED

        if not QUICK_SCAN_CACHE_ENABLED:
            return None
        key = self._cache_key(url)
        with self._lock:
            entry = self._entries.get(key)
            if not entry:
                return None
            results, expires_at = entry
            if time.time() > expires_at:
                del self._entries[key]
                return None
            logger.info("Quick scan cache hit for %s", key)
            return copy.deepcopy(results)

    def set(self, url: str, results: Dict[str, Any]) -> None:
        from services.quick_scan.config import QUICK_SCAN_CACHE_ENABLED, QUICK_SCAN_CACHE_TTL_S

        if not QUICK_SCAN_CACHE_ENABLED or not results.get("success"):
            return
        key = self._cache_key(url)
        with self._lock:
            self._entries[key] = (copy.deepcopy(results), time.time() + QUICK_SCAN_CACHE_TTL_S)
            logger.debug("Quick scan cache stored for %s (ttl=%ss)", key, QUICK_SCAN_CACHE_TTL_S)

    def invalidate(self, url: str) -> None:
        key = self._cache_key(url)
        with self._lock:
            self._entries.pop(key, None)


result_cache = QuickScanResultCache()
