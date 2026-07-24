"""Phase 3 (2026-07-05): one scoped rule per audited element ("a switch per bulb").

Covers:
1. build_aep_heal_plan fans out per-element fixes when heal rows carry a selector
   (unique scoped rule names; shared DE name; same-selector rows collapse; rows without a
   selector fall back to the grouped recipe fix and are reported in grouped_scenarios).
2. run_aep_heal_fix creates N scoped rules but ONE shared data element; the rule create
   receives the element selector; name collisions ("already been taken") are skipped as
   already-healed instead of failing the deploy; an existing DE is adopted by name.
3. The service-level rule create swaps the catch-all click selector for the row's selector.
"""
import asyncio
import json

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan, build_scoped_rule_name
from core.heal.aep.setup import run_aep_heal_fix
from core.platform.aep_websdk.tags_client import MockTagsClient


def _ctx(rows):
    return {
        "scenario_ids": [r["scenario_id"] for r in rows],
        "heal_rows": rows,
    }


def _row(sid, selector=None, label="Read More", section="Hero"):
    row = {"scenario_id": sid, "category": "Interaction Tracking Audit", "scenario_title": f"AEP Button Click - {label}"}
    if selector is not None:
        row["element_metadata"] = {
            "control_label": label,
            "selector": selector,
            "selector_unique": True,
            "section_heading": section,
            "nearest_heading": section,
        }
    return row


def test_plan_fans_out_one_fix_per_selector():
    rows = [
        _row("aep_cta_1", 'a[href="/blog/a.html"]', "Read More"),
        _row("aep_cta_2", 'a[href="/blog/b.html"]', "Read More"),
        _row("aep_cta_3", "#signup", "Open an Account"),
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))

    fixes = plan["fixes"]
    assert len(fixes) == 3
    assert [f["element_selector"] for f in fixes] == [
        'a[href="/blog/a.html"]', 'a[href="/blog/b.html"]', "#signup",
    ]
    # Unique names (selector-hashed), shared DE.
    names = [f["rule_name"] for f in fixes]
    assert len(set(names)) == 3
    assert all(n.startswith("AEP Heal - Click: ") for n in names)
    assert {f["data_element_name"] for f in fixes} == {"AEP Heal - Link Clicks XDM"}


def test_plan_same_selector_rows_share_one_switch():
    rows = [
        _row("aep_cta_1", "#signup"),
        _row("aep_cta_2", "#signup"),  # same physical element listed twice
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))
    assert len(plan["fixes"]) == 1


def test_plan_rows_without_selector_fall_back_grouped():
    rows = [
        _row("aep_cta_1", "#signup"),
        _row("aep_cta_2"),            # no selector -> grouped generic rule
        _row("aep_cta_3"),            # second selector-less row folds into the same group
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))
    fixes = plan["fixes"]
    assert len(fixes) == 2
    scoped, grouped_fix = fixes
    assert scoped["element_selector"] == "#signup"
    assert "element_selector" not in grouped_fix
    assert grouped_fix["rule_name"] == "AEP Heal - Button Click sendEvent"
    assert plan["grouped_scenarios"] == ["aep_cta_3"]


def test_plan_without_heal_rows_behaves_like_before():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_cta_1", "aep_cta_2", "aep_scroll_depth"]})
    # Click family dedupes to one grouped fix; scroll keeps its own recipe fix.
    assert [f["recipe_id"] for f in plan["fixes"]] == [
        "aep_button_click_tracking", "aep_scroll_depth",
    ]


def test_scoped_rule_name_is_stable_and_clean():
    a = build_scoped_rule_name("Read More →", 'a[href="/blog/a.html"]', section_heading="Blog")
    b = build_scoped_rule_name("Read More →", 'a[href="/blog/a.html"]', section_heading="Blog")
    c = build_scoped_rule_name("Read More →", 'a[href="/blog/b.html"]', section_heading="Blog")
    assert a == b            # same element -> same switch name (re-heal collides, not dupes)
    assert a != c            # different element -> different switch
    assert "→" not in a      # labels sanitized to printable ascii
    assert "Read More | Blog" in a


def test_scoped_rule_name_includes_dropdown_category_and_section():
    name = build_scoped_rule_name(
        "Products",
        ".nav-dropdown-toggle:nth-of-type(1)",
        kind="Dropdown",
        section_heading="Navigation",
    )
    assert name.startswith("AEP Heal - Dropdown: ")
    assert "Products | Navigation" in name


def test_plan_dropdown_fans_out_with_section():
    rows = [
        {
            "scenario_id": "dropdown_menu_tracking",
            "scenario_title": "Dropdown Menu Tracking",
            "element_metadata": {
                "control_label": "Products",
                "selector": ".nav-dropdown-toggle:nth-of-type(1)",
                "section_heading": "Navigation",
            },
        },
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["recipe_id"] == "aep_dropdown_tracking"
    assert fix["trigger"] == "dropdown"
    assert "Products | Navigation" in fix["rule_name"]
    assert fix["rule_name"].startswith("AEP Heal - Dropdown: ")
    assert fix["section_heading"] == "Navigation"
    assert fix["interaction_category"] == "Dropdown"


def test_plan_skips_click_rows_missing_section():
    rows = [
        {
            "scenario_id": "aep_cta_1",
            "element_metadata": {"control_label": "Apply", "selector": "#apply"},
        },
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))
    assert plan["fixes"] == []
    assert plan["skipped_scenarios"] == ["aep_cta_1"]


def test_plan_image_click_heals_without_section_heading():
    """Team-card image clicks often lack nearest heading; label+selector must still heal."""
    from core.heal.aep.plan import build_aep_heal_plan, stamp_heal_supported

    rows = [
        {
            "scenario_id": "image_click_tracking",
            "interaction_filter_key": "image_click",
            "element_metadata": {
                "control_label": "Arun Mehta Managing Director & CEO View Profile",
                "selector": "div.team-card[data-leader-id='1']",
                "interaction_kind": "image_click",
            },
        },
        {
            "scenario_id": "image_click_tracking",
            "interaction_filter_key": "image_click",
            "element_metadata": {
                "control_label": "Rajiv Sharma Chief Technology Officer View Profile",
                "selector": "div.team-card[data-leader-id='3']",
                "interaction_kind": "image_click",
            },
        },
    ]
    stamped = stamp_heal_supported([{**row} for row in rows])
    assert all(row["heal_supported"] is True for row in stamped)

    plan = build_aep_heal_plan(
        {},
        {"scenario_ids": ["image_click_tracking"], "heal_rows": rows},
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 2
    labels = {fix.get("control_label") for fix in plan["fixes"]}
    assert any("Arun Mehta" in str(label) for label in labels)
    assert any("Rajiv Sharma" in str(label) for label in labels)


def test_plan_fans_out_four_tabs_same_scenario_id():
    rows = [
        {
            "scenario_id": "tabs_tracking",
            "interaction_filter_key": "tabs",
            "element_metadata": {
                "control_label": label,
                "selector": selector,
                "section_heading": "Product Tabs",
                "interaction_kind": "tabs",
            },
        }
        for label, selector in (
            ("General", '[role="tab"]:nth-of-type(1)'),
            ("Accounts", '[role="tab"]:nth-of-type(2)'),
            ("Loans", '[role="tab"]:nth-of-type(3)'),
            ("Digital Banking", '[role="tab"]:nth-of-type(4)'),
        )
    ]
    plan = build_aep_heal_plan(
        {},
        {"scenario_ids": ["tabs_tracking"], "heal_rows": rows},
    )
    assert len(plan["fixes"]) == 4
    names = [f["rule_name"] for f in plan["fixes"]]
    assert all(n.startswith("AEP Heal - Tab: ") for n in names)
    assert all("Product Tabs" in n for n in names)
    assert len(set(names)) == 4
    assert plan["fixes"][0]["interaction_category"] == "Tab"
    assert plan["fixes"][0]["control_label"] == "General"


def test_plan_dropdown_scoped_rule_includes_category_and_button():
    rows = [
        {
            "scenario_id": "dropdown_menu_tracking",
            "interaction_filter_key": "dropdown",
            "element_metadata": {
                "control_label": "Products",
                "selector": ".nav-dropdown-toggle:nth-of-type(1)",
                "section_heading": "Navigation",
                "interaction_kind": "dropdown",
            },
        },
    ]
    plan = build_aep_heal_plan({}, {"scenario_ids": ["dropdown_menu_tracking"], "heal_rows": rows})
    fix = plan["fixes"][0]
    assert fix["recipe_id"] == "aep_dropdown_tracking"
    assert "Products | Navigation" in fix["rule_name"]
    assert fix["rule_name"].startswith("AEP Heal - Dropdown: ")
    assert fix["interaction_category"] == "Dropdown"
    assert fix["control_label"] == "Products"


def test_enrich_heal_row_element_metadata_stamps_category():
    from core.heal.aep.plan import enrich_heal_row_element_metadata

    row = enrich_heal_row_element_metadata(
        {
            "scenario_id": "tabs_tracking",
            "interaction_filter_key": "tabs",
            "element_metadata": {"control_label": "Loans", "selector": "#tab-loans"},
        }
    )
    meta = row["element_metadata"]
    assert meta["interaction_category"] == "Tab"
    assert meta["interaction_kind"] == "tabs"
    assert meta["control_label"] == "Loans"


async def test_heal_fix_creates_n_rules_one_shared_de():
    rows = [
        _row("aep_cta_1", 'a[href="/blog/a.html"]'),
        _row("aep_cta_2", 'a[href="/blog/b.html"]'),
        _row("aep_cta_3", "#signup"),
    ]
    plan = build_aep_heal_plan({}, _ctx(rows))
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")

    seen_selectors = []
    orig_rule = client.create_websdk_rule

    async def rule_spy(property_id, name, data_element_refs=None, trigger="click", element_selector="", condition_source=""):
        seen_selectors.append(element_selector)
        return await orig_rule(property_id, name, data_element_refs, trigger, element_selector, condition_source)

    de_creates = {"n": 0}
    orig_de = client.create_xdm_data_element

    async def de_spy(*args, **kwargs):
        de_creates["n"] += 1
        return await orig_de(*args, **kwargs)

    client.create_websdk_rule = rule_spy
    client.create_xdm_data_element = de_spy
    result = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    assert len(result["applied"]) == 3
    assert de_creates["n"] == 1                       # ONE shared XDM data element
    assert seen_selectors == [
        'a[href="/blog/a.html"]', 'a[href="/blog/b.html"]', "#signup",
    ]
    assert len(manifest["created"]["rules"]) == 3
    # ONE shared XDM DE + the shared click-name resolver.
    assert len(manifest["created"]["data_elements"]) == 2
    # Every applied fix references the same DE id.
    de_ids = {a["data_element_id"] for a in result["applied"]}
    assert len(de_ids) == 1


async def test_rule_name_collision_is_skipped_as_already_healed():
    rows = [_row("aep_cta_1", "#signup"), _row("aep_cta_2", "#apply")]
    plan = build_aep_heal_plan({}, _ctx(rows))
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")

    orig_rule = client.create_websdk_rule

    async def collide_first(property_id, name, data_element_refs=None, trigger="click", element_selector="", condition_source=""):
        if element_selector == "#signup":
            raise RuntimeError('{"errors":[{"code":"invalid-name","detail":"has already been taken"}]}')
        return await orig_rule(property_id, name, data_element_refs, trigger, element_selector, condition_source)

    client.create_websdk_rule = collide_first
    result = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    # The colliding bulb is reported already-healed; the other one deploys; nothing fails.
    assert [a["element_selector"] for a in result["applied"]] == ["#apply"]
    assert len(result["already_healed"]) == 1
    assert result["already_healed"][0]["scenario_id"] == "aep_cta_1"
    assert len(manifest["created"]["rules"]) == 1


async def test_existing_de_is_adopted_by_name_not_claimed():
    rows = [_row("aep_cta_1", "#signup")]
    plan = build_aep_heal_plan({}, _ctx(rows))
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")

    async def de_taken(*args, **kwargs):
        raise RuntimeError('{"errors":[{"code":"invalid-name","detail":"has already been taken"}]}')

    captured_refs = {}
    orig_rule = client.create_websdk_rule

    async def rule_spy(property_id, name, data_element_refs=None, trigger="click", element_selector="", condition_source=""):
        captured_refs["refs"] = list(data_element_refs or [])
        return await orig_rule(property_id, name, data_element_refs, trigger, element_selector, condition_source)

    client.create_xdm_data_element = de_taken
    client.create_websdk_rule = rule_spy
    result = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    # Rule still deploys, referencing the pre-existing DE by NAME; the manifest claims no DE.
    assert len(result["applied"]) == 1
    assert captured_refs["refs"] == ["AEP Heal - Link Clicks XDM"]
    # The adopted XDM DE is NOT claimed; only the resolver DE (created fresh) lands on
    # the manifest.
    assert [d["name"] for d in manifest["created"]["data_elements"]] == ["AEP Heal - Click Name"]


def test_service_rule_create_uses_row_selector(adobe_http_mock, aep_credentials):
    import httpx

    from core.deploy.orchestrator import AutotagService

    captured = {}

    def handler(request):
        url, method = str(request.url), request.method
        if url.endswith("/rules") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "RL1"}})
        if "rule_components" in url and method == "POST":
            body = json.loads(request.content.decode() or "{}")
            settings = json.loads(body["data"]["attributes"].get("settings") or "{}")
            captured.setdefault("component_settings", []).append(settings)
            return httpx.Response(201, json={"data": {"id": "RC1"}})
        if "/extensions" in url:
            return httpx.Response(200, json={"data": [
                {"id": "EXcore1", "attributes": {"name": "core"}},
                {"id": "EXalloy", "attributes": {"name": "adobe-alloy", "settings": '{"instances":[{"name":"alloy"}]}'}},
            ]})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    asyncio.run(AutotagService().create_websdk_rule(
        "tok", aep_credentials, "PR1", "EXalloy", "Scoped Rule", ["AEP Heal - Link Clicks XDM"],
        trigger="click", element_selector="#signup",
    ))
    event_settings = captured["component_settings"][0]
    assert event_settings.get("elementSelector") == "#signup"
    # The catch-all default must NOT leak into a scoped rule.
    assert "a, button" not in json.dumps(event_settings)
