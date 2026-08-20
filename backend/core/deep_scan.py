from urllib.parse import urlparse

from core.audit.crawler import _discover_sitemap_urls
from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY
from core.audit.scan_types import SCAN_TYPE_DEEP

DEPTH_MAX_LINKS = {
    "3": 3,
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
        urls = list(discovered)
        if seed not in urls:
            urls.insert(0, seed)
        return urls[:max_links]
    manual = req.get("urls")
    if manual:
        return list(manual)
    return [req["url"]]
