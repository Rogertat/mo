"""Tests for AuditLogger message formatting and structured data."""

from __future__ import annotations

from services.audit_logger import AuditLogger


def test_info_accepts_percent_format_positional_args():
    logger = AuditLogger(audit_session_id="test-session")
    logger.info(
        "Interaction discovery on %s: total=%s classified=%s unclassified=%s",
        "https://example.com/",
        4,
        3,
        1,
    )
    assert logger.logs[-1]["message"] == (
        "Interaction discovery on https://example.com/: total=4 classified=3 unclassified=1"
    )


def test_info_accepts_message_plus_data_dict():
    logger = AuditLogger(audit_session_id="test-session")
    payload = {"scenario_id": "button_click_tracking", "data_layer_audit": True}
    logger.info("Data Layer Event Not Found:", payload)
    assert logger.logs[-1]["message"] == "Data Layer Event Not Found:"
    assert logger.logs[-1]["data"] == payload


def test_info_accepts_keyword_data_with_format_args():
    logger = AuditLogger(audit_session_id="test-session")
    logger.info("Loaded %s proxies", 3, data={"proxy_enabled": True})
    assert logger.logs[-1]["message"] == "Loaded 3 proxies"
    assert logger.logs[-1]["data"] == {"proxy_enabled": True}


def test_error_and_warning_support_percent_formatting():
    logger = AuditLogger(audit_session_id="test-session")
    logger.error("Batch %s timed out after %s seconds", 2, 300)
    logger.warning("Partial results: %s/%s interactions completed", 5, 10)
    assert logger.logs[0]["message"] == "Batch 2 timed out after 300 seconds"
    assert logger.logs[1]["message"] == "Partial results: 5/10 interactions completed"
