import asyncio
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.audit.crawler import _discover_sitemap_urls
from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY
from core.audit.scan_types import SCAN_TYPE_DEEP
from core.tag_platforms.base import platform_slice
from db.engine import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB

DEPTH_MAX_LINKS = {
    "5": 5,
    "10": 10,
    "25": 25,
    "40": 40,
    "50": 50,
    "100": 100,
    "all": 1000,
    "entire": 1000,
    "single": 1,
}

DEFAULT_MAX_LINKS = 25


def max_links_for_depth(audit_depth):
    key = str(audit_depth or "").strip().lower()
    return DEPTH_MAX_LINKS.get(key, DEFAULT_MAX_LINKS)


async def resolve_url_list(req):
    if req.get("scan_type") == SCAN_TYPE_DEEP:
        seed = req.get("entry_url") or req["url"]
        if 'http' not in seed:
            seed = 'https://' + seed
        parsed = urlparse(seed)
        input_host = DEFAULT_URL_POLICY.normalize_host(parsed.hostname or "")
        max_links = max_links_for_depth(req.get("audit_depth"))
        discovered = await _discover_sitemap_urls(seed, input_host, max_links)
        print(f"Discovered: {len(discovered)} URLs")
        urls = list(discovered)
        if seed not in urls:
            urls.insert(0, seed)
        return urls[:max_links]
    manual = req.get("urls")
    if manual:
        return list(manual)
    return [req["url"]]


async def visit(url, audit_id, scope, audit_type, scenario_offset):
    platform = platform_slice(audit_type)
    specs = platform.specs(scope)
    n = 0
    passed = 0
    for key in scope:
        spec = specs.get(key)
        if spec is None:
            continue
        n += 1
        passed += 1
        print(f"{url} {key}")
    return n, passed, scenario_offset + n


async def _main_async(req):
    urls = await resolve_url_list(req)
    audit_type = req.get("audit_type") or req["audit_types"][0]
    scenario_offset = 0
    for url in urls:
        _, _, scenario_offset = await visit(
            url, 0, req["interaction_scope"], audit_type, scenario_offset
        )


# def main():
#     asyncio.run(
#         _main_async(
#             {
#                 "project_id": 849,
#                 "url": "https://citibank.com.sg/",
#                 "entry_url": "https://citibank.com.sg/",
#                 "enable_proxy_rotation": True,
#                 "max_concurrent": 3,
#                 "audit_depth": "all",
#                 "interaction_scope": ["page_load", "button_click"],
#                 "show_infrastructure_issues": False,
#                 "discovery_mode": "prescriptive",
#                 "scan_type": "deep_scan",
#                 "audit_types": ["gtm"],
#                 "audit_type": "gtm",
#             }
#         )
#     )


# if __name__ == "__main__":
#     main()
