"""Tests for the per-run interaction-detection logs (summary + detail files)."""

import uuid

import pytest

from core.audit.logger import AuditLogger
from core.interaction.detection_logger import (
    InteractionDetectionRunLogger,
    end_interaction_detection_run,
    get_interaction_detection_run,
    get_run_for_logger,
    is_interaction_log_enabled,
    platform_label,
    start_interaction_detection_run,
)


@pytest.fixture(autouse=True)
def enable_interaction_log(monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")


def _new_session_id() -> str:
    return f"audit_{uuid.uuid4()}"


def _summary_files(tmp_path):
    return [
        f
        for f in tmp_path.rglob("*.txt")
        if f.is_file() and not f.name.endswith("_details.txt")
    ]


def _detail_files(tmp_path):
    return [f for f in tmp_path.rglob("*_details.txt") if f.is_file()]


def _read_summary(tmp_path) -> str:
    files = _summary_files(tmp_path)
    assert len(files) == 1, f"expected exactly one summary log, found {files}"
    return files[0].read_text(encoding="utf-8")


def _read_detail(tmp_path) -> str:
    files = _detail_files(tmp_path)
    assert len(files) == 1, f"expected exactly one detail log, found {files}"
    return files[0].read_text(encoding="utf-8")


def test_creates_timestamped_platform_file(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(
        sid,
        "aep_websdk",
        project_id=7,
        initial_url="https://www.ibm.com",
        base_dir=tmp_path,
    )
    try:
        assert run is not None
        files = _summary_files(tmp_path)
        assert len(files) == 1
        name = files[0].name
        assert "_aep_websdk_" in name
        # Timestamp prefix: YYYY-MM-DD_HH-MM-SS
        assert name[:4].isdigit() and name[4] == "-"

        content = files[0].read_text(encoding="utf-8")
        assert "INTERACTION DETECTION RUN" in content
        assert "AEP Web SDK" in content
        assert sid in content
        assert "Project   : 7" in content
        assert "https://www.ibm.com" in content
    finally:
        end_interaction_detection_run(sid)


def test_page_sections_stage_lines_and_results(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    try:
        run.url_start(
            "https://example.com",
            url_index=1,
            total_urls=2,
            engine_label="Adobe Launch audit engine",
        )
        run.stage("https://example.com", "cta_tracking", "completed", interaction_count=12)
        run.stage("https://example.com", "hover_probe", "skipped", skip_reason="not_scoped")
        run.stage("https://example.com", "form_tracking", "failed")
        run.url_result(
            "https://example.com",
            url_index=1,
            total_urls=2,
            overall_status="PASS",
            health_score=82,
            passed=40,
            failed=6,
            warning=3,
            total_scenarios=49,
        )

        content = _read_summary(tmp_path)
        assert "Page 1/2: https://example.com" in content
        assert "Engine: Adobe Launch audit engine" in content
        assert "cta_tracking: COMPLETED (12 interaction(s) found)" in content
        assert "hover_probe: SKIPPED (reason: not_scoped)" in content
        assert "form_tracking: FAILED" in content
        assert "Page 1/2 result: PASS - health 82% | 40 PASS / 6 FAIL / 3 WARN (49 scenarios)" in content
    finally:
        end_interaction_detection_run(sid)


def test_stage_duration_recorded_between_started_and_completed(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        run.stage("https://example.com", "cta_tracking", "started")
        run.stage("https://example.com", "cta_tracking", "completed", interaction_count=9)
        content = _read_summary(tmp_path)
        assert "cta_tracking: STARTED" in content
        # Duration suffix "in N.Ns" appears once the started event was seen.
        assert "cta_tracking: COMPLETED in 0." in content
    finally:
        end_interaction_detection_run(sid)


def test_url_result_error_line(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "gtm", base_dir=tmp_path)
    try:
        run.url_result(
            "https://example.com",
            url_index=2,
            total_urls=3,
            error="timeout waiting for page",
        )
        content = _read_summary(tmp_path)
        assert "Page 2/3 result: FAIL - could not analyze (timeout waiting for page)" in content
    finally:
        end_interaction_detection_run(sid)


def test_finalize_summary_and_unregister(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    ended = end_interaction_detection_run(
        sid,
        overall_status="PASS",
        health_score=82,
        total_scenarios=49,
        passed=40,
        failed=6,
        warnings=3,
    )
    assert ended is not None
    assert get_interaction_detection_run(sid) is None

    content = _read_summary(tmp_path)
    assert "RUN FINISHED" in content
    assert "Overall   : PASS  |  Health score: 82%" in content
    assert "Scenarios : 49 total - 40 PASS / 6 FAIL / 3 WARN" in content
    assert "duration" in content


def test_finalize_with_error_writes_run_failed(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    end_interaction_detection_run(sid, error="boom")
    content = _read_summary(tmp_path)
    assert "RUN FAILED" in content
    assert "Error     : boom" in content


def test_end_without_start_is_safe():
    assert end_interaction_detection_run(f"missing-{uuid.uuid4()}") is None
    assert get_interaction_detection_run(None) is None
    assert get_interaction_detection_run("") is None
    assert get_run_for_logger(None) is None


def test_disabled_when_interaction_log_env_false(monkeypatch, tmp_path):
    monkeypatch.setenv("INTERACTION_LOG", "false")
    assert is_interaction_log_enabled() is False

    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    assert run is None
    assert get_interaction_detection_run(sid) is None
    assert _summary_files(tmp_path) == []
    assert _detail_files(tmp_path) == []

    assert end_interaction_detection_run(sid, overall_status="PASS") is None


def test_disabled_when_enable_logs_env_false(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_LOGS", "false")
    monkeypatch.setenv("INTERACTION_LOG", "true")

    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    assert run is None
    assert _summary_files(tmp_path) == []


def test_writes_under_platform_crawl_folder(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "gtm", base_dir=tmp_path)
    try:
        assert run is not None
        assert run.file_path is not None
        assert run.file_path.parent.name == "gtm_crawl"
        assert (tmp_path / "gtm_crawl").is_dir()
    finally:
        end_interaction_detection_run(sid)


def test_unwritable_dir_disables_logging_without_raising(tmp_path):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("occupied", encoding="utf-8")
    sid = _new_session_id()
    # base_dir points at an existing FILE -> mkdir fails -> logger disables itself.
    run = start_interaction_detection_run(sid, "launch", base_dir=blocker)
    try:
        assert run is not None
        # None of these may raise even though nothing can be written.
        run.line("still alive")
        run.url_start("https://example.com", url_index=1, total_urls=1)
        run.stage("https://example.com", "discovery", "completed", interaction_count=1)
        run.interaction_attempt(url="https://example.com", stage="cta_tracking", label="x", outcome="ok")
        run.console_event("https://example.com", "error", "boom")
        run.detection_event({"event": "probe_crawl"})
        run.url_result("https://example.com", overall_status="PASS")
    finally:
        end_interaction_detection_run(sid)


def test_platform_labels():
    assert platform_label("aep_websdk") == "AEP Web SDK"
    assert platform_label("gtm") == "GTM / GA4"
    assert platform_label("launch") == "Adobe Launch / Analytics"
    assert platform_label("adobe_launch") == "Adobe Launch / Analytics"
    assert platform_label(None) == "Adobe Launch / Analytics"
    assert platform_label("something_else") == "something_else"


def test_short_session_id_in_filename(tmp_path):
    sid = "audit_323f3313-7335-402f-b8a6-1223ca9a3280"
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        assert run.file_path is not None
        # "audit_" prefix stripped, first 8 chars of the uuid kept.
        assert run.file_path.name.endswith("_323f3313.txt")
    finally:
        end_interaction_detection_run(sid)


def test_audit_logger_mirrors_pipeline_stage_events(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        # Bare AuditLogger instance: no file handlers / DB / websocket side effects.
        audit_logger = AuditLogger.__new__(AuditLogger)
        audit_logger.audit_session_id = sid

        audit_logger._mirror_to_interaction_detection_log(
            {
                "interaction_crawl": True,
                "event": "pipeline_stage",
                "url": "https://example.com",
                "stage": "interaction_probes",
                "status": "completed",
                "interaction_count": 5,
            }
        )
        # Non-crawl payloads are ignored.
        audit_logger._mirror_to_interaction_detection_log({"event": "other"})
        audit_logger._mirror_to_interaction_detection_log(None)

        content = _read_summary(tmp_path)
        assert "interaction_probes: COMPLETED (5 interaction(s) found)" in content
        assert "other" not in content
    finally:
        end_interaction_detection_run(sid)


# -- detail file -------------------------------------------------------------


def test_detail_file_created_lazily(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    # Header + finalize alone never touch the detail file.
    end_interaction_detection_run(sid, overall_status="PASS")
    assert _detail_files(tmp_path) == []


def test_interaction_attempt_written_to_detail(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        run.interaction_attempt(
            url="https://truist.com/",
            stage="cta_tracking",
            action="click",
            label="Open an account",
            index=3,
            outcome="failed",
            duration_s=3.24,
            selector="a.btn-primary",
            note="click_failed: Locator.click: Timeout 3000ms",
            interaction_type="button_click",
        )
        run.interaction_attempt(
            url="https://truist.com/",
            stage="cta_tracking",
            action="click",
            label="Sign in",
            index=4,
            outcome="ok",
            duration_s=2.0,
            tracking="1 AEP call(s), eventType=web.webinteraction.linkClicks -> verdict PASS",
            interaction_type="text_link",
        )
        content = _read_detail(tmp_path)
        assert "INTERACTION DETAIL LOG" in content
        assert (
            'ATTEMPT cta_tracking #3 [button_click] click "Open an account" '
            "-> FAILED in 3.2s"
        ) in content
        assert "selector: a.btn-primary" in content
        assert "note: click_failed: Locator.click: Timeout 3000ms" in content
        assert "tracking: NONE" in content
        assert 'ATTEMPT cta_tracking #4 [text_link] click "Sign in" -> OK in 2.0s' in content
        assert "eventType=web.webinteraction.linkClicks -> verdict PASS" in content
    finally:
        end_interaction_detection_run(sid)


def test_console_events_deduped(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        for _ in range(6):
            run.console_event("https://x.com", "error", "Refused to execute script (CSP)")
        run.console_event("https://x.com", "pageerror", "TypeError: foo is undefined")
        content = _read_detail(tmp_path)
        # Identical message capped at 3 lines, third marks suppression.
        assert content.count("Refused to execute script (CSP)") == 3
        assert "(further repeats suppressed)" in content
        assert "CONSOLE PAGEERROR: TypeError: foo is undefined" in content
    finally:
        end_interaction_detection_run(sid)


def test_detection_events_formatted(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        run.detection_event(
            {
                "event": "scope_plan",
                "scoped": True,
                "interaction_scope": ["button_click", "scroll"],
                "url": "https://x.com",
            }
        )
        run.detection_event(
            {"event": "collector_run", "collector": "button", "candidate_count": 14, "url": "https://x.com"}
        )
        run.detection_event(
            {
                "event": "discovery_summary",
                "total": 16,
                "classified": 15,
                "unclassified": 1,
                "by_subtype": [
                    {"subtype_key": "button_click", "count": 9},
                    {"subtype_key": "text_link", "count": 6},
                ],
                "url": "https://x.com",
            }
        )
        run.detection_event(
            {
                "event": "probe_crawl",
                "stage": "cta_tracking",
                "subtype_key": "button_click",
                "method": "interaction_inventory",
                "matched_count": 9,
                "probed_count": 9,
                "samples": [{"text": "Open an account", "selector": "a.btn"}],
                "url": "https://x.com",
            }
        )
        content = _read_detail(tmp_path)
        assert "SCOPE: scoped audit - only [button_click, scroll]" in content
        assert "DISCOVERY collector button: 14 candidate(s)" in content
        assert "DISCOVERY SUMMARY: total=16 classified=15 unclassified=1" in content
        assert "by subtype: button_click=9, text_link=6" in content
        assert "PROBE cta_tracking/button_click via interaction_inventory: matched=9 probed=9" in content
        assert 'sample: "Open an account" (a.btn)' in content
    finally:
        end_interaction_detection_run(sid)


def test_audit_logger_mirrors_crawl_events_to_detail(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        audit_logger = AuditLogger.__new__(AuditLogger)
        audit_logger.audit_session_id = sid
        audit_logger._mirror_to_interaction_detection_log(
            {
                "interaction_crawl": True,
                "event": "probe_crawl",
                "stage": "interaction_probes",
                "subtype_key": "dropdown",
                "method": "dom_locator",
                "matched_count": 2,
                "probed_count": 1,
                "url": "https://x.com",
            }
        )
        content = _read_detail(tmp_path)
        assert "PROBE interaction_probes/dropdown via dom_locator: matched=2 probed=1" in content
    finally:
        end_interaction_detection_run(sid)


def test_finalize_footer_written_to_detail_when_used(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    run.detail_line("something happened")
    end_interaction_detection_run(sid, overall_status="PASS", health_score=90)
    content = _read_detail(tmp_path)
    assert "something happened" in content
    assert "RUN FINISHED" in content


def test_get_run_for_logger_resolves_by_session(tmp_path):
    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    try:
        fake_logger = AuditLogger.__new__(AuditLogger)
        fake_logger.audit_session_id = sid
        assert get_run_for_logger(fake_logger) is run
    finally:
        end_interaction_detection_run(sid)


def test_direct_constructor_defaults_platform(tmp_path):
    run = InteractionDetectionRunLogger("sid-x", None, base_dir=tmp_path)
    assert run.audit_type == "launch"
    assert run.platform == "Adobe Launch / Analytics"


def test_page_interaction_rollup_covers_discovery_mapping_beacon_ui(tmp_path):
    from core.interaction.detection_logger import build_page_interaction_rollup_lines

    inventory = [
        {
            "interaction_filter_key": "button_click",
            "title": "Sign up",
            "discovery_source": "cdp_catalog",
            "element_metadata": {"control_label": "Sign up", "selector": "#signup"},
        }
    ]
    scenarios = [
        {
            "scenario_id": "cdp_aep_websdk_button_click",
            "scenario_title": "AEP Web SDK Button Click Tracking",
            "status": "PASS",
            "interaction_filter_key": "button_click",
            "element_metadata": {"control_label": "Sign up"},
            "evidence_window": {
                "matched": True,
                "observed_reason": "matched_platform_beacon",
            },
        },
        {
            "scenario_id": "cdp_aep_websdk_hamburger_menu",
            "scenario_title": "AEP Web SDK Hamburger menu Tracking",
            "status": "INFO",
            "interaction_filter_key": "hamburger_menu",
            "gap_code": "interaction_not_on_page",
            "details": "No matching control on this page.",
        },
        {
            "scenario_id": "cdp_aep_websdk_card_click",
            "scenario_title": "AEP Web SDK Card Click Tracking",
            "status": "FAIL",
            "interaction_filter_key": "card_click",
            "element_metadata": {"control_label": "Apply Now"},
            "gap_code": "missing_datalayer",
            "evidence_window": {
                "matched": False,
                "not_observed_reason": "no_qualifying_beacon",
            },
            "details": "Expected tracking not observed.",
        },
    ]
    summary, detail = build_page_interaction_rollup_lines(
        "https://example.com/",
        inventory=inventory,
        scenarios=scenarios,
        stamp="12:00:00",
    )
    summary_text = "\n".join(summary)
    detail_text = "\n".join(detail)
    assert "INTERACTION ROLLUP" in summary_text
    assert "discovered=1" in summary_text
    assert "ui_scenarios=3" in summary_text
    assert "mapped_ok=1" in summary_text
    assert "skipped=1" in summary_text
    assert "failed=1" in summary_text
    assert "UI INTERACTIONS" in summary_text
    assert "DISCOVERED INTERACTIONS" in detail_text
    assert "MAPPING TO SUPPORTED INTERACTIONS" in detail_text
    assert "BEACON + OUTCOME" in detail_text
    assert 'beacon=YES (matched_platform_beacon)' in detail_text
    assert "[SKIPPED]" in detail_text
    assert "[FAILED]" in detail_text
    assert "interaction_not_on_page" in detail_text

    sid = _new_session_id()
    run = start_interaction_detection_run(sid, "aep_websdk", base_dir=tmp_path)
    try:
        run.page_interaction_rollup(
            "https://example.com/",
            inventory=inventory,
            scenarios=scenarios,
        )
    finally:
        end_interaction_detection_run(sid)
    assert "INTERACTION ROLLUP" in _read_summary(tmp_path)
    assert "DISCOVERED INTERACTIONS" in _read_detail(tmp_path)
