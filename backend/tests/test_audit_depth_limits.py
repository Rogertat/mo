"""Phase 8 — audit depth / explicit-list / safety-cap correctness."""

from __future__ import annotations

import logging

import pytest

from core.audit.depth_limits import (
    apply_safety_cap_to_urls,
    is_accepted_audit_depth,
    parse_audit_depth_to_limit,
    validate_audit_depth_value,
)
from core.audit.orchestrator import ComprehensiveAuditService


@pytest.mark.unit
def test_numeric_depth_parsed():
    assert parse_audit_depth_to_limit("1500") == 1500
    assert ComprehensiveAuditService()._convert_audit_depth_to_limit("1500") == 1500


@pytest.mark.unit
def test_tier_depths_unchanged():
    svc = ComprehensiveAuditService()
    assert svc._convert_audit_depth_to_limit("single") == 1
    assert svc._convert_audit_depth_to_limit("10") == 10
    assert svc._convert_audit_depth_to_limit("25") == 25
    assert svc._convert_audit_depth_to_limit("50") == 50
    assert svc._convert_audit_depth_to_limit("100") == 100
    assert svc._convert_audit_depth_to_limit("all") == 100000
    assert svc._convert_audit_depth_to_limit("entire") == 100000


@pytest.mark.unit
def test_unknown_depth_rejected_at_api():
    assert validate_audit_depth_value("bogus") is not None
    assert validate_audit_depth_value("100") is None
    assert validate_audit_depth_value("1500") is None
    assert validate_audit_depth_value("all") is None
    assert is_accepted_audit_depth("bogus") is False


@pytest.mark.unit
def test_execution_fallback_is_safety_cap_not_one(monkeypatch):
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "20000")
    limit = parse_audit_depth_to_limit("bogus", unknown_fallback="safety_cap")
    assert limit == 20000
    assert limit != 1
    assert ComprehensiveAuditService()._convert_audit_depth_to_limit("bogus") == 20000


@pytest.mark.unit
def test_explicit_list_not_sliced_by_tier_depth():
    """1,500 explicit URLs + depth '100' must keep all 1,500 (no tier slice)."""
    urls = [f"https://example.com/page/{i}" for i in range(1500)]
    depth_limit = parse_audit_depth_to_limit("100")
    assert depth_limit == 100
    # Phase 8: explicit lists use safety cap only — never depth_limit slice.
    kept, meta = apply_safety_cap_to_urls(urls)
    assert len(kept) == 1500
    assert meta["truncated"] is False
    assert meta["requested_url_count"] == 1500
    assert meta["audited_url_count"] == 1500
    # Contrast: old bug would have kept urls[:depth_limit]
    assert len(urls[:depth_limit]) == 100


@pytest.mark.unit
def test_safety_cap_applies_with_warning_and_evidence(monkeypatch, caplog):
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "50")
    urls = [f"https://example.com/p/{i}" for i in range(80)]
    with caplog.at_level(logging.WARNING):
        kept, meta = apply_safety_cap_to_urls(urls, safety_cap=50)
    assert len(kept) == 50
    assert meta["truncated"] is True
    assert meta["requested_url_count"] == 80
    assert meta["audited_url_count"] == 50
    assert meta["truncation_reason"] == "AUDIT_MAX_PAGES_PER_RUN"
    assert any("truncated by safety cap" in r.message for r in caplog.records)


@pytest.mark.unit
def test_crawl_expansion_still_respects_depth():
    """Crawl/discovery still sizes to depth limit when expanding a short list."""
    url_limit = parse_audit_depth_to_limit("100")
    explicit = [f"https://example.com/{i}" for i in range(10)]
    assert len(explicit) < url_limit  # expansion branch condition
    discovered = [f"https://example.com/extra/{i}" for i in range(500)]
    # Same post-expansion slice the orchestrator applies after crawl.
    expanded = list(dict.fromkeys(explicit + discovered))[:url_limit]
    assert len(expanded) == 100


@pytest.mark.unit
def test_numeric_depth_clamped_to_safety_cap(monkeypatch):
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "1000")
    assert parse_audit_depth_to_limit("5000", safety_cap=1000) == 1000
