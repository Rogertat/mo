"""Tests for legacy multi-platform audit_group_id inference."""

from __future__ import annotations

from datetime import datetime, timedelta

from services.legacy_audit_group_backfill import (
    LegacyAuditRow,
    assign_group_ids_to_clusters,
    cluster_legacy_audit_rows,
    normalize_audit_url,
)


def _row(
    row_id: int,
    *,
    project_id: int = 1,
    url: str = "https://xerabank.example/",
    created_at: datetime,
    audit_type: str,
) -> LegacyAuditRow:
    return LegacyAuditRow(
        id=row_id,
        project_id=project_id,
        url=url,
        created_at=created_at,
        audit_type=audit_type,
        technical_details={"audit_type": audit_type},
    )


def test_normalize_audit_url_strips_trailing_slash():
    assert normalize_audit_url("https://Example.com/path/") == normalize_audit_url(
        "https://example.com/path"
    )


def test_clusters_launch_and_gtm_started_together():
    start = datetime(2026, 7, 3, 10, 0, 0)
    rows = [
        _row(1, created_at=start, audit_type="launch"),
        _row(2, created_at=start + timedelta(seconds=1), audit_type="gtm"),
    ]
    clusters = cluster_legacy_audit_rows(rows)
    assert len(clusters) == 1
    assert {row.id for row in clusters[0]} == {1, 2}


def test_does_not_cluster_same_platform_reruns():
    start = datetime(2026, 7, 3, 10, 0, 0)
    rows = [
        _row(1, created_at=start, audit_type="gtm"),
        _row(2, created_at=start + timedelta(seconds=30), audit_type="gtm"),
    ]
    clusters = cluster_legacy_audit_rows(rows)
    assert clusters == []


def test_does_not_cluster_runs_hours_apart():
    start = datetime(2026, 7, 3, 10, 0, 0)
    rows = [
        _row(1, created_at=start, audit_type="launch"),
        _row(2, created_at=start + timedelta(hours=3), audit_type="gtm"),
    ]
    clusters = cluster_legacy_audit_rows(rows)
    assert clusters == []


def test_clusters_three_platforms_within_window():
    start = datetime(2026, 7, 3, 10, 0, 0)
    rows = [
        _row(1, created_at=start, audit_type="launch"),
        _row(2, created_at=start + timedelta(seconds=2), audit_type="gtm"),
        _row(3, created_at=start + timedelta(seconds=5), audit_type="aep_websdk"),
    ]
    clusters = cluster_legacy_audit_rows(rows)
    assert len(clusters) == 1
    assert len(clusters[0]) == 3


def test_assign_group_ids_sets_shared_group_and_requested_types():
    start = datetime(2026, 7, 3, 10, 0, 0)
    rows = [
        _row(10, created_at=start, audit_type="launch"),
        _row(11, created_at=start + timedelta(seconds=1), audit_type="gtm"),
    ]
    clusters = cluster_legacy_audit_rows(rows)
    updates = assign_group_ids_to_clusters(clusters)
    assert set(updates) == {10, 11}
    group_a, details_a = updates[10]
    group_b, details_b = updates[11]
    assert group_a == group_b
    assert details_a["audit_group_id"] == group_a
    assert set(details_a["audit_types_requested"]) == {"gtm", "launch"}
    assert details_b["audit_types_requested"] == details_a["audit_types_requested"]
