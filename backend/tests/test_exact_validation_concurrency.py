"""TS-3 ExactValidation concurrency safety tests."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from core.validate.contract_checker import ExactValidationService
from core.validate.exact_validation_result import ExactValidationResult


def _web_data_for_url(url: str, issue: str) -> str:
    return json.dumps(
        {
            url: {
                "formtype": [{"Form": "No"}],
                "console_data": [],
                "event_name_tracking": [],
            }
        }
    )


class TestExactValidationConcurrency:
    def test_in_memory_mode_writes_no_shared_files(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        service = ExactValidationService(
            audit_session_id="audit-a",
            write_output_files=False,
        )
        service.negative_log = [{"url": "https://a.example", "issue": "issue-a"}]
        service._generate_exact_summary(1, 1, 1)

        assert (tmp_path / "output").exists() is False
        assert isinstance(service.last_result, ExactValidationResult)
        assert service.last_result.issues_count == 1
        assert service.last_result.output_paths is None

    def test_audit_scoped_output_directories_do_not_collide(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        barrier = threading.Barrier(2)
        results: dict[str, ExactValidationResult] = {}

        def _run(session_id: str, issue: str) -> None:
            service = ExactValidationService(
                audit_session_id=session_id,
                write_output_files=True,
            )
            service.negative_log = [
                {"url": f"https://{session_id}.example", "issue": issue}
            ]
            barrier.wait()
            service._generate_exact_summary(1, 1, 1)
            assert service.last_result is not None
            results[session_id] = service.last_result

        t1 = threading.Thread(target=_run, args=("audit-one", "issue-one"))
        t2 = threading.Thread(target=_run, args=("audit-two", "issue-two"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        path_one = Path(results["audit-one"].output_paths["error_log"])
        path_two = Path(results["audit-two"].output_paths["error_log"])
        assert path_one != path_two
        assert path_one.parent.name == "audit-one"
        assert path_two.parent.name == "audit-two"

        data_one = json.loads(path_one.read_text(encoding="utf-8"))
        data_two = json.loads(path_two.read_text(encoding="utf-8"))
        assert "issue-one" in str(data_one)
        assert "issue-two" in str(data_two)
        assert "issue-two" not in str(data_one)
        assert "issue-one" not in str(data_two)

    def test_legacy_shared_output_uses_lock(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        service = ExactValidationService(write_output_files=True)
        service.negative_log = [{"url": "https://legacy.example", "issue": "legacy-issue"}]
        service._generate_exact_summary(2, 2, 2)

        summary_path = tmp_path / "output" / "summary_report.json"
        error_path = tmp_path / "output" / "final_Error_log1.json"
        assert summary_path.is_file()
        assert error_path.is_file()
        assert service.last_result is not None
        assert service.last_result.failed_pages == 1

    @pytest.mark.asyncio
    async def test_run_exact_validation_returns_structured_result(self, monkeypatch):
        from core.validate.orchestrator import run_exact_validation

        async def _fake_validate(self, total_pages, scanned_pages, web_data, project_id):
            self.negative_log = [{"url": "https://x.example", "issue": "missing"}]
            return self._generate_exact_summary(total_pages, scanned_pages, total_pages)

        monkeypatch.setattr(ExactValidationService, "validate_data", _fake_validate)
        result = await run_exact_validation(
            1,
            _web_data_for_url("https://x.example", "missing"),
            audit_session_id="tag-scan-123",
            write_output_files=False,
        )
        assert result.issues_count == 1
        assert result.audit_session_id == "tag-scan-123"
        assert result.exact_validation_pass is False
