"""Form ABANDON via custom-code EVENT + per-form rows (checklist item 6).

The old recipe approximated abandon with a scoped CLICK on form fields — it over-fired on
every field exit and overlapped form-start. Replaced with the REAL design: a custom-code
EVENT (core::events::custom-code, live-verified: required {source}, wrapped into a function
by Launch) whose source tracks started(input)/submitted(submit) per form and calls trigger()
on pagehide/beforeunload only when started && !submitted.
"""

from services.aep_heal_plan import AEP_HEAL_RECIPES, build_aep_heal_plan, resolve_aep_recipe
from services.aep_websdk_audit_engine import AepWebSdkAuditEngine
from services.websdk_rules import (
    event_delegate_for_trigger,
    event_settings_for,
    form_abandon_event_source,
)
from tests.test_aep_form_start_rows import _detection, _form_results


def _engine():
    return AepWebSdkAuditEngine(None)


# --------------------------------------------------------------------------- #
# Delegate + settings + source
# --------------------------------------------------------------------------- #

def test_formabandon_uses_custom_code_event_delegate():
    assert event_delegate_for_trigger("formabandon") == "core::events::custom-code"
    recipe = AEP_HEAL_RECIPES["aep_form_abandon_tracking"]
    assert recipe["trigger"] == "formabandon"


def test_formabandon_settings_are_source_only_with_embedded_selector():
    settings = event_settings_for("formabandon", "#contactForm")
    # custom-code schema allows ONLY {source} (additionalProperties: false).
    assert set(settings) == {"source"}
    src = settings["source"]
    assert '"#contactForm"' in src
    assert "started" in src and "submitted" in src
    assert "pagehide" in src and "beforeunload" in src
    assert "trigger()" in src


def test_formabandon_grouped_settings_cover_all_forms():
    settings = event_settings_for("formabandon", "")
    assert set(settings) == {"source"}
    assert '"form"' in settings["source"]


def test_abandon_source_escapes_selector_safely():
    src = form_abandon_event_source('form[name="weird\\"sel"]')
    assert "querySelectorAll(" in src  # embedded via json.dumps — no raw quote breakage
    assert "trigger()" in src


# --------------------------------------------------------------------------- #
# Rows + resolution + plan
# --------------------------------------------------------------------------- #

def test_per_form_abandon_rows_emitted_fail_with_selectors():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        row = rows[f"aep_form_abandon_{i}"]
        assert row["status"] == "FAIL"
        assert row["interaction_filter_key"] == "form"
        assert row["element_metadata"]["selector"]


def test_abandon_rows_pass_when_abandon_events_seen():
    detection = _detection()
    detection["ee_classification_counts"] = {"form_abandon": 1}
    scenarios = _engine()._generate_aep_scenario_results(
        detection, None, _form_results(), None
    )
    rows = [s for s in scenarios if s["scenario_id"].startswith("aep_form_abandon_")]
    assert len(rows) == 3 and all(s["status"] == "PASS" for s in rows)


def test_abandon_id_resolves_to_abandon_recipe():
    assert resolve_aep_recipe("aep_form_abandon_2") == "aep_form_abandon_tracking"


def test_plan_fans_out_abandon_rules_per_form():
    ctx = {
        "scenario_ids": ["aep_form_abandon_1", "aep_form_abandon_2"],
        "heal_rows": [
            {"scenario_id": "aep_form_abandon_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_abandon_2",
             "element_metadata": {"selector": "#newsletterForm", "control_label": "newsletterForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    fixes = plan["fixes"]
    assert len(fixes) == 2
    assert all(f["trigger"] == "formabandon" for f in fixes)
    # element_selector keeps the FORM identity; event_settings_for embeds it in the source.
    assert fixes[0]["element_selector"] == "#contactForm"
    assert fixes[0]["rule_name"].startswith("AEP Heal - Form Abandon: contactForm [")
