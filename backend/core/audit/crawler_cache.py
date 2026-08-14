"""Disk cache for URL crawler discovery results (per host, under backend/.cache)."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_CACHE_DIR = _BACKEND_ROOT / ".cache" / "url_discovery"

_CACHE_ENABLED = os.getenv("URL_CRAWLER_CACHE_ENABLED", "true").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)


def _cache_ttl_seconds() -> int:
    raw = os.getenv("URL_CRAWLER_CACHE_TTL_S", str(24 * 60 * 60)).strip()
    try:
        return int(raw)
    except ValueError:
        return 24 * 60 * 60


def get_url_crawler_cache_dir() -> Path:
    configured = os.getenv("URL_CRAWLER_CACHE_DIR", "").strip()
    if configured:
        return Path(configured)
    return _DEFAULT_CACHE_DIR


def _cache_path_for_host(host: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", host.strip().lower()) or "unknown_host"
    return get_url_crawler_cache_dir() / f"{safe}.json"


def load_cached_urls(host: str) -> Optional[List[str]]:
    """Return cached URL list for a host, or None if missing/expired/disabled."""
    if not _CACHE_ENABLED:
        return None

    path = _cache_path_for_host(host)
    if not path.is_file():
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("URL crawler cache read failed for %s: %s", host, exc)
        return None

    if not isinstance(payload, dict):
        return None

    cached_at = float(payload.get("cached_at") or 0)
    ttl_s = _cache_ttl_seconds()
    if ttl_s > 0 and cached_at > 0:
        if time.time() - cached_at > ttl_s:
            logger.info("URL crawler cache expired for host=%s", host)
            return None

    urls = payload.get("urls")
    if not isinstance(urls, list):
        return None

    cleaned = [str(item).strip() for item in urls if str(item).strip()]
    if not cleaned:
        return None

    logger.info("URL crawler cache hit for host=%s (%s URLs)", host, len(cleaned))
    return cleaned


def save_cached_urls(host: str, seed_url: str, urls: List[str]) -> None:
    """Persist discovered URLs for a host (best effort)."""
    if not _CACHE_ENABLED or not urls:
        return

    path = _cache_path_for_host(host)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "host": host,
            "seed_url": seed_url,
            "cached_at": time.time(),
            "urls": sorted(set(urls)),
        }
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(path)
        logger.info("URL crawler cache saved for host=%s (%s URLs)", host, len(urls))
    except Exception as exc:
        logger.warning("URL crawler cache write failed for %s: %s", host, exc)
