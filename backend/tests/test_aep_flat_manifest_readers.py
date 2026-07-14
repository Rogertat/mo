"""Manifest readers must survive the canonical §13.5 FLAT-LIST shape.

develop's step3 refactor persists ``created``/``updated`` as flat lists whose entries carry
``type: "rule" | "data_element"``; older manifests nested them as ``{"rules": [...]}``.

Found LIVE on 2026-07-14 (demo morning): every existing preview test seeded the NESTED shape, so
nothing caught that ``_active_manifest_rule_names`` read ``created`` as a dict. On any config whose
last heal was written by the refactored backend, the whole Heal Preview died with
``'list' object has no attribute 'get'`` — the dialog showed "Failed to preview AEP Web SDK
Auto-Heal" and Confirm & Apply stayed disabled.

These tests pin BOTH shapes for the preview's duplicate-guard and for run_aep_heal_fix.
"""

import pytest

from core.heal.aep.preview import _active_manifest_rule_names

RULE_ACTIVE = "AEP Heal - Form Start: newsletterForm [86c874]"
RULE_ROLLED_BACK = "AEP Heal - Click: Open search [8291d1]"

FLAT_MANIFEST = {
    "property_id": "PRtest123",
    "created": [
        {"type": "rule", "id": "RL1", "name": RULE_ACTIVE, "scenario_id": "aep_form_start_1"},
        {
            "type": "rule",
            "id": "RL2",
            "name": RULE_ROLLED_BACK,
            "scenario_id": "aep_cta_1",
            "rolled_back": True,
        },
        {"type": "data_element", "id": "DE1", "name": "AEP Heal - Link Clicks XDM"},
    ],
}

NESTED_MANIFEST = {
    "property_id": "PRtest123",
    "created": {
        "rules": [
            {"id": "RL1", "name": RULE_ACTIVE, "scenario_id": "aep_form_start_1"},
            {
                "id": "RL2",
                "name": RULE_ROLLED_BACK,
                "scenario_id": "aep_cta_1",
                "rolled_back": True,
            },
        ],
        "data_elements": [{"id": "DE1", "name": "AEP Heal - Link Clicks XDM"}],
    },
}


@pytest.mark.parametrize(
    "manifest, label",
    [(FLAT_MANIFEST, "flat §13.5"), (NESTED_MANIFEST, "legacy nested")],
)
def test_preview_reads_active_rule_names_from_either_shape(manifest, label):
    names = _active_manifest_rule_names(manifest)
    assert names == {RULE_ACTIVE}, label  # the rolled-back rule must not be treated as active


def test_preview_tolerates_empty_and_missing_manifests():
    assert _active_manifest_rule_names(None) == set()
    assert _active_manifest_rule_names({}) == set()
    assert _active_manifest_rule_names({"created": []}) == set()


@pytest.mark.asyncio
async def test_run_aep_heal_fix_normalizes_a_flat_manifest_in_place():
    """The heal itself must not blow up on a flat manifest either (defensive normalize)."""
    from core.platform.aep_websdk.tags_client import MockTagsClient
    from core.heal.aep.setup import run_aep_heal_fix

    manifest = dict(FLAT_MANIFEST)
    manifest["created"] = list(FLAT_MANIFEST["created"])

    await run_aep_heal_fix(
        MockTagsClient(property_id="PRtest123"),
        heal_plan={"fixes": []},
        manifest=manifest,
        property_id="PRtest123",
    )

    # Normalized to nested buckets, with every prior entry preserved.
    assert isinstance(manifest["created"], dict)
    names = {r["name"] for r in manifest["created"]["rules"]}
    assert names == {RULE_ACTIVE, RULE_ROLLED_BACK}
    assert [d["id"] for d in manifest["created"]["data_elements"]] == ["DE1"]
