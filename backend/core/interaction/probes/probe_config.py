"""Default selector registries for config-driven interaction probes."""

from __future__ import annotations

from typing import Any, Dict, List

DEFAULT_LOCATION_CONTROLS: List[Dict[str, str]] = [
    {"selector": "[data-locator*=branch i], [data-locator*=location i]", "label": "Branch / location control"},
    {"selector": "a[href*='/locations' i], a[href*='/branches' i], a[href*='/find-a-branch' i]", "label": "Find a branch"},
    {"selector": "[data-analytics-role=location], [data-analytics-role=branch-finder]", "label": "Location finder"},
]

DEFAULT_BACK_TO_TOP_CONTROLS: List[Dict[str, str]] = [
    {"selector": "a[href='#top'], a[href='#Top']", "label": "Back to top"},
    {"selector": ".back-to-top, .backToTop, [class*='back-to-top' i]", "label": "Scroll to top"},
    {"selector": "[aria-label*='back to top' i], [title*='back to top' i]", "label": "Back to top"},
]

WHATSAPP_HOSTS = ("wa.me", "api.whatsapp.com", "web.whatsapp.com")
WHATSAPP_SCHEMES = ("whatsapp",)


def probe_config_for_project(project_config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    cfg = dict(project_config or {})
    return {
        "location_controls": list(cfg.get("location_controls") or DEFAULT_LOCATION_CONTROLS),
        "back_to_top_controls": list(cfg.get("back_to_top_controls") or DEFAULT_BACK_TO_TOP_CONTROLS),
        "whatsapp_hosts": list(cfg.get("whatsapp_hosts") or WHATSAPP_HOSTS),
        "whatsapp_schemes": list(cfg.get("whatsapp_schemes") or WHATSAPP_SCHEMES),
    }
