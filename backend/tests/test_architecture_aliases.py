"""Step 2.8 — architecture §5 class aliases remain identical to legacy names."""

from core.audit.orchestrator import AuditOrchestrator, ComprehensiveAuditService
from core.audit.presence import AnalyticsPresenceService, AuditPresence
from core.contract.blueprint.models import BlueprintRegistry, TrackingBlueprintRegistry
from core.deploy.orchestrator import AutotagService, DeployOrchestrator
from core.heal.launch.orchestrator.interaction_heal_orchestrator import (
    InteractionHealOrchestrator,
    LaunchHealOrchestrator,
)
from core.platform.gtm.data_layer import GtmDataLayerReader, GtmDataLayerService
from core.platform.gtm.heal_proof_driver import GtmProofDriver
from core.platform.gtm.proof_driver import GtmValidationService
from core.quick_scan.scanner import QuickAnalyticsScanService, QuickScanOrchestrator
from core.validate.contract_checker import ContractChecker, ExactValidationService
from core.validate.datalayer_checker import AsyncDataLayerService, DataLayerChecker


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


def test_contract_checker_alias():
    assert ContractChecker is ExactValidationService


def test_data_layer_checker_alias():
    assert DataLayerChecker is AsyncDataLayerService


def test_gtm_data_layer_reader_alias():
    assert GtmDataLayerReader is GtmDataLayerService


def test_gtm_proof_driver_preferred_for_heal_loop():
    """Heal/registry proof uses GtmProofDriver; GtmValidationService stays validation-run."""
    assert GtmProofDriver is not GtmValidationService
    assert hasattr(GtmProofDriver, "verify")
    assert hasattr(GtmValidationService, "validate_data")


def test_launch_heal_orchestrator_alias():
    assert LaunchHealOrchestrator is InteractionHealOrchestrator


def test_preflight_checker_alias():
    from core.deploy.preflight import IPreflightChecker, PreflightService

    assert IPreflightChecker is PreflightService


def test_package_exports():
    from core import audit, deploy, quick_scan, validate
    from core.contract import blueprint
    from core.platform import gtm

    assert audit.AuditOrchestrator is ComprehensiveAuditService
    assert deploy.DeployOrchestrator is AutotagService
    assert quick_scan.QuickScanOrchestrator is QuickAnalyticsScanService
    assert blueprint.BlueprintRegistry is TrackingBlueprintRegistry
    assert validate.ContractChecker is ExactValidationService
    assert validate.DataLayerChecker is AsyncDataLayerService
    assert gtm.GtmDataLayerReader is GtmDataLayerService
