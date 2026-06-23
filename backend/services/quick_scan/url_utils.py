"""URL normalization and duration formatting."""

from __future__ import annotations


def normalize_url(url: str) -> str:
    """Add https:// if missing; strip stray slashes."""
    if not url:
        raise ValueError("URL cannot be empty")

    url = url.strip().lstrip("/").rstrip("/")

    has_protocol = url.startswith(("http://", "https://"))
    if has_protocol:
        if url.startswith("https://"):
            protocol = "https://"
            url_without_protocol = url[8:]
        else:
            protocol = "http://"
            url_without_protocol = url[7:]
    else:
        protocol = "https://"
        url_without_protocol = url

    return f"{protocol}{url_without_protocol}"


def format_duration(seconds: float) -> str:
    """Format duration in seconds to human-readable string."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    if seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.1f}s"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}h {minutes}m {secs:.1f}s"
