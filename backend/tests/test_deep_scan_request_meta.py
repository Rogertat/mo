"""Tests for durable Deep Scan request metadata stamping (#10 / #11)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.audit.deep_scan.request_meta import (
    normalize_orchestrate_seed_urls,
    stamp_durable_deep_scan_request_meta,
)


def test_normalize_orchestrate_seed_urls_defers_discovery():
    assert normalize_orchestrate_seed_urls(None, "https://example.com/") is None
    assert normalize_orchestrate_seed_urls([], "https://example.com/") is None
    assert normalize_orchestrate_seed_urls(
        ["https://example.com/a", ""], "https://example.com/"
    ) == ["https://example.com/a"]


def test_stamp_durable_deep_scan_request_meta_writes_journeys():
    audit = MagicMock()
    audit.technical_details = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            ok = stamp_durable_deep_scan_request_meta(
                audit_id=42,
                audit_session_id="sess-j",
                entry_url="https://example.com/",
                journeys=[{"id": "j1", "steps": []}],
                inventory_seeds=["https://example.com/seed"],
            )

    assert ok is True
    tech = audit.technical_details
    assert tech["journeys"] == [{"id": "j1", "steps": []}]
    assert tech["entry_url"] == "https://example.com/"
    assert tech["initial_url"] == "https://example.com/"
    assert tech["inventory_seeds"] == ["https://example.com/seed"]
    assert tech["durable_orchestration"] is True
    session.commit.assert_called()
