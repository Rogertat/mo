"""Tests for config-aware Data Layer event matching."""

from core.contract.datalayer_event_matcher import (
    filter_pushes_matching_event_key,
    infer_datalayer_root,
    push_matches_event_key,
)


def test_push_matches_exact_and_case_insensitive():
    assert push_matches_event_key({"event": "ctaClick"}, "ctaClick") is True
    assert push_matches_event_key({"eventKey": "pageLoad"}, "pageload") is True
    assert push_matches_event_key({"eventName": "scroll_depth"}, "scrollDepth") is True


def test_hover_generic_wrapper_matches_subtype_contract():
    push = {"event": "hoverInteraction", "hover": {"element": "menu"}}
    assert push_matches_event_key(
        push,
        "hoverAnimation",
        datalayer_root="hover",
        interaction_filter_key="hover_animation",
    ) is True
    assert push_matches_event_key(
        push,
        "hoverDropdown",
        datalayer_root="hover",
        interaction_filter_key="hover_dropdown",
    ) is True


def test_hover_does_not_match_without_payload_root():
    push = {"event": "hoverInteraction"}
    assert push_matches_event_key(push, "hoverAnimation", datalayer_root="hover") is False


def test_form_phases_do_not_cross_match():
    assert push_matches_event_key(
        {"event": "formLoad", "form": {"name": "Apply"}},
        "formStart",
        datalayer_root="form",
        event_paths=["form.name"],
    ) is False


def test_scroll_subtypes_match_with_shared_root():
    push = {"event": "horizontalScroll", "scroll": {"depth": 50}}
    assert push_matches_event_key(
        push,
        "scrollDepth",
        datalayer_root="scroll",
        interaction_filter_key="horizontal_scroll",
    ) is True


def test_cta_events_do_not_false_positive():
    assert push_matches_event_key(
        {"event": "ctaClick", "internalCampaign": {"ctatext": "Go"}},
        "internalcampaignClick",
        datalayer_root="internalCampaign",
    ) is False


def test_infer_datalayer_root_from_event_paths():
    assert infer_datalayer_root(event_paths=["hover.element"]) == "hover"
    assert infer_datalayer_root(interaction_filter_key="hover_zoom") == "hover"


def test_filter_pushes_matching_event_key():
    pushes = [
        {"event": "pageLoad", "page": {"name": "Home"}},
        {"event": "hoverInteraction", "hover": {"element": "nav"}},
    ]
    matched = filter_pushes_matching_event_key(
        pushes,
        "hoverAnimation",
        datalayer_root="hover",
    )
    assert len(matched) == 1
    assert matched[0]["event"] == "hoverInteraction"
