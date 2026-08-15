"""HTTP / local file fetch helpers (stdlib only)."""

from __future__ import annotations

import hashlib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .errors import AuthRequiredError, InvalidInputError, ResourceInaccessibleError

DEFAULT_TIMEOUT_SEC = 30.0
USER_AGENT = (
    "TrueMeasure-LaunchTagScan-POC/0.1 "
    "(+configuration-assessment; not a crawler)"
)


@dataclass
class FetchedResource:
    url: str
    body: str
    content_type: str
    sha256: str
    fetched_at: str
    bytes_length: int
    status_code: int = 200
    from_file: bool = False


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def fetch_url(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> FetchedResource:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    context = ssl.create_default_context()
    try:
        with urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read()
            content_type = str(response.headers.get("Content-Type") or "")
            charset = "utf-8"
            lower_ct = content_type.lower()
            if "charset=" in lower_ct:
                charset = content_type.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
            body = raw.decode(charset, errors="replace")
            return FetchedResource(
                url=str(response.geturl() or url),
                body=body,
                content_type=content_type,
                sha256=hashlib.sha256(raw).hexdigest(),
                fetched_at=_utc_now(),
                bytes_length=len(raw),
                status_code=getattr(response, "status", 200) or 200,
                from_file=False,
            )
    except HTTPError as exc:
        if exc.code in {401, 403}:
            raise AuthRequiredError(
                f"HTTP {exc.code} fetching {url} - authentication or access denied.",
                hint=(
                    "Public Launch builds are usually on assets.adobedtm.com. "
                    "Private/CDN-gated URLs are out of scope for this POC."
                ),
            ) from exc
        raise ResourceInaccessibleError(
            f"HTTP {exc.code} fetching {url}: {exc.reason}",
            hint="Check the URL and network access.",
        ) from exc
    except URLError as exc:
        raise ResourceInaccessibleError(
            f"Failed to fetch {url}: {exc.reason}",
            hint="Verify DNS, TLS, and that the host is reachable.",
        ) from exc
    except TimeoutError as exc:
        raise ResourceInaccessibleError(
            f"Timed out fetching {url} after {timeout}s.",
            hint="Retry with a higher --timeout value.",
        ) from exc


def read_local_file(path: str) -> FetchedResource:
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise InvalidInputError(
            f"Local file not found: {file_path}",
            hint="Pass an existing .js path or use a remote URL.",
        )
    if not file_path.is_file():
        raise InvalidInputError(f"Path is not a file: {file_path}")
    raw = file_path.read_bytes()
    return FetchedResource(
        url=file_path.as_uri(),
        body=raw.decode("utf-8", errors="replace"),
        content_type="application/javascript",
        sha256=hashlib.sha256(raw).hexdigest(),
        fetched_at=_utc_now(),
        bytes_length=len(raw),
        status_code=200,
        from_file=True,
    )
