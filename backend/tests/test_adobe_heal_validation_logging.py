import logging

from services.launch_auto_heal.core.validation_logging import log_heal_validation_result


def test_log_heal_validation_result_writes_failed_checks(caplog, monkeypatch):
    # logging_config._configure_heal_validation_logging() (run when the app is imported
    # elsewhere in the suite) sets propagate=False on "heal.validation" when ENABLE_LOGS
    # is off, attaching its own console handler instead. caplog captures via a root
    # handler, so re-enable propagation for the duration of this test.
    monkeypatch.setattr(logging.getLogger("heal.validation"), "propagate", True)
    caplog.set_level(logging.WARNING, logger="heal.validation")

    summary = log_heal_validation_result(
        project_id=385,
        original_audit_id=42,
        heal_url="https://example.com",
        goals_loaded=True,
        goals_configured=False,
        goals_auto_selectable=False,
        checks=[
            {
                "id": "data_layer_values_missing",
                "label": "Required data layer values (Define Goals)",
                "passed": False,
                "message": "No Define Goals are available for this project.",
            },
            {
                "id": "launch_script_missing",
                "label": "Adobe Launch script on website",
                "passed": True,
                "message": "Launch detected.",
            },
        ],
    )

    assert summary["failed_count"] == 1
    assert "data_layer_values_missing" in summary["failed_check_ids"]
    messages = " ".join(record.message for record in caplog.records)
    assert "HEAL_VALIDATION_FAILED" in messages
    assert "HEAL_VALIDATION_BLOCKER" in messages
    assert "data_layer_values_missing" in messages
    assert "No Define Goals are available" in messages
