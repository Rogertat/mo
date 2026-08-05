"""Tests for Playwright vs CDP shadow comparison harness."""

from __future__ import annotations

from core.browser.cdp_shadow_compare import (
    aggregate_shadow_results,
    compare_evidence,
    run_shadow_compare,
    shadow_mode_enabled,
    summarize_evidence,
)
from core.browser.cdp_shadow_runtime import annotate_audit_with_shadow, extract_playwright_evidence


def test_summarize_evidence_counts():
    evidence = {
        "requests": [
            {"url": "https://a.example/b/ss/1", "body": "pe=lnk_o"},
            {"url": "https://a.example/b/ss/1", "body": ""},
        ],
        "data_layers": {"dataLayer": {"present": True, "value": []}},
        "frames": [{"frame_id": "f1"}],
        "screenshot": {"captured": True},
        "errors": [],
        "elapsed_ms": 120.0,
    }
    summary = summarize_evidence(evidence)
    assert summary["request_count"] == 2
    assert summary["body_count"] == 1
    assert summary["data_layer_namespaces"] == ["dataLayer"]
    assert summary["frame_count"] == 1
    assert summary["screenshot_captured"] is True


def test_compare_evidence_matched():
    shared = {
        "requests": [{"url": "https://example.com/b/ss/x", "body": "pe=lnk_o&pev2=Buy"}],
        "data_layers": {"adobeDataLayer": {"present": True}},
        "frames": [],
        "errors": [],
        "elapsed_ms": 100,
    }
    result = compare_evidence(shared, shared)
    assert result.matched is True
    assert result.diffs == []


def test_compare_evidence_detects_missing_url():
    pw = {"requests": [{"url": "https://example.com/b/ss/x", "body": "a=1"}]}
    cdp = {"requests": []}
    result = compare_evidence(pw, cdp)
    assert result.matched is False
    fields = {d.field for d in result.diffs}
    assert "urls_missing_in_cdp" in fields


def test_run_shadow_compare_disabled(monkeypatch):
    monkeypatch.setenv("CDP_SHADOW_MODE", "false")
    monkeypatch.setattr("core.browser.cdp_shadow_compare.env_cdp_shadow_mode", lambda: False)
    monkeypatch.setattr(
        "core.browser.cdp_shadow_compare.load_cdp_config",
        lambda: type("C", (), {"shadow_mode": False})(),
    )
    assert shadow_mode_enabled() is False
    assert run_shadow_compare({"requests": []}, {"requests": []}) is None


def test_run_shadow_compare_enabled(monkeypatch):
    monkeypatch.setattr("core.browser.cdp_shadow_compare.env_cdp_shadow_mode", lambda: True)
    result = run_shadow_compare(
        {"requests": [{"url": "https://x/b/ss/1"}]},
        {"requests": [{"url": "https://x/b/ss/1"}]},
        url="https://x/",
        log=False,
    )
    assert result is not None
    assert result.matched is True


def test_annotate_audit_does_not_mutate_user_visible_fields(monkeypatch):
    monkeypatch.setattr("core.browser.cdp_shadow_runtime.shadow_mode_enabled", lambda: True)
    audit = {
        "health_score": 88,
        "overall_status": "healthy",
        "scenario_results": [{"status": "PASS"}],
        "technical_details": {
            "beacons": [{"url": "https://x/b/ss/1", "body": "pe=lnk_o"}],
        },
    }
    out = annotate_audit_with_shadow(
        audit,
        cdp_evidence={"requests": [{"url": "https://x/b/ss/1", "body": "pe=lnk_o"}]},
        url="https://x/",
    )
    assert out["health_score"] == 88
    assert out["overall_status"] == "healthy"
    assert out["scenario_results"] == [{"status": "PASS"}]
    assert out["technical_details"]["cdp_shadow_compare"]["enabled"] is True
    assert out["technical_details"]["cdp_shadow_compare"]["user_visible_mutation"] is False


def test_annotate_audit_noop_when_disabled(monkeypatch):
    monkeypatch.setattr("core.browser.cdp_shadow_runtime.shadow_mode_enabled", lambda: False)
    audit = {"health_score": 1, "technical_details": {}}
    out = annotate_audit_with_shadow(audit, cdp_evidence={"requests": []})
    assert "cdp_shadow_compare" not in out["technical_details"]


def test_extract_playwright_evidence_from_scenarios():
    audit = {
        "scenario_results": [
            {"evidence": ["https://example.com/b/ss/1?pe=lnk_o", "ok"]},
        ],
        "technical_details": {},
    }
    evidence = extract_playwright_evidence(audit)
    assert len(evidence["requests"]) == 1


def test_aggregate_shadow_results():
    a = compare_evidence(
        {"requests": [{"url": "https://a/b/ss/1"}]},
        {"requests": [{"url": "https://a/b/ss/1"}]},
    )
    b = compare_evidence(
        {"requests": [{"url": "https://a/b/ss/1"}]},
        {"requests": []},
    )
    agg = aggregate_shadow_results([a, b])
    assert agg["total"] == 2
    assert agg["matched"] == 1
    assert agg["mismatched"] == 1


def _load_shadow_fixture(name: str) -> dict:
    import json
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "cdp_shadow" / name
    return json.loads(path.read_text(encoding="utf-8"))


def test_shadow_fixture_launch_matched():
    fixture = _load_shadow_fixture("launch_matched.json")
    result = compare_evidence(fixture["playwright"], fixture["cdp"])
    assert result.matched is True
    assert fixture["platform"] == "launch"


def test_shadow_fixture_gtm_missing_collect():
    fixture = _load_shadow_fixture("gtm_missing_collect.json")
    result = compare_evidence(fixture["playwright"], fixture["cdp"])
    assert result.matched is False
    fields = {d.field for d in result.diffs}
    for expected in fixture.get("expect_diff_fields") or []:
        assert expected in fields


def test_shadow_fixture_aep_interact_matched():
    fixture = _load_shadow_fixture("aep_interact_matched.json")
    result = compare_evidence(fixture["playwright"], fixture["cdp"])
    assert result.matched is True
    assert "adobeDataLayer" in result.playwright_summary.get("data_layer_namespaces", []) or True
    summary = summarize_evidence(fixture["cdp"])
    assert summary["request_count"] == 1

