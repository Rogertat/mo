import logging
import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

import monitoring.logging_config as logging_config


@pytest.fixture(autouse=True)
def reset_logging_state():
    """Reset logging between tests."""
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()
    logging.disable(logging.NOTSET)
    logging_config._current_run_log_path = None
    logging_config._current_celery_log_path = None
    logging_config._celery_file_handler = None
    yield
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()
    logging.disable(logging.NOTSET)
    logging_config._current_run_log_path = None
    logging_config._current_celery_log_path = None
    logging_config._celery_file_handler = None


@pytest.fixture
def temp_logs_dir(monkeypatch):
    temp_dir = Path(tempfile.mkdtemp())
    monkeypatch.chdir(temp_dir)
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_is_logs_enabled_defaults_to_false(monkeypatch):
    monkeypatch.delenv("ENABLE_LOGS", raising=False)
    assert logging_config.is_logs_enabled() is False


@pytest.mark.parametrize("value", ["true", "True", "1", "yes", "YES"])
def test_is_logs_enabled_truthy_values(monkeypatch, value):
    monkeypatch.setenv("ENABLE_LOGS", value)
    assert logging_config.is_logs_enabled() is True


def test_logs_disabled_produces_no_output(temp_logs_dir, monkeypatch, capsys):
    monkeypatch.setenv("ENABLE_LOGS", "false")
    logging_config.setup_application_logging()

    logger = logging.getLogger("core.deploy.orchestrator")
    logger.info("Found 1 KPI categories in goal 1")

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
    assert logging_config.get_current_run_log_path() is None
    assert list((temp_logs_dir / "main").glob("application_*.log")) == []


def test_logs_enabled_writes_console_and_file(temp_logs_dir, monkeypatch, capsys):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    logging_config.setup_application_logging()

    logger = logging.getLogger("core.deploy.orchestrator")
    message = "Found 1 KPI categories in goal 1"
    logger.info(message)

    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "core.deploy.orchestrator" in combined
    assert message in combined

    log_path = logging_config.get_current_run_log_path()
    assert log_path is not None
    assert log_path.parent.name == "main"
    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8")
    assert "core.deploy.orchestrator" in content
    assert message in content
    assert " - INFO - " in content


def test_each_startup_creates_new_log_file(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")

    logging_config.setup_application_logging()
    first_path = logging_config.get_current_run_log_path()
    logging.getLogger("test").info("first run")

    for handler in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(handler)
        handler.close()

    with patch("monitoring.logging_config.datetime") as mock_dt:
        mock_dt.now.return_value.strftime.return_value = "20260618_999999"
        logging_config.setup_application_logging()
        second_path = logging_config.get_current_run_log_path()

    assert first_path != second_path
    assert first_path.parent.name == "main"
    assert first_path.name.startswith("application_")
    assert second_path.name == "application_20260618_999999.log"


def test_response_logging_uses_main_and_skips_adobe_container(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    logging_config.setup_response_logging()

    log_path = logging_config.get_current_run_log_path()
    assert log_path is not None
    assert log_path.parent.name == "main"
    assert log_path.name.startswith("application_")
    assert log_path.exists()
    assert not (temp_logs_dir / "adobe_aep_integration").exists()
    assert not (temp_logs_dir / "responses").exists()


def test_response_logging_does_not_override_existing_run_log(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    logging_config.setup_application_logging()
    first_path = logging_config.get_current_run_log_path()

    logging_config.setup_response_logging()
    assert logging_config.get_current_run_log_path() == first_path
    assert not (temp_logs_dir / "adobe_aep_integration").exists()


def test_response_logging_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_RESPONSE_LOGS", raising=False)
    assert logging_config.is_response_logging_enabled() is False


@pytest.mark.parametrize("value", ["true", "1", "yes"])
def test_response_logging_truthy_values(monkeypatch, value):
    monkeypatch.setenv("ENABLE_RESPONSE_LOGS", value)
    assert logging_config.is_response_logging_enabled() is True


def test_detail_file_logging_requires_both_env_flags(monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "false")
    monkeypatch.setenv("INTERACTION_LOG", "false")
    assert logging_config.is_detail_file_logging_enabled() is False

    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "false")
    assert logging_config.is_detail_file_logging_enabled() is False

    monkeypatch.setenv("ENABLE_LOGS", "false")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    assert logging_config.is_detail_file_logging_enabled() is False

    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    assert logging_config.is_detail_file_logging_enabled() is True


def test_crawl_and_auto_heal_dirs_live_under_main(temp_logs_dir):
    adobe = logging_config.get_crawl_logs_dir("launch")
    gtm = logging_config.get_crawl_logs_dir("gtm")
    aep = logging_config.get_crawl_logs_dir("aep_websdk")
    heal = logging_config.get_auto_heal_logs_dir("deploy")
    adobe_heal = logging_config.get_heal_logs_dir("launch", kind="deploy")
    gtm_heal = logging_config.get_heal_logs_dir("gtm", kind="rollback")
    aep_heal = logging_config.get_heal_logs_dir("aep_websdk", kind="deploy")

    assert adobe.resolve() == (temp_logs_dir / "logs" / "main" / "adobe_crawl").resolve()
    assert gtm.resolve() == (temp_logs_dir / "logs" / "main" / "gtm_crawl").resolve()
    assert aep.resolve() == (temp_logs_dir / "logs" / "main" / "aep_crawl").resolve()
    assert heal.resolve() == (temp_logs_dir / "logs" / "main" / "aep_heal" / "deploy").resolve()
    assert adobe_heal.resolve() == (temp_logs_dir / "logs" / "main" / "adobe_heal" / "deploy").resolve()
    assert gtm_heal.resolve() == (temp_logs_dir / "logs" / "main" / "gtm_heal" / "rollback").resolve()
    assert aep_heal.resolve() == (temp_logs_dir / "logs" / "main" / "aep_heal" / "deploy").resolve()


def test_ensure_platform_log_folders_creates_crawl_and_heal_tree(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    logging_config.setup_application_logging()
    main = temp_logs_dir / "logs" / "main"
    for crawl in ("adobe_crawl", "gtm_crawl", "aep_crawl"):
        assert (main / crawl).is_dir()
    for heal in ("adobe_heal", "gtm_heal", "aep_heal"):
        assert (main / heal / "deploy").is_dir()
        assert (main / heal / "rollback").is_dir()


def test_celery_logging_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_CELERY_LOGS", raising=False)
    assert logging_config.is_celery_logging_enabled() is False


@pytest.mark.parametrize("value", ["true", "1", "yes"])
def test_celery_logging_truthy_values(monkeypatch, value):
    monkeypatch.setenv("ENABLE_CELERY_LOGS", value)
    assert logging_config.is_celery_logging_enabled() is True


def test_celery_logging_disabled_creates_no_file(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_CELERY_LOGS", "false")
    path = logging_config.attach_celery_file_handler(logging.getLogger("celery.test"))
    assert path is None
    assert logging_config.get_current_celery_log_path() is None
    assert not (temp_logs_dir / "logs" / "celery").exists()


def test_celery_logging_enabled_writes_under_logs_celery(temp_logs_dir, monkeypatch):
    monkeypatch.setenv("ENABLE_CELERY_LOGS", "true")
    logger = logging.getLogger("celery.test")
    path = logging_config.attach_celery_file_handler(logger)
    assert path is not None
    assert path.parent.name == "celery"
    assert path.name.startswith("celery_")
    assert path.exists()

    logger.info("page worker ready")
    content = path.read_text(encoding="utf-8")
    assert "page worker ready" in content

    # Idempotent: second attach reuses the same handler/file
    again = logging_config.attach_celery_file_handler(logging.getLogger("celery.task"))
    assert again == path
