"""Tests for Launch CTA shared-page path helpers."""

from core.interaction.cta_engine import (
    WorkerResult,
    _aggregate_launch_cta_worker_results,
    _build_launch_cta_analysis_response,
    _normalize_audit_url_key,
    _pack_cta_button_entry,
    plan_cta_clicks,
)


def test_normalize_audit_url_key_strips_www_and_trailing_slash():
    assert _normalize_audit_url_key("https://www.example.com/path/") == "example.com/path"


def test_aggregate_launch_cta_worker_results():
    results = _aggregate_launch_cta_worker_results([
        WorkerResult(
            worker_id=1,
            iteration=0,
            success=True,
            button_info="btn",
            tracking_calls=1,
            has_link_tracking=True,
            link_type="lnk_o",
            error=None,
            navigation_occurred=False,
            popup_detected=False,
            timeout_occurred=False,
        ),
        WorkerResult(
            worker_id=1,
            iteration=1,
            success=False,
            button_info="btn2",
            tracking_calls=0,
            has_link_tracking=False,
            link_type=None,
            error="timeout",
            navigation_occurred=True,
            popup_detected=False,
            timeout_occurred=True,
        ),
    ])

    assert results.total_iterations == 2
    assert results.successful_interactions == 1
    assert results.failed_interactions == 1
    assert results.total_tracking_calls == 1
    assert results.tracking_calls_with_link_params == 1
    assert results.navigation_events == 1
    assert results.timeout_events == 1


def test_build_launch_cta_analysis_response_zero_iterations():
    payload = _build_launch_cta_analysis_response(
        _aggregate_launch_cta_worker_results([]),
    )
    assert payload["total_interactions"] == 0
    assert payload["cta_scenarios"][0]["status"] == "FAIL"
    assert payload["cta_scenarios"][0]["scenario_id"] == "button_tracking_summary"


def test_build_launch_cta_zero_tracking_emits_one_scenario_per_element():
    results = _aggregate_launch_cta_worker_results(
        [
            WorkerResult(
                worker_id=1,
                iteration=0,
                success=False,
                button_info="About Us",
                tracking_calls=0,
                has_link_tracking=False,
                link_type=None,
                error=None,
                navigation_occurred=True,
                popup_detected=False,
                timeout_occurred=False,
                inventory_item={
                    "interaction_filter_key": "text_link",
                    "discovery_id": "about-link",
                    "element": {"selector": "a.about", "tag": "a"},
                },
            ),
            WorkerResult(
                worker_id=1,
                iteration=1,
                success=False,
                button_info="Home",
                tracking_calls=0,
                has_link_tracking=False,
                link_type=None,
                error=None,
                navigation_occurred=False,
                popup_detected=False,
                timeout_occurred=False,
                inventory_item={
                    "interaction_filter_key": "logo_home",
                    "discovery_id": "home-logo",
                    "element": {"selector": "a.logo", "tag": "a"},
                },
            ),
        ],
        matched_by_subtype={
            "button_click": 2,
            "text_link": 13,
            "logo_home": 2,
            "click_phone": 1,
            "cta": 44,
        },
    )
    payload = _build_launch_cta_analysis_response(results)
    assert len(payload["cta_scenarios"]) == 2
    assert all(
        scenario["scenario_id"].startswith("cta_interaction_")
        for scenario in payload["cta_scenarios"]
    )
    assert len({scenario["scenario_id"] for scenario in payload["cta_scenarios"]}) == 2
    assert all(scenario["status"] == "FAIL" for scenario in payload["cta_scenarios"])
    assert {
        scenario["element_metadata"]["discovery_id"]
        for scenario in payload["cta_scenarios"]
    } == {"about-link", "home-logo"}
    probed = set(payload["probed_interaction_keys"])
    assert probed == {"button_click", "text_link", "logo_home", "click_phone"}
    assert all(
        set(scenario["probed_interaction_keys"]) == probed
        for scenario in payload["cta_scenarios"]
    )
    assert "cta" not in probed
    assert "card_click" not in probed


def test_launch_cta_scenario_id_is_stable_across_order_changes():
    def result(iteration, discovery_id):
        return WorkerResult(
            worker_id=1,
            iteration=iteration,
            success=False,
            button_info="Same label",
            tracking_calls=0,
            has_link_tracking=False,
            link_type=None,
            error=None,
            navigation_occurred=False,
            popup_detected=False,
            timeout_occurred=False,
            inventory_item={
                "interaction_filter_key": "button_click",
                "discovery_id": discovery_id,
                "element": {"selector": f"#{discovery_id}", "tag": "button"},
            },
        )

    first = _build_launch_cta_analysis_response(
        _aggregate_launch_cta_worker_results([result(0, "first"), result(1, "second")])
    )
    second = _build_launch_cta_analysis_response(
        _aggregate_launch_cta_worker_results([result(0, "second"), result(1, "first")])
    )

    first_ids = {
        row["element_metadata"]["discovery_id"]: row["scenario_id"]
        for row in first["cta_scenarios"]
    }
    second_ids = {
        row["element_metadata"]["discovery_id"]: row["scenario_id"]
        for row in second["cta_scenarios"]
    }
    assert first_ids == second_ids


def _entry(key: str, label: str, locator_id: str):
    return _pack_cta_button_entry(
        locator_id,
        {
            "interaction_filter_key": key,
            "discovery_id": f"{key}-{label}",
            "element": {"text": label, "selector": f"#{locator_id}", "href": f"/{label}"},
        },
    )


def _plan_keys(plan):
    keys = []
    for entry in plan:
        inv = entry[1] if isinstance(entry, tuple) and len(entry) >= 2 else None
        keys.append((inv or {}).get("interaction_filter_key") if isinstance(inv, dict) else None)
    return keys


def test_plan_cta_clicks_unscoped_round_robin_is_deterministic():
    entries = [
        _entry("text_link", "About", "a1"),
        _entry("text_link", "Blog", "a2"),
        _entry("button_click", "Subscribe", "b1"),
        _entry("button_click", "View All", "b2"),
        _entry("logo_home", "Home", "l1"),
        _entry("card_click", "Card", "c1"),
    ]
    plan1 = plan_cta_clicks(entries, max_iterations=4)
    plan2 = plan_cta_clicks(entries, max_iterations=4)
    assert plan1 == plan2
    # Priority order round-robin: logo_home, button_click, card_click, text_link
    assert _plan_keys(plan1) == ["logo_home", "button_click", "card_click", "text_link"]


def test_plan_cta_clicks_scoped_clicks_all_matched():
    entries = [
        _entry("text_link", "About", "a1"),
        _entry("text_link", "Blog", "a2"),
        _entry("button_click", "Subscribe", "b1"),
        _entry("logo_home", "Home", "l1"),
        _entry("card_click", "Card", "c1"),
    ]
    plan = plan_cta_clicks(
        entries,
        cta_filter_keys=["button_click", "text_link", "logo_home"],
        max_iterations=4,
    )
    # All matched in-scope controls (card_click excluded); priority-ordered groups
    assert _plan_keys(plan) == ["logo_home", "button_click", "text_link", "text_link"]
    assert len(plan) == 4


def test_plan_cta_clicks_scoped_respects_safety_cap():
    entries = [_entry("text_link", f"Link{i}", f"a{i}") for i in range(10)]
    plan = plan_cta_clicks(
        entries,
        cta_filter_keys=["text_link"],
        max_scoped_clicks=3,
    )
    assert len(plan) == 3
