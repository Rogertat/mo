"""Unit tests for the shared data-layer globals module."""

from core.contract.data_layer_globals import (
    KNOWN_DATA_LAYER_GLOBALS,
    NAMESPACE_ADOBE_DATA_LAYER,
    NAMESPACE_CITI_DATA,
    NAMESPACE_DATA_LAYER,
    NAMESPACE_DIGITAL_DATA,
    acdl_extension_settings,
    default_namespace_for_platform,
    known_globals,
    push_target_for_platform,
    resolve_namespace,
    window_push_statement,
)


def test_platform_defaults():
    assert default_namespace_for_platform("adobe_launch") == NAMESPACE_ADOBE_DATA_LAYER
    assert default_namespace_for_platform("aep_websdk") == NAMESPACE_ADOBE_DATA_LAYER
    assert default_namespace_for_platform("gtm") == NAMESPACE_DATA_LAYER
    assert default_namespace_for_platform("launch") == NAMESPACE_ADOBE_DATA_LAYER


def test_resolve_prefers_observed_site_namespace():
    assert (
        resolve_namespace(observed=NAMESPACE_DIGITAL_DATA, platform="adobe_launch")
        == NAMESPACE_DIGITAL_DATA
    )
    assert resolve_namespace(observed="", platform="gtm") == NAMESPACE_DATA_LAYER


def test_push_targets():
    assert push_target_for_platform("gtm") == NAMESPACE_DATA_LAYER
    assert push_target_for_platform("adobe_launch") == NAMESPACE_ADOBE_DATA_LAYER
    assert push_target_for_platform("aep_websdk") == "alloy"


def test_acdl_settings_and_known_globals():
    settings = acdl_extension_settings()
    assert settings["dataLayerName"] == NAMESPACE_ADOBE_DATA_LAYER
    assert settings["injectLibrary"] is True
    assert known_globals() == KNOWN_DATA_LAYER_GLOBALS
    assert NAMESPACE_DIGITAL_DATA in known_globals()
    assert NAMESPACE_CITI_DATA in known_globals()


def test_window_push_statement_uses_platform_default():
    snippet = window_push_statement('{"event":"x"}', platform="adobe_launch")
    assert f"window.{NAMESPACE_ADOBE_DATA_LAYER}" in snippet
    gtm = window_push_statement('{"event":"x"}', platform="gtm")
    assert f"window.{NAMESPACE_DATA_LAYER}" in gtm


def test_push_evidence_keys_include_known_globals():
    from core.contract.data_layer_globals import push_evidence_keys

    keys = push_evidence_keys()
    assert "datalayer_push" in keys
    assert NAMESPACE_ADOBE_DATA_LAYER in keys
    assert NAMESPACE_DATA_LAYER in keys
    assert NAMESPACE_DIGITAL_DATA in keys
    assert NAMESPACE_CITI_DATA in keys
