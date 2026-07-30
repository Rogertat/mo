"""Phase 2 CDP configuration facade."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _truthy(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class CdpConfig:
    enabled: bool
    shadow_mode: bool
    browser_slots: int
    browser_max_pages: int
    browser_max_rss_mb: int
    page_timeout_seconds: int


def load_cdp_config() -> CdpConfig:
    return CdpConfig(
        enabled=_truthy("CDP_ENABLED", "false"),
        shadow_mode=_truthy("CDP_SHADOW_MODE", "false"),
        browser_slots=max(1, _int_env("CDP_BROWSER_SLOTS", 4)),
        browser_max_pages=max(1, _int_env("CDP_BROWSER_MAX_PAGES", 50)),
        browser_max_rss_mb=max(128, _int_env("CDP_BROWSER_MAX_RSS_MB", 1024)),
        page_timeout_seconds=max(5, _int_env("CDP_PAGE_TIMEOUT_SECONDS", 30)),
    )


def validate_cdp_config(config: CdpConfig) -> None:
    if config.browser_slots <= 0:
        raise ValueError("CDP_BROWSER_SLOTS must be positive")
    if config.browser_max_pages <= 0:
        raise ValueError("CDP_BROWSER_MAX_PAGES must be positive")
    if config.browser_max_rss_mb < 128:
        raise ValueError("CDP_BROWSER_MAX_RSS_MB must be at least 128")
    if config.page_timeout_seconds < 5:
        raise ValueError("CDP_PAGE_TIMEOUT_SECONDS must be at least 5")
