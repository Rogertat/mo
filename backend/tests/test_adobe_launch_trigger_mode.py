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


def test_choice_a_exit_link_uses_direct_beacon_inject():
    """Choice A: exit_link deploys additive custom lnk_o rule; exit link left alone."""
    decision = decide_trigger_mode(
        _inject_row(gap_code="exit_link", interaction_filter_key="click_phone"),
        _contract(),
        _element(selector='a[href^="tel:"]', selector_source="href"),
    )
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_reason"] == "approved_direct_beacon_injection"


def test_choice_a_missing_datalayer_uses_inject_mode():
    """Card/CTA rows stamped missing_datalayer must still get Choice A inject."""
    decision = decide_trigger_mode(
        _inject_row(
            gap_code="missing_datalayer",
            interaction_filter_key="card_click",
            event_name_approved=True,
            data_layer_namespace="adobeDataLayer",
        ),
        _contract(source="legacy_unverified"),
        _element(selector='div[data-leader-id="1"]', selector_source="data"),
    )
    # approved via row.event_name_approved even when contract_source is legacy
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_reason"] == "approved_missing_datalayer_injection"


def test_stamp_approvals_from_define_goals_unblocks_legacy_card_click():
    """Regression: application_20260720_184011.log — Card Click missing_datalayer.

    Prescription rows arrive with empty provenance (legacy_unverified) and no
    ``event_name_approved`` / ``data_layer_namespace``. Provenance publish can
    still authorize via Define Goals confirmation, but trigger-mode used to
    409 with ``event_name_not_approved``. Stamping approvals from the matched
    Define Goals metric must unlock Choice A inject.
    """
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan
    from core.heal.launch.core.trigger_mode import (
        stamp_trigger_mode_approvals_on_heal_rows,
    )

    row = {
        "scenario_id": "cta_interaction_ca03bd6b6b6f28a7",
        "category": "Interaction Tracking Audit",
        "scenario_title": 'Arun Mehta Managing Director & CEO VIEW PROFILE',
        "gap_code": "missing_datalayer",
        "interaction_filter_key": "card_click",
        "status": "FAIL",
        "prescriptive_mode": True,
        "source_url": "https://xerabank.xerago.com/about.html",
        "discovery_id": "ba01bbbfe6b43d7f594cfcf6e2ba560c",
        "expected_contract": {
            "platform": "adobe_launch",
            "provenance": {},
            "beacon_type": "link",
            "issue_types": ["Button / CTA"],
            "scenario_id": "cta_interaction_ca03bd6b6b6f28a7",
            "discovery_id": "ba01bbbfe6b43d7f594cfcf6e2ba560c",
            "datalayer_root": "clickInteraction",
            "coarse_interaction": "Click",
            "dimension_mappings": [
                {"name": "CTA Text", "data_layer_path": "clickInteraction.label"},
                {"name": "Category", "data_layer_path": "clickInteraction.category"},
            ],
            "event_trigger_type": "click",
            "datalayer_event_name": "clickInteraction",
            "required_field_paths": [
                "clickInteraction.label",
                "clickInteraction.category",
            ],
            "interaction_filter_key": "card_click",
            "expected_datalayer_push": {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Arun Mehta",
                    "category": "Card click",
                    "placement": "Card CTA",
                },
            },
        },
        "element_metadata": {
            "tag": "div",
            "selector": 'div[data-leader-id="1"]',
            "selector_source": "data",
            "selector_unique": True,
            "discovery_id": "ba01bbbfe6b43d7f594cfcf6e2ba560c",
        },
        "element_context": {
            "selector": 'div[data-leader-id="1"]',
            "selector_source": "data",
            "selector_unique": True,
        },
    }
    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "CTA",
                    "kpis": [
                        {
                            "kpi_name": "Card Click",
                            "metrics": [
                                {
                                    "metric_id": 42,
                                    "metric_name": "Card Click",
                                    "metadata": {
                                        "interaction_filter_key": "card_click",
                                    },
                                    "events": [
                                        {
                                            "datalayer_event_name": "clickInteraction",
                                            "datalayer_path": [
                                                "clickInteraction.label",
                                                "clickInteraction.category",
                                            ],
                                            "event_trigger_type": "click",
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    ]

    # Without confirmation, approvals must not stamp (P2-REQ-002).
    from core.heal.launch.core.metrics_matcher import list_metric_specs_from_goals

    specs = list_metric_specs_from_goals(goals)
    unconfirmed = stamp_trigger_mode_approvals_on_heal_rows(
        [row], specs, define_goals_contract_confirmed=False
    )
    assert unconfirmed[0].get("event_name_approved") is not True

    stamped = stamp_trigger_mode_approvals_on_heal_rows(
        [row], specs, define_goals_contract_confirmed=True
    )
    assert stamped[0]["event_name_approved"] is True
    assert stamped[0]["data_layer_namespace"] == "adobeDataLayer"

    from core.contract.goal_generator import contract_from_dict

    contract = contract_from_dict(row["expected_contract"])
    assert contract is not None
    decision = decide_trigger_mode(
        {**stamped[0], "duplicate_risk_preflight": {"passed": True}},
        contract,
        _element(selector='div[data-leader-id="1"]', selector_source="data"),
    )
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_reason"] == "approved_missing_datalayer_injection"

    plan = build_adobe_deploy_plan(
        {"goals": goals},
        {
            "scenario_ids": ["cta_interaction_ca03bd6b6b6f28a7"],
            "issue_types": ["Button / CTA"],
            "heal_rows": [row],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 579,
            "audit_session_id": "audit_339b3149-51b1-4498-97c6-cec82ddb8ea7",
        },
    )
    validation = plan["trigger_mode_validation"]
    assert validation["blockers"] == []
    assert validation["publish_authorized"] is True
    assert any(d["trigger_mode"] == "inject" for d in validation["decisions"])


def test_stamp_approvals_from_confirmed_prescription_without_metric_match():
    """CDP dropdown rows often fail metric match (Hover vs Click) with empty goals."""
    from core.heal.launch.core.trigger_mode import (
        stamp_trigger_mode_approvals_on_heal_rows,
    )

    row = {
        "scenario_id": "cdp_launch_dropdown_1",
        "interaction_filter_key": "dropdown",
        "gap_code": "missing_datalayer",
        "expected_contract": {
            "datalayer_event_name": "clickInteraction",
            "platform": "adobe_launch",
            "provenance": {"contract_source": "legacy_unverified"},
        },
    }
    unconfirmed = stamp_trigger_mode_approvals_on_heal_rows(
        [row], [], define_goals_contract_confirmed=False
    )
    assert unconfirmed[0].get("event_name_approved") is not True

    stamped = stamp_trigger_mode_approvals_on_heal_rows(
        [row], [], define_goals_contract_confirmed=True
    )
    assert stamped[0]["event_name_approved"] is True
    assert stamped[0]["data_layer_namespace"] == "adobeDataLayer"


def test_non_injectable_gap_still_blocked():
    decision = decide_trigger_mode(
        _inject_row(gap_code="wrong_event"),
        _contract(),
        _element(),
    )
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "injection_requires_missing_tracking"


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


def test_landmark_selector_allows_injection():
    """Shared class/href under header/footer/main may heal via landmark-scoped CSS."""
    decision = decide_trigger_mode(
        _inject_row(),
        _contract(),
        _element(
            selector="footer a.logo-link",
            selector_unique=True,
            selector_source="landmark",
        ),
    )
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_inputs"]["selector_approved"] is True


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
    assert "adobeDataLayer" in push_source
    assert ".push(" in push_source or ".push(payload)" in push_source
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


def test_cdp_page_load_define_goals_uses_listen_without_css_selector():
    """Reproduce production blocker: page_load + define_goals must not require Click CSS."""
    contract = contract_from_dict(
        {
            "interaction_filter_key": "page_load",
            "platform": "adobe_launch",
            "datalayer_event_name": "pageLoad",
            "datalayer_root": "page",
            "event_trigger_type": "Page Load",
            "beacon_type": "page",
            "required_field_paths": ["page.pageName"],
            "expected_datalayer_push": {"event": "pageLoad", "page": {"pageName": ""}},
            "provenance": {
                "contract_source": "define_goals",
                "publish_authorized": False,
            },
        }
    )
    assert contract is not None
    row = {
        "scenario_id": "cdp_launch_page_load",
        "gap_code": "missing_tracking",
        "interaction_filter_key": "page_load",
        "event_name_approved": True,
        "data_layer_namespace": "adobeDataLayer",
        "duplicate_risk_preflight": {"passed": True},
        "element_metadata": {"engine": "nodriver_cdp"},
        "contract_provenance": {
            "contract_source": "define_goals",
            "publish_authorized": False,
        },
    }
    decision = decide_trigger_mode(row, contract, {"engine": "nodriver_cdp"})
    assert decision["trigger_mode"] == "listen"
    assert decision["trigger_mode_reason"] == "approved_page_load_listen"
    assert decision["trigger_mode_inputs"]["selector_approved"] is False


def test_page_load_define_goals_still_requires_event_approval():
    contract = contract_from_dict(
        {
            "interaction_filter_key": "page_load",
            "platform": "adobe_launch",
            "datalayer_event_name": "",
            "datalayer_root": "page",
            "event_trigger_type": "Page Load",
            "beacon_type": "page",
            "required_field_paths": ["page.pageName"],
            "expected_datalayer_push": {"event": "pageLoad"},
            "provenance": {"contract_source": "define_goals"},
        }
    )
    assert contract is not None
    decision = decide_trigger_mode(
        {
            "gap_code": "missing_tracking",
            "interaction_filter_key": "page_load",
            "data_layer_namespace": "adobeDataLayer",
        },
        contract,
        {},
    )
    assert decision["trigger_mode"] == "blocked"
    assert decision["trigger_mode_reason"] == "event_name_not_approved"


def test_build_plan_authorizes_cdp_page_load_trigger_mode():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Page Load",
                    "kpis": [
                        {
                            "kpi_name": "Page Load",
                            "dimensions": [
                                {
                                    "dimension_name": "Page Name",
                                    "evars": [
                                        {
                                            "evar_name": "eVar1",
                                            "data_layer_path": ["page.pageName"],
                                        }
                                    ],
                                }
                            ],
                            "metrics": [
                                {
                                    "metric_name": "Page Load",
                                    "events": [
                                        {
                                            "datalayer_event_name": "pageLoad",
                                            "datalayer_path": ["page.pageName"],
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    ]
    plan = build_adobe_deploy_plan(
        {"goals": goals},
        {
            "scenario_ids": ["cdp_launch_page_load"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_launch_page_load",
                    "category": "Tag Presence Audit",
                    "source_url": "https://xerabank.xerago.com/about.html",
                    "interaction_filter_key": "page_load",
                    "gap_code": "missing_tracking",
                    "element_metadata": {"engine": "nodriver_cdp"},
                    "status": "FAIL",
                }
            ],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 728,
            "audit_session_id": "audit_session_page_load",
        },
    )
    assert plan["provenance_validation"]["publish_authorized"] is True
    trigger = plan["trigger_mode_validation"]
    assert trigger["publish_authorized"] is True
    assert not trigger.get("blockers")
    assert any(
        d.get("trigger_mode") == "listen"
        and d.get("trigger_mode_reason") == "approved_page_load_listen"
        for d in trigger.get("decisions") or []
    )


def test_decide_trigger_mode_allows_scroll_inject_without_css_selector():
    """CDP vertical scroll is page-level; body selector must not block inject."""
    contract = contract_from_dict(
        {
            "interaction_filter_key": "scroll",
            "platform": "adobe_launch",
            "datalayer_event_name": "scrollDepth",
            "datalayer_root": "scroll",
            "event_trigger_type": "scroll",
            "beacon_type": "link",
            "required_field_paths": ["scroll.percent"],
            "expected_datalayer_push": {
                "event": "scrollDepth",
                "scroll": {"percent": "<Scroll Percent>"},
            },
            "provenance": {"contract_source": "legacy_unverified"},
        }
    )
    assert contract is not None
    row = {
        "scenario_id": "cdp_launch_scroll",
        "interaction_filter_key": "scroll",
        "gap_code": "missing_datalayer",
        "event_name_approved": True,
        "data_layer_namespace": "adobeDataLayer",
        "duplicate_risk_preflight": {"passed": True},
        "element_context": {"tag": "body", "selector": "body"},
    }
    decision = decide_trigger_mode(row, contract, row["element_context"])
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_reason"] == "approved_missing_datalayer_injection"


def test_stamp_scroll_inject_push_source_without_element_selector():
    from core.heal.launch.core.launch_rule_scope import (
        HEAL_CORRELATION_FIELD,
        stamp_heal_rule_scope_on_metric,
    )

    contract = contract_from_dict(
        {
            "interaction_filter_key": "scroll",
            "platform": "adobe_launch",
            "datalayer_event_name": "scrollDepth",
            "datalayer_root": "scroll",
            "event_trigger_type": "scroll",
            "beacon_type": "link",
            "required_field_paths": ["scroll.percent"],
            "expected_datalayer_push": {
                "event": "scrollDepth",
                "scroll": {"percent": "<Scroll Percent>"},
            },
            "provenance": {
                "contract_source": "define_goals",
                "data_layer_namespace": "adobeDataLayer",
            },
        }
    )
    assert contract is not None
    row = {
        "scenario_id": "cdp_launch_scroll",
        "interaction_filter_key": "scroll",
        "gap_code": "missing_datalayer",
        "event_name_approved": True,
        "data_layer_namespace": "adobeDataLayer",
        "duplicate_risk_preflight": {"passed": True},
        "element_context": {"tag": "body", "selector": "body"},
    }
    metric = stamp_heal_rule_scope_on_metric(
        {"metadata": {}},
        contract,
        row["element_context"],
        row,
    )
    meta = metric["metadata"]
    assert meta["trigger_mode"] == "inject"
    assert "element_selector" not in meta
    push = meta["heal_datalayer_push_source"]
    assert "scrollDepth" in push
    assert "scrollPercent" in push or "percent" in push
    assert HEAL_CORRELATION_FIELD in push


def test_ensure_heal_row_infers_scroll_gap_code():
    from core.heal.launch.core.contract_bridge import ensure_heal_row_inject_prerequisites

    row = ensure_heal_row_inject_prerequisites(
        {
            "scenario_id": "cdp_launch_scroll",
            "interaction_filter_key": "scroll",
            "expected_contract": {
                "interaction_filter_key": "scroll",
                "platform": "adobe_launch",
                "datalayer_event_name": "scrollDepth",
                "datalayer_root": "scroll",
                "event_trigger_type": "scroll",
                "required_field_paths": ["scroll.percent"],
                "expected_datalayer_push": {"event": "scrollDepth"},
            },
        }
    )
    assert row["gap_code"] == "missing_datalayer"
