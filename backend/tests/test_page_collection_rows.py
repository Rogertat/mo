"""Phase 12 — per-page collection rows (no blob RMW)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.audit.page_collections import (
    aggregate_inventory_from_rows,
    page_collections_as_legacy_dict,
    upsert_page_collection,
)
from core.audit.page_scan.cdp_runner import persist_page_collection_to_audit
from core.audit.aggregation.runtime_finish import build_audit_data_from_row


class _FakeSession:
    def __init__(self):
        self.rows = {}
        self.committed = 0
        self._audit = SimpleNamespace(
            id=7,
            audit_session_id="sess-7",
            technical_details={"requested_urls": []},
        )

    def get(self, model, pk):
        if pk == 7:
            return self._audit
        return None

    def exec(self, statement):
        class _R:
            def __init__(self, rows):
                self._rows = rows

            def first(self):
                return self._rows[0] if self._rows else None

            def all(self):
                return list(self._rows)

        # Upsert path: return existing row for the URL if present.
        # Heuristic — any prior row with matching source_url in store.
        return _R([])

    def add(self, obj):
        source_url = getattr(obj, "source_url", None)
        if source_url:
            if getattr(obj, "id", None) is None:
                obj.id = len(self.rows) + 1
            self.rows[source_url] = obj

    def commit(self):
        self.committed += 1

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.mark.unit
def test_page_persist_is_single_upsert_no_blob_read(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr("database.get_db_session", lambda: fake)
    monkeypatch.setattr(
        "core.audit.page_collections.ensure_audit_page_collections_table",
        lambda engine=None: None,
    )
    monkeypatch.setattr(
        "sqlalchemy.orm.attributes.flag_modified",
        lambda *a, **k: None,
    )

    persist_page_collection_to_audit(
        audit_id=7,
        audit_session_id="sess-7",
        url="https://example.com/a",
        scenarios=[{"scenario_id": "s1", "status": "PASS"}],
        inventory=[{"page_url": "https://example.com/a", "kind": "click"}],
        ok=True,
    )

    assert fake.committed == 1
    assert "https://example.com/a" in fake.rows
    td = fake._audit.technical_details
    assert "page_collections" not in td
    assert td.get("page_collections_storage") == "audit_page_collections"
    assert "https://example.com/a" in td.get("requested_urls", [])


@pytest.mark.unit
def test_duplicate_page_upsert_idempotent(monkeypatch):
    store = {}

    class _Sess:
        def exec(self, statement):
            class _R:
                def first(self_inner):
                    return store.get("https://example.com/a")

            return _R()

        def add(self, obj):
            store[obj.source_url] = obj

    sess = _Sess()
    monkeypatch.setattr(
        "core.audit.page_collections.ensure_audit_page_collections_table",
        lambda engine=None: None,
    )

    first = upsert_page_collection(
        sess,
        audit_id=1,
        audit_session_id="s",
        source_url="https://example.com/a",
        scenarios=[{"status": "PASS"}],
        inventory=[{"k": 1}],
        ok=True,
    )
    second = upsert_page_collection(
        sess,
        audit_id=1,
        audit_session_id="s",
        source_url="https://example.com/a",
        scenarios=[{"status": "FAIL"}, {"status": "PASS"}],
        inventory=[{"k": 2}],
        ok=True,
    )
    assert store["https://example.com/a"] is second or first is second
    row = store["https://example.com/a"]
    assert row.scenario_count == 2
    assert row.failed_count == 1
    assert row.passed_count == 1
    assert row.inventory_json == [{"k": 2}]


@pytest.mark.unit
def test_reader_fallback_for_legacy_audits():
    audit = SimpleNamespace(
        id=None,
        audit_session_id="legacy",
        project_id=1,
        overall_status="COMPLETED",
        health_score=80,
        scenario_results=[],
        technical_details={
            "page_collections": {
                "https://example.com/x": {
                    "url": "https://example.com/x",
                    "scenarios": [{"scenario_id": "a", "status": "PASS"}],
                    "inventory": [{"page_url": "https://example.com/x", "kind": "click"}],
                }
            }
        },
        evidence_summary={},
    )
    with patch("database.get_db_session", side_effect=RuntimeError("no db")):
        data = build_audit_data_from_row(audit)
    assert len(data["scenario_results"]) == 1
    assert len(data["discovered_interactions"]) == 1


@pytest.mark.unit
def test_list_page_collections_avoids_sql_order_by_on_json_blobs():
    """MySQL 1038: ORDER BY while selecting large JSON blows sort buffer.

    Production page-scan finish failed with OperationalError 1038 when reading
    audit_page_collections (scenarios_json ~250KB) with ORDER BY id.
    """
    from core.audit.page_collections import list_page_collections

    captured = {}

    class _Result:
        def all(self):
            return [
                SimpleNamespace(id=2, source_url="b"),
                SimpleNamespace(id=1, source_url="a"),
            ]

    class _Sess:
        def exec(self, statement):
            captured["statement"] = statement
            return _Result()

    with patch(
        "core.audit.page_collections.ensure_audit_page_collections_table",
        lambda engine=None: None,
    ):
        rows = list_page_collections(_Sess(), audit_id=914)

    sql = str(captured["statement"]).lower()
    assert "order by" not in sql
    assert [r.id for r in rows] == [1, 2]


@pytest.mark.unit
def test_legacy_dict_shape_from_rows():
    rows = [
        SimpleNamespace(
            source_url="https://example.com/1",
            scenarios_json=[{"status": "PASS"}],
            inventory_json=[{"page_url": "https://example.com/1"}],
            status="completed",
            scenario_count=1,
            passed_count=1,
            failed_count=0,
        )
    ]
    legacy = page_collections_as_legacy_dict(rows)
    assert "https://example.com/1" in legacy
    assert aggregate_inventory_from_rows(rows)[0]["page_url"] == "https://example.com/1"
