"""Tests for batch 2 interaction probes (categories 9-12)."""

from core.audit.interaction_scope import (
    GATE_AUTH_PROBE,
    GATE_FEEDBACK_PROBE,
    GATE_GESTURE_PROBE,
    GATE_HERO_MEDIA_PROBE,
    InteractionScopeRunner,
    engine_gates_for_scope,
    scope_keys_include_gate,
)
from core.audit.diagnosis_capabilities import get_diagnosis_capabilities
from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.interaction.probes.auth_probe import (
    auth_subtype_keys_for_scope,
    is_login_form_label,
    is_signup_form_label,
)
from core.interaction.probes.feedback_probe import feedback_subtype_keys_for_scope
from core.interaction.probes.gesture_probe import gesture_subtype_keys_for_scope
from core.interaction.probes.hero_media_probe import hero_media_subtype_keys_for_scope

_HERO_MEDIA_KEYS = (
    "carousel_slider",
    "video_play_pause",
    "image_zoom",
    "lightbox_interaction",
    "gallery_interaction",
)

_FEEDBACK_KEYS = (
    "loading_indicators",
    "progress_bars",
    "success_messages",
    "error_messages",
    "toast_notifications",
    "confirmation_dialogs",
)

_AUTH_KEYS = (
    "login",
    "signup",
    "password_toggle",
    "otp_verification",
    "forgot_password",
    "social_login",
)

_GESTURE_KEYS = (
    "swipe",
    "drag_and_drop",
    "pinch_zoom",
    "pull_to_refresh",
    "long_press",
)


def _sync_batch2_registry():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_hero_media_subtype_keys_for_scope_filters_to_selected():
    runner = InteractionScopeRunner(interaction_scope=["carousel_slider", "cta"])
    keys = hero_media_subtype_keys_for_scope(runner)
    assert keys == {"carousel_slider"}


def test_carousel_probe_selector_reaches_realistic_arrows():
    """Live INFO 2026-07-13: arrows labeled aria-label="Next slide" with an "…-arrow" class
    inside a carousel container matched none of the original rungs — the probe reported the
    carousel absent on a page that had one. The added rungs stay container-scoped so
    pagination's "Next page" buttons remain out of reach."""
    from core.interaction.probes.hero_media_probe import _SUBTYPE_SELECTORS

    selector = _SUBTYPE_SELECTORS["carousel_slider"]
    assert "[class*='carousel' i] button[aria-label*='next' i]" in selector
    assert "[class*='slider' i] button[aria-label*='next' i]" in selector
    assert "[class*='carousel' i] button[class*='arrow' i]" in selector
    # the pre-existing rungs must survive the widening
    assert ".swiper-button-next" in selector and ".slick-next" in selector


def test_feedback_subtype_keys_for_scope_unrestricted():
    runner = InteractionScopeRunner(interaction_scope=None)
    keys = feedback_subtype_keys_for_scope(runner)
    assert "toast_notifications" in keys
    assert len(keys) == 6


def test_auth_form_label_helpers():
    assert is_login_form_label("Sign in to your account")
    assert is_signup_form_label("Create account and register")
    assert not is_login_form_label("Browse products")


def test_gesture_gate_in_scope_resolution():
    _sync_batch2_registry()
    assert scope_keys_include_gate(["swipe"], GATE_GESTURE_PROBE)
    gates = engine_gates_for_scope(["pinch_zoom", "form"])
    assert GATE_GESTURE_PROBE in gates
    assert "form_tracking" in gates


def test_batch2_keys_are_diagnosis_supported():
    _sync_batch2_registry()
    caps = get_diagnosis_capabilities("launch")
    supported = set(caps.get("supported_interaction_keys") or [])
    for key in (
        *_HERO_MEDIA_KEYS,
        *_FEEDBACK_KEYS,
        *_AUTH_KEYS,
        *_GESTURE_KEYS,
    ):
        assert key in supported, key


def test_batch2_gate_constants_resolve_per_category():
    _sync_batch2_registry()
    assert scope_keys_include_gate(["carousel_slider"], GATE_HERO_MEDIA_PROBE)
    assert scope_keys_include_gate(["loading_indicators"], GATE_FEEDBACK_PROBE)
    assert scope_keys_include_gate(["login"], GATE_AUTH_PROBE)
    assert scope_keys_include_gate(["long_press"], GATE_GESTURE_PROBE)


def test_auth_subtype_keys_for_scope_filters_to_selected():
    runner = InteractionScopeRunner(interaction_scope=["social_login", "scroll"])
    keys = auth_subtype_keys_for_scope(runner)
    assert keys == {"social_login"}
