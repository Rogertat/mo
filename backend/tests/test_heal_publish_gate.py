"""Tests for heal library publish gate after deploy manifest is populated."""

from services.adobe_deploy_manifest import new_adobe_deploy_manifest, record_created
from services.launch_auto_heal.deploy.deploy_orchestrator import (
    resolve_heal_needs_publish,
    should_skip_heal_library_publish,
)


def test_resolve_heal_needs_publish_false_on_empty_manifest():
    manifest = new_adobe_deploy_manifest(scenario_ids=["click_to_phone_tracking"])
    assert resolve_heal_needs_publish(manifest) is False
    assert resolve_heal_needs_publish(manifest, configure_only=True) is False


def test_resolve_heal_needs_publish_true_after_manifest_records_changes():
    manifest = new_adobe_deploy_manifest(scenario_ids=["click_to_phone_tracking"])
    record_created(
        manifest,
        "rules",
        "RL123",
        "02|Global|Click|Adobe Analytics|Click to Phone",
    )
    assert resolve_heal_needs_publish(manifest) is True
    assert resolve_heal_needs_publish(manifest, configure_only=True) is False


def test_should_skip_heal_library_publish_uses_post_deploy_manifest():
    manifest = new_adobe_deploy_manifest()
    heal_context = {"configure_only": False}
    assert should_skip_heal_library_publish(manifest, heal_context) is True

    record_created(manifest, "data_elements", "DE456", "01|Global|CTAText")
    assert should_skip_heal_library_publish(manifest, heal_context) is False

    heal_context["configure_only"] = True
    assert should_skip_heal_library_publish(manifest, heal_context) is True
