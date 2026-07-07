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


def test_resolve_filter_key_aep_cta_prefix():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert filters.resolve_filter_key("aep_cta_1", {}) == "button_click"
    assert filters.resolve_filter_key("aep_cta_12", {}) == "button_click"
    assert filters.resolve_filter_key("gtm_cta_tracking_missing", {}) == "button_click"


def test_unresolved_returns_none():
    filters = AuditInteractionFilters.from_rows([], _mapping_rows())
    assert filters.resolve_filter_key("unknown_scenario", {}) is None
    assert filters.resolve_filter_key("aep_cta_", {}) == "button_click"


def test_from_rows_preserves_taxonomy_fields():
    key_rows = [
        _Row(
            key="popup",
            label="Pop-up Open",
            engine_gate="cta_tracking",
            taxonomy_category_key="overlay_modal",
            taxonomy_category_label="Overlay & Modal Interactions",
            taxonomy_category_sort_order=7,
            execution_profile="heavy",
            is_active=True,
            sort_order=0,
        )
    ]
    filters = AuditInteractionFilters.from_rows(key_rows, [])
    popup = next(item for item in filters.filter_keys if item.key == "popup")
    assert popup.taxonomy_category_key == "overlay_modal"
    assert popup.execution_profile == "heavy"


def test_to_api_dict_includes_taxonomy():
    filters = AuditInteractionFilters.from_rows(
        [
            _Row(
                key="cta",
                label="CTA Click",
                engine_gate="cta_tracking",
                taxonomy_category_key="click",
                taxonomy_category_label="Click Interactions",
                taxonomy_category_sort_order=1,
                execution_profile="heavy",
                is_active=True,
                sort_order=0,
            )
        ],
        [],
    )
    payload = filters.to_api_dict()
    assert payload["filter_keys"][0]["taxonomy_category_key"] == "click"
    assert payload["taxonomy"][0]["category_key"] == "click"
    assert payload["taxonomy"][0]["interactions"][0]["key"] == "cta"


def test_from_api_dict_round_trips_taxonomy():
    filters = AuditInteractionFilters.from_api_dict(
        {
            "filter_keys": [
                {
                    "key": "hover",
                    "label": "Hover",
                    "engine_gate": "hover_probe",
                    "taxonomy_category_key": "engagement",
                    "taxonomy_category_label": "Engagement Interactions",
                    "taxonomy_category_sort_order": 6,
                    "execution_profile": "light",
                    "is_active": True,
                    "sort_order": 1,
                }
            ]
        }
    )
    hover = filters.filter_keys[0]
    assert hover.taxonomy_category_key == "engagement"
    assert hover.execution_profile == "light"
    round_trip = filters.to_api_dict()["filter_keys"][0]
    assert round_trip["taxonomy_category_key"] == "engagement"
