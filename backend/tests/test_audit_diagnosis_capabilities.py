"""Tests for diagnosis capabilities API service."""

from __future__ import annotations

import pytest

from core.audit.diagnosis_capabilities import get_diagnosis_capabilities
from core.audit.interaction_filter_defaults import default_filter_keys
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.audit.interaction_scope import validate_interaction_scope_for_audit_type

_PROMOTED_SUBTYPE_KEYS = (
    "card_click",
    "image_click",
    "hover_animation",
    "hover_tooltip",
    "hover_dropdown",
    "hover_zoom",
    "horizontal_scroll",
    "infinite_scroll",
    "sticky_scroll",
    "scroll_reveal_animation",
    "parallax_scroll",
)


def test_get_diagnosis_capabilities_launch():
    caps = get_diagnosis_capabilities("launch")
    assert caps["audit_type"] == "launch"


def test_get_diagnosis_capabilities_accepts_adobe_launch_alias():
    caps = get_diagnosis_capabilities("adobe_launch")
    assert caps["audit_type"] == "launch"
    # the legacy `cta` umbrella was retired (c4e7a745) — button_click is the generic click key
    assert "cta" not in caps["supported_interaction_keys"]
    assert "button_click" in caps["supported_interaction_keys"]
    assert "search" in caps["supported_interaction_keys"]
    assert any(row["key"] == "hover" and row["supported"] for row in caps["filter_keys"])
    search_row = next(row for row in caps["filter_keys"] if row["key"] == "search")
    assert search_row["diagnosis_supported"] is True
    assert search_row["heal_supported"] is True


def test_get_diagnosis_capabilities_aep_heal_unsupported():
    caps = get_diagnosis_capabilities("aep_websdk")
    assert caps["audit_type"] == "aep_websdk"
    assert "search" in caps["supported_interaction_keys"]
    assert caps.get("heal_supported_interaction_keys") == []
    form_row = next(row for row in caps["filter_keys"] if row["key"] == "form")
    assert form_row["diagnosis_supported"] is True
    assert form_row["heal_supported"] is False
    assert "AEP heal not implemented" in (form_row.get("notes") or "")


def test_get_diagnosis_capabilities_page_load_heal_partial():
    caps = get_diagnosis_capabilities("gtm")
    page_load_row = next(row for row in caps["filter_keys"] if row["key"] == "page_load")
    assert page_load_row["heal_supported"] is True
    assert page_load_row.get("notes")


def test_get_diagnosis_capabilities_rejects_unknown_audit_type():
    with pytest.raises(ValueError):
        get_diagnosis_capabilities("unknown_platform")


def test_registry_seed_promotes_planned_subtypes():
    by_key = {item["key"]: item for item in default_filter_keys()}
    for key in _PROMOTED_SUBTYPE_KEYS:
        item = by_key[key]
        assert item.get("engine_gate") not in (None, "", "planned"), key
        assert item.get("execution_profile") not in (None, "", "planned"), key


def test_launch_capabilities_include_promoted_subtypes_after_registry_sync():
    sync_registry_audit_interaction_filters()
    caps = get_diagnosis_capabilities("launch")
    for key in _PROMOTED_SUBTYPE_KEYS:
        assert key in caps["supported_interaction_keys"], key


def test_validate_interaction_scope_accepts_promoted_subtypes_for_launch():
    sync_registry_audit_interaction_filters()
    validate_interaction_scope_for_audit_type(list(_PROMOTED_SUBTYPE_KEYS), "launch")


def test_normalize_audit_types_dedupes_and_aliases():
    from core.audit.diagnosis_capabilities import normalize_audit_types

    assert normalize_audit_types(["launch", "adobe_launch", "gtm"]) == ["launch", "gtm"]
    assert normalize_audit_types(["aep", "aep_websdk"]) == ["aep_websdk"]


def test_normalize_audit_types_rejects_unknown():
    from core.audit.diagnosis_capabilities import normalize_audit_types

    with pytest.raises(ValueError):
        normalize_audit_types(["launch", "unknown_platform"])


def test_normalize_audit_types_requires_at_least_one():
    from core.audit.diagnosis_capabilities import normalize_audit_types

    with pytest.raises(ValueError):
        normalize_audit_types([])
