"""Tests for DB-backed audit interaction filter configuration."""

from __future__ import annotations

from services.audit_interaction_filter_defaults import default_audit_interaction_filter_mapping_rows
from services.audit_interaction_filter_mappings import AuditInteractionFilters


class _Row:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


def _mapping_rows():
    return [
        _Row(**row)
        for row in default_audit_interaction_filter_mapping_rows()
    ]


def test_resolve_filter_key_uses_scenario_mapping():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert filters.resolve_filter_key("scroll_depth_tracking", {}) == "scroll"


def test_resolve_filter_key_uses_link_kind_priority():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert (
        filters.resolve_filter_key(
            "button_click_tracking",
            {"link_kind": "tel", "placement_id": "hero_banner"},
        )
        == "click_phone"
    )


def test_resolve_filter_key_logo_home_rule():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert (
        filters.resolve_filter_key(
            "button_click_tracking",
            {"placement_id": "header_nav", "nav_role": "logo_home"},
        )
        == "logo_home"
    )


def test_resolve_filter_key_form_prefix():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert filters.resolve_filter_key("form_tracking_2_formSubmit", {}) == "form"


def test_unresolved_returns_none():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert filters.resolve_filter_key("unknown_scenario", {}) is None
