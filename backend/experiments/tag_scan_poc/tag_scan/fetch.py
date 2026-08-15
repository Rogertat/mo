"""Fetch page HTML or public container bytes (stdlib urllib)."""

from __future__ import annotations

import hashlib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_TIMEOUT_SEC = 30
USER_AGENT = "TrueMeasure-TagScan-POC/0.1 (+configuration-assessment; not a crawler)"


@dataclass
class FetchedResource:
    url: str
    body: str
    content_type: str
    sha256: str
    fetched_at: str
    bytes_length: int
    from_file: bool = False


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_url(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> FetchedResource:
    """GET a URL and return decoded text body plus metadata."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    context = ssl.create_default_context()
    try:
        with urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read()
            content_type = str(response.headers.get("Content-Type") or "")
            charset = "utf-8"
            if "charset=" in content_type.lower():
                charset = content_type.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
            body = raw.decode(charset, errors="replace")
            return FetchedResource(
                url=str(response.geturl() or url),
                body=body,
                content_type=content_type,
                sha256=_sha256(raw),
                fetched_at=_utc_now(),
                bytes_length=len(raw),
                from_file=False,
            )
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} fetching {url}: {exc.reason}") from exc
    except URLError as exc:
        raise RuntimeError(f"Failed to fetch {url}: {exc.reason}") from exc


def read_local_file(path: str) -> FetchedResource:
    file_path = Path(path).expanduser().resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"Local file not found: {file_path}")
    raw = file_path.read_bytes()
    return FetchedResource(
        url=file_path.as_uri(),
        body=raw.decode("utf-8", errors="replace"),
        content_type="application/javascript",
        sha256=_sha256(raw),
        fetched_at=_utc_now(),
        bytes_length=len(raw),
        from_file=True,
    )


def fetch_optional(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> Optional[FetchedResource]:
    try:
        return fetch_url(url, timeout=timeout)
    except Exception:
        return None
