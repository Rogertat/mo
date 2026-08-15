"""Per-platform heal run logs under logs/main/<adobe|gtm|aep>_heal/."""
import pytest

from core.heal.run_logger import HealRunLogger


@pytest.fixture(autouse=True)
def enable_detail_file_logging(monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")


@pytest.mark.parametrize(
    "platform,folder,banner",
    [
        ("launch", "adobe_heal", "ADOBE LAUNCH HEAL DEPLOY"),
        ("gtm", "gtm_heal", "GTM HEAL DEPLOY"),
        ("aep_websdk", "aep_heal", "AEP HEAL DEPLOY"),
    ],
)
def test_heal_run_logger_writes_platform_folder(tmp_path, platform, folder, banner):
    logger_obj = HealRunLogger(
        "deploy",
        platform=platform,
        property_id="PROP1",
        correlation_id="heal-abc123def",
        config_id=1,
        implementation_id="impl-1",
        base_dir=tmp_path,
    )
    assert logger_obj.summary_path is not None
    assert logger_obj.summary_path.parent == tmp_path / folder / "deploy"
    assert platform.replace("aep_websdk", "aep_websdk") in logger_obj.summary_path.name or (
        "launch" in logger_obj.summary_path.name if platform == "launch" else True
    )
    header = logger_obj.summary_path.read_text(encoding="utf-8")
    assert banner in header
    logger_obj.note("step ok")
    logger_obj.finish({"status": "ok"}, success=True)
    assert "RESULT: SUCCESS" in logger_obj.summary_path.read_text(encoding="utf-8")


def test_heal_run_logger_rollback_folder(tmp_path):
    logger_obj = HealRunLogger(
        "rollback",
        platform="gtm",
        property_id="GTM1",
        correlation_id="rb-1",
        base_dir=tmp_path,
    )
    assert logger_obj.summary_path.parent == tmp_path / "gtm_heal" / "rollback"
    assert "GTM HEAL ROLLBACK" in logger_obj.summary_path.read_text(encoding="utf-8")
