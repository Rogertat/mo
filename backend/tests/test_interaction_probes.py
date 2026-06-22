"""Tests for P3 interaction probe helpers."""

from services.interaction_probes.link_utils import resolve_link_kind
from services.interaction_probes.probe_common import build_probe_scenario
from services.interaction_probes.probe_config import probe_config_for_project


WHATSAPP_HOSTS = ("wa.me", "api.whatsapp.com", "web.whatsapp.com")
WHATSAPP_SCHEMES = ("whatsapp",)


def test_resolve_link_kind_tel():
    assert resolve_link_kind("tel:+18005551212", whatsapp_hosts=WHATSAPP_HOSTS, whatsapp_schemes=WHATSAPP_SCHEMES) == "tel"


def test_resolve_link_kind_whatsapp_scheme():
    assert (
        resolve_link_kind(
            "whatsapp://send?phone=123",
            whatsapp_hosts=WHATSAPP_HOSTS,
            whatsapp_schemes=WHATSAPP_SCHEMES,
        )
        == "whatsapp"
    )


def test_resolve_link_kind_whatsapp_host():
    assert (
        resolve_link_kind(
            "https://wa.me/15551234567",
            whatsapp_hosts=WHATSAPP_HOSTS,
            whatsapp_schemes=WHATSAPP_SCHEMES,
        )
        == "whatsapp"
    )


def test_build_probe_scenario_sets_metadata():
    row = build_probe_scenario(
        "click_to_phone_tracking",
        "Click to Phone Tracking",
        link_kind="tel",
        control_label="Call us",
        evidence=["Target Element: <a href=\"tel:123\">"],
        tracking_count=0,
    )
    assert row["status"] == "FAIL"
    assert row["element_metadata"]["link_kind"] == "tel"
    assert row["element_metadata"]["control_label"] == "Call us"


def test_probe_config_defaults():
    cfg = probe_config_for_project()
    assert cfg["location_controls"]
    assert cfg["back_to_top_controls"]
