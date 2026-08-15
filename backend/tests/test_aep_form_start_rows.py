"""Form START per-form rows + real Core focus delegate + focus fan-out (checklist item 3).

Live discovery 2026-07-05: the Core package DOES expose core::events::focus (and ::blur) with
the same settings schema as click — the old "Core has no focus event" click approximation is
retired. Form-start evidence is genuinely per-form (the form engine simulates formStart per
form), so per-form rows carry real verdicts and the aggregate row demotes to an INFO summary
when addresses exist (otherwise the UI could heal BOTH the grouped aggregate and the scoped
per-form rules — double-fire).
"""

from core.heal.aep.plan import build_aep_heal_plan, resolve_aep_recipe
from core.audit.engines.aep import AepWebSdkAuditEngine, _classify_ee_event
from core.platform.aep_websdk.rules import default_event_settings, event_delegate_for_trigger


def _engine():
    return AepWebSdkAuditEngine(None)


def _detection(has_alloy=True):
    return {
        "websdk_detected_via_ee": True,
        "ee_interact_calls": 1,
        "ee_event_records": [],
        "ee_event_issues": [],
        "ee_classification_counts": {},
        "alloy_object_present": True,
        "has_alloy_library": has_alloy,
        "launch_scripts": [],
        "js_check": {},
        "has_interact_ee": True,
        "interact_ee_requests": [],
        "config_id": "cfg",
        "has_valid_page_view": True,
        "page_view_evidence": [],
        "xdm_payloads": [],
    }


def _form_results(formstart_platforms=None, with_addresses=True):
    """formstart_platforms: {form_index: [platform, ...]} for simulated formStart results."""
    formstart_platforms = formstart_platforms or {1: [], 2: [], 3: []}
    scenario_results = []
    for idx, platforms in formstart_platforms.items():
        if not platforms:
            scenario_results.append({"form": idx, "phase": "formStart", "status": "FAIL", "platform": "-"})
        for platform in platforms:
            scenario_results.append({"form": idx, "phase": "formStart", "status": "PASS", "platform": platform})
    results = {"forms_found": len(formstart_platforms), "scenario_results": scenario_results}
    if with_addresses:
        results["form_addresses"] = [
            {"form_index": i, "selector": sel, "selector_source": "id", "selector_unique": True, "label": lbl}
            for i, (sel, lbl) in enumerate(
                [("#contactForm", "contactForm"), ("#branchSearchForm", "branchSearchForm"),
                 ("#newsletterForm", "newsletterForm")][: len(formstart_platforms)], 1
            )
        ]
    return results


# --------------------------------------------------------------------------- #
# Delegate + recipe resolution
# --------------------------------------------------------------------------- #

def test_focus_uses_real_core_focus_delegate():
    assert event_delegate_for_trigger("focus") == "core::events::focus"
    assert default_event_settings("focus") == {
        "elementSelector": "form input, form textarea, form select"
    }


def test_per_form_start_id_resolves_to_form_start_recipe_not_submit():
    assert resolve_aep_recipe("aep_form_start_2") == "aep_form_start_tracking"
    # And the generic form fallback still routes submit variants to submit.
    assert resolve_aep_recipe("aep_form_submit_2") == "aep_form_submit_classified"


# --------------------------------------------------------------------------- #
# /ee event classification: form events split by PHASE
# --------------------------------------------------------------------------- #

def test_form_events_classify_by_phase_not_all_as_submit():
    # Everything form-ish used to land in form_submit — a start-only site (or our own healed
    # form-start rules) wrongly PASSed the submit rows on re-audit.
    cases = {
        "web.webinteraction.formStart": "form_start",
        "web.webinteraction.formError": "form_error",
        "web.webinteraction.formView": "form_view",
        "web.webinteraction.formAbandon": "form_abandon",
        "web.webinteraction.formSubmit": "form_submit",
        "form_interaction": "form_submit",  # generic form events keep the historical bucket
    }
    for event_type, expected in cases.items():
        assert _classify_ee_event(event_type, {}, None, None, None) == expected, event_type


def test_submit_rows_not_fooled_by_tracked_form_starts():
    detection = _detection()
    detection["ee_classification_counts"] = {"form_start": 3, "form_submit": 0}
    scenarios = _engine()._generate_aep_scenario_results(
        detection, None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        assert rows[f"aep_form_submit_{i}"]["status"] == "FAIL"


# --------------------------------------------------------------------------- #
# Per-form START row emission
# --------------------------------------------------------------------------- #

def test_per_form_start_rows_fail_when_sim_produced_no_aep_events():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        row = rows[f"aep_form_start_{i}"]
        assert row["status"] == "FAIL"
        assert row["interaction_filter_key"] == "form"
        assert row["element_metadata"]["selector"]


def test_per_form_start_passes_when_page_ee_has_form_start():
    """Healed formStart appears in /ee; do not keep Dark Data if simulation alone missed it."""
    detection = _detection()
    detection["ee_classification_counts"] = {"form_start": 1}
    scenarios = _engine()._generate_aep_scenario_results(
        detection, None, _form_results({1: [], 2: [], 3: []}), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        assert rows[f"aep_form_start_{i}"]["status"] == "PASS"


def test_per_form_start_statuses_follow_per_form_evidence():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(),
        None,
        _form_results({1: ["AEP"], 2: ["AEP", "AEP"], 3: []}),
        None,
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    assert rows["aep_form_start_1"]["status"] == "PASS"
    assert rows["aep_form_start_2"]["status"] == "WARN"   # duplicate events for one interaction
    assert rows["aep_form_start_3"]["status"] == "FAIL"


def test_aggregate_form_start_omitted_when_per_form_addresses_exist():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    ids = {s["scenario_id"] for s in scenarios}
    assert "aep_form_start_tracking" not in ids
    assert "aep_form_start_1" in ids
    assert "aep_form_start_2" in ids
    assert "aep_form_start_3" in ids


def test_aggregate_form_start_keeps_verdict_without_addresses():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(with_addresses=False), None
    )
    aggregate = next(s for s in scenarios if s["scenario_id"] == "aep_form_start_tracking")
    assert aggregate["status"] == "FAIL"  # legacy grouped-heal path unchanged
    assert not any(s["scenario_id"].startswith("aep_form_start_") and s["scenario_id"] != "aep_form_start_tracking" for s in scenarios)


# --------------------------------------------------------------------------- #
# Heal plan fan-out for focus
# --------------------------------------------------------------------------- #

def _start_heal_context():
    return {
        "scenario_ids": ["aep_form_start_1", "aep_form_start_2"],
        "heal_rows": [
            {"scenario_id": "aep_form_start_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_start_2",
             "element_metadata": {"selector": "#branchSearchForm", "control_label": "branchSearchForm"}},
        ],
    }


def test_plan_fans_out_scoped_focus_rules_targeting_fields_inside_form():
    plan = build_aep_heal_plan({}, _start_heal_context())
    fixes = plan["fixes"]
    assert len(fixes) == 2
    assert all(f["recipe_id"] == "aep_form_start_tracking" for f in fixes)
    assert all(f["trigger"] == "focus" for f in fixes)
    assert fixes[0]["rule_name"].startswith("AEP Heal - Form Start: contactForm [")
    # The rule fires on the FIELDS inside the specific form, not the form element itself.
    assert fixes[0]["element_selector"] == (
        "#contactForm input, #contactForm textarea, #contactForm select"
    )
    assert fixes[1]["element_selector"] == (
        "#branchSearchForm input, #branchSearchForm textarea, #branchSearchForm select"
    )


def test_same_form_submit_and_start_are_two_switches():
    # Dedup is per (recipe, element): healing submit AND start for the SAME form in one batch
    # must produce BOTH rules (a plain selector-keyed dedup silently dropped the second).
    ctx = {
        "scenario_ids": ["aep_form_submit_1", "aep_form_start_1"],
        "heal_rows": [
            {"scenario_id": "aep_form_submit_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_start_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    names = sorted(f["rule_name"] for f in plan["fixes"])
    assert len(plan["fixes"]) == 2
    assert names[0].startswith("AEP Heal - Form Start: contactForm [")
    assert names[1].startswith("AEP Heal - Form Submit: contactForm [")
    # Same element identity -> same hash suffix; the kind prefix keeps the names unique.
    assert names[0].split("[")[1] == names[1].split("[")[1]


def test_duplicate_rows_same_recipe_same_element_still_collapse():
    ctx = {
        "scenario_ids": ["aep_form_start_1", "aep_form_start_1b"],
        "heal_rows": [
            {"scenario_id": "aep_form_start_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_start_1b",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    assert len(plan["fixes"]) == 1  # one switch for one bulb
