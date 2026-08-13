"""Adobe Reactor HTTP helpers with rate-limit and timeout retry."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

REACTOR_RATE_LIMIT_MAX_RETRIES = 5
REACTOR_RATE_LIMIT_BASE_BACKOFF_SEC = 1.0
REACTOR_RATE_LIMIT_MAX_BACKOFF_SEC = 30.0
REACTOR_TRANSIENT_STATUS_CODES = {429, 502, 503, 504}
REACTOR_TRANSPORT_ERRORS = (httpx.TimeoutException, httpx.NetworkError)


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


def format_reactor_transport_error(exc: BaseException, method: str, url: str) -> str:
    """User-facing message for empty httpx ConnectTimeout / network failures."""
    name = exc.__class__.__name__
    return (
        f"Adobe Launch API {name} on {method} {url}. "
        "This is usually a temporary network issue — wait a moment and retry Auto Heal."
    )


def is_reactor_timeout_error(exc: BaseException) -> bool:
    name = exc.__class__.__name__
    if isinstance(exc, REACTOR_TRANSPORT_ERRORS):
        return True
    return name in {
        "ConnectTimeout",
        "ReadTimeout",
        "WriteTimeout",
        "PoolTimeout",
        "TimeoutException",
        "ConnectError",
        "NetworkError",
    }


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
    """Execute a Reactor request and retry on 429/5xx and transient network timeouts."""
    method = str(method or "GET").upper()
    max_attempts = max(1, int(max_retries) + 1)
    last_response: Optional[httpx.Response] = None
    last_transport_error: Optional[BaseException] = None

    for attempt in range(max_attempts):
        try:
            response = await client.request(method, url, **kwargs)
        except REACTOR_TRANSPORT_ERRORS as exc:
            last_transport_error = exc
            if attempt >= max_attempts - 1:
                raise RuntimeError(format_reactor_transport_error(exc, method, url)) from exc
            sleep_sec = min(
                float(max_backoff_sec),
                float(base_backoff_sec) * (2 ** attempt),
            )
            logger.warning(
                "Adobe Reactor %s on %s %s; retry %d/%d in %.1fs",
                exc.__class__.__name__,
                method,
                url,
                attempt + 1,
                max_retries,
                sleep_sec,
            )
            await asyncio.sleep(sleep_sec)
            continue

        last_response = response
        if response.status_code not in REACTOR_TRANSIENT_STATUS_CODES:
            return response

        if attempt >= max_attempts - 1:
            logger.warning(
                "Adobe Reactor HTTP %s on %s %s after %d retries",
                response.status_code,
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
            "Adobe Reactor HTTP %s on %s %s; retry %d/%d in %.1fs",
            response.status_code,
            method,
            url,
            attempt + 1,
            max_retries,
            sleep_sec,
        )
        await asyncio.sleep(sleep_sec)

    if last_transport_error is not None:
        raise RuntimeError(
            format_reactor_transport_error(last_transport_error, method, url)
        ) from last_transport_error
    if last_response is None:
        raise RuntimeError(f"No Adobe Reactor response received for {method} {url}")
    return last_response
