import logging

from core.heal.launch.core.status_logging import (
    log_heal_runtime_proof_result,
    log_heal_verification_persisted,
)


def test_log_heal_verification_persisted_writes_failed_rows(caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("heal.status"), "propagate", True)
    caplog.set_level(logging.WARNING, logger="heal.status")

    summary = log_heal_verification_persisted(
        project_id=560,
        config_id=97,
        implementation_id="adobe_impl_97_1784636828",
        original_audit_id=596,
        verification_audit_id=597,
        before_health_score=22,
        after_health_score=44,
        score_delta=22,
        row_results=[
            {
                "storage_key": "https://xerabank.xerago.com/about.html::dropdown::products",
                "scenario_id": "dropdown_menus",
                "before_status": "FAIL",
                "after_status": "PASS",
                "verification_status": "failed",
                "analytics_proof": {
                    "network_beacon": False,
                    "data_layer_runtime": True,
                },
            },
            {
                "storage_key": "https://xerabank.xerago.com/about.html::dropdown::help",
                "scenario_id": "dropdown_menus",
                "before_status": "FAIL",
                "after_status": "PASS",
                "verification_status": "verified",
            },
        ],
    )

    assert summary["failed"] == 1
    assert summary["verified"] == 1
    messages = " ".join(record.message for record in caplog.records)
    assert "HEAL_VERIFY_PERSISTED" in messages
    assert "HEAL_VERIFY_ROW" in messages
    assert "verification_status='failed'" in messages or 'verification_status="failed"' in messages
    assert "dropdown_menus" in messages


def test_log_heal_runtime_proof_result_writes_proof_layers(caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("heal.status"), "propagate", True)
    caplog.set_level(logging.WARNING, logger="heal.status")

    summary = log_heal_runtime_proof_result(
        project_id=560,
        original_audit_id=596,
        heal_url="https://xerabank.xerago.com/about.html",
        skipped=False,
        row_results={
            "https://xerabank.xerago.com/about.html::dropdown::products": {
                "storage_key": "https://xerabank.xerago.com/about.html::dropdown::products",
                "scenario_id": "dropdown_menus",
                "proof_status": "failed",
                "layers": {
                    "data_layer_runtime": True,
                    "network_beacon": False,
                    "payload_mapping": True,
                },
                "errors": ["Expected 1 beacon, observed 2"],
                "beacon_urls": ["https://example.com/b/ss/1", "https://example.com/b/ss/2"],
            }
        },
    )

    assert summary["failed"] == 1
    messages = " ".join(record.message for record in caplog.records)
    assert "HEAL_PROOF_SUMMARY" in messages
    assert "HEAL_PROOF_ROW" in messages
    assert "network_beacon" in messages
    assert "Expected 1 beacon, observed 2" in messages


def test_log_heal_runtime_proof_result_writes_skipped_reason(caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("heal.status"), "propagate", True)
    caplog.set_level(logging.WARNING, logger="heal.status")

    summary = log_heal_runtime_proof_result(
        project_id=560,
        heal_url="https://xerabank.xerago.com/about.html",
        skipped=True,
        reason="library_build_skipped",
        row_results={},
    )

    assert summary["skipped"] is True
    messages = " ".join(record.message for record in caplog.records)
    assert "HEAL_PROOF_SKIPPED" in messages
    assert "library_build_skipped" in messages
