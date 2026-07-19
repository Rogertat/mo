from core.contract.goal_generator import contract_from_dict
from core.contract.provenance import build_site_observed_provenance
from core.heal.launch.core.launch_rule_scope import stamp_heal_rule_scope_on_metric
from core.heal.launch.core.trigger_mode import decide_trigger_mode


def _contract(*, source: str = "approved_injected"):
    value = {
        "interaction_filter_key": "button_click",
        "platform": "adobe_launch",
        "datalayer_event_name": "ctaClick",
        "datalayer_root": "clickInteraction",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_field_paths": [
            "clickInteraction.label",
            "clickInteraction.category",
        ],
        "expected_datalayer_push": {
            "event": "ctaClick",
            "clickInteraction": {"label": "Buy", "category": "button_click"},
        },
        "provenance": {
            "contract_source": source,
            "publish_authorized": True,
        },
    }
    contract = contract_from_dict(value)
    assert contract is not None
    return contract


def _inject_row(**overrides):
    row = {
        "gap_code": "missing_tracking",
        "interaction_filter_key": "button_click",
        "data_layer_namespace": "adobeDataLayer",
        "duplicate_risk_preflight": {"passed": True},
        "element_context": {
            "selector": "#buy-now",
            "selector_unique": True,
            "selector_source": "id",
        },
    }
    row.update(overrides)
    return row


def _element(**overrides):
    element = {
        "selector": "#buy-now",
        "selector_unique": True,
        "selector_source": "id",
    }
    element.update(overrides)
    return element


def test_approved_missing_tracking_contract_uses_inject_mode():
    decision = decide_trigger_mode(_inject_row(), _contract(), _element())
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_reason"] == "approved_missing_tracking_injection"


def test_missing_tracking_without_approved_event_is_blocked():
    decision = decide_trigger_mode(
        _inject_row(),
        _contract(source="blueprint_structural"),
        _element(),
    )
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "event_name_not_approved"


def test_weak_selector_blocks_injection():
    decision = decide_trigger_mode(
        _inject_row(),
        _contract(),
        _element(selector_unique=False, selector_source="position"),
    )
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "selector_not_approved"


def test_verified_site_push_forces_listen_mode():
    contract = _contract()
    provenance = build_site_observed_provenance(
        payload={
            "event": "ctaClick",
            "clickInteraction": {"label": "Buy", "category": "button_click"},
        },
        audit_session_id="session-1",
        audit_id="audit-1",
        scenario_id="cta-1",
        row_key="row-1",
        discovery_id="discovery-1",
        source_url="https://example.test/product",
        interaction_filter_key="button_click",
        data_layer_namespace="adobeDataLayer",
        capture_window={
            "before_count": 0,
            "after_count": 1,
            "start_monotonic_ms": 10,
            "end_monotonic_ms": 20,
        },
    )
    contract.provenance = provenance
    decision = decide_trigger_mode({}, contract, _element())
    assert decision["trigger_mode"] == "listen"
    assert decision["trigger_mode_reason"] == "site_observed_push"
    metric = stamp_heal_rule_scope_on_metric(
        {"metadata": {}},
        contract,
        _element(),
        {},
    )
    assert metric["metadata"]["trigger_mode"] == "listen"
    assert "heal_datalayer_push_source" not in metric["metadata"]


def test_approved_injection_stamps_push_source_with_correlation_marker():
    from core.heal.launch.core.launch_rule_scope import HEAL_CORRELATION_FIELD

    row = _inject_row()
    metric = stamp_heal_rule_scope_on_metric(
        {"metadata": {}},
        _contract(),
        _element(),
        row,
    )
    meta = metric["metadata"]
    assert meta["trigger_mode"] == "inject"
    assert meta["element_selector"] == "#buy-now"
    push_source = meta["heal_datalayer_push_source"]
    assert "adobeDataLayer.push" in push_source
    assert HEAL_CORRELATION_FIELD in push_source


def test_contract_prohibiting_extra_fields_suppresses_marker():
    from core.heal.launch.core.launch_rule_scope import (
        HEAL_CORRELATION_FIELD,
        build_heal_click_push_source,
    )

    contract = _contract()
    contract.provenance = dict(contract.provenance or {})
    contract.provenance["prohibit_extra_payload_fields"] = True
    push_source = build_heal_click_push_source(contract, _element())
    assert push_source
    assert HEAL_CORRELATION_FIELD not in push_source


def test_runtime_proof_row_persists_trigger_mode():
    from core.heal.launch.core.contract_bridge import contract_runtime_proof_row

    row = _inject_row(scenario_id="cta_click_tracking")
    proof_row = contract_runtime_proof_row(row, _contract())
    assert proof_row["trigger_mode"] == "inject"
    assert proof_row["trigger_mode_reason"] == "approved_missing_tracking_injection"
    assert proof_row["heal_correlation_field"] == "healCorrelationId"


def test_unverified_observed_push_matching_event_uses_listen_mode():
    """exit_link rows whose site already pushes the event must listen, not block.

    Regression: click_phone / click_whatsapp rows with legacy observed evidence
    (datalayer_pushes without namespace/capture-window) were blocked with
    injection_requires_missing_tracking and the deploy 409'd.
    """
    contract = _contract(source="site_observed")
    # Provenance lacks the fields required for site_observed verification.
    contract.provenance = {"contract_source": "site_observed"}
    row = {
        "scenario_id": "click_to_phone_tracking",
        "gap_code": "exit_link",
        "observed_contract": {
            "datalayer_pushes": [
                {"event": "ctaClick", "clickInteraction": {"label": "Call"}}
            ]
        },
    }
    decision = decide_trigger_mode(row, contract, _element())
    assert decision["trigger_mode"] == "listen"
    assert decision["trigger_mode_reason"] == "site_observed_push"
    assert decision["trigger_mode_inputs"]["site_observed_verified"] is False
    assert decision["trigger_mode_inputs"]["site_push_matches_event"] is True


def test_unverified_observed_push_plus_requested_injection_is_blocked():
    contract = _contract(source="site_observed")
    contract.provenance = {"contract_source": "site_observed"}
    row = {
        "scenario_id": "click_to_phone_tracking",
        "gap_code": "exit_link",
        "trigger_mode": "inject",
        "observed_contract": {
            "datalayer_pushes": [{"event": "ctaClick"}]
        },
    }
    decision = decide_trigger_mode(row, contract, _element())
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "site_observed_injection_conflict"


def test_ambiguous_observed_pushes_do_not_grant_listen():
    contract = _contract(source="site_observed")
    contract.provenance = {"contract_source": "site_observed"}
    row = {
        "gap_code": "exit_link",
        "observed_pushes_ambiguous": True,
        "observed_contract": {
            "datalayer_pushes": [{"event": "ctaClick"}]
        },
    }
    decision = decide_trigger_mode(row, contract, _element())
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "ambiguous_observed_pushes"


def test_deploy_plan_stamps_listen_for_exit_link_row_with_observed_push():
    """End-to-end: build_adobe_deploy_plan must not block an exit_link heal row
    whose observed evidence contains the contract event (legacy push shape)."""
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    push = {
        "event": "clickInteraction",
        "click": {"subtype": "Click to phone", "label": "+91 1800 123 4567"},
    }
    row = {
        "scenario_id": "click_to_phone_tracking",
        "row_key": "click_to_phone_tracking::about",
        "storage_key": "click_to_phone_tracking::about",
        "category": "Button / CTA",
        "scenario_title": "+91 1800 123 4567",
        "status": "WARN",
        "gap_code": "exit_link",
        "interaction_filter_key": "click_phone",
        "source_url": "https://example.test/about.html",
        "discovery_id": "disc-click-phone",
        "element_metadata": {
            "selector": 'a[href^="tel:"]',
            "discovery_id": "disc-click-phone",
        },
        "element_context": {
            "selector": 'a[href^="tel:"]',
            "selector_unique": True,
            "selector_source": "href",
        },
        "observed_contract": {"datalayer_pushes": [push]},
    }
    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["click_to_phone_tracking"],
            "issue_types": ["Button / CTA"],
            "heal_rows": [row],
            "original_audit_id": 542,
            "audit_session_id": "session-1",
        },
    )
    validation = plan["trigger_mode_validation"]
    assert validation["blockers"] == []
    assert validation["publish_authorized"] is True
    modes = {
        (d["metric_name"], d["trigger_mode"]) for d in validation["decisions"]
    }
    assert modes, "expected at least one stamped trigger-mode decision"
    assert all(mode == "listen" for _, mode in modes)


def test_site_push_plus_requested_injection_is_blocked():
    contract = _contract()
    contract.provenance = build_site_observed_provenance(
        payload={"event": "ctaClick", "clickInteraction": {"label": "Buy"}},
        audit_session_id="session-1",
        audit_id="audit-1",
        scenario_id="cta-1",
        row_key="row-1",
        discovery_id="discovery-1",
        source_url="https://example.test/product",
        interaction_filter_key="button_click",
        data_layer_namespace="adobeDataLayer",
        capture_window={
            "before_count": 0,
            "after_count": 1,
            "start_monotonic_ms": 10,
            "end_monotonic_ms": 20,
        },
    )
    decision = decide_trigger_mode(
        {"trigger_mode": "inject"},
        contract,
        _element(),
    )
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "site_observed_injection_conflict"
