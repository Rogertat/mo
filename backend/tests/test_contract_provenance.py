"""Phase 1 contract provenance unit tests."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from core.contract.goal_generator_from_observed import (
    apply_site_observed_to_heal_row,
    classify_site_interaction_candidates,
)
from core.contract.provenance import (
    assess_contract_provenance,
    build_site_observed_provenance,
    canonical_payload_json,
    evaluate_staleness,
    normalize_provenance,
    payload_hash,
    verify_payload_hash,
    validate_heal_rows_for_publish,
)
from core.heal.launch.deploy.deploy_orchestrator import (
    prepare_heal_deploy_context,
    run_heal_library_publish,
)


def _complete_provenance(payload):
    return build_site_observed_provenance(
        payload=payload,
        audit_session_id="audit_session_1",
        audit_id=123,
        scenario_id="button_click_1",
        row_key="row-1",
        discovery_id="discovery-1",
        source_url="https://example.com/products/",
        interaction_filter_key="button_click",
        data_layer_namespace="adobeDataLayer",
        captured_at="2026-07-19T12:00:00Z",
        capture_window={
            "before_count": 4,
            "after_count": 6,
            "start_monotonic_ms": 1000,
            "end_monotonic_ms": 1800,
        },
        candidate_evidence=[
            {
                "index": 5,
                "namespace": "adobeDataLayer",
                "payload": payload,
                "selected": True,
            }
        ],
    )


def test_canonical_hash_is_stable_across_key_order():
    first = {"event": "ctaClick", "click": {"label": "Buy", "count": 1}}
    second = {"click": {"count": 1, "label": "Buy"}, "event": "ctaClick"}
    assert canonical_payload_json(first) == canonical_payload_json(second)
    assert payload_hash(first) == payload_hash(second)
    assert verify_payload_hash(second, payload_hash(first)) is True


def test_missing_provenance_is_legacy_unverified():
    provenance = normalize_provenance(None)
    assert provenance["contract_source"] == "legacy_unverified"
    assert provenance["publish_authorized"] is False


def test_staleness_reports_all_changed_identity_fields():
    provenance = _complete_provenance({"event": "ctaClick"})
    result = evaluate_staleness(
        provenance,
        audit_id=124,
        source_url="https://example.com/checkout",
        discovery_id="different",
        data_layer_namespace="dataLayer",
    )
    assert result["stale"] is True
    assert set(result["reasons"]) >= {
        "audit_revision_changed",
        "source_route_changed",
        "discovery_identity_changed",
        "data_layer_namespace_changed",
    }


def test_candidate_classification_retains_selected_and_rejected_pushes():
    result = classify_site_interaction_candidates(
        [
            {
                "index": 4,
                "namespace": "dataLayer",
                "payload": {"event": "pageLoad", "page": {"name": "Home"}},
            },
            {
                "index": 5,
                "namespace": "adobeDataLayer",
                "payload": {
                    "event": "ctaClick",
                    "clickInteraction": {"label": "Buy"},
                },
            },
        ],
        interaction_filter_key="button_click",
    )
    assert result["selected_payload"]["event"] == "ctaClick"
    assert len(result["candidates"]) == 2
    assert result["candidates"][0]["rejection_reason"] == "cross_family_or_noise"
    assert result["candidates"][1]["selected"] is True


def test_missing_candidate_namespace_defaults_by_platform():
    """Legacy raw pushes without envelopes use the platform default global."""
    from core.contract.goal_generator_from_observed import apply_site_observed_to_heal_row

    payload = {
        "event": "clickInteraction",
        "click": {"subtype": "Click to phone", "label": "+91 1800 123 4567"},
    }
    adobe_row = {
        "platform": "adobe_launch",
        "scenario_id": "click_to_phone_tracking",
        "source_url": "https://xerabank.xerago.com/about.html",
        "interaction_filter_key": "click_phone",
        "discovery_id": "discovery-phone",
        "observed_contract": {
            "datalayer_pushes": [payload],
            "capture_window": {
                "before_count": 0,
                "after_count": 1,
                "start_monotonic_ms": 0,
                "end_monotonic_ms": 10,
            },
        },
    }
    adobe_enriched = apply_site_observed_to_heal_row(adobe_row)
    assert (
        adobe_enriched["expected_contract"]["provenance"]["data_layer_namespace"]
        == "adobeDataLayer"
    )

    gtm_payload = {
        "event": "select_content",
        "click": {"subtype": "Click to phone", "label": "+91 1800 123 4567"},
    }
    gtm_row = {
        **adobe_row,
        "platform": "gtm",
        "observed_contract": {
            "datalayer_pushes": [gtm_payload],
            "capture_window": {
                "before_count": 0,
                "after_count": 1,
                "start_monotonic_ms": 0,
                "end_monotonic_ms": 10,
            },
        },
    }
    gtm_enriched = apply_site_observed_to_heal_row(gtm_row)
    assert (
        gtm_enriched["expected_contract"]["provenance"]["data_layer_namespace"]
        == "dataLayer"
    )


def test_observed_custom_namespace_wins_over_platform_default():
    """Site-specific globals (digitalData) must not be overwritten by platform defaults."""
    from core.contract.goal_generator_from_observed import apply_site_observed_to_heal_row

    payload = {
        "event": "clickInteraction",
        "click": {"subtype": "Card click", "label": "Arun Mehta"},
    }
    row = {
        "platform": "adobe_launch",
        "scenario_id": "cta_interaction_card",
        "interaction_filter_key": "card_click",
        "discovery_id": "discovery-card",
        "source_url": "https://example.com/about.html",
        "observed_contract": {
            "datalayer_pushes": [payload],
            "datalayer_candidates": [
                {
                    "index": 1,
                    "namespace": "digitalData",
                    "payload": payload,
                }
            ],
            "capture_window": {
                "before_count": 0,
                "after_count": 1,
                "start_monotonic_ms": 0,
                "end_monotonic_ms": 10,
            },
        },
    }
    enriched = apply_site_observed_to_heal_row(row)
    assert (
        enriched["expected_contract"]["provenance"]["data_layer_namespace"]
        == "digitalData"
    )


def test_complete_capture_builds_site_observed_contract_provenance():
    payload = {
        "event": "ctaClick",
        "clickInteraction": {"label": "Buy", "category": "button_click"},
    }
    row = {
        "audit_session_id": "audit_session_1",
        "audit_id": 123,
        "scenario_id": "button_click_1",
        "row_key": "row-1",
        "discovery_id": "discovery-1",
        "source_url": "https://example.com/products",
        "interaction_filter_key": "button_click",
        "observed_contract": {
            "datalayer_pushes": [payload],
            "datalayer_candidates": [
                {
                    "index": 4,
                    "namespace": "adobeDataLayer",
                    "captured_at": "2026-07-19T12:00:00Z",
                    "monotonic_ms": 1400,
                    "payload": payload,
                }
            ],
            "capture_window": {
                "before_count": 4,
                "after_count": 5,
                "start_monotonic_ms": 1000,
                "end_monotonic_ms": 1800,
            },
        },
    }
    enriched = apply_site_observed_to_heal_row(row)
    provenance = enriched["expected_contract"]["provenance"]
    assert provenance["contract_source"] == "site_observed"
    assert provenance["publish_authorized"] is True
    assert verify_payload_hash(payload, provenance["payload_hash"])
    assert provenance["candidate_evidence"][0]["namespace"] == "adobeDataLayer"


def test_adobe_page_view_raw_pushes_authorize_publish_without_define_goals():
    """Page-load crawl evidence (no interaction capture window) must authorize heal."""
    payload = {
        "event": "pageView",
        "pageInfo": {
            "name": "About Us",
            "url": "https://xerabank.xerago.com/about.html",
            "path": "/about.html",
        },
    }
    row = {
        "scenario_id": "adobe_page_view",
        "source_url": "https://xerabank.xerago.com/about.html",
        "interaction_filter_key": "page_load",
        "observed_contract": {
            "datalayer_pushes": [
                {"event": "gtm.js"},
                payload,
            ],
        },
    }
    rows, validation = validate_heal_rows_for_publish(
        [row],
        audit_id=600,
        audit_session_id="audit_session_page_view",
    )
    assert validation["publish_authorized"] is True
    contract = rows[0]["expected_contract"]
    provenance = contract["provenance"]
    assert provenance["contract_source"] == "site_observed"
    assert provenance["publish_authorized"] is True
    assert str(contract.get("datalayer_event_name") or "").lower() == "pageview"
    assert provenance.get("discovery_id", "").startswith("page_load:")


@pytest.mark.parametrize(
    "scenario_id,payload",
    [
        (
            "aep_page_view",
            {
                "event": "page_view",
                "eventType": "web.webpagedetails.pageViews",
            },
        ),
        (
            "ga4_page_view_coverage",
            {
                "event": "page_view",
                "page_location": "https://example.com/about",
            },
        ),
    ],
)
def test_aep_and_ga4_page_view_raw_pushes_authorize_publish(scenario_id, payload):
    row = {
        "scenario_id": scenario_id,
        "source_url": "https://example.com/about",
        "interaction_filter_key": "page_load",
        "observed_contract": {"datalayer_pushes": [payload]},
    }
    _rows, validation = validate_heal_rows_for_publish(
        [row],
        audit_id=601,
        audit_session_id="audit_session_cross_platform",
    )
    assert validation["publish_authorized"] is True
    assert validation["decisions"][0]["provenance"]["contract_source"] == "site_observed"


def test_publish_assessment_recomputes_hash_and_ignores_stored_authorization():
    payload = {"event": "ctaClick", "clickInteraction": {"label": "Buy"}}
    provenance = _complete_provenance(payload)
    provenance["publish_authorized"] = True
    contract = {"provenance": provenance}

    accepted = assess_contract_provenance(
        contract,
        audit_id=123,
        source_url="https://example.com/products?campaign=summer",
        discovery_id="discovery-1",
        data_layer_namespace="adobeDataLayer",
    )
    assert accepted["publish_authorized"] is True

    contract["provenance"]["candidate_evidence"][0]["payload"]["event"] = "tampered"
    rejected = assess_contract_provenance(
        contract,
        audit_id=123,
        source_url="https://example.com/products",
        discovery_id="discovery-1",
        data_layer_namespace="adobeDataLayer",
    )
    assert rejected["publish_authorized"] is False
    assert "payload_hash_mismatch" in rejected["reasons"]


def test_legacy_publish_requires_confirmation_or_feature_flag_exception():
    contract = {"provenance": None}
    assert not assess_contract_provenance(contract)["publish_authorized"]
    exception = assess_contract_provenance(
        contract,
        allow_legacy_exception=True,
    )
    assert exception["publish_authorized"] is True
    assert exception["authorization_basis"] == "legacy_feature_flag_exception"
    accepted = assess_contract_provenance(
        contract,
        allow_legacy_exception=True,
        define_goals_confirmed=True,
    )
    assert accepted["publish_authorized"] is True


def test_blueprint_structural_publish_requires_confirmation():
    from core.contract.provenance import build_blueprint_structural_provenance

    contract = {
        "datalayer_event_name": "breadcrumbClick",
        "provenance": build_blueprint_structural_provenance(
            scenario_id="scenario_23",
            interaction_filter_key="breadcrumb_navigation",
        ),
    }
    assert not assess_contract_provenance(contract)["publish_authorized"]
    accepted = assess_contract_provenance(contract, define_goals_confirmed=True)
    assert accepted["publish_authorized"] is True
    assert accepted["contract_source"] == "blueprint_structural"
    assert accepted["authorization_basis"] == "define_goals_confirmed"


def test_heal_row_validation_enriches_retained_capture_before_publish():
    payload = {"event": "ctaClick", "clickInteraction": {"label": "Buy"}}
    row = {
        "scenario_id": "button_click_1",
        "row_key": "row-1",
        "discovery_id": "discovery-1",
        "source_url": "https://example.com/products",
        "interaction_filter_key": "button_click",
        "observed_contract": {
            "datalayer_candidates": [
                {
                    "index": 1,
                    "namespace": "adobeDataLayer",
                    "captured_at": "2026-07-19T12:00:00Z",
                    "monotonic_ms": 1200,
                    "payload": payload,
                }
            ],
            "capture_window": {
                "before_count": 1,
                "after_count": 2,
                "start_monotonic_ms": 1000,
                "end_monotonic_ms": 1500,
            },
        },
    }
    rows, validation = validate_heal_rows_for_publish(
        [row],
        audit_id=123,
        audit_session_id="audit_session_1",
    )
    assert validation["publish_authorized"] is True
    assert rows[0]["expected_contract"]["provenance"]["audit_id"] == 123


def test_deploy_mutation_is_blocked_for_unverified_contract():
    request = SimpleNamespace(
        heal_context={
            "scenario_ids": ["button_click_1"],
            "heal_rows": [
                {
                    "scenario_id": "button_click_1",
                    "expected_contract": {
                        "interaction_filter_key": "button_click",
                        "datalayer_event_name": "ctaClick",
                    },
                }
            ],
        },
        xdr_config={},
        existing_property_id="PR123",
    )
    service = SimpleNamespace(_get_config_data=lambda _: {"goals": []})
    with pytest.raises(HTTPException) as exc_info:
        prepare_heal_deploy_context(request, service)
    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["code"] == "contract_provenance_not_authorized"


@pytest.mark.asyncio
async def test_library_publish_rechecks_manifest_provenance_gate():
    class _Service:
        async def publish_launch_library(self, *args, **kwargs):
            raise AssertionError("publish API must not be called")

    with pytest.raises(HTTPException) as exc_info:
        await run_heal_library_publish(
            _Service(),
            access_token="token",
            credentials=object(),
            property_id="PR123",
            environments_result=[],
            heal_context={},
            deploy_manifest={
                "contract_provenance": {
                    "validation": {
                        "publish_authorized": False,
                        "blockers": [{"reasons": ["payload_hash_mismatch"]}],
                    }
                }
            },
            rules_to_create=[],
            rules_results=[],
            data_element_results=[],
        )
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_run_heal_library_publish_includes_reused_data_elements():
    """Unchanged/reused DEs from this deploy run must enter library publish scope."""
    captured: dict = {}

    class _Service:
        async def publish_launch_library(self, *args, **kwargs):
            captured["deploy_resource_ids"] = kwargs.get("deploy_resource_ids")
            return {"skipped": False, "library_id": "LB1"}

    await run_heal_library_publish(
        _Service(),
        access_token="token",
        credentials=object(),
        property_id="PR123",
        environments_result=[],
        heal_context={"publish_environment": "development"},
        deploy_manifest={
            "created": {
                "rules": [{"id": "RL_NEW", "name": "Page Load"}],
                "data_elements": [],
            },
            "updated": {"rules": [], "data_elements": []},
            "contract_provenance": {"validation": {"publish_authorized": True}},
        },
        rules_to_create=[{"name": "Page Load"}],
        rules_results=[{"id": "RL_NEW"}],
        data_element_results=[
            {"data": {"id": "DE_REUSED_1"}},
            {"data": {"id": "DE_REUSED_2"}},
        ],
    )

    assert captured["deploy_resource_ids"]["rules"] == ["RL_NEW"]
    assert captured["deploy_resource_ids"]["data_elements"] == [
        "DE_REUSED_1",
        "DE_REUSED_2",
    ]


def _page_load_goal_specs():
    from core.heal.launch.core.metrics_matcher import list_metric_specs_from_goals

    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Page Load",
                    "kpis": [
                        {
                            "kpi_name": "Page Views",
                            "dimensions": [
                                {
                                    "dimension_name": "Page Name",
                                    "evars": [
                                        {
                                            "evar_name": "eVar1",
                                            "data_layer_path": ["pageInfo.name"],
                                        }
                                    ],
                                }
                            ],
                            "metrics": [
                                {
                                    "metric_id": 42,
                                    "metric_name": "Page View",
                                    "events": [
                                        {
                                            "datalayer_event_name": "pageLoad",
                                            "datalayer_path": ["pageInfo.name"],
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
    return list_metric_specs_from_goals(goals), goals


def test_missing_contract_stamped_from_define_goals_when_confirmed():
    specs, _goals = _page_load_goal_specs()
    row = {
        "scenario_id": "cdp_launch_page_load",
        "source_url": "https://xerabank.xerago.com/blog.html",
        "interaction_filter_key": "page_load",
    }
    rows, validation = validate_heal_rows_for_publish(
        [row],
        audit_id=727,
        audit_session_id="audit_session_page_load",
        define_goals_confirmed=True,
        define_goal_specs=specs,
    )
    assert validation["publish_authorized"] is True
    contract = rows[0]["expected_contract"]
    assert contract["datalayer_event_name"] == "pageLoad"
    assert contract["beacon_type"] == "page"
    assert contract["provenance"]["contract_source"] == "define_goals"
    assert validation["decisions"][0]["authorization_basis"] == "define_goals_confirmed"
    assert any(
        m.get("data_layer_path") == "pageInfo.name"
        for m in contract.get("dimension_mappings") or []
    )


def test_define_goals_stamp_requires_confirmation():
    specs, _goals = _page_load_goal_specs()
    row = {"scenario_id": "cdp_launch_page_load", "interaction_filter_key": "page_load"}
    _rows, validation = validate_heal_rows_for_publish(
        [row],
        define_goals_confirmed=False,
        define_goal_specs=specs,
    )
    assert validation["publish_authorized"] is False
    assert "define_goals_confirmation_required" in validation["blockers"][0]["reasons"]


def test_site_observed_still_wins_over_define_goals_stamp():
    specs, _goals = _page_load_goal_specs()
    payload = {
        "event": "pageView",
        "pageInfo": {"name": "About Us", "path": "/about.html"},
    }
    row = {
        "scenario_id": "cdp_launch_page_load",
        "source_url": "https://xerabank.xerago.com/about.html",
        "interaction_filter_key": "page_load",
        "observed_contract": {"datalayer_pushes": [payload]},
    }
    rows, validation = validate_heal_rows_for_publish(
        [row],
        audit_id=728,
        audit_session_id="audit_session_observed",
        define_goals_confirmed=True,
        define_goal_specs=specs,
    )
    assert validation["publish_authorized"] is True
    assert rows[0]["expected_contract"]["provenance"]["contract_source"] == "site_observed"


def test_build_adobe_deploy_plan_authorizes_cdp_page_load_from_goals():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    _specs, goals = _page_load_goal_specs()
    plan = build_adobe_deploy_plan(
        {"goals": goals},
        {
            "scenario_ids": ["cdp_launch_page_load"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_launch_page_load",
                    "source_url": "https://xerabank.xerago.com/blog.html",
                    "interaction_filter_key": "page_load",
                }
            ],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 727,
            "audit_session_id": "audit_session_plan",
        },
    )
    provenance = plan.get("provenance_validation") or {}
    assert provenance.get("publish_authorized") is True
    decisions = provenance.get("decisions") or []
    assert decisions
    assert decisions[0].get("publish_authorized") is True
    assert decisions[0].get("contract_source") == "define_goals"
    assert decisions[0].get("authorization_basis") == "define_goals_confirmed"


def _cdp_dropdown_prescription_row() -> dict:
    """CDP selection/dropdown heal row shaped like xerabank Auto Heal failures."""
    return {
        "scenario_id": "cdp_launch_dropdown_1",
        "category": "Interaction Tracking Audit",
        "gap_code": "missing_datalayer",
        "interaction_filter_key": "dropdown",
        "status": "FAIL",
        "source_url": "https://xerabank.xerago.com/index.html",
        "expected_contract": {
            "platform": "adobe_launch",
            "provenance": {"contract_source": "legacy_unverified"},
            "beacon_type": "link",
            "datalayer_root": "clickInteraction",
            "datalayer_event_name": "clickInteraction",
            "event_trigger_type": "click",
            "interaction_filter_key": "dropdown",
            "required_field_paths": [
                "clickInteraction.label",
                "clickInteraction.category",
            ],
            "expected_datalayer_push": {
                "event": "clickInteraction",
                "clickInteraction": {"label": "Menu", "category": "Dropdown"},
            },
            "dimension_mappings": [
                {"name": "Label", "data_layer_path": "clickInteraction.label"},
                {"name": "Category", "data_layer_path": "clickInteraction.category"},
            ],
        },
        "element_metadata": {
            "tag": "a",
            "selector": "nav .dropdown > a",
            "selector_source": "css",
            "selector_unique": True,
        },
        "element_context": {
            "selector": "nav .dropdown > a",
            "selector_source": "css",
            "selector_unique": True,
        },
    }


def test_build_adobe_deploy_plan_authorizes_cdp_dropdown_without_saved_goals():
    """Regression: Auto Heal for selection/dropdown stuck at 0% (2026-08-10).

    FE confirms Auto Heal without saved Define Goals. Backend previously required
    matching project goals, so ``legacy_unverified`` CDP dropdown contracts raised
    ``contract_provenance_not_authorized`` before any progress step was written.
    """
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["cdp_launch_dropdown_1"],
            "heal_rows": [_cdp_dropdown_prescription_row()],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 1600,
            "audit_session_id": "audit_session_dropdown",
        },
    )
    provenance = plan.get("provenance_validation") or {}
    assert provenance.get("publish_authorized") is True
    assert not provenance.get("blockers")
    trigger = plan.get("trigger_mode_validation") or {}
    assert trigger.get("publish_authorized") is True
    assert not trigger.get("blockers")
    assert any(
        d.get("trigger_mode") == "inject"
        for d in trigger.get("decisions") or []
    )


def test_cdp_dropdown_without_confirmation_still_blocked():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["cdp_launch_dropdown_1"],
            "heal_rows": [_cdp_dropdown_prescription_row()],
            "define_goals_contract_confirmed": False,
        },
    )
    provenance = plan.get("provenance_validation") or {}
    assert provenance.get("publish_authorized") is False
    assert any(
        "legacy_contract_publish_blocked" in (b.get("reasons") or [])
        for b in provenance.get("blockers") or []
    )