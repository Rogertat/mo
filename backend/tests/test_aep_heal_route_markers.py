"""The /aep/trigger-implementation route injects an AEP marker into xdr_config (with empty
report suites) so execute_implementation routes the heal through the AEP Web SDK branch.
These tests pin that marker behaviour via _is_aep_websdk_flow."""
from types import SimpleNamespace

from core.deploy.orchestrator import _is_aep_websdk_flow

# The exact marker value the AEP trigger route injects.
AEP_MARKER_CONFIG = {"aep_websdk_heal": "aep web sdk heal"}


def _req(xdr_config, rsd="", rss="", rsp=""):
    return SimpleNamespace(
        report_suite_dev=rsd,
        report_suite_staging=rss,
        report_suite_prod=rsp,
        xdr_config=xdr_config,
    )


def test_aep_marker_selects_websdk_flow():
    assert _is_aep_websdk_flow(_req(AEP_MARKER_CONFIG)) is True


def test_report_suites_force_analytics_flow_even_with_marker():
    # If report suites are set, it's the Analytics/Launch path regardless of the marker.
    assert _is_aep_websdk_flow(_req(AEP_MARKER_CONFIG, rsd="rsid123")) is False


def test_plain_config_is_not_aep():
    assert _is_aep_websdk_flow(_req({"goals": ["button click tracking"]})) is False
