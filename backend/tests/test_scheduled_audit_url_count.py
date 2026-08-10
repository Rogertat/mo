"""Phase 8 — scheduled audit explicit URL lists are not tier-sliced."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.audit.depth_limits import apply_safety_cap_to_urls, parse_audit_depth_to_limit
from core.audit.scheduler import _build_request_from_schedule


@pytest.mark.unit
def test_schedule_request_forwards_full_explicit_list():
    urls = [f"https://example.com/page/{i}" for i in range(300)]
    schedule = SimpleNamespace(
        project_id=1,
        target_url="https://example.com/",
        target_urls_json=urls,
        audit_type="launch",
        audit_depth="100",
        scan_type=None,
        interaction_scope=None,
    )
    req = _build_request_from_schedule(schedule)
    assert req.audit_depth == "100"
    assert req.urls is not None
    assert len(req.urls) == 300


@pytest.mark.unit
def test_scheduled_explicit_list_not_sliced_by_depth_100():
    """300 scheduled URLs + depth 100 → all 300 kept (safety cap only)."""
    urls = [f"https://example.com/page/{i}" for i in range(300)]
    schedule = SimpleNamespace(
        project_id=1,
        target_url="https://example.com/",
        target_urls_json=urls,
        audit_type="launch",
        audit_depth="100",
        scan_type=None,
        interaction_scope=None,
    )
    req = _build_request_from_schedule(schedule)
    depth_limit = parse_audit_depth_to_limit(req.audit_depth)
    assert depth_limit == 100

    # Orchestrator Phase 8 path: safety cap, not depth slice.
    kept, meta = apply_safety_cap_to_urls(list(req.urls or []))
    assert len(kept) == 300
    assert meta["truncated"] is False
    assert len(kept) > depth_limit


@pytest.mark.unit
def test_schedule_normalize_target_urls_not_capped_at_25():
    from core.audit.depth_limits import normalize_target_url_list

    urls = [f"https://example.com/{i}" for i in range(300)]
    normalized = normalize_target_url_list(urls)
    assert normalized is not None
    assert len(normalized) == 300
