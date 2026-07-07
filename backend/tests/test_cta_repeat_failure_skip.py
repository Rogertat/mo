"""Fix 1 (2026-07-03): skip CTA candidates whose label keeps failing."""

from services.cta_tracking_engine import _should_skip_repeat_failure


def test_skips_after_two_consecutive_failures_of_same_label():
    assert _should_skip_repeat_failure("english", "english", 2) is True
    assert _should_skip_repeat_failure("english", "english", 5) is True


def test_no_skip_below_threshold():
    assert _should_skip_repeat_failure("english", "english", 1) is False
    assert _should_skip_repeat_failure("english", "english", 0) is False


def test_no_skip_for_different_or_empty_labels():
    assert _should_skip_repeat_failure("english", "other", 3) is False
    assert _should_skip_repeat_failure("", "", 5) is False
    assert _should_skip_repeat_failure("", "english", 5) is False


def test_custom_threshold():
    assert _should_skip_repeat_failure("x", "x", 2, threshold=3) is False
    assert _should_skip_repeat_failure("x", "x", 3, threshold=3) is True
