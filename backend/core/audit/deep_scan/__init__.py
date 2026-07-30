"""Deep Scan package (full-site runtime audit)."""

from core.audit.deep_scan.service import DeepScanService
from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY, UrlPolicy
from core.audit.deep_scan.cdp_bfs_crawler import cdp_deep_discovery_enabled

__all__ = [
    "DeepScanService",
    "DEFAULT_URL_POLICY",
    "UrlPolicy",
    "cdp_deep_discovery_enabled",
]
