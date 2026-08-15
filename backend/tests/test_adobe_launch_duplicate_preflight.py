"""Phase 2 — duplicate-risk preflight and legacy rule classification tests."""

from core.heal.launch.core.duplicate_preflight import (
    collect_trigger_mode_decisions,
    run_duplicate_risk_preflight,
)
from core.platform.launch.rule_components import (
    DELEGATE_CLEAR_VARIABLES,
    DELEGATE_CORE_CLICK,
    DELEGATE_CUSTOM_CODE_ACTION,
    DELEGATE_DATALAYER_PUSH,
    DELEGATE_SEND_BEACON,
    DELEGATE_SET_VARIABLES,
    classify_rule_components_trigger_mode,
)


def _inject_row(**overrides):
    row = {
        "scenario_id": "cta_click_tracking",
        "row_key": "row-1",
        "gap_code": "missing_tracking",
        "interaction_filter_key": "button_click",
        "expected_contract": {
            "interaction_filter_key": "button_click",
            "platform": "adobe_launch",
            "datalayer_event_name": "ctaClick",
            "datalayer_root": "clickInteraction",
            "event_trigger_type": "click",
            "expected_datalayer_push": {
                "event": "ctaClick",
                "clickInteraction": {"label": "Buy", "category": "button_click"},
            },
        },
        "element_context": {"selector": "#buy-now", "selector_unique": True},
    }
    row.update(overrides)
    return row


def _component(delegate_id, settings=None):
    return {
        "attributes": {
            "delegate_descriptor_id": delegate_id,
            "settings": __import__("json").dumps(settings or {}),
        }
    }


def _listen_rule_components(event_key="ctaClick"):
    return [
        _component(
            DELEGATE_DATALAYER_PUSH,
            {"scope": "all", "method": "specificEvent", "eventKey": event_key},
        ),
        _component(DELEGATE_SET_VARIABLES),
        _component(DELEGATE_SEND_BEACON, {"type": "link"}),
        _component(DELEGATE_CLEAR_VARIABLES),
    ]


def _inject_rule_components(selector="#buy-now"):
    return [
        _component(DELEGATE_CORE_CLICK, {"elementSelector": selector}),
        _component(
            DELEGATE_CUSTOM_CODE_ACTION,
            {"language": "javascript", "source": "window.adobeDataLayer.push({});"},
        ),
        _component(DELEGATE_SET_VARIABLES),
        _component(DELEGATE_SEND_BEACON, {"type": "link"}),
    ]


def test_clean_row_passes_preflight():
    result = run_duplicate_risk_preflight([_inject_row()])
    assert result["passed"] is True
    assert result["rows"]["row-1"]["passed"] is True
    stamped = result["stamped_rows"][0]
    assert stamped["duplicate_risk_preflight"]["passed"] is True


def test_observed_site_push_fails_preflight():
    row = _inject_row(
        observed_contract={
            "datalayer_pushes": [
                {"event": "ctaClick", "clickInteraction": {"label": "Buy"}}
            ]
        }
    )
    result = run_duplicate_risk_preflight([row])
    findings = result["rows"]["row-1"]["findings"]
    assert result["passed"] is False
    assert any(f["code"] == "observed_site_push" for f in findings)


def test_existing_listen_rule_same_event_fails_preflight():
    result = run_duplicate_risk_preflight(
        [_inject_row()],
        existing_rules=[
            {"name": "Existing CTA Rule", "components": _listen_rule_components()}
        ],
    )
    findings = result["rows"]["row-1"]["findings"]
    assert any(f["code"] == "existing_listen_rule" for f in findings)


def test_existing_inject_rule_selector_overlap_fails_preflight():
    result = run_duplicate_risk_preflight(
        [_inject_row()],
        existing_rules=[
            {"name": "Old Click Rule", "components": _inject_rule_components()}
        ],
    )
    findings = result["rows"]["row-1"]["findings"]
    assert any(
        f["code"] == "existing_inject_rule_selector_overlap" for f in findings
    )


def test_batch_duplicate_intent_flags_second_row_only():
    first = _inject_row(row_key="row-1")
    second = _inject_row(row_key="row-2")
    result = run_duplicate_risk_preflight([first, second])
    assert result["rows"]["row-1"]["passed"] is True
    findings = result["rows"]["row-2"]["findings"]
    assert any(f["code"] == "batch_duplicate_intent" for f in findings)


def test_phone_whatsapp_family_selectors_not_batch_duplicates():
    """Choice A: shared clickInteraction event is fine when CSS families differ."""
    phone = _inject_row(
        row_key="click_to_phone_tracking",
        scenario_id="click_to_phone_tracking",
        interaction_filter_key="click_phone",
        gap_code="exit_link",
        expected_contract={
            "interaction_filter_key": "click_phone",
            "platform": "adobe_launch",
            "datalayer_event_name": "clickInteraction",
            "datalayer_root": "clickInteraction",
            "event_trigger_type": "click",
        },
        element_context={"href": "tel:+9118001234567"},
        element_metadata={"href": "tel:+9118001234567"},
    )
    whatsapp = _inject_row(
        row_key="click_to_whatsapp_tracking",
        scenario_id="click_to_whatsapp_tracking",
        interaction_filter_key="click_whatsapp",
        gap_code="exit_link",
        expected_contract={
            "interaction_filter_key": "click_whatsapp",
            "platform": "adobe_launch",
            "datalayer_event_name": "clickInteraction",
            "datalayer_root": "clickInteraction",
            "event_trigger_type": "click",
        },
        element_context={"href": "https://wa.me/911800123456"},
        element_metadata={"href": "https://wa.me/911800123456"},
    )
    result = run_duplicate_risk_preflight([phone, whatsapp])
    assert result["passed"] is True
    assert result["rows"]["click_to_phone_tracking"]["passed"] is True
    assert result["rows"]["click_to_whatsapp_tracking"]["passed"] is True


def test_high_risk_override_marks_row_passed_with_findings():
    row = _inject_row(
        observed_contract={"datalayer_pushes": [{"event": "ctaClick"}]}
    )
    result = run_duplicate_risk_preflight([row], high_risk_override=True)
    row_result = result["rows"]["row-1"]
    assert row_result["passed"] is True
    assert row_result["high_risk_override"] is True
    assert row_result["findings"]


def test_classify_legacy_listen_chain():
    classification = classify_rule_components_trigger_mode(_listen_rule_components())
    assert classification["trigger_mode"] == "listen"
    assert classification["trigger_mode_reason"] == "legacy_client_data_layer_event"
    assert classification["event_key"] == "ctaClick"
    assert classification["legacy"] is True


def test_classify_legacy_inject_chain():
    classification = classify_rule_components_trigger_mode(_inject_rule_components())
    assert classification["trigger_mode"] == "inject"
    assert classification["trigger_mode_reason"] == "legacy_core_click_push"
    assert classification["element_selector"] == "#buy-now"


def test_classify_mixed_chain_is_blocked():
    components = _listen_rule_components() + _inject_rule_components()
    classification = classify_rule_components_trigger_mode(components)
    assert classification["trigger_mode"] == "blocked"
    assert classification["trigger_mode_reason"] == "mixed_event_sources"


def test_classify_unknown_chain_is_blocked():
    components = [
        _component(DELEGATE_SET_VARIABLES),
        _component(DELEGATE_SEND_BEACON, {"type": "link"}),
    ]
    classification = classify_rule_components_trigger_mode(components)
    assert classification["trigger_mode"] == "blocked"
    assert classification["trigger_mode_reason"] == "unrecognized_component_chain"


def test_collect_trigger_mode_decisions_reports_blockers():
    goals = [
        {
            "kpi_categories": [
                {
                    "kpis": [
                        {
                            "metrics": [
                                {
                                    "metric_name": "CTA Click",
                                    "metadata": {
                                        "scenario_id": "cta_click_tracking",
                                        "trigger_mode": "blocked",
                                        "trigger_mode_reason": "event_name_not_approved",
                                        "contract_source": "blueprint_structural",
                                    },
                                },
                                {
                                    "metric_name": "Phone Click",
                                    "metadata": {
                                        "trigger_mode": "listen",
                                        "trigger_mode_reason": "site_observed_push",
                                        "contract_source": "site_observed",
                                    },
                                },
                            ]
                        }
                    ]
                }
            ]
        }
    ]
    validation = collect_trigger_mode_decisions(goals)
    assert len(validation["decisions"]) == 2
    assert len(validation["blockers"]) == 1
    assert validation["publish_authorized"] is False
    assert validation["blockers"][0]["trigger_mode_reason"] == "event_name_not_approved"
    assert "Define Goals" in str(validation["blockers"][0].get("message") or "")


def test_collect_trigger_mode_decisions_from_heal_rows_blocks_unapproved_inject():
    """Row recomputation must block publish even when metric metadata is missing."""
    validation = collect_trigger_mode_decisions(
        goals=[],
        heal_rows=[_inject_row()],
    )
    assert validation["publish_authorized"] is False
    assert validation["blockers"]
    assert validation["blockers"][0]["trigger_mode_reason"] == "event_name_not_approved"
    assert validation["blockers"][0]["scenario_id"] == "cta_click_tracking"


def test_build_adobe_deploy_plan_blocks_unapproved_inject_publish():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["cta_click_tracking"],
            "heal_rows": [_inject_row()],
        },
    )
    validation = plan["trigger_mode_validation"]
    assert validation["publish_authorized"] is False
    assert any(
        str(b.get("trigger_mode_reason") or "") == "event_name_not_approved"
        for b in validation.get("blockers") or []
    )


def test_build_adobe_deploy_plan_persists_trigger_mode_and_preflight():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["cta_click_tracking"],
            "heal_rows": [_inject_row()],
        },
    )
    assert "duplicate_risk_preflight" in plan
    assert "trigger_mode_validation" in plan
    assert plan["duplicate_risk_preflight"]["rows"]["row-1"]["passed"] is True
