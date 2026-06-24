from services.audit_logger import AuditLogger
from services.audit_step_tracker import (
    AuditStepTracker,
    STEP_BEACON_CAPTURE,
    STEP_PAGE_LOAD,
    STEP_VALIDATION,
    STATUS_FAILURE,
    STATUS_SUCCESS,
    log_beacon_capture_step,
    log_data_layer_capture_step,
    log_page_load_step,
    log_validation_step,
    sample_beacon_urls,
    sample_data_layer_pushes,
    summarize_interaction_detection,
)


def test_sample_beacon_urls_trims_and_limits():
    urls = [f"https://example.com/b/ss/?v={i}" for i in range(10)]
    samples = sample_beacon_urls(urls, max_items=2)
    assert len(samples) == 2


def test_sample_data_layer_pushes_returns_trimmed_dicts():
    pushes = [{"event": f"evt-{i}", "payload": "x" * 500} for i in range(5)]
    samples = sample_data_layer_pushes(pushes, max_items=2)
    assert len(samples) == 2
    assert len(str(samples[0]["payload"])) <= 300


def test_tracker_records_last_successful_step():
    tracker = AuditStepTracker()
    tracker.set_url("https://example.com")
    tracker.record_step(STEP_PAGE_LOAD, status=STATUS_SUCCESS)
    tracker.record_step(STEP_BEACON_CAPTURE, status=STATUS_SUCCESS)
    tracker.record_step(STEP_VALIDATION, status=STATUS_FAILURE, reason="scenario failed")

    context = tracker.build_failure_context(
        STEP_VALIDATION,
        reason="scenario failed",
        evidence={"failed_scenarios": 2},
    )
    assert context["last_successful_step"] == STEP_BEACON_CAPTURE
    assert context["failing_step"] == STEP_VALIDATION
    assert context["failure_reason"] == "scenario failed"
    assert context["captured_evidence"]["failed_scenarios"] == 2


def test_audit_logger_log_audit_step_emits_structured_data():
    logger = AuditLogger("test-session", project_id=1)
    logger.set_current_url("https://example.com/home")
    logger.log_audit_step(
        STEP_PAGE_LOAD,
        status=STATUS_SUCCESS,
        payload_samples={"final_url": "https://example.com/home"},
    )
    assert logger.logs
    last = logger.logs[-1]
    assert last["data"]["audit_step"] is True
    assert last["data"]["step"] == STEP_PAGE_LOAD
    assert last["data"]["status"] == STATUS_SUCCESS


def test_audit_logger_log_flow_failure_includes_context():
    logger = AuditLogger("test-session-2", project_id=1)
    logger.set_current_url("https://example.com")
    log_page_load_step(logger, "https://example.com", success=True)
    context = logger.log_flow_failure(
        STEP_VALIDATION,
        reason="engine crashed",
        evidence={"exception_type": "RuntimeError"},
        url="https://example.com",
    )
    assert context["last_successful_step"] == STEP_PAGE_LOAD
    assert context["failing_step"] == STEP_VALIDATION
    failure_logs = [entry for entry in logger.logs if entry["data"].get("audit_flow_failure")]
    assert failure_logs


def test_summarize_interaction_detection_counts_probes():
    summary = summarize_interaction_detection(
        cta_results={"total_interactions": 3, "successful_interactions": 2, "failed_interactions": 1},
        probe_scenarios=[{"scenario_id": "hover"}],
    )
    assert summary["cta_total_interactions"] == 3
    assert summary["probe_count"] == 1


def test_log_data_layer_capture_step_marks_failure_without_pushes():
    logger = AuditLogger("test-session-3", project_id=1)
    log_data_layer_capture_step(logger, "https://example.com", [])
    failure_entries = [entry for entry in logger.logs if entry["data"].get("status") == STATUS_FAILURE]
    assert failure_entries


def test_log_validation_step_success_when_no_failures():
    logger = AuditLogger("test-session-4", project_id=1)
    log_validation_step(
        logger,
        "https://example.com",
        health_score=90,
        total_scenarios=5,
        passed_scenarios=5,
        failed_scenarios=0,
        warning_scenarios=0,
        overall_status="COMPLETED",
    )
    assert logger.logs[-1]["data"]["status"] == STATUS_SUCCESS
