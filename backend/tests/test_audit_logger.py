"""Tests for AuditLogger message formatting and structured data."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest

from core.audit.logger import AuditLogger


@pytest.fixture
def temp_cwd(monkeypatch):
    temp_dir = Path(tempfile.mkdtemp())
    monkeypatch.chdir(temp_dir)
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_info_accepts_percent_format_positional_args(temp_cwd):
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


def test_info_accepts_message_plus_data_dict(temp_cwd):
    logger = AuditLogger(audit_session_id="test-session")
    payload = {"scenario_id": "button_click_tracking", "data_layer_audit": True}
    logger.info("Data Layer Event Not Found:", payload)
    assert logger.logs[-1]["message"] == "Data Layer Event Not Found:"
    assert logger.logs[-1]["data"] == payload


def test_info_accepts_keyword_data_with_format_args(temp_cwd):
    logger = AuditLogger(audit_session_id="test-session")
    logger.info("Loaded %s proxies", 3, data={"proxy_enabled": True})
    assert logger.logs[-1]["message"] == "Loaded 3 proxies"
    assert logger.logs[-1]["data"] == {"proxy_enabled": True}


def test_error_and_warning_support_percent_formatting(temp_cwd):
    logger = AuditLogger(audit_session_id="test-session")
    logger.error("Batch %s timed out after %s seconds", 2, 300)
    logger.warning("Partial results: %s/%s interactions completed", 5, 10)
    assert logger.logs[0]["message"] == "Batch 2 timed out after 300 seconds"
    assert logger.logs[1]["message"] == "Partial results: 5/10 interactions completed"


@pytest.mark.parametrize(
    "audit_type,folder",
    [
        ("launch", "adobe_crawl"),
        ("gtm", "gtm_crawl"),
        ("aep_websdk", "aep_crawl"),
    ],
)
def test_audit_logger_writes_under_platform_crawl_folder(
    temp_cwd, audit_type, folder, monkeypatch
):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    logger = AuditLogger(audit_session_id=f"sess-{audit_type}", audit_type=audit_type)
    logger.info("hello")
    assert logger.log_file_path is not None
    assert logger.log_file_path.parent.name == folder
    assert (temp_cwd / "logs" / "main" / folder).is_dir()
    assert logger.log_file_path.exists()
    assert "hello" in logger.log_file_path.read_text(encoding="utf-8")


def test_audit_logger_skips_crawl_file_when_interaction_log_off(temp_cwd, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "false")
    logger = AuditLogger(audit_session_id="sess-gated", audit_type="gtm")
    logger.info("no file")
    assert logger.log_file_path is None
    crawl = temp_cwd / "logs" / "main" / "gtm_crawl"
    if crawl.is_dir():
        assert list(crawl.glob("audit_*.txt")) == []
