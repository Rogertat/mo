"""Site chrome (header/footer) scope for interaction scans.

Header and footer interactions are audited only on the website's main domain
page (homepage). All other URLs scan the main body only so shared chrome is
not re-counted on every deep-scan page.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional
from urllib.parse import urlparse, unquote

# DOM placements stamped by CDP discovery / CTA placement helpers.
SITE_CHROME_PLACEMENTS = frozenset({"header_nav", "footer"})

# Parent containers that indicate shared site chrome when placement_id is empty.
SITE_CHROME_PARENTS = frozenset({"header", "footer", "nav"})

# Interaction keys that live only in site chrome (skip entirely off-homepage).
SITE_CHROME_ONLY_FILTER_KEYS = frozenset(
    {
        "logo_home",
        "menu_navigation",
        "hamburger_menu",
        "side_drawer",
        "fullscreen_overlay",
        "sticky_scroll",
    }
)

_HOME_PATHS = frozenset(
    {
        "",
        "/",
        "/index",
        "/index.html",
        "/index.htm",
        "/home",
        "/home.html",
        "/home.htm",
        "/default.html",
        "/default.htm",
    }
)


def _normalize_path(path: str) -> str:
    raw = unquote(str(path or "")).strip()
    if not raw:
        return "/"
    # Collapse duplicate slashes and drop trailing slash (except root).
    parts = [p for p in raw.split("/") if p]
    if not parts:
        return "/"
    return "/" + "/".join(parts)


def is_main_domain_page(url: str) -> bool:
    """True when ``url`` is the site homepage / main domain landing page."""
    text = str(url or "").strip()
    if not text:
        return False
    try:
        parsed = urlparse(text if "://" in text else f"https://{text}")
    except Exception:
        return False
    path = _normalize_path(parsed.path or "/")
    return path.lower() in _HOME_PATHS


def should_include_site_chrome(
    page_url: str,
    *,
    entry_url: Optional[str] = None,
) -> bool:
    """Header/footer interactions are included only on the main domain page.

    ``entry_url`` is accepted for call-site clarity but does not broaden scope:
    chrome is never audited on non-homepage URLs, even when they are the audit
    seed (e.g. a lone page_scan of ``/about.html``).
    """
    del entry_url  # intentional: homepage path is the sole gate
    return is_main_domain_page(page_url)


def is_site_chrome_filter_key(filter_key: str) -> bool:
    return str(filter_key or "").strip().lower() in SITE_CHROME_ONLY_FILTER_KEYS


def is_site_chrome_control(control: Optional[Mapping[str, Any]]) -> bool:
    """True when a discovered control sits in header/nav/footer chrome."""
    if not isinstance(control, Mapping):
        return False

    meta = control.get("element_metadata")
    meta_dict = meta if isinstance(meta, dict) else {}

    placement = str(
        control.get("placement_id") or meta_dict.get("placement_id") or ""
    ).strip().lower()
    if placement in SITE_CHROME_PLACEMENTS:
        return True

    parent = str(
        control.get("parent_container") or meta_dict.get("parent_container") or ""
    ).strip().lower()
    return parent in SITE_CHROME_PARENTS


def filter_controls_for_site_chrome(
    controls: list,
    *,
    include_site_chrome: bool,
) -> list:
    """Drop header/footer controls when chrome is out of scope for this page."""
    if include_site_chrome or not controls:
        return list(controls or [])
    return [c for c in controls if not is_site_chrome_control(c)]


def should_skip_filter_key_for_site_chrome(
    filter_key: str,
    *,
    include_site_chrome: bool,
) -> bool:
    """Skip chrome-only catalog keys entirely on non-homepage pages."""
    if include_site_chrome:
        return False
    return is_site_chrome_filter_key(filter_key)
