from core.heal.launch.core.runtime_proof import (
    beacon_has_evar,
    beacon_has_event,
    build_runtime_proof_contracts,
    combine_heal_verification_status,
    derive_analytics_proof_status,
    enrich_heal_rows_source_urls,
    normalize_heal_proof_url,
    parse_ss_beacon_url,
    parse_source_url_from_heal_storage_key,
    push_matches_event_key,
    resolve_heal_row_source_url,
    validate_beacon_payload_mapping,
    validate_data_layer_runtime,
)


def test_parse_ss_beacon_url_extracts_events_and_evars():
    parsed = parse_ss_beacon_url(
        "https://metrics.example.com/b/ss/rsid/?"
        "events=event5&pe=lnk_o&v10=ProductName&c1=Hero&pageName=Home"
    )
    assert parsed["events"] == "event5"
    assert parsed["pe"] == "lnk_o"
    assert parsed["evars"]["v10"] == "ProductName"
    assert parsed["props"]["c1"] == "Hero"
    assert parsed["pageName"] == "Home"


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
    beacon_url = "https://metrics.example.com/b/ss/rsid/?events=event5&pe=lnk_o"
    present, complete, errors = validate_beacon_payload_mapping(
        [beacon_url],
        event_id="event5",
        associated_evars=[{"name": "eVar10", "data_layer_path": ["cta", "label"]}],
        beacon_type="link",
        launch_link_type="o",
    )
    assert present is True
    assert complete is False
    assert any("eVar10" in error for error in errors)


def test_validate_beacon_payload_mapping_detects_missing_prop():
    beacon_url = (
        "https://metrics.example.com/b/ss/rsid/?events=event5&pe=lnk_o&v10=CTA"
    )
    present, complete, errors = validate_beacon_payload_mapping(
        [beacon_url],
        event_id="event5",
        associated_evars=[{"name": "eVar10", "data_layer_path": ["cta", "label"]}],
        associated_props=[{"name": "prop1", "data_layer_path": ["cta", "label"]}],
        beacon_type="link",
        launch_link_type="o",
    )
    assert present is True
    assert complete is False
    assert any("prop1" in error for error in errors)


def test_validate_beacon_payload_mapping_requires_pagename_on_page_hit():
    beacon_url = "https://metrics.example.com/b/ss/rsid/?events=event40"
    present, complete, errors = validate_beacon_payload_mapping(
        [beacon_url],
        event_id="event40",
        associated_evars=[],
        beacon_type="page",
    )
    assert present is True
    assert complete is False
    assert any("pageName" in error for error in errors)

    ok_url = "https://metrics.example.com/b/ss/rsid/?events=event40&pageName=Home"
    present, complete, errors = validate_beacon_payload_mapping(
        [ok_url],
        event_id="event40",
        associated_evars=[],
        beacon_type="page",
    )
    assert present is True
    assert complete is True
    assert errors == []


def test_validate_beacon_payload_mapping_complete_link_with_evar_and_prop():
    beacon_url = (
        "https://metrics.example.com/b/ss/rsid/?"
        "events=event5&pe=lnk_o&v10=CTA&c1=Hero"
    )
    present, complete, errors = validate_beacon_payload_mapping(
        [beacon_url],
        event_id="event5",
        associated_evars=[{"name": "eVar10", "data_layer_path": ["cta", "label"]}],
        associated_props=[{"name": "prop1", "data_layer_path": ["cta", "placement"]}],
        beacon_type="link",
        launch_link_type="o",
    )
    assert present is True
    assert complete is True
    assert errors == []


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


def test_derive_analytics_proof_status_dl_correlation_without_beacon_still_fails():
    """Network-signal-only: DL healCorrelationId alone does not verify without /b/ss/."""
    assert (
        derive_analytics_proof_status(
            data_layer_pass=True,
            beacon_present=False,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
            requires_data_layer=False,
            data_layer_correlation=True,
        )
        == "failed"
    )


def test_derive_analytics_proof_status_beacon_present_verified_even_if_payload_incomplete():
    """Network-signal-only: /b/ss/ present → verified; payload mapping is optional."""
    assert (
        derive_analytics_proof_status(
            data_layer_pass=True,
            beacon_present=True,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
        )
        == "verified"
    )


def test_derive_analytics_proof_status_beacon_present_verified_even_without_audit_improved():
    """AEP parity: network signal alone is enough — audit_improved is diagnostic."""
    assert (
        derive_analytics_proof_status(
            data_layer_pass=False,
            beacon_present=True,
            payload_complete=False,
            audit_improved=False,
            library_build_skipped=False,
        )
        == "verified"
    )


def test_derive_analytics_proof_status_strict_payload_does_not_block_beacon():
    assert (
        derive_analytics_proof_status(
            data_layer_pass=True,
            beacon_present=True,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
            strict_payload=True,
        )
        == "verified"
    )
    assert (
        derive_analytics_proof_status(
            data_layer_pass=False,
            beacon_present=True,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
            requires_data_layer=False,
            strict_payload=True,
        )
        == "verified"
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


def test_derive_analytics_proof_status_adobe_only_beacon_without_payload_verified():
    assert (
        derive_analytics_proof_status(
            data_layer_pass=False,
            beacon_present=True,
            payload_complete=False,
            audit_improved=True,
            library_build_skipped=False,
            requires_data_layer=False,
        )
        == "verified"
    )


def test_validate_beacon_payload_mapping_rejects_exit_link_and_duplicates():
    exit_beacon = (
        "https://metrics.example.com/b/ss/rsid/?pe=lnk_e&pev1=tel:+9118001234567"
    )
    other_beacon = (
        "https://metrics.example.com/b/ss/rsid/?pe=lnk_o&pev2=Click%20to%20Phone&v1=Call"
    )
    _, complete_exit, exit_errors = validate_beacon_payload_mapping(
        [exit_beacon],
        event_id="event1",
        associated_evars=[],
        launch_link_type="o",
        max_beacons=1,
    )
    assert complete_exit is False
    assert any("pe mismatch" in error.lower() for error in exit_errors)

    _, complete_dup, dup_errors = validate_beacon_payload_mapping(
        [exit_beacon, other_beacon],
        event_id="event1",
        associated_evars=[],
        launch_link_type="o",
        max_beacons=1,
    )
    assert complete_dup is False
    assert any("multiple" in error.lower() for error in dup_errors)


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


def test_normalize_heal_proof_url_rejects_bare_scheme():
    assert normalize_heal_proof_url("") == ""
    assert normalize_heal_proof_url("https://") == ""
    assert (
        normalize_heal_proof_url("https://xerabank.xerago.com/products.html")
        == "https://xerabank.xerago.com/products.html"
    )


def test_parse_source_url_from_heal_storage_key():
    parsed = parse_source_url_from_heal_storage_key(
        "https://xerabank.xerago.com/products.html::Interaction::dropdown_menu_tracking"
    )
    assert parsed == "https://xerabank.xerago.com/products.html"


def test_resolve_heal_row_source_url_from_row_keys():
    row = {"scenario_id": "dropdown_menu_tracking"}
    row_keys = [
        "https://xerabank.xerago.com/products.html::Interaction::dropdown_menu_tracking"
    ]
    assert (
        resolve_heal_row_source_url(row, row_keys=row_keys)
        == "https://xerabank.xerago.com/products.html"
    )


def test_enrich_heal_rows_source_urls_sets_missing_source_url():
    rows = enrich_heal_rows_source_urls(
        [{"scenario_id": "pagename_detection"}],
        row_keys=[
            "https://xerabank.xerago.com/products.html::Library::pagename_detection"
        ],
    )
    assert rows[0]["source_url"] == "https://xerabank.xerago.com/products.html"


def test_build_runtime_proof_contracts_uses_row_key_fallback():
    contracts = build_runtime_proof_contracts(
        {"goals": []},
        [
            {
                "scenario_id": "dropdown_menu_tracking",
                "expected_contract": {
                    "interaction_filter_key": "dropdown",
                    "datalayer_event_name": "internalcampaignClick",
                    "required_field_paths": ["internalCampaign.category"],
                },
            }
        ],
        row_keys=[
            "https://xerabank.xerago.com/products.html::Interaction::dropdown_menu_tracking"
        ],
    )
    assert len(contracts) == 1
    assert contracts[0]["source_url"] == "https://xerabank.xerago.com/products.html"
    assert contracts[0]["contract_source"] == "legacy_unverified"
    assert contracts[0]["contract_provenance"]["publish_authorized"] is False
