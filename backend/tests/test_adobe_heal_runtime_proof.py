from services.adobe_heal_runtime_proof import (
    beacon_has_evar,
    beacon_has_event,
    combine_heal_verification_status,
    derive_analytics_proof_status,
    parse_ss_beacon_url,
    push_matches_event_key,
    validate_beacon_payload_mapping,
    validate_data_layer_runtime,
)


def test_parse_ss_beacon_url_extracts_events_and_evars():
    parsed = parse_ss_beacon_url(
        "https://metrics.example.com/b/ss/rsid/?"
        "events=event5&pe=lnk_o&v10=ProductName"
    )
    assert parsed["events"] == "event5"
    assert parsed["pe"] == "lnk_o"
    assert parsed["evars"]["v10"] == "ProductName"


def test_beacon_has_event_matches_event_id():
    assert beacon_has_event("event5,event2", "event5") is True
    assert beacon_has_event("event5", "5") is True
    assert beacon_has_event("event2", "event5") is False


def test_validate_data_layer_runtime_requires_event_key():
    passed, errors = validate_data_layer_runtime(
        [{"event": "formStart", "form": {"name": "Apply"}}],
        datalayer_event_name="formStart",
        data_layer_paths=[["form", "name"]],
    )
    assert passed is True
    assert errors == []

    failed, errors = validate_data_layer_runtime(
        [{"event": "otherEvent"}],
        datalayer_event_name="formStart",
        data_layer_paths=[],
    )
    assert failed is False
    assert "formStart" in errors[0]


def test_validate_beacon_payload_mapping_detects_missing_evar():
    beacon_url = "https://metrics.example.com/b/ss/rsid/?events=event5"
    present, complete, errors = validate_beacon_payload_mapping(
        [beacon_url],
        event_id="event5",
        associated_evars=[{"name": "eVar10", "data_layer_path": ["cta", "label"]}],
    )
    assert present is True
    assert complete is False
    assert any("eVar10" in error for error in errors)


def test_derive_analytics_proof_status_failed_without_beacon():
    assert (
        derive_analytics_proof_status(
            data_layer_pass=True,
            beacon_present=False,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
        )
        == "failed"
    )


def test_derive_analytics_proof_status_partial_missing_evars():
    assert (
        derive_analytics_proof_status(
            data_layer_pass=True,
            beacon_present=True,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
        )
        == "partial"
    )


def test_derive_analytics_proof_status_adobe_only_without_data_layer():
    assert (
        derive_analytics_proof_status(
            data_layer_pass=False,
            beacon_present=True,
            payload_complete=True,
            audit_improved=True,
            library_build_skipped=False,
            requires_data_layer=False,
        )
        == "verified"
    )


def test_combine_heal_verification_status_prefers_stricter_proof():
    assert combine_heal_verification_status("verified", "failed") == "failed"
    assert combine_heal_verification_status("verified", "partial") == "partial"
    assert combine_heal_verification_status("verified", "verified") == "verified"


def test_push_matches_event_key():
    assert push_matches_event_key({"event": "ctaClick"}, "ctaClick") is True
    assert push_matches_event_key({"eventKey": "ctaClick"}, "ctaClick") is True
    assert push_matches_event_key(
        {"event": "hoverInteraction", "hover": {"element": "menu"}},
        "hoverAnimation",
        datalayer_root="hover",
    ) is True
    assert beacon_has_evar({"v10": "x"}, "eVar10") is True
