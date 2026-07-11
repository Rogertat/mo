"""Unit tests for launch_auto_heal interaction profiles and registry."""

from __future__ import annotations

import pytest

from core.launch_auto_heal.interactions.base import COARSE_BUCKETS, InteractionHealProfile
from core.launch_auto_heal.interactions.click.__init__ import profile as click
from core.launch_auto_heal.interactions.form.__init__ import profile as form
from core.launch_auto_heal.interactions.hover.__init__ import profile as hover
from core.launch_auto_heal.interactions.page_load.__init__ import profile as page_load
from core.launch_auto_heal.interactions.scroll.__init__ import profile as scroll
from core.launch_auto_heal.interactions.search.__init__ import profile as search
from core.launch_auto_heal.interactions.video.__init__ import profile as video
from core.launch_auto_heal.interactions.registry import (
    clear_profiles_cache,
    derive_coarse_bucket,
    get_profile_by_bucket,
    get_profile_for_row,
    list_coarse_buckets,
    load_profiles_config,
)


@pytest.fixture(autouse=True)
def _reset_profile_cache():
    clear_profiles_cache()
    yield
    clear_profiles_cache()


def test_load_profiles_config_has_seven_buckets():
    config = load_profiles_config()
    assert config["version"] == "1.0.0"
    assert set(config["profiles"].keys()) == set(COARSE_BUCKETS)


def test_list_coarse_buckets_sorted():
    assert list_coarse_buckets() == sorted(COARSE_BUCKETS)


@pytest.mark.parametrize(
    ("scenario_id", "expected_bucket"),
    [
        ("button_click_tracking", "Click"),
        ("scroll_depth_tracking", "Scroll"),
        ("internal_search_tracking", "Search"),
        ("form_tracking_0_formstart", "Form"),
        ("hover_interaction_tracking", "Hover"),
        ("video_play_pause_tracking", "Video"),
        ("adobe_launch", "Page Load"),
        ("pagename_detection", "Page Load"),
    ],
)
def test_derive_coarse_bucket_from_scenario(scenario_id, expected_bucket):
    bucket = derive_coarse_bucket({"scenario_id": scenario_id})
    assert bucket == expected_bucket
    profile = get_profile_for_row({"scenario_id": scenario_id})
    assert profile.coarse_bucket == expected_bucket


def test_click_profile_module_matches_registry():
    profile = click.get_profile()
    assert profile.coarse_bucket == "Click"
    assert profile.proof_driver_key == "click"
    assert profile.requires_data_layer is True
    assert profile is get_profile_by_bucket("Click")


def test_form_profile_has_phase_triggers():
    profile = form.get_profile()
    assert profile.form_phase_triggers is not None
    assert "focus" in profile.form_phase_triggers["formstart"]
    assert profile.proof_driver_key == "form"


def test_hover_profile_has_longer_proof_wait():
    profile = hover.get_profile()
    assert profile.proof_wait_ms >= 800


def test_page_load_profile_is_infrastructure_only():
    profile = page_load.get_profile()
    assert profile.infrastructure_only is True
    assert profile.default_beacon_type == "page"


def test_all_bucket_modules_resolve():
    modules = (page_load, click, scroll, search, form, hover, video)
    for module in modules:
        profile = module.get_profile()
        assert profile.coarse_bucket == module.BUCKET


def test_interaction_heal_profile_from_dict_rejects_invalid_beacon():
    with pytest.raises(ValueError, match="default_beacon_type"):
        InteractionHealProfile.from_config_dict(
            {
                "coarse_bucket": "Click",
                "allowed_triggers": ["click"],
                "default_beacon_type": "invalid",
                "datalayer_path_roots": [],
                "proof_driver_key": "click",
            }
        )


def test_get_profile_by_bucket_unknown_raises():
    with pytest.raises(KeyError):
        get_profile_by_bucket("Unknown")
