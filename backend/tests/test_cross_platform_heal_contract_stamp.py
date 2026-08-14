"""Cross-platform Auto Heal: incomplete contracts must be stamped for Launch/GTM/AEP."""

from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform
from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan
from core.heal.gtm.preview import build_gtm_heal_plan


def _incomplete_signup_row():
    return {
        "scenario_id": "scenario_1",
        "scenario_title": "Signup",
        "category": "Tag Presence Audit",
        "gap_code": "missing_datalayer",
        "event_name_approved": True,
        "data_layer_namespace": "adobeDataLayer",
        "expected_contract": {
            "platform": "adobe_launch",
            "datalayer_event_name": "clickInteraction",
            "event_trigger_type": "click",
            "required_field_paths": ["clickInteraction"],
            "expected_datalayer_push": {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Signup",
                    "category": "Authentication",
                    "subtype": "Authentication",
                },
            },
            "provenance": {"contract_source": "legacy_unverified"},
        },
        "element_metadata": {
            "tag": "a",
            "selector": "a.signup",
            "selector_source": "css",
            "selector_unique": True,
            "text": "Signup",
        },
    }


def test_stamp_heal_rows_for_launch_repairs_incomplete_signup():
    rows = stamp_heal_rows_for_platform([_incomplete_signup_row()], platform="adobe_launch")
    assert len(rows) == 1
    contract = rows[0].get("expected_contract") or {}
    assert str(rows[0].get("interaction_filter_key") or "") == "signup"
    assert str(contract.get("datalayer_root") or "").strip()
    assert any("." in str(p) for p in (contract.get("required_field_paths") or []))


def test_stamp_heal_rows_for_gtm_sets_gtm_platform_contract():
    row = _incomplete_signup_row()
    row["expected_contract"] = None
    rows = stamp_heal_rows_for_platform([row], platform="gtm")
    assert len(rows) == 1
    contract = rows[0].get("expected_contract") or {}
    assert str(rows[0].get("interaction_filter_key") or "") == "signup"
    assert str(contract.get("platform") or "").lower() == "gtm"
    assert str(contract.get("datalayer_event_name") or "").strip()


def test_stamp_heal_rows_for_aep_sets_filter_key_for_recipe_resolution():
    row = _incomplete_signup_row()
    row["expected_contract"] = None
    rows = stamp_heal_rows_for_platform([row], platform="aep_websdk")
    assert len(rows) == 1
    assert str(rows[0].get("interaction_filter_key") or "") == "signup"


def test_launch_and_gtm_plans_authorize_incomplete_signup():
    launch_plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "platform": "adobe_launch",
            "scenario_ids": ["scenario_1"],
            "heal_rows": [_incomplete_signup_row()],
            "define_goals_contract_confirmed": True,
        },
    )
    assert (launch_plan.get("provenance_validation") or {}).get("publish_authorized") is True
    assert (launch_plan.get("trigger_mode_validation") or {}).get("publish_authorized") is True

    gtm_row = _incomplete_signup_row()
    gtm_row["expected_contract"] = None
    gtm_plan = build_gtm_heal_plan(
        {"platform": "gtm", "scenario_ids": ["scenario_1"], "heal_rows": [gtm_row]},
        project_data={"goals": []},
    )
    assert int(gtm_plan.get("events_planned") or 0) >= 1
    assert gtm_plan.get("event_names")
