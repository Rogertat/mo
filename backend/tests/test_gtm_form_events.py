"""Tests for GTM form lifecycle GA4 event matching."""

from core.platform.gtm.form_events import (
    GTM_FORM_PHASE_COMPLETE,
    GTM_FORM_PHASE_LOAD,
    GTM_FORM_PHASE_START,
    GTM_FORM_PHASE_VALIDATION,
    detect_form_phase_in_hits,
    event_matches_gtm_form_phase,
    find_form_phase_events,
    gtm_form_proof_event_names,
    normalize_prescriptive_form_phase,
)


def _hit(name: str, **params: str) -> dict:
    row = {"eventName": name, "parameters": {}}
    for key, value in params.items():
        row["parameters"][key] = value
    return row


def test_form_load_matches_camelcase_and_snake_case():
    assert event_matches_gtm_form_phase("formLoad", GTM_FORM_PHASE_LOAD)
    assert event_matches_gtm_form_phase("form_load", GTM_FORM_PHASE_LOAD)


def test_form_start_matches_camelcase_and_legacy_aliases():
    assert event_matches_gtm_form_phase("formStart", GTM_FORM_PHASE_START)
    assert event_matches_gtm_form_phase("form_start", GTM_FORM_PHASE_START)
    assert event_matches_gtm_form_phase("form_begin", GTM_FORM_PHASE_START)


def test_form_validation_error_matches_xerabank_style():
    assert event_matches_gtm_form_phase(
        "formValidationError", GTM_FORM_PHASE_VALIDATION
    )
    assert event_matches_gtm_form_phase(
        "form_validation_error", GTM_FORM_PHASE_VALIDATION
    )
    assert event_matches_gtm_form_phase("fieldError", GTM_FORM_PHASE_VALIDATION)
    assert event_matches_gtm_form_phase("field_error", GTM_FORM_PHASE_VALIDATION)


def test_form_complete_accepts_complete_and_submitted_variants():
    assert event_matches_gtm_form_phase("formComplete", GTM_FORM_PHASE_COMPLETE)
    assert event_matches_gtm_form_phase("formSubmitted", GTM_FORM_PHASE_COMPLETE)
    assert event_matches_gtm_form_phase("form_submit", GTM_FORM_PHASE_COMPLETE)


def test_find_form_phase_events_from_batched_hits():
    hits = [
        _hit("formLoad", **{"ep.formName": "Contact Form"}),
        _hit("page_view"),
        _hit("formStart", **{"ep.formName": "Contact Form"}),
        _hit("formValidationError", **{"ep.validationErrorNameWithFieldName": "Required fields missing"}),
        _hit("formComplete", **{"ep.applicationStatus": "Completed"}),
    ]
    assert len(find_form_phase_events(hits, GTM_FORM_PHASE_LOAD)) == 1
    assert len(find_form_phase_events(hits, GTM_FORM_PHASE_START)) == 1
    assert len(find_form_phase_events(hits, GTM_FORM_PHASE_VALIDATION)) == 1
    assert len(find_form_phase_events(hits, GTM_FORM_PHASE_COMPLETE)) == 1
    assert detect_form_phase_in_hits(hits, GTM_FORM_PHASE_COMPLETE)


def test_gtm_form_proof_event_names_for_complete_phase():
    pushes = [
        {"event": "formSubmitted", "ep.formName": "Contact Form"},
        {"event": "page_view"},
    ]
    names = gtm_form_proof_event_names(pushes, GTM_FORM_PHASE_COMPLETE)
    assert names == ["formSubmitted"]


def test_normalize_prescriptive_form_phase():
    assert normalize_prescriptive_form_phase("formLoad") == GTM_FORM_PHASE_LOAD
    assert normalize_prescriptive_form_phase("formValidationError") == GTM_FORM_PHASE_VALIDATION
    assert normalize_prescriptive_form_phase("fieldError") == GTM_FORM_PHASE_VALIDATION
    assert normalize_prescriptive_form_phase("formSubmit") == GTM_FORM_PHASE_COMPLETE
    assert normalize_prescriptive_form_phase("form_complete") == GTM_FORM_PHASE_COMPLETE


def test_filter_form_phase_pushes_adobe_events():
    from core.platform.gtm.form_events import filter_form_phase_pushes

    pushes = [
        {"event": "formStart", "form": {"id": "contactForm"}},
        {"event": "fieldError", "form": {"id": "contactForm"}},
        {"event": "formSubmit", "form": {"id": "contactForm"}},
        {"event": "ctaClick"},
    ]
    assert [p["event"] for p in filter_form_phase_pushes(pushes, "formStart")] == [
        "formStart"
    ]
    assert [p["event"] for p in filter_form_phase_pushes(pushes, "fieldError")] == [
        "fieldError"
    ]
    assert [p["event"] for p in filter_form_phase_pushes(pushes, "formSubmit")] == [
        "formSubmit"
    ]