"""T05 — inventory truncation visibility + Celery target/budget alignment."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.audit.deep_scan.service import DeepScanService
from core.audit.depth_limits import effective_discovery_max_pages
from core.jobs.audit_task_config import load_audit_task_limits


def test_celery_page_limits_cover_page_budget(monkeypatch):
    for key in (
        "AUDIT_TASK_PAGE_SOFT",
        "AUDIT_TASK_PAGE_HARD",
        "AUDIT_TASK_VISIBILITY_TIMEOUT",
    ):
        monkeypatch.delenv(key, raising=False)
    limits = load_audit_task_limits()
    assert limits.page_soft >= 180
    assert limits.page_hard > limits.page_soft
    assert limits.visibility_timeout >= limits.page_hard


def test_depth_target_lifts_discovery_cap(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    monkeypatch.delenv("AUDIT_MAX_PAGES_PER_RUN", raising=False)
    assert effective_discovery_max_pages(requested_page_target=100) == 100
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "500")
    assert effective_discovery_max_pages() == 500
    assert effective_discovery_max_pages(requested_page_target=100) == 100
    assert effective_discovery_max_pages(requested_page_target=1000) == 1000


def test_stamp_surfaces_inventory_truncated_on_evidence():
    service = DeepScanService()
    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            service._stamp_discovery_source(
                audit_id=7,
                audit_session_id="sess-t05",
                discovery_source="cdp_bfs",
                discovered_count=200,
                reconciliation_meta={
                    "inventory_truncated": True,
                    "discovery_max_pages": 200,
                    "requested_page_target": 20000,
                    "bfs_frontier_empty": False,
                },
            )

    evidence = audit.evidence_summary
    technical = audit.technical_details
    assert evidence["inventory_truncated"] is True
    assert evidence["discovery_max_pages"] == 200
    assert evidence["requested_page_target"] == 20000
    assert evidence["bfs_frontier_empty"] is False
    assert technical["inventory_truncated"] is True
    assert technical["discovery_max_pages"] == 200
    assert technical["inventory_reconciliation"]["inventory_truncated"] is True
