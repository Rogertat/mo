"""UTC time helpers — single source of truth for timestamps in this project."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Optional

UTC = timezone.utc


def ensure_process_utc() -> None:
    """Pin the process to UTC (best-effort; logging also uses UTC explicitly)."""
    os.environ.setdefault("TZ", "UTC")
    if hasattr(time, "tzset"):
        try:
            time.tzset()
        except Exception:
            pass


def utc_now() -> datetime:
    """Timezone-aware current instant in UTC."""
    return datetime.now(UTC)


def utc_now_iso(*, timespec: str = "microseconds") -> str:
    """ISO-8601 UTC timestamp with offset (+00:00)."""
    return utc_now().isoformat(timespec=timespec)


def utc_filename_stamp() -> str:
    """Compact UTC stamp for log filenames (YYYYMMDD_HHMMSS)."""
    return utc_now().strftime("%Y%m%d_%H%M%S")


def parse_utc_iso(value: str) -> Optional[datetime]:
    """Parse an ISO string as UTC (naive values are treated as UTC)."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
