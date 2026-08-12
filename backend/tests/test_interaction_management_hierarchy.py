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


def test_profile_catalog_exposes_tier_without_domain_requirement():
    catalog = profile_catalog([])
    types = {item["key"]: item for item in catalog["profile_types"]}
    assert "default" in types
    assert types["domain"]["name"] == "Tier"
    assert [tier["key"] for tier in catalog["tiers"]] == [
        "tier_1",
        "tier_2",
        "tier_3",
        "not_applicable",
    ]
    not_applicable = next(tier for tier in catalog["tiers"] if tier["key"] == "not_applicable")
    assert not_applicable["name"] == "Non Relevant"


def test_filter_catalog_interactions_drops_retired_cta_from_tier():
    from core.interaction_management.service import _filter_catalog_interactions
    from models.interaction_management import PROFILE_TYPE_DOMAIN

    rows = [
        {"interaction_key": "cta", "name": "CTA click"},
        {"interaction_key": "success_messages", "name": "Success messages"},
    ]
    filtered = _filter_catalog_interactions(rows, profile_type=PROFILE_TYPE_DOMAIN)
    assert [row["interaction_key"] for row in filtered] == ["success_messages"]


def test_normalize_selected_profile_is_tier_only():
    from core.interaction_management.defaults import normalize_selected_profile

    selected = normalize_selected_profile("domain", None, tier_key="tier_2")
    assert selected["profile_type"] == "domain"
    assert selected["profile_key"] == "tier_2"
    assert selected["tier_key"] == "tier_2"
    assert selected["domain_key"] == ""
    assert selected["profile_label"] == "Tier 2"


def test_seed_rows_for_tier_profiles_partition_all_keys():
    from core.interaction_management.defaults import (
        seed_rows_for_tier_profiles,
        TIER_1_INTERACTION_KEYS,
        TIER_2_INTERACTION_KEYS,
        TIER_3_INTERACTION_KEYS,
        NOT_APPLICABLE_INTERACTION_KEYS,
    )

    filter_keys = [
        {"key": key, "label": key, "taxonomy_category_key": "x", "is_active": True, "sort_order": i}
        for i, key in enumerate(
            sorted(
                TIER_1_INTERACTION_KEYS
                | TIER_2_INTERACTION_KEYS
                | TIER_3_INTERACTION_KEYS
                | NOT_APPLICABLE_INTERACTION_KEYS
            )
        )
    ]
    rows = seed_rows_for_tier_profiles(filter_keys)
    assert len(rows) == len(filter_keys)
    by_tier = {}
    for row in rows:
        by_tier.setdefault(row["tier_key"], set()).add(row["interaction_key"])
    assert by_tier["tier_1"] == TIER_1_INTERACTION_KEYS
    assert by_tier["tier_2"] == TIER_2_INTERACTION_KEYS
    assert by_tier["tier_3"] == TIER_3_INTERACTION_KEYS
    assert by_tier["not_applicable"] == NOT_APPLICABLE_INTERACTION_KEYS
    # No duplicates across tiers.
    seen = set()
    for keys in by_tier.values():
        assert not (seen & keys)
        seen |= keys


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


def test_seed_rows_skip_retired_cta_key():
    from core.interaction_management.defaults import (
        seed_rows_for_tier_profiles,
        seed_rows_from_filter_keys,
    )

    filter_keys = [
        {
            "key": "cta",
            "label": "CTA click",
            "taxonomy_category_label": "Click Interactions",
            "taxonomy_category_key": "click",
            "is_active": False,
            "sort_order": 0,
        },
        {
            "key": "button_click",
            "label": "Button click",
            "taxonomy_category_label": "Click Interactions",
            "taxonomy_category_key": "click",
            "is_active": True,
            "sort_order": 1,
        },
    ]
    default_rows = seed_rows_from_filter_keys(filter_keys)
    assert [row["interaction_key"] for row in default_rows] == ["button_click"]

    tier_rows = seed_rows_for_tier_profiles(filter_keys)
    assert all(row["interaction_key"] != "cta" for row in tier_rows)
    assert any(row["interaction_key"] == "button_click" for row in tier_rows)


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


def test_move_tier_payload_normalizes_key():
    from models.interaction_management_api_schemas import InteractionMoveTierPayload

    payload = InteractionMoveTierPayload(tier_key=" Tier_2 ")
    assert payload.tier_key == "tier_2"


def test_move_interaction_to_tier_updates_profile_fields(monkeypatch):
    from core.interaction_management import service as svc

    class _Row:
        id = 42
        profile_type = "domain"
        profile_key = "tier_1"
        domain_key = None
        tier_key = "tier_1"
        interaction_key = "button_click"
        name = "Button Click"
        category = "Click"
        category_key = "click"
        is_active = True
        sort_order = 1
        description = None
        updated_at = None
        created_at = None

    row = _Row()
    calls = {}

    monkeypatch.setattr(svc, "get_entry_by_id", lambda _s, _id: row)
    monkeypatch.setattr(svc, "get_entry", lambda *_a, **_k: None)
    monkeypatch.setattr(svc, "_delete_other_tier_copies", lambda *_a, **_k: None)

    def _update(_session, target, payload):
        calls["payload"] = dict(payload)
        target.profile_key = payload["profile_key"]
        target.tier_key = payload["tier_key"]
        target.domain_key = payload.get("domain_key")
        return target

    monkeypatch.setattr(svc, "update_entry", _update)

    result = svc.move_interaction_to_tier(None, 42, target_tier_key="tier_2")
    assert calls["payload"]["profile_key"] == "tier_2"
    assert calls["payload"]["tier_key"] == "tier_2"
    assert result["profile_key"] == "tier_2"
    assert result["tier_key"] == "tier_2"


def test_move_interaction_rejects_default_profile(monkeypatch):
    from core.interaction_management import service as svc

    class _Row:
        id = 7
        profile_type = "default"
        profile_key = "default"
        interaction_key = "button_click"

    monkeypatch.setattr(svc, "get_entry_by_id", lambda *_a, **_k: _Row())
    try:
        svc.move_interaction_to_tier(None, 7, target_tier_key="tier_2")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "Tier-profile" in str(exc)


def test_set_interaction_active_only_patches_is_active(monkeypatch):
    """Default/Tier isolation: toggle only mutates the targeted entry id."""
    from core.interaction_management import service as svc

    seen = {}

    def _patch(_session, entry_id, payload):
        seen["entry_id"] = entry_id
        seen["payload"] = dict(payload)
        return {"id": entry_id, **payload}

    monkeypatch.setattr(svc, "patch_interaction", _patch)
    svc.set_interaction_active(None, 99, is_active=False)
    assert seen == {"entry_id": 99, "payload": {"is_active": False}}


def test_sync_missing_tier_entries_skips_keys_assigned_elsewhere(monkeypatch):
    """Moved keys must not be re-seeded into their original seed tier."""
    from db.query import interaction_management_queries as q

    seed_rows = [
        {
            "profile_type": "domain",
            "profile_key": "tier_1",
            "tier_key": "tier_1",
            "interaction_key": "login",
            "name": "Login",
            "category": "Authentication Interactions",
            "category_key": "authentication",
            "is_active": True,
            "sort_order": 1,
        }
    ]

    monkeypatch.setattr(
        q,
        "list_interaction_keys_for_profile_type",
        lambda *_a, **_k: {"login"},  # already on tier_2 after a move
    )
    monkeypatch.setattr(q, "list_entries", lambda *_a, **_k: [])

    added = []

    class _Session:
        def add(self, row):
            added.append(row)

        def commit(self):
            return None

    inserted = q.sync_missing_tier_entries(_Session(), seed_rows)
    assert inserted == 0
    assert added == []


def test_enforce_unique_tier_keeps_non_seed_copy(monkeypatch):
    from db.query import interaction_management_queries as q

    class _Row:
        def __init__(self, id_, profile_key, tier_key, updated_at=None):
            self.id = id_
            self.profile_type = "domain"
            self.profile_key = profile_key
            self.tier_key = tier_key
            self.interaction_key = "login"
            self.updated_at = updated_at
            self.created_at = None

    seed_copy = _Row(1, "tier_1", "tier_1")
    moved_copy = _Row(2, "tier_2", "tier_2")
    deleted = []

    class _Session:
        def delete(self, row):
            deleted.append(row.id)

        def commit(self):
            return None

    monkeypatch.setattr(
        q,
        "list_entries",
        lambda *_a, **_k: [seed_copy, moved_copy],
    )
    removed = q.enforce_unique_tier_interaction_keys(_Session())
    assert removed == 1
    assert deleted == [1]


def test_move_category_to_tier_moves_each_entry(monkeypatch):
    from core.interaction_management import service as svc

    class _Row:
        def __init__(self, id_):
            self.id = id_
            self.category_key = "click"
            self.interaction_key = f"k{id_}"

    moved_ids = []

    monkeypatch.setattr(
        svc,
        "list_entries",
        lambda *_a, **_k: [_Row(1), _Row(2), _Row(3)],
    )

    def _move(_session, entry_id, *, target_tier_key):
        moved_ids.append((entry_id, target_tier_key))
        return {"id": entry_id, "tier_key": target_tier_key}

    monkeypatch.setattr(svc, "move_interaction_to_tier", _move)

    result = svc.move_category_to_tier(
        None,
        category_key="click",
        from_tier_key="tier_1",
        target_tier_key="tier_2",
    )
    assert result["moved"] == 3
    assert moved_ids == [(1, "tier_2"), (2, "tier_2"), (3, "tier_2")]


def test_move_category_same_tier_is_noop():
    from core.interaction_management import service as svc

    result = svc.move_category_to_tier(
        None,
        category_key="click",
        from_tier_key="tier_2",
        target_tier_key="tier_2",
    )
    assert result["moved"] == 0
    assert "already" in result["message"].lower()
