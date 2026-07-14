"""Exit-link (lnk_e) proof must be Mistracked (WARN), not Accurate (PASS)."""

from core.interaction.cta_engine import WorkerResult, _build_launch_cta_analysis_response
from core.platform.launch.analytics_beacon import (
    is_exit_link_tracking,
    ss_beacons_are_exit_link_only,
)


def test_is_exit_link_tracking_labels():
    assert is_exit_link_tracking("lnk_e (Exit Link)") is True
    assert is_exit_link_tracking("lnk_e") is True
    assert is_exit_link_tracking("e") is True
    assert is_exit_link_tracking("lnk_o (Custom Link)") is False
    assert is_exit_link_tracking("lnk_o") is False
    assert is_exit_link_tracking(None) is False


def test_ss_beacons_are_exit_link_only():
    exit_url = (
        "https://example.sc.omtrdc.net/b/ss/rsid/1/JS-2.0.0/s123?"
        "pe=lnk_e&pev2=https%3A%2F%2Fwa.me%2F1"
    )
    custom_url = (
        "https://example.sc.omtrdc.net/b/ss/rsid/1/JS-2.0.0/s123?"
        "pe=lnk_o&pev2=Subscribe"
    )
    assert ss_beacons_are_exit_link_only([{"url": exit_url, "post_data": ""}]) is True
    assert (
        ss_beacons_are_exit_link_only(
            [
                {"url": exit_url, "post_data": ""},
                {"url": custom_url, "post_data": ""},
            ]
        )
        is False
    )
    assert ss_beacons_are_exit_link_only([]) is False


def test_launch_cta_exit_link_is_warn_mistracked():
    from core.interaction.cta_engine import _aggregate_launch_cta_worker_results

    results = _aggregate_launch_cta_worker_results(
        [
            WorkerResult(
                worker_id=1,
                iteration=0,
                success=True,
                button_info='<a> "+91 1800 123 4567"',
                tracking_calls=1,
                has_link_tracking=True,
                link_type="lnk_e (Exit Link)",
                error=None,
                navigation_occurred=False,
                popup_detected=False,
                timeout_occurred=False,
                inventory_item={"interaction_filter_key": "click_phone"},
                link_beacons=[
                    {
                        "url": (
                            "https://example.sc.omtrdc.net/b/ss/rsid/1/JS-2.0.0/s123?"
                            "pe=lnk_e&pev2=tel%3A%2B9118001234567"
                        ),
                        "post_data": "",
                    }
                ],
            )
        ]
    )
    payload = _build_launch_cta_analysis_response(results)
    scenarios = [
        s
        for s in payload.get("cta_scenarios") or []
        if s.get("scenario_id") != "button_tracking_summary"
    ]
    assert scenarios, "expected per-click CTA scenarios"
    assert scenarios[0]["status"] == "WARN"
    assert "exit" in str(scenarios[0].get("ui_details") or "").lower()


def test_launch_cta_exit_link_prescriptive_stays_mistracked():
    """Prescriptive enrich must not upgrade exit-only to Accurate (PASS)."""
    from core.interaction.cta_engine import _aggregate_launch_cta_worker_results

    exit_url = (
        "https://example.sc.omtrdc.net/b/ss/rsid/1/JS-2.0.0/s123?"
        "pe=lnk_e&pev2=tel%3A%2B9118001234567"
    )
    results = _aggregate_launch_cta_worker_results(
        [
            WorkerResult(
                worker_id=1,
                iteration=0,
                success=True,
                button_info='<a> "+91 1800 123 4567"',
                tracking_calls=1,
                has_link_tracking=True,
                link_type="lnk_e (Exit Link)",
                error=None,
                navigation_occurred=False,
                popup_detected=False,
                timeout_occurred=False,
                inventory_item={"interaction_filter_key": "click_phone"},
                link_beacons=[{"url": exit_url, "post_data": ""}],
            )
        ]
    )
    payload = _build_launch_cta_analysis_response(
        results,
        prescriptive_mode=True,
        platform="adobe_launch",
    )
    scenarios = [
        s
        for s in payload.get("cta_scenarios") or []
        if s.get("scenario_id") != "button_tracking_summary"
    ]
    assert scenarios, "expected per-click CTA scenarios"
    assert scenarios[0]["status"] == "WARN"
    assert scenarios[0].get("gap_code") in {None, "exit_link"} or "exit" in str(
        scenarios[0].get("ui_details") or ""
    ).lower()
