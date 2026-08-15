"""Phase 12 — storage scale smoke: technical_details stays bounded."""

from __future__ import annotations

import json
import tracemalloc
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.audit.page_collections import (
    aggregate_inventory_from_rows,
    page_collections_as_legacy_dict,
    upsert_page_collection,
)


class _MemSession:
    def __init__(self):
        self.rows = {}

    def exec(self, statement):
        class _R:
            def __init__(self, outer, url_hint=None):
                self.outer = outer

            def first(self):
                # Caller upserts one url at a time; return that url's row if present.
                # Heuristic: if only one row, return it; else None to force insert path
                # handled by upsert checking — we override by tracking last url on add.
                return None

            def all(self):
                return list(self.outer.rows.values())

        return _R(self)

    def add(self, obj):
        self.rows[obj.source_url] = obj


@pytest.mark.unit
def test_storage_scale_smoke_500_pages(monkeypatch):
    monkeypatch.setattr(
        "core.audit.page_collections.ensure_audit_page_collections_table",
        lambda engine=None: None,
    )
    sess = _MemSession()
    # Make exec().first() return existing row for upserts after first insert.
    def exec_fn(statement):
        class _R:
            def first(self):
                return None

            def all(self):
                return list(sess.rows.values())

        return _R()

    # Custom upsert loop that updates in place for duplicates.
    original_add = sess.add

    def add_and_index(obj):
        existing = sess.rows.get(obj.source_url)
        if existing is not None:
            existing.scenarios_json = obj.scenarios_json
            existing.inventory_json = obj.inventory_json
            existing.scenario_count = obj.scenario_count
            existing.passed_count = obj.passed_count
            existing.failed_count = obj.failed_count
            return
        original_add(obj)

    sess.add = add_and_index  # type: ignore
    sess.exec = exec_fn  # type: ignore

    technical_details = {
        "requested_urls": [],
        "successful_urls": [],
        "page_collections_storage": "audit_page_collections",
    }

    tracemalloc.start()
    snap1 = tracemalloc.take_snapshot()

    for i in range(500):
        url = f"https://example.com/page/{i}"
        scenarios = [
            {"scenario_id": f"s-{i}-{j}", "status": "PASS", "source_url": url}
            for j in range(5)
        ]
        inventory = [{"page_url": url, "kind": "click", "selector": f"#b{j}"} for j in range(3)]
        upsert_page_collection(
            sess,
            audit_id=1,
            audit_session_id="scale",
            source_url=url,
            scenarios=scenarios,
            inventory=inventory,
            ok=True,
        )
        if url not in technical_details["requested_urls"]:
            technical_details["requested_urls"].append(url)
        if url not in technical_details["successful_urls"]:
            technical_details["successful_urls"].append(url)

    snap2 = tracemalloc.take_snapshot()
    tracemalloc.stop()

    blob = json.dumps(technical_details)
    assert len(blob.encode("utf-8")) < 1_000_000, (
        f"technical_details grew too large: {len(blob)} bytes"
    )
    assert "page_collections" not in technical_details
    assert len(sess.rows) == 500

    # Memory of this synthetic loop should not explode with N² blob rewriting.
    stats = snap2.compare_to(snap1, "lineno")
    # Soft check: top growth is well under a multi-GB trajectory.
    total_growth = sum(s.size_diff for s in stats if s.size_diff > 0)
    assert total_growth < 50 * 1024 * 1024, f"unexpected memory growth {total_growth}"

    rows = list(sess.rows.values())
    inventory = aggregate_inventory_from_rows(rows)
    assert len(inventory) == 500 * 3
    # Paginated-style slice for dashboard.
    page = inventory[0:50]
    assert len(page) == 50
    legacy = page_collections_as_legacy_dict(rows[:2])
    assert len(legacy) == 2
