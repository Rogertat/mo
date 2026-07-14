"""Per-run AEP heal deploy/rollback logs.

The run logger writes a summary + details file per deploy/rollback under
logs/main/aep_heal/<kind>/ (or base_dir/aep_heal/<kind>/), and
LoggingTagsClient records every TagsClient call without changing engine
behavior. A logging failure must never break a run.

Files are created only when ENABLE_LOGS and INTERACTION_LOG are both true.
"""
import pytest

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.run_logger import AepHealRunLogger, LoggingTagsClient
from core.heal.aep.setup import run_aep_heal_fix, run_aep_heal_rollback
from core.platform.aep_websdk.tags_client import MockTagsClient


@pytest.fixture(autouse=True)
def enable_detail_file_logging(monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")


def _new_logger(tmp_path, kind="deploy"):
    return AepHealRunLogger(
        kind,
        property_id="PRtest123",
        correlation_id="heal-abc123def456",
        environment="development",
        environment_id="EN123",
        config_id=7,
        implementation_id="impl-1",
        base_dir=tmp_path,
    )


def test_logger_creates_both_files_in_the_kind_folder(tmp_path):
    logger_obj = _new_logger(tmp_path, "deploy")
    assert logger_obj.summary_path.parent == tmp_path / "aep_heal" / "deploy"
    assert logger_obj.summary_path.exists()
    assert logger_obj.details_path.exists()
    assert logger_obj.details_path.name.endswith("_details.txt")
    assert "aep_websdk" in logger_obj.summary_path.name

    rollback_logger = _new_logger(tmp_path, "rollback")
    assert rollback_logger.summary_path.parent == tmp_path / "aep_heal" / "rollback"

    header = logger_obj.summary_path.read_text(encoding="utf-8")
    assert "AEP HEAL DEPLOY" in header
    assert "PRtest123" in header
    assert "heal-abc123def456" in header


def test_logger_disabled_when_env_flags_false(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_LOGS", "false")
    logger_obj = _new_logger(tmp_path, "deploy")
    assert logger_obj._disabled is True
    assert logger_obj.summary_path is None
    assert list(tmp_path.rglob("*.txt")) == []


def test_full_deploy_run_is_readable_from_the_log(tmp_path):
    import asyncio

    logger_obj = _new_logger(tmp_path, "deploy")
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])
    client = LoggingTagsClient(MockTagsClient(property_id="PRtest123"), logger_obj)

    async def on_step(step_id, status, result=None):
        logger_obj.log_step(step_id, status, result)

    logger_obj.log_plan(plan)
    result = asyncio.run(
        run_aep_heal_fix(
            client, heal_plan=plan, manifest=manifest, property_id="PRtest123", on_step=on_step
        )
    )
    logger_obj.log_manifest(manifest)
    logger_obj.finish(result)

    summary = logger_obj.summary_path.read_text(encoding="utf-8")
    assert "tags client mode: MOCK" in summary
    assert "heal plan: 1 fix(es)" in summary
    assert "step extension: running" in summary
    assert "step library_build: completed" in summary
    assert "RESULT: SUCCESS" in summary

    details = logger_obj.details_path.read_text(encoding="utf-8")
    # Every Adobe operation is in the details file with its result.
    assert "find_websdk_extension" in details
    assert "create_xdm_data_element" in details
    assert "create_websdk_rule" in details
    assert "build_and_publish" in details
    assert "FINAL RESULT" in details


def test_rollback_run_logs_deletes(tmp_path):
    import asyncio

    logger_obj = _new_logger(tmp_path, "rollback")
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    raw_client = MockTagsClient(property_id="PRtest123")
    asyncio.run(
        run_aep_heal_fix(raw_client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    )

    client = LoggingTagsClient(raw_client, logger_obj)
    logger_obj.log_manifest(manifest, label="manifest to roll back")
    result = asyncio.run(
        run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")
    )
    logger_obj.finish(result, success=not result.get("errors"))

    summary = logger_obj.summary_path.read_text(encoding="utf-8")
    assert "manifest to roll back" in summary
    assert "RESULT: SUCCESS" in summary
    details = logger_obj.details_path.read_text(encoding="utf-8")
    assert "delete_resources" in details


async def test_logging_client_delegates_and_propagates_exceptions(tmp_path):
    logger_obj = _new_logger(tmp_path)

    class _Boom:
        is_mock = True

        async def create_websdk_rule(self, *args, **kwargs):
            raise RuntimeError("reactor said no")

        async def find_websdk_extension(self, property_id):
            return {"extension_id": "EX1"}

    client = LoggingTagsClient(_Boom(), logger_obj)
    assert client.is_mock is True

    ok = await client.find_websdk_extension("PR1")
    assert ok == {"extension_id": "EX1"}  # results pass through unchanged

    with pytest.raises(RuntimeError, match="reactor said no"):
        await client.create_websdk_rule("PR1", "rule")

    summary = logger_obj.summary_path.read_text(encoding="utf-8")
    assert "ADOBE CALL FAILED: create_websdk_rule" in summary
    details = logger_obj.details_path.read_text(encoding="utf-8")
    assert "EXCEPTION" in details and "reactor said no" in details


async def test_logger_failure_never_breaks_the_run(tmp_path):
    # Point the logger at an impossible base dir (a path under a FILE) — it must
    # disable itself silently and every call must be a harmless no-op.
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file, not dir", encoding="utf-8")
    logger_obj = AepHealRunLogger("deploy", property_id="PR1", base_dir=blocker)

    logger_obj.log_plan({"fixes": []})
    logger_obj.log_step("extension", "running")
    logger_obj.log_error("boom")
    logger_obj.finish({}, success=False)

    # And the wrapped client still works end-to-end.
    client = LoggingTagsClient(MockTagsClient(property_id="PR1"), logger_obj)
    result = await client.find_websdk_extension("PR1")
    assert result["extension_id"]
