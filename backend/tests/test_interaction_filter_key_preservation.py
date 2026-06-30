"""Phase-0 gate: probe-set ``interaction_filter_key`` survives taxonomy pass.

Mirrors Dynamic Fix Guide §3.2.2 and the original test layout used in
``backend/tests/test_audit_interaction_taxonomy.py``.

If this test fails, classify-first; do not attempt heal work.
"""

from __future__ import annotations

import pytest

from services.audit_interaction_taxonomy import apply_interaction_filter_keys


@pytest.mark.parametrize(
    "row,expected",
    [
        ({"interaction_filter_key": "cta"}, "cta"),
        ({"interaction_filter_key": "hover_dropdown"}, "hover_dropdown"),
        ({"interaction_filter_key": "horizontal_scroll"}, "horizontal_scroll"),
        ({"interaction_filter_key": "image_click"}, "image_click"),
    ],
)
def test_taxonomy_preserves_non_null_key(row, expected):
    """The taxonomy pass must not overwrite a non-null filter_key."""
    out = apply_interaction_filter_keys([row])
    assert isinstance(out, list) and len(out) == 1
    assert out[0].get("interaction_filter_key") == expected


def test_taxonomy_handles_null_key_without_crash():
    """Probe may have set ``interaction_filter_key`` to ``None``; taxonomy
    must not blow up — it should leave ``None`` (or replace via rules)."""
    row = {"interaction_filter_key": None, "element_metadata": {}}
    out = apply_interaction_filter_keys([row])
    assert isinstance(out, list) and len(out) == 1
    # Whatever the actual replacement is (None or a populated value),
    # the function must return without throwing.
    assert "interaction_filter_key" in out[0]
