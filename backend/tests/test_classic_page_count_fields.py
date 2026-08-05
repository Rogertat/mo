from __future__ import annotations

from core.audit.aggregation.audit_aggregator import aggregate_runtime_audit_result
from core.audit.coverage.stamp import apply_classic_page_count_fields, coverage_counts_from_audit


def test_apply_classic_page_count_fields_sets_requested_and_total():
    evidence: dict = {}
    apply_classic_page_count_fields(evidence, declared=1, checked=1, failed=0)
    assert evidence["requested_pages"] == 1
    assert evidence["total_pages_scanned"] == 1
    assert evidence["successfully_analyzed_pages"] == 1
    assert evidence["failed_pages"] == 0


def test_apply_classic_page_count_fields_ignores_zero_declared():
    evidence = {"requested_pages": 3}
    apply_classic_page_count_fields(evidence, declared=0)
    assert evidence["requested_pages"] == 3


def test_aggregate_runtime_audit_result_mirrors_page_counts():
    out = aggregate_runtime_audit_result(
        {
            "scenario_results": [{"interaction_filter_key": "page_load", "status": "PASS"}],
            "technical_details": {
                "requested_urls": ["https://example.com/"],
                "successful_urls": ["https://example.com/"],
            },
        },
        scan_type="page_scan",
    )
    evidence = out["evidence_summary"]
    assert evidence["requested_pages"] == 1
    assert evidence["total_pages_scanned"] == 1
    assert evidence["coverage_summary"]["urls_declared"] == 1


class _AuditStub:
    def __init__(self, *, technical=None, evidence=None):
        self.technical_details = technical or {}
        self.evidence_summary = evidence or {}


def test_coverage_counts_from_audit_uses_requested_urls():
    audit = _AuditStub(
        technical={"requested_urls": ["https://a.example/", "https://b.example/"], "successful_urls": ["https://a.example/"]},
    )
    declared, checked, failed, skipped = coverage_counts_from_audit(audit)
    assert declared == 2
    assert checked == 1
    assert failed == 0
    assert skipped == 1
