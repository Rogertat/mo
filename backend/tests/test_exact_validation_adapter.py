from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.audit.aggregation.exact_validation_adapter import (
    adapt_runtime_evidence_to_validation_input,
    cdp_evidence_to_engine_shape,
    run_exact_validation_from_runtime,
)


def test_adapt_runtime_evidence_to_validation_input_builds_expected_page_shape():
    payload = adapt_runtime_evidence_to_validation_input(
        {
            "scenario_results": [
                {
                    "page_url": "https://example.com/",
                    "interaction_filter_key": "page_load",
                    "status": "PASS",
                    "title": "Homepage",
                },
                {
                    "page_url": "https://example.com/",
                    "interaction_filter_key": "form_start",
                    "status": "PASS",
                    "title": "Lead Form",
                },
            ],
            "discovered_interactions": [
                {
                    "page_url": "https://example.com/",
                    "discovery_id": "missing-1",
                    "title": "Pricing CTA",
                    "element": {"href": "/pricing", "text": "Pricing"},
                }
            ],
        }
    )
    page = payload["https://example.com/"]
    assert page["formtype"] == [{"Form": "Yes"}]
    assert page["console_data"][0]["event"] == "Page Load"
    assert page["console_data"][1]["event"] == "formStart"
    assert page["no_interaction_clicks"][0]["href"] == "/pricing"


def test_cdp_evidence_to_engine_shape_aliases_adapter():
    audit = {
        "scenario_results": [
            {
                "page_url": "https://example.com/",
                "interaction_filter_key": "page_load",
                "status": "PASS",
                "title": "Home",
            }
        ],
        "discovered_interactions": [],
    }
    assert cdp_evidence_to_engine_shape(audit) == adapt_runtime_evidence_to_validation_input(audit)


@pytest.mark.asyncio
async def test_run_exact_validation_from_runtime_uses_isolated_output_dir(monkeypatch, tmp_path):
    lock_events = []

    class FakeService:
        def __init__(self, log_capture=None, *, output_dir="output"):
            self.output_dir = output_dir

        async def validate_data(self, total_pages, scanned_pages, web_data, project_id):
            Path(self.output_dir).mkdir(parents=True, exist_ok=True)
            Path(self.output_dir, "summary_report.json").write_text("{}", encoding="utf-8")
            payload = json.loads(web_data)
            assert "https://example.com/" in payload
            return {"failed_pages": 0, "passed_pages": total_pages}

    monkeypatch.setattr(
        "core.audit.aggregation.exact_validation_adapter._begin_redis_validation_lock",
        lambda: lock_events.append("redis_begin") or True,
    )
    monkeypatch.setattr(
        "core.audit.aggregation.exact_validation_adapter._begin_validation_run",
        lambda: lock_events.append("local_begin") or True,
    )
    monkeypatch.setattr(
        "core.audit.aggregation.exact_validation_adapter._end_validation_run",
        lambda: lock_events.append("local_end"),
    )
    monkeypatch.setattr(
        "core.audit.aggregation.exact_validation_adapter._release_redis_validation_lock",
        lambda: lock_events.append("redis_end"),
    )

    out = await run_exact_validation_from_runtime(
        project_id=7,
        audit_data={
            "scenario_results": [
                {
                    "page_url": "https://example.com/",
                    "interaction_filter_key": "page_load",
                    "status": "PASS",
                    "title": "Homepage",
                }
            ]
        },
        service_cls=FakeService,
        output_dir=str(tmp_path / "validation-run-1"),
    )
    assert out["status"] == "passed"
    assert out["exact_validation_run"] is True
    assert (tmp_path / "validation-run-1" / "summary_report.json").exists()
    assert lock_events == ["redis_begin", "local_begin", "local_end", "redis_end"]
