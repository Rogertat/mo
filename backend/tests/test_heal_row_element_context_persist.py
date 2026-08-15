"""Persist element_context onto heal_rows at trigger enrichment time."""

from __future__ import annotations

from core.heal.launch.core.runtime_proof import enrich_heal_rows_element_context


def test_enrich_heal_rows_element_context_from_metadata():
    rows = enrich_heal_rows_element_context(
        [
            {
                "scenario_id": "cta_1",
                "element_metadata": {
                    "selector": "#cta-b",
                    "text": "Buy",
                    "id": "cta-b",
                },
            }
        ]
    )
    ctx = rows[0]["element_context"]
    assert ctx.get("selector") == "#cta-b" or ctx.get("id") == "cta-b"
    assert ctx.get("text") == "Buy"


def test_enrich_aliases_css_selector_to_selector():
    rows = enrich_heal_rows_element_context(
        [
            {
                "scenario_id": "cta_1",
                "element_context": {"css_selector": "a.cta-primary", "text": "Go"},
            }
        ]
    )
    assert rows[0]["element_context"]["selector"] == "a.cta-primary"
