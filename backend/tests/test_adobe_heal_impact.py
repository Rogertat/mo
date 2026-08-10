"""Tests for heal impact scoring on patched original audit scenarios."""
from core.heal.launch.core.impact import compute_heal_impact, patch_scenarios_for_heal


def _scenario(scenario_id: str, status: str, title: str = "", source_url: str = ""):
    return {
        "scenario_id": scenario_id,
        "scenario_title": title or scenario_id,
        "status": status,
        "source_url": source_url,
    }


def test_patch_only_verified_rows():
    original = [
        _scenario("adobe_launch", "FAIL", "Adobe Launch", "https://example.com"),
        _scenario("rsid_detection", "PASS", "RSID", "https://example.com"),
    ]
    row_results = [
        {
            "scenario_id": "adobe_launch",
            "source_url": "https://example.com",
            "verification_status": "verified",
            "after_status": "PASS",
            "after_details": "Adobe Launch container detected",
        },
        {
            "scenario_id": "form_tracking_1_formStart",
            "source_url": "https://example.com",
            "verification_status": "failed",
            "after_status": "FAIL",
        },
    ]
    patched = patch_scenarios_for_heal(original, row_results)
    assert patched[0]["status"] == "PASS"
    assert patched[0]["details"] == "Adobe Launch container detected"
    assert patched[1]["status"] == "PASS"


def test_patch_downgrades_contradictory_pass_status():
    original = [
        {
            "scenario_id": "adobe_analytics_beacons",
            "scenario_title": "Adobe Analytics Beacons Detection",
            "status": "FAIL",
            "source_url": "https://example.com",
            "details": "No Adobe Analytics beacons found",
        }
    ]
    row_results = [
        {
            "scenario_id": "adobe_analytics_beacons",
            "source_url": "https://example.com",
            "verification_status": "verified",
            "after_status": "PASS",
            "after_details": "No Adobe Analytics beacons found",
        }
    ]
    patched = patch_scenarios_for_heal(original, row_results)
    assert patched[0]["status"] == "FAIL"
    assert patched[0]["details"] == "No Adobe Analytics beacons found"


def test_compute_heal_impact_increases_when_critical_scenario_healed():
    original = [
        _scenario("adobe_launch", "FAIL", "Adobe Launch", "https://example.com"),
        _scenario("rsid_detection", "PASS", "RSID", "https://example.com"),
        _scenario("form_tracking_1_formStart", "FAIL", "Form start", "https://example.com"),
    ]
    row_results = [
        {
            "scenario_id": "adobe_launch",
            "source_url": "https://example.com",
            "verification_status": "verified",
            "after_status": "PASS",
        }
    ]
    impact = compute_heal_impact(original, row_results)
    assert impact is not None
    assert impact["after_health_score"] > impact["before_health_score"]
    assert impact["score_delta"] > 0
    assert impact["scenario_count"] == 3


def test_build_weighted_audit_snapshot_preserves_running_during_live_partial():
    from core.audit.scoring import build_weighted_audit_snapshot

    class _Audit:
        health_score = 29
        overall_status = "RUNNING"
        evidence_summary = {"live_partial": True, "completed_urls": 3, "total_urls": 7}
        technical_details = {"live_partial": True}
        total_scenarios = 120
        passed_scenarios = 12
        failed_scenarios = 100
        warning_scenarios = 8

    class _Row:
        def __init__(self, scenario_id, scenario_title, status, source_url):
            self.scenario_id = scenario_id
            self.scenario_title = scenario_title
            self.status = status
            self.source_url = source_url

    snapshot = build_weighted_audit_snapshot(
        _Audit(),
        [
            _Row("gtm_tag_presence", "GTM Tag Presence", "FAIL", "https://example.com/"),
            _Row("gtm_cta_tracking", "CTA Tracking", "FAIL", "https://example.com/about"),
        ],
    )
    assert snapshot["overall_status"] == "RUNNING"
    assert snapshot["health_score"] < 40


def test_build_weighted_audit_snapshot_ignores_sticky_live_partial_when_terminal():
    """Regression: finish cleared evidence live_partial but left technical True.

    API remapped FAIL → RUNNING and the dashboard stayed In Progress.
    """
    from core.audit.scoring import (
        build_weighted_audit_snapshot,
        is_audit_run_in_progress,
    )

    class _Audit:
        health_score = 3
        overall_status = "FAIL"
        evidence_summary = {"scan_type": "page_scan"}
        technical_details = {"live_partial": True, "scan_type": "page_scan"}
        total_scenarios = 72
        passed_scenarios = 1
        failed_scenarios = 39
        warning_scenarios = 0

    class _Row:
        def __init__(self, scenario_id, scenario_title, status, source_url):
            self.scenario_id = scenario_id
            self.scenario_title = scenario_title
            self.status = status
            self.source_url = source_url

    audit = _Audit()
    assert is_audit_run_in_progress(audit) is False
    snapshot = build_weighted_audit_snapshot(
        audit,
        [
            _Row("gtm_tag_presence", "GTM Tag Presence", "FAIL", "https://example.com/"),
            _Row("gtm_cta_tracking", "CTA Tracking", "FAIL", "https://example.com/"),
        ],
    )
    assert snapshot["overall_status"] == "FAIL"


def test_build_weighted_audit_snapshot_from_scenarios():
    from core.audit.scoring import build_weighted_audit_snapshot

    class _Audit:
        health_score = 10
        overall_status = "FAIL"
        evidence_summary = {}
        technical_details = {}
        total_scenarios = 2
        passed_scenarios = 0
        failed_scenarios = 2
        warning_scenarios = 0

    class _Row:
        def __init__(self, scenario_id, scenario_title, status, source_url):
            self.scenario_id = scenario_id
            self.scenario_title = scenario_title
            self.status = status
            self.source_url = source_url

    snapshot = build_weighted_audit_snapshot(
        _Audit(),
        [
            _Row("adobe_launch", "Adobe Launch", "PASS", "https://example.com"),
            _Row("rsid_detection", "RSID", "PASS", "https://example.com"),
        ],
    )
    assert snapshot["health_score"] > 10
    assert snapshot["evidence_summary"]["category_scores"]
    assert snapshot["technical_details"]["category_breakdown"]


def test_build_weighted_audit_snapshot_respects_interaction_scope():
    from core.audit.scoring import build_weighted_audit_snapshot

    class _Audit:
        health_score = 25
        overall_status = "FAIL"
        evidence_summary = {}
        technical_details = {"interaction_scope": ["location"]}
        interaction_scope = ["location"]
        total_scenarios = 3
        passed_scenarios = 0
        failed_scenarios = 2
        warning_scenarios = 1

    class _Row:
        def __init__(self, scenario_id, scenario_title, status, source_url, **kwargs):
            self.scenario_id = scenario_id
            self.scenario_title = scenario_title
            self.status = status
            self.source_url = source_url
            self.interaction_filter_key = kwargs.get("interaction_filter_key")
            self.element_metadata = kwargs.get("element_metadata")

    rows = [
        _Row("button_click_tracking", "Button Click Tracking", "WARN", "https://example.com"),
        _Row("scroll_depth_tracking", "Scroll Depth Tracking", "WARN", "https://example.com"),
        _Row(
            "location_interaction_tracking",
            "Location Interaction Tracking",
            "PASS",
            "https://example.com",
            element_metadata={"interaction_kind": "location"},
        ),
    ]
    snapshot = build_weighted_audit_snapshot(_Audit(), rows)
    assert snapshot["total_scenarios"] == 1
    assert snapshot["passed_scenarios"] == 1
    assert snapshot["health_score"] == 100


def test_apply_heal_impact_to_audit_updates_scenario_statuses():
    class _Scenario:
        def __init__(self, scenario_id, scenario_title, status, source_url):
            self.scenario_id = scenario_id
            self.scenario_title = scenario_title
            self.status = status
            self.source_url = source_url

    class _Audit:
        def __init__(self):
            self.health_score = 0
            self.total_scenarios = 0
            self.passed_scenarios = 0
            self.failed_scenarios = 0
            self.warning_scenarios = 0
            self.overall_status = "FAIL"
            self.evidence_summary = {}
            self.technical_details = {}

    class _Db:
        def __init__(self, audit, scenarios):
            self._audit = audit
            self._scenarios = scenarios
            self.added = []

        def get(self, _model, audit_id):
            del audit_id
            return self._audit

        def exec(self, _query):
            class _Result:
                def __init__(self, rows):
                    self._rows = rows

                def all(self):
                    return self._rows

            return _Result(self._scenarios)

        def add(self, obj):
            self.added.append(obj)

    from core.heal.launch.core.impact import apply_heal_impact_to_audit

    audit = _Audit()
    scenarios = [
        _Scenario("adobe_launch", "Adobe Launch", "FAIL", "https://example.com"),
        _Scenario("rsid_detection", "RSID", "PASS", "https://example.com"),
    ]
    db = _Db(audit, scenarios)
    impact = apply_heal_impact_to_audit(
        db,
        1,
        [
            {
                "scenario_id": "adobe_launch",
                "source_url": "https://example.com",
                "verification_status": "verified",
                "after_status": "PASS",
            }
        ],
    )
    assert impact is not None
    assert scenarios[0].status == "PASS"
    assert audit.health_score == impact["after_health_score"]
    assert audit.evidence_summary["category_scores"]
    assert audit.technical_details["category_breakdown"]
    assert audit.technical_details["heal_impact"]["score_delta"] == impact["score_delta"]
