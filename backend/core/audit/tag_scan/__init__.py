"""Tag Scan package (configuration assessment)."""

from core.audit.tag_scan.container_discovery import discover_deployments
from core.audit.tag_scan.artifact_fetcher import fetch_discovered_artifacts
from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchResult,
    FetchedArtifact,
    GtmParseResult,
    GtmTagDetail,
    LaunchDataElement,
    LaunchParseResult,
    LaunchRuleDetail,
    TagScanDiscoveryPayload,
    TagScanResultPayload,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.adobe_parser import parse_launch_build
from core.audit.tag_scan.aep_parser import parse_aep_deployment
from core.audit.tag_scan.gtm_parser import parse_gtm_container
from core.audit.tag_scan.verification_contract import (
    TagScanCoverageSummary,
    TagScanGateResult,
    TagScanLedgerItem,
    TagScanLedgerSnapshot,
    TagScanValidationResult,
)

__all__ = [
    "TagScanService",
    "discover_deployments",
    "fetch_discovered_artifacts",
    "parse_launch_build",
    "parse_gtm_container",
    "parse_aep_deployment",
    "DiscoveredArtifact",
    "DiscoveryResult",
    "FetchResult",
    "FetchedArtifact",
    "GtmParseResult",
    "GtmTagDetail",
    "LaunchDataElement",
    "LaunchParseResult",
    "LaunchRuleDetail",
    "TagScanDiscoveryPayload",
    "TagScanResultPayload",
    "XdrMappingItem",
    "XdrMappingResult",
    "TagScanCoverageSummary",
    "TagScanGateResult",
    "TagScanLedgerItem",
    "TagScanLedgerSnapshot",
    "TagScanValidationResult",
]


def __getattr__(name: str):
    if name == "TagScanService":
        from core.audit.tag_scan.service import TagScanService

        return TagScanService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
