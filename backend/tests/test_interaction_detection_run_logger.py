"""Tests for the per-run interaction-detection log file (logs/interaction_detection/)."""

import uuid

from services.audit_logger import AuditLogger
from services.interaction_detection_logger import (
    InteractionDetectionRunLogger,
    end_interaction_detection_run,
    get_interaction_detection_run,
    platform_label,
    start_interaction_detection_run,
)


def _new_session_id() -> str:
    return f"audit_{uuid.uuid4()}"


def _read_single_log(tmp_path) -> str:
    files = list(tmp_path.glob("*.txt"))
    assert len(files) == 1, f"expected exactly one run log, found {files}"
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
        files = list(tmp_path.glob("*.txt"))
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

        content = _read_single_log(tmp_path)
        assert "Page 1/2: https://example.com" in content
        assert "Engine: Adobe Launch audit engine" in content
        assert "cta_tracking: COMPLETED (12 interaction(s) found)" in content
        assert "hover_probe: SKIPPED (reason: not_scoped)" in content
        assert "form_tracking: FAILED" in content
        assert "Page 1/2 result: PASS - health 82% | 40 PASS / 6 FAIL / 3 WARN (49 scenarios)" in content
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
        content = _read_single_log(tmp_path)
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

    content = _read_single_log(tmp_path)
    assert "RUN FINISHED" in content
    assert "Overall   : PASS  |  Health score: 82%" in content
    assert "Scenarios : 49 total - 40 PASS / 6 FAIL / 3 WARN" in content
    assert "duration" in content


def test_finalize_with_error_writes_run_failed(tmp_path):
    sid = _new_session_id()
    start_interaction_detection_run(sid, "launch", base_dir=tmp_path)
    end_interaction_detection_run(sid, error="boom")
    content = _read_single_log(tmp_path)
    assert "RUN FAILED" in content
    assert "Error     : boom" in content


def test_end_without_start_is_safe():
    assert end_interaction_detection_run(f"missing-{uuid.uuid4()}") is None
    assert get_interaction_detection_run(None) is None
    assert get_interaction_detection_run("") is None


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
        # Non-pipeline payloads are ignored.
        audit_logger._mirror_to_interaction_detection_log({"event": "other"})
        audit_logger._mirror_to_interaction_detection_log(None)

        content = _read_single_log(tmp_path)
        assert "interaction_probes: COMPLETED (5 interaction(s) found)" in content
        assert "other" not in content
    finally:
        end_interaction_detection_run(sid)


def test_direct_constructor_defaults_platform(tmp_path):
    run = InteractionDetectionRunLogger("sid-x", None, base_dir=tmp_path)
    assert run.audit_type == "launch"
    assert run.platform == "Adobe Launch / Analytics"
