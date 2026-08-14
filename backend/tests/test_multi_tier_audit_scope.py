"""Multi-tier audit-scope returns by_tier union for wizard catalogs."""

from core.interaction_management.defaults import TIER_PROFILES
from core.interaction_management.service import list_audit_interaction_scope


class _FakeEntry:
    def __init__(self, key: str, active: bool = True):
        self.interaction_key = key
        self.is_active = active


def test_list_audit_interaction_scope_multi_tier_union(monkeypatch):
    calls = []

    def fake_normalize(profile_type, profile_key, tier_key=None, domain_key=None):
        return {
            "profile_type": profile_type,
            "profile_key": f"tier__{tier_key}",
            "tier_key": tier_key,
            "profile_label": tier_key,
        }

    def fake_seed(*_args, **_kwargs):
        return None

    def fake_list_entries(session, *, profile_type, profile_key):
        calls.append(profile_key)
        if profile_key.endswith("tier_1"):
            return [_FakeEntry("page_load"), _FakeEntry("button_click")]
        if profile_key.endswith("tier_2"):
            return [_FakeEntry("form"), _FakeEntry("button_click")]
        if profile_key.endswith("tier_3"):
            return [_FakeEntry("scroll"), _FakeEntry("hover")]
        return []

    monkeypatch.setattr(
        "core.interaction_management.service.normalize_selected_profile",
        fake_normalize,
    )
    monkeypatch.setattr(
        "core.interaction_management.service._build_tier_seed_rows",
        lambda _session: [],
    )
    monkeypatch.setattr(
        "core.interaction_management.service.seed_entries_for_profiles_if_empty",
        fake_seed,
    )
    monkeypatch.setattr(
        "core.interaction_management.service.list_entries",
        fake_list_entries,
    )

    result = list_audit_interaction_scope(
        session=object(),
        mode="tier",
        tier_keys=["tier_1", "tier_2", "tier_3"],
    )
    assert result["mode"] == "tier"
    assert result["tier_keys"] == ["tier_1", "tier_2", "tier_3"]
    assert result["by_tier"]["tier_1"] == ["page_load", "button_click"]
    assert result["by_tier"]["tier_2"] == ["form", "button_click"]
    assert result["by_tier"]["tier_3"] == ["scroll", "hover"]
    assert result["interaction_keys"] == [
        "page_load",
        "button_click",
        "form",
        "scroll",
        "hover",
    ]
    assert result["tiers"] == TIER_PROFILES
    assert len(calls) == 3


def test_list_audit_interaction_scope_single_tier_backcompat(monkeypatch):
    def fake_normalize(profile_type, profile_key, tier_key=None, domain_key=None):
        return {
            "profile_type": profile_type,
            "profile_key": f"tier__{tier_key}",
            "tier_key": tier_key,
            "profile_label": tier_key,
        }

    monkeypatch.setattr(
        "core.interaction_management.service.normalize_selected_profile",
        fake_normalize,
    )
    monkeypatch.setattr(
        "core.interaction_management.service._build_tier_seed_rows",
        lambda _session: [],
    )
    monkeypatch.setattr(
        "core.interaction_management.service.seed_entries_for_profiles_if_empty",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "core.interaction_management.service.list_entries",
        lambda *_a, **_k: [_FakeEntry("page_load")],
    )

    result = list_audit_interaction_scope(
        session=object(),
        mode="tier",
        tier_key="tier_2",
    )
    assert result["tier_key"] == "tier_2"
    assert result["tier_keys"] == ["tier_2"]
    assert result["interaction_keys"] == ["page_load"]
