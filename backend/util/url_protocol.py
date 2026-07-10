"""URL scheme helpers — localhost dev hosts default to http, not https."""

from __future__ import annotations

from urllib.parse import urlsplit

_LOCALHOST_NAMES = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})


def extract_hostname(url_or_host: str) -> str:
    """Return lowercase hostname from a URL or bare host[:port] string."""
    value = (url_or_host or "").strip().lower()
    if not value:
        return ""
    if "://" in value:
        return (urlsplit(value).hostname or "").lower()
    return value.split("/")[0].split(":")[0].split("@")[-1]


def is_localhost_host(url_or_host: str) -> bool:
    """True for loopback hosts used in local development."""
    host = extract_hostname(url_or_host)
    if not host:
        return False
    if host in _LOCALHOST_NAMES:
        return True
    return host.startswith("127.")


def default_url_scheme(url_or_host: str) -> str:
    return "http" if is_localhost_host(url_or_host) else "https"


def ensure_url_with_protocol(url: str) -> str:
    """Add http(s):// when missing; preserve an explicit scheme when present."""
    value = (url or "").strip().lstrip("/").rstrip("/")
    if not value:
        raise ValueError("URL cannot be empty")
    if value.startswith(("http://", "https://")):
        return value
    return f"{default_url_scheme(value)}://{value}"


def canonical_audit_scheme(url: str) -> str:
    """Scheme used when normalizing audit URLs (http for localhost, https otherwise)."""
    return default_url_scheme(url)
