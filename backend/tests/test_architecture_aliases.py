"""Step 2.8 — architecture §5 class aliases remain identical to legacy names."""

from core.audit.orchestrator import AuditOrchestrator, ComprehensiveAuditService
from core.audit.presence import AnalyticsPresenceService, AuditPresence
from core.contract.blueprint.models import BlueprintRegistry, TrackingBlueprintRegistry
from core.deploy.orchestrator import AutotagService, DeployOrchestrator
from core.quick_scan.scanner import QuickAnalyticsScanService, QuickScanOrchestrator


def test_audit_orchestrator_alias():
    assert AuditOrchestrator is ComprehensiveAuditService


def test_audit_presence_alias():
    assert AuditPresence is AnalyticsPresenceService


def test_quick_scan_orchestrator_alias():
    assert QuickScanOrchestrator is QuickAnalyticsScanService


def test_deploy_orchestrator_alias():
    assert DeployOrchestrator is AutotagService


def test_blueprint_registry_alias():
    assert BlueprintRegistry is TrackingBlueprintRegistry


def test_package_exports():
    from core import audit, deploy, quick_scan
    from core.contract import blueprint

    assert audit.AuditOrchestrator is ComprehensiveAuditService
    assert deploy.DeployOrchestrator is AutotagService
    assert quick_scan.QuickScanOrchestrator is QuickAnalyticsScanService
    assert blueprint.BlueprintRegistry is TrackingBlueprintRegistry
