"""Fullscreen-overlay impression closure: probe opens the overlay; rule matches fullscreen.

Live 0-calls (2026-07-13 overlay solo): an always-visible overlay sample consumes its own
enters-viewport firstEntry during page-load settle, so the old dismiss-only interact could
never earn a beacon — while the page's REAL overlay (hidden until opened) matched none of the
rule's class rungs. The fix pairs (a) an aep-only impression interact that clicks an
"Open … overlay" trigger inside the capture window with (b) a [class*="fullscreen" i] rung in
the recipe selector.
"""

from core.interaction.probes.popup_overlay_probe import _matches_overlay_trigger_text
from core.platform.aep_websdk.rules import default_event_settings


def test_overlay_trigger_text_matches_openers_not_closers():
    assert _matches_overlay_trigger_text("Open full-screen overlay")
    assert _matches_overlay_trigger_text("Show overlay")
    assert _matches_overlay_trigger_text("LAUNCH FULLSCREEN")
    assert not _matches_overlay_trigger_text("Close")
    assert not _matches_overlay_trigger_text("Dismiss overlay")
    assert not _matches_overlay_trigger_text("Overlay sample text")
    assert not _matches_overlay_trigger_text("")


def test_overlay_impression_selector_covers_fullscreen_classes():
    selector = default_event_settings("overlayimpression")["elementSelector"]
    assert '[class*="fullscreen" i]' in selector
    assert '[class*="overlay" i]' in selector  # original rungs survive
    assert default_event_settings("overlayimpression")["frequency"] == "firstEntry"
