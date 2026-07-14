"""The nudge-phase overlay dismissal must not delete a scoped overlay probe's target.

Live find (2026-07-12 impressions batch): escape_popup's JS removal deleted the bench's
`.overlay.fullscreen-overlay` sample before probes ran — the fullscreen_overlay probe matched 0
elements while bare Playwright matched 1. The dismissal now steps aside ONLY when the audit is
explicitly scoped to overlay-probe subtypes; every other audit keeps the anti-poisoning dismissal.
"""

from core.audit.engines.aep import OVERLAY_PROBE_SCOPE_KEYS, _overlay_dismissal_skipped
from core.audit.interaction_scope import InteractionScopeRunner


def test_unscoped_audit_keeps_dismissal():
    assert _overlay_dismissal_skipped(None) is False
    assert _overlay_dismissal_skipped(InteractionScopeRunner([])) is False


def test_scope_without_overlay_keys_keeps_dismissal():
    runner = InteractionScopeRunner(["filters", "tabs", "login"])
    assert _overlay_dismissal_skipped(runner) is False


def test_fullscreen_overlay_scope_skips_dismissal():
    runner = InteractionScopeRunner(["fullscreen_overlay"])
    assert _overlay_dismissal_skipped(runner) is True


def test_mixed_scope_with_an_overlay_key_skips_dismissal():
    runner = InteractionScopeRunner(["filters", "modal_interaction"])
    assert _overlay_dismissal_skipped(runner) is True


def test_overlay_key_set_matches_popup_overlay_probe_family():
    assert OVERLAY_PROBE_SCOPE_KEYS == {
        "fullscreen_overlay",
        "popup",
        "modal_interaction",
        "alert_popup",
        "side_drawer",
        "tooltip",
    }
