from core.audit.logger import AuditLogger
from core.audit.step_tracker import (
    AuditStepTracker,
    STEP_BEACON_CAPTURE,
    STEP_DATA_LAYER_CAPTURE,
    STEP_PAGE_LOAD,
    STEP_VALIDATION,
    STATUS_FAILURE,
    STATUS_SKIPPED,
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


def test_summarize_interaction_detection_scroll_ran_with_subtype_only():
    summary = summarize_interaction_detection(
        scroll_subtype_scenarios=[{"scenario_id": "sticky_scroll_tracking", "status": "PASS"}],
    )
    assert summary["scroll_ran"] is True
    assert summary["scroll_subtype_probe_count"] == 1


def test_log_data_layer_capture_step_marks_failure_without_pushes():
    logger = AuditLogger("test-session-3", project_id=1)
    log_data_layer_capture_step(logger, "https://example.com", [], capture_required=True)
    failure_entries = [entry for entry in logger.logs if entry["data"].get("status") == STATUS_FAILURE]
    assert failure_entries


def test_log_data_layer_capture_step_skipped_when_not_required():
    logger = AuditLogger("test-session-3b", project_id=1)
    log_data_layer_capture_step(logger, "https://example.com", [], capture_required=False)
    skipped = [entry for entry in logger.logs if entry["data"].get("status") == STATUS_SKIPPED]
    assert skipped
    assert logger.step_tracker_for("https://example.com").build_manifest()["url"] == "https://example.com"


def test_log_interaction_detection_step_skipped_for_page_load_only_scope():
    from core.audit.interaction_scope import InteractionScopeRunner
    from core.audit.step_tracker import (
        STEP_INTERACTION_DETECTION,
        log_interaction_detection_step,
    )

    logger = AuditLogger("test-session-page-load", project_id=1)
    runner = InteractionScopeRunner(interaction_scope=["page_load"])
    log_interaction_detection_step(
        logger,
        "https://example.com",
        scope_runner=runner,
    )
    step_entries = [
        entry
        for entry in logger.logs
        if entry["data"].get("step") == STEP_INTERACTION_DETECTION
    ]
    assert step_entries
    assert step_entries[-1]["data"]["status"] == STATUS_SKIPPED
    failure_entries = [entry for entry in logger.logs if entry["data"].get("audit_step_failure")]
    assert not failure_entries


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
    assert logger.logs[-1]["level"] == "SUCCESS"


def test_log_validation_step_warning_when_scenarios_fail():
    logger = AuditLogger("test-session-4b", project_id=1)
    log_validation_step(
        logger,
        "https://example.com",
        health_score=40,
        total_scenarios=10,
        passed_scenarios=4,
        failed_scenarios=6,
        warning_scenarios=0,
        overall_status="WARN",
    )
    assert logger.logs[-1]["data"]["status"] == STATUS_SUCCESS
    assert logger.logs[-1]["level"] == "WARNING"
    failure_entries = [entry for entry in logger.logs if entry["data"].get("audit_step_failure")]
    assert not failure_entries


def test_parallel_url_step_trackers_remain_isolated():
    logger = AuditLogger("test-session-parallel", project_id=1)
    log_page_load_step(logger, "https://example.com/a", success=True)
    log_page_load_step(logger, "https://example.com/b", success=True)

    manifest_a = logger.step_tracker_for("https://example.com/a").build_manifest()
    manifest_b = logger.step_tracker_for("https://example.com/b").build_manifest()

    assert manifest_a["url"] == "https://example.com/a"
    assert manifest_b["url"] == "https://example.com/b"
    assert manifest_a["steps"][0]["url"] == "https://example.com/a"
    assert manifest_b["steps"][0]["url"] == "https://example.com/b"
