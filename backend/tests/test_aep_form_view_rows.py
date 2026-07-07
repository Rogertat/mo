"""Form VIEW per-form rows + enters-viewport scoped settings (checklist item 5).

enters-viewport schema live-verified 2026-07-05: elementSelector REQUIRED, frequency enum
firstEntry|everyEntry. The per-element override must PRESERVE frequency=firstEntry (a bare
selector-only override would re-fire on every scroll pass = duplicate impressions).
"""

from services.aep_heal_plan import build_aep_heal_plan, resolve_aep_recipe
from services.aep_websdk_audit_engine import AepWebSdkAuditEngine
from services.websdk_rules import event_settings_for
from tests.test_aep_form_start_rows import _detection, _form_results


def _engine():
    return AepWebSdkAuditEngine(None)


# --------------------------------------------------------------------------- #
# Settings override semantics
# --------------------------------------------------------------------------- #

def test_formview_scoped_settings_keep_first_entry():
    assert event_settings_for("formview", "#contactForm") == {
        "elementSelector": "#contactForm",
        "frequency": "firstEntry",
    }


def test_click_scoped_settings_stay_selector_only():
    # The selector-only shape is LIVE-PROVEN for click/submit/focus — must not change.
    assert event_settings_for("click", "#openAccount") == {"elementSelector": "#openAccount"}
    assert event_settings_for("submit", "#contactForm") == {"elementSelector": "#contactForm"}


def test_empty_selector_falls_back_to_trigger_defaults():
    assert event_settings_for("formview", "") == {"elementSelector": "form", "frequency": "firstEntry"}
    assert "bubbleFireIfParent" in event_settings_for("click", "")


# --------------------------------------------------------------------------- #
# Row emission + resolution
# --------------------------------------------------------------------------- #

def test_per_form_view_rows_emitted_fail_with_selectors():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        row = rows[f"aep_form_view_{i}"]
        assert row["status"] == "FAIL"
        assert row["interaction_filter_key"] == "form"
        assert row["element_metadata"]["selector"]


def test_per_form_view_rows_pass_when_view_events_seen():
    detection = _detection()
    detection["ee_classification_counts"] = {"form_view": 1}
    scenarios = _engine()._generate_aep_scenario_results(
        detection, None, _form_results(), None
    )
    rows = [s for s in scenarios if s["scenario_id"].startswith("aep_form_view_")]
    assert len(rows) == 3
    assert all(s["status"] == "PASS" for s in rows)


def test_form_view_id_resolves_to_form_load_recipe():
    assert resolve_aep_recipe("aep_form_view_2") == "aep_form_load_tracking"


# --------------------------------------------------------------------------- #
# Plan fan-out: rule watches the FORM element itself (not its fields)
# --------------------------------------------------------------------------- #

def test_plan_fans_out_form_view_rules_scoped_to_form_element():
    ctx = {
        "scenario_ids": ["aep_form_view_1", "aep_form_view_2"],
        "heal_rows": [
            {"scenario_id": "aep_form_view_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_view_2",
             "element_metadata": {"selector": "#newsletterForm", "control_label": "newsletterForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    fixes = plan["fixes"]
    assert len(fixes) == 2
    assert all(f["recipe_id"] == "aep_form_load_tracking" for f in fixes)
    assert all(f["trigger"] == "formview" for f in fixes)
    # The enters-viewport rule watches the form ELEMENT — selector NOT expanded to fields.
    assert fixes[0]["element_selector"] == "#contactForm"
    assert fixes[0]["rule_name"].startswith("AEP Heal - Form View: contactForm [")
