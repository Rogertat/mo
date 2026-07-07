"""Regression-proofing for the audit report download / Excel export (WBS 1.0).

The report-download path had no direct test. These characterization tests lock in
the existing behaviour of the pure (DB-free) export helpers and prove a real,
loadable .xlsx is produced — without rebuilding anything.
"""

import io
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from services.audit_excel_export import (
    AEP_CTA_DUPLICATE_WARN_IMPACT,
    DEFAULT_IMPACT,
    EXCEL_EXCLUDED_AEP_SCENARIO_IDS,
    PASS_IMPACT,
    _get_impact,
    _get_pages_by_url,
    _normalize_url,
    _status_display_label,
    build_export_data,
    write_xlsx_to_buffer,
)


# --------------------------------------------------------------------------- #
# _get_impact
# --------------------------------------------------------------------------- #
def test_impact_pass_is_no_impact():
    assert _get_impact("adobe_analytics_beacons", "PASS") == PASS_IMPACT


def test_impact_exact_map_hit():
    assert "Insight Blackout" in _get_impact("adobe_analytics_beacons", "FAIL")


def test_impact_aep_cta_duplicate_warn():
    out = _get_impact("aep_cta_click", "WARN", recommendation="duplicate sendEvent detected")
    assert out == AEP_CTA_DUPLICATE_WARN_IMPACT


def test_impact_gtm_info_branch():
    out = _get_impact("gtm_cta_tracking", "INFO")
    assert "Informational" in out


def test_impact_unknown_scenario_defaults():
    assert _get_impact("totally_unknown_scenario_xyz", "FAIL") == DEFAULT_IMPACT


# --------------------------------------------------------------------------- #
# _normalize_url
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw,expected", [
    ("", "/"),
    (None, "/"),
    ("example.com", "https://example.com/"),
    ("https://www.example.com/", "https://example.com/"),
    ("https://example.com/path/", "https://example.com/path"),
    ("http://example.com/path", "https://example.com/path"),
])
def test_normalize_url(raw, expected):
    assert _normalize_url(raw) == expected


# --------------------------------------------------------------------------- #
# _status_display_label
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw,expected", [
    ("PASS", "Accurate"),
    ("WARN", "Mistracked"),
    ("FAIL", "Dark"),
    ("", "UNKNOWN"),
    ("CUSTOM", "CUSTOM"),
])
def test_status_display_label(raw, expected):
    assert _status_display_label(raw) == expected


# --------------------------------------------------------------------------- #
# _get_pages_by_url
# --------------------------------------------------------------------------- #
def test_pages_grouped_by_source_url_with_audit_fallback():
    scenarios = [
        SimpleNamespace(source_url="https://a.com/x", scenario_id="s1"),
        SimpleNamespace(source_url=None, scenario_id="s2"),  # falls back to audit url
    ]
    groups = _get_pages_by_url(scenarios, "https://b.com/home")
    assert "https://a.com/x" in groups
    assert "https://b.com/home" in groups


# --------------------------------------------------------------------------- #
# build_export_data
# --------------------------------------------------------------------------- #
def _fake_audit(**overrides):
    base = dict(
        url="https://shop.example.com",
        evidence_summary={"total_pages_scanned": 3, "total_issues_found": 2, "all_issues": []},
        technical_details={},
        health_score=72,
        overall_status="Mistracked",
        recommendations=["Fix the beacons"],
        total_scenarios=10,
        passed_scenarios=6,
        failed_scenarios=3,
        warning_scenarios=1,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _scenario(scenario_id, status="FAIL", source_url="https://shop.example.com/p", title="T"):
    return SimpleNamespace(
        scenario_id=scenario_id,
        status=status,
        source_url=source_url,
        scenario_title=title,
        recommendation="do x",
        details="detail",
    )


def test_build_export_data_core_shape():
    audit = _fake_audit()
    scenarios = [_scenario("adobe_analytics_beacons"), _scenario("button_click_tracking")]
    data = build_export_data(audit, scenarios)

    assert set(data) >= {"header", "summary", "page_rows", "analyzed_urls", "all_issues"}
    assert data["header"]["url"] == "https://shop.example.com"
    assert data["header"]["health_score"] == 72
    assert data["summary"]["total_scenarios"] == 10
    assert data["summary"]["passed_scenarios"] == 6
    assert len(data["page_rows"]) == 2


def test_build_export_data_excludes_legacy_aep_rows():
    audit = _fake_audit()
    excluded = next(iter(EXCEL_EXCLUDED_AEP_SCENARIO_IDS))
    scenarios = [_scenario("adobe_analytics_beacons"), _scenario(excluded)]
    data = build_export_data(audit, scenarios)
    ids = {row["scenario_id"] for row in data["page_rows"]}
    assert excluded not in ids
    assert "adobe_analytics_beacons" in ids


def test_build_export_data_adds_failed_url_placeholder():
    audit = _fake_audit(
        technical_details={"failed_url_details": [{"url": "https://shop.example.com/broken", "error": "nav timeout"}]}
    )
    data = build_export_data(audit, [_scenario("adobe_analytics_beacons")])
    failed_rows = [r for r in data["page_rows"] if r["scenario_id"] == "analysis_failed"]
    assert len(failed_rows) == 1
    assert "broken" in failed_rows[0]["url"]


# --------------------------------------------------------------------------- #
# write_xlsx_to_buffer — produces a real, loadable workbook
# --------------------------------------------------------------------------- #
def test_write_xlsx_produces_valid_workbook():
    audit = _fake_audit()
    scenarios = [_scenario("adobe_analytics_beacons"), _scenario("button_click_tracking", status="PASS")]
    data = build_export_data(audit, scenarios)

    buffer = write_xlsx_to_buffer(data)
    raw = buffer.getvalue()
    assert raw[:2] == b"PK"  # xlsx is a zip

    wb = load_workbook(io.BytesIO(raw))
    assert "Summary" in wb.sheetnames
    assert "Page Results" in wb.sheetnames
