"""Tests for Interaction Management Category → Interaction hierarchy."""

from __future__ import annotations

from core.interaction_management.hierarchy import (
    HIERARCHY_DESCRIPTION,
    category_identity,
    group_interactions_by_category,
)
from core.interaction_management.defaults import profile_catalog, seed_rows_from_filter_keys
from models.interaction_management import entry_to_dict
from models.interaction_management_api_schemas import (
    InteractionEntryCreatePayload,
    InteractionEntryPatchPayload,
)


def test_category_identity_defaults_uncategorized():
    key, label = category_identity({"category": None, "category_key": None})
    assert key == "uncategorized"
    assert label == "Uncategorized"


def test_group_interactions_by_category_orders_and_counts():
    interactions = [
        {
            "id": 1,
            "name": "Phone",
            "interaction_key": "click_phone",
            "category": "Click Interactions",
            "category_key": "click",
            "is_active": True,
            "sort_order": 2,
        },
        {
            "id": 2,
            "name": "Button Click",
            "interaction_key": "button_click",
            "category": "Click Interactions",
            "category_key": "click",
            "is_active": False,
            "sort_order": 1,
        },
        {
            "id": 3,
            "name": "Page Load",
            "interaction_key": "page_load",
            "category": None,
            "category_key": None,
            "is_active": True,
            "sort_order": 0,
        },
    ]

    categories = group_interactions_by_category(interactions)
    assert [item["category_key"] for item in categories] == ["uncategorized", "click"]

    click = categories[1]
    assert click["interaction_count"] == 2
    assert click["active_count"] == 1
    assert [item["interaction_key"] for item in click["interactions"]] == [
        "button_click",
        "click_phone",
    ]


def test_profile_catalog_hierarchy_is_category_then_interaction():
    catalog = profile_catalog([])
    assert catalog["hierarchy"]["description"] == HIERARCHY_DESCRIPTION
    assert [level["key"] for level in catalog["hierarchy"]["levels"]] == [
        "category",
        "interaction",
    ]


def test_seed_rows_omit_scan_types_and_platforms():
    rows = seed_rows_from_filter_keys(
        [
            {
                "key": "button_click",
                "label": "Button click",
                "taxonomy_category_label": "Click Interactions",
                "taxonomy_category_key": "click",
                "is_active": True,
                "sort_order": 1,
                "description": None,
            }
        ]
    )
    assert len(rows) == 1
    assert "scan_page" not in rows[0]
    assert "platforms" not in rows[0]
    assert rows[0]["category_key"] == "click"


def test_create_and_patch_payloads_reject_removed_fields():
    created = InteractionEntryCreatePayload(
        interaction_key="button_click",
        name="Button Click",
        category="Click Interactions",
    )
    dumped = created.model_dump()
    assert "scan_types" not in dumped
    assert "platforms" not in dumped

    patched = InteractionEntryPatchPayload(name="Button Click Updated")
    assert "scan_types" not in patched.model_dump(exclude_unset=True)
    assert "platforms" not in patched.model_dump(exclude_unset=True)


def test_entry_to_dict_omits_scan_types_and_platforms():
    class _Row:
        id = 10
        profile_type = "default"
        profile_key = "default"
        domain_key = None
        tier_key = None
        interaction_key = "button_click"
        name = "Button Click"
        category = "Click Interactions"
        category_key = "click"
        scan_page = True
        scan_deep = True
        scan_tag = True
        platforms = ["adobe_launch"]
        is_active = True
        sort_order = 1
        description = None
        updated_at = None
        created_at = None

    payload = entry_to_dict(_Row())  # type: ignore[arg-type]
    assert "scan_types" not in payload
    assert "platforms" not in payload
    assert payload["interaction_key"] == "button_click"
    assert payload["category_key"] == "click"
