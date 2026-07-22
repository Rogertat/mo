"""Per-form AEP form-submit rows + submit fan-out in the heal plan (2026-07-05).

Why: the first form-scoped audit (audit 119, contact.html with 3 forms) saved ONLY the
"no matching control found" fallback row. Two gaps:
  1. No AEP form row carried the 'form' interaction filter key (and the DB mappings only
     cover the Launch-side `form_tracking_` prefix), so scoped filtering dropped them all.
  2. No form row carried a per-form element selector, so form heal could never be per-bulb.
These tests pin the fixes: per-form healable rows with selectors + 'form' keys, the selector
capture helper, and the heal plan fanning out one scoped SUBMIT rule per form.
"""

import asyncio

from core.heal.aep.plan import (
    build_aep_heal_plan,
    build_scoped_rule_name,
    resolve_aep_recipe,
)
from core.audit.engines.aep import AepWebSdkAuditEngine


def _engine():
    return AepWebSdkAuditEngine(None)


def _detection(form_submit_events=0, has_alloy=True, websdk_ee=True):
    return {
        "websdk_detected_via_ee": websdk_ee,
        "ee_interact_calls": 1,
        "ee_event_records": [],
        "ee_event_issues": [],
        "ee_classification_counts": {"form_submit": form_submit_events},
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


def _form_results(with_addresses=True):
    results = {
        "forms_found": 3,
        "scenario_results": [
            {"form": i, "phase": "formStart", "status": "FAIL", "platform": "-"}
            for i in (1, 2, 3)
        ],
    }
    if with_addresses:
        results["form_addresses"] = [
            {"form_index": 1, "selector": "#contactForm", "selector_source": "id",
             "selector_unique": True, "label": "contactForm"},
            {"form_index": 2, "selector": "#branchSearchForm", "selector_source": "id",
             "selector_unique": True, "label": "branchSearchForm"},
            {"form_index": 3, "selector": "#newsletterForm", "selector_source": "id",
             "selector_unique": True, "label": "newsletterForm"},
        ]
    return results


# --------------------------------------------------------------------------- #
# Per-form row emission
# --------------------------------------------------------------------------- #

def test_per_form_submit_rows_emitted_with_selectors_and_form_key():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios if s["scenario_id"].startswith("aep_form_submit_")}
    # Aggregate classified row is skipped when per-form addresses exist (same as formStart).
    assert set(rows) == {
        "aep_form_submit_1",
        "aep_form_submit_2",
        "aep_form_submit_3",
    }
    row = rows["aep_form_submit_1"]
    assert row["status"] == "FAIL"
    assert row["interaction_filter_key"] == "form"
    meta = row["element_metadata"]
    assert meta["selector"] == "#contactForm"
    assert meta["control_label"] == "contactForm"
    assert meta["interaction_kind"] == "form"
    assert meta["selector_unique"] is True


def test_per_form_rows_pass_when_submit_events_seen():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(form_submit_events=2), None, _form_results(), None
    )
    per_form = [s for s in scenarios if s["scenario_id"] in ("aep_form_submit_1", "aep_form_submit_2", "aep_form_submit_3")]
    assert len(per_form) == 3
    assert all(s["status"] == "PASS" for s in per_form)


def test_per_form_rows_fail_when_sdk_missing():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(has_alloy=False), None, _form_results(), None
    )
    row = next(s for s in scenarios if s["scenario_id"] == "aep_form_submit_1")
    assert row["status"] == "FAIL"
    assert "not detected" in row["details"]


def test_aggregate_form_rows_carry_form_filter_key():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    by_id = {s["scenario_id"]: s for s in scenarios}
    # Per-form rows replace aggregates when addresses are captured.
    assert "aep_form_submit_classified" not in by_id
    assert "aep_form_start_tracking" not in by_id
    assert by_id["aep_form_submit_1"]["interaction_filter_key"] == "form"
    assert by_id["aep_form_start_1"]["interaction_filter_key"] == "form"


def test_no_addresses_no_per_form_rows():
    # Selector capture failed / legacy form_results: no per-form rows, aggregates intact.
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(with_addresses=False), None
    )
    ids = {s["scenario_id"] for s in scenarios}
    assert "aep_form_submit_classified" in ids
    assert "aep_form_start_tracking" in ids
    assert not any(i in ids for i in ("aep_form_submit_1", "aep_form_submit_2", "aep_form_submit_3"))


def test_per_form_scenario_id_resolves_to_submit_recipe():
    assert resolve_aep_recipe("aep_form_submit_2") == "aep_form_submit_classified"


# --------------------------------------------------------------------------- #
# Selector capture helper (fake page — no browser)
# --------------------------------------------------------------------------- #

class _FakeHandle:
    def __init__(self, visible=True, selector_result=None, label=""):
        self._visible = visible
        self._selector_result = selector_result or {}
        self._label = label

    async def evaluate(self, script, *args):
        # NOTE: ELEMENT_SELECTOR_JS itself contains "aria-label", so dispatch on markers
        # unique to each caller script, most specific first.
        if script == "el => !!(el.offsetWidth || el.offsetHeight)":
            return self._visible
        if "section_heading" in script:
            # the form-meta script returns {label, section_heading} since section headings landed
            return {"label": self._label, "section_heading": ""}
        if "|| el.id ||" in script:
            return self._label
        return self._selector_result  # ELEMENT_SELECTOR_JS ladder


class _FakePage:
    def __init__(self, handles):
        self._handles = handles

    async def query_selector_all(self, selector):
        assert selector == "form"
        return self._handles


def test_capture_form_addresses_indexes_visible_forms_only():
    engine = _engine()
    engine.page = _FakePage([
        _FakeHandle(visible=True,
                    selector_result={"selector": "#contactForm", "source": "id", "unique": True},
                    label="contactForm"),
        _FakeHandle(visible=False),  # hidden form: skipped, does NOT consume an index
        _FakeHandle(visible=True, selector_result={}, label=""),  # no address -> grouped row
    ])
    addresses = asyncio.run(engine._capture_form_addresses())
    assert [a["form_index"] for a in addresses] == [1, 2]
    assert addresses[0]["selector"] == "#contactForm"
    assert addresses[0]["label"] == "contactForm"
    assert addresses[1]["selector"] == ""          # selector-less: heals grouped
    assert addresses[1]["label"] == "Form 2"       # fallback label


# --------------------------------------------------------------------------- #
# Heal plan fan-out for submit
# --------------------------------------------------------------------------- #

def _heal_context():
    return {
        "scenario_ids": ["aep_form_submit_1", "aep_form_submit_2", "aep_form_submit_3"],
        "heal_rows": [
            {"scenario_id": "aep_form_submit_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_submit_2",
             "element_metadata": {"selector": "#branchSearchForm", "control_label": "branchSearchForm"}},
            {"scenario_id": "aep_form_submit_3",
             "element_metadata": {"selector": "#newsletterForm", "control_label": "newsletterForm"}},
        ],
    }


def test_plan_fans_out_one_submit_rule_per_form():
    plan = build_aep_heal_plan({}, _heal_context())
    fixes = plan["fixes"]
    assert len(fixes) == 3
    assert all(f["recipe_id"] == "aep_form_submit_classified" for f in fixes)
    assert all(f["trigger"] == "submit" for f in fixes)
    assert [f["element_selector"] for f in fixes] == [
        "#contactForm", "#branchSearchForm", "#newsletterForm",
    ]
    names = [f["rule_name"] for f in fixes]
    assert all(n.startswith("AEP Heal - Form Submit: ") for n in names)
    assert len(set(names)) == 3
    assert plan["grouped_scenarios"] == []


def test_plan_selectorless_form_row_falls_back_to_grouped():
    ctx = {
        "scenario_ids": ["aep_form_submit_1", "aep_form_submit_2"],
        "heal_rows": [
            {"scenario_id": "aep_form_submit_1", "element_metadata": {}},
            {"scenario_id": "aep_form_submit_2", "element_metadata": {}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    # Same recipe, no selectors -> ONE grouped rule, second row reported as grouped.
    assert len(plan["fixes"]) == 1
    assert plan["fixes"][0]["rule_name"] == "AEP Heal - Form Submit sendEvent"
    assert plan["grouped_scenarios"] == ["aep_form_submit_2"]


def test_plan_mixed_click_and_submit_fan_out():
    ctx = {
        "scenario_ids": ["aep_cta_1", "aep_form_submit_1"],
        "heal_rows": [
            {"scenario_id": "aep_cta_1",
             "element_metadata": {
                 "selector": "#openAccount",
                 "control_label": "Open an Account",
                 "section_heading": "Hero",
             }},
            {"scenario_id": "aep_form_submit_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    names = {f["rule_name"] for f in plan["fixes"]}
    assert len(plan["fixes"]) == 2
    assert any(n.startswith("AEP Heal - Click: ") for n in names)
    assert any(n.startswith("AEP Heal - Form Submit: ") for n in names)


def test_scoped_rule_name_kind_defaults_to_click():
    # Existing callers/tests pass no kind — names must stay identical for clicks.
    assert build_scoped_rule_name("Open an Account", "#openAccount").startswith(
        "AEP Heal - Click: Open an Account ["
    )
    assert build_scoped_rule_name("contactForm", "#contactForm", "Form Submit").startswith(
        "AEP Heal - Form Submit: contactForm ["
    )
