"""URL helpers for link-kind classification (tel, whatsapp)."""

from __future__ import annotations

from typing import Optional
from urllib.parse import urlparse


def resolve_link_kind(href: str, *, whatsapp_hosts: tuple[str, ...], whatsapp_schemes: tuple[str, ...]) -> Optional[str]:
    raw = str(href or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low.startswith("tel:"):
        return "tel"
    try:
        parsed = urlparse(low)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()
        if scheme in whatsapp_schemes:
            return "whatsapp"
        if host:
            if host.startswith("www."):
                host = host[4:]
            if any(host == allowed or host.endswith(f".{allowed}") for allowed in whatsapp_hosts):
                return "whatsapp"
    except Exception:
        pass
    if "wa.me/" in low or "whatsapp.com" in low:
        return "whatsapp"
    return None
