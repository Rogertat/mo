"""Step 2 — Launch deploy_client extraction from adobe_aep_controller."""

from __future__ import annotations

from core.platform.interfaces import IDeployClient
from core.platform.launch.deploy_client import (
    AdobeDataElementService,
    AdobeExtensionService,
    AdobePropertyService,
    AdobeRuleService,
    AdobeWorkflowService,
    LaunchDeployClient,
    LaunchPropertyService,
)
from core.platform.registry import PlatformRegistry


def test_adobe_services_live_in_deploy_client():
    assert LaunchPropertyService is AdobePropertyService
    assert callable(AdobePropertyService.generate_property_name)
    assert AdobeExtensionService is not None
    assert AdobeRuleService is not None
    assert AdobeWorkflowService is not None
    assert AdobeDataElementService is not None


def test_controller_reexports_adobe_services():
    from controllers import adobe_aep_controller as ctrl

    assert ctrl.AdobePropertyService is AdobePropertyService
    assert ctrl.AdobeExtensionService is AdobeExtensionService
    assert ctrl.LaunchDeployClient is LaunchDeployClient


def test_launch_deploy_client_protocol_and_registry():
    client = LaunchDeployClient()
    assert isinstance(client, IDeployClient)
    out = client.configure({"access_token": "abc"})
    assert out["status"] == "configured"
    assert out["platform"] == "launch"

    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("launch")
    assert isinstance(plugin.deploy, LaunchDeployClient)
    PlatformRegistry.clear_cache()
