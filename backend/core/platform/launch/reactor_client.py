"""Adobe Reactor HTTP helpers with rate-limit retry."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

REACTOR_RATE_LIMIT_MAX_RETRIES = 5
REACTOR_RATE_LIMIT_BASE_BACKOFF_SEC = 1.0
REACTOR_RATE_LIMIT_MAX_BACKOFF_SEC = 30.0


def parse_reactor_retry_after_seconds(header_value: Optional[str]) -> Optional[float]:
    """Parse Retry-After header values from Reactor responses."""
    text = str(header_value or "").strip()
    if not text:
        return None
    try:
        seconds = float(text)
        return seconds if seconds >= 0 else None
    except ValueError:
        return None


async def reactor_request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    max_retries: int = REACTOR_RATE_LIMIT_MAX_RETRIES,
    base_backoff_sec: float = REACTOR_RATE_LIMIT_BASE_BACKOFF_SEC,
    max_backoff_sec: float = REACTOR_RATE_LIMIT_MAX_BACKOFF_SEC,
    **kwargs: Any,
) -> httpx.Response:
    """Execute a Reactor request and retry on HTTP 429 with exponential backoff."""
    method = str(method or "GET").upper()
    max_attempts = max(1, int(max_retries) + 1)
    last_response: Optional[httpx.Response] = None

    for attempt in range(max_attempts):
        response = await client.request(method, url, **kwargs)
        last_response = response
        if response.status_code != 429:
            return response

        if attempt >= max_attempts - 1:
            logger.warning(
                "Adobe Reactor rate limit (429) on %s %s after %d retries",
                method,
                url,
                max_retries,
            )
            return response

        sleep_sec = min(
            float(max_backoff_sec),
            float(base_backoff_sec) * (2 ** attempt),
        )
        retry_after = parse_reactor_retry_after_seconds(response.headers.get("Retry-After"))
        if retry_after is not None:
            sleep_sec = max(sleep_sec, retry_after)

        logger.info(
            "Adobe Reactor rate limit (429) on %s %s; retry %d/%d in %.1fs",
            method,
            url,
            attempt + 1,
            max_retries,
            sleep_sec,
        )
        await asyncio.sleep(sleep_sec)

    if last_response is None:
        raise RuntimeError(f"No Adobe Reactor response received for {method} {url}")
    return last_response
