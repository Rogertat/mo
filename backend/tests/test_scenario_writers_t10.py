"""T10: scenario table writes go through live + finish helpers only."""

from __future__ import annotations

from pathlib import Path

from core.audit.aggregation.runtime_finish import (
    persist_finish_scenario_rows,
    persist_live_scenario_rows,
)


class _FakeSession:
    def __init__(self) -> None:
        self.added: list = []
        self.deleted: list = []
        self._query_filters: list = []

    def exec(self, _statement):  # noqa: ANN001
        return _EmptyResult()

    def delete(self, row) -> None:  # noqa: ANN001
        self.deleted.append(row)

    def add(self, row) -> None:  # noqa: ANN001
        self.added.append(row)

    def query(self, _model):  # noqa: ANN001
        return _FakeQuery(self)


class _FakeQuery:
    def __init__(self, session: _FakeSession) -> None:
        self._session = session

    def filter(self, *args):  # noqa: ANN001
        self._session._query_filters.append(args)
        return self

    def delete(self, synchronize_session=False):  # noqa: ANN001
        return 0


class _EmptyResult:
    def all(self):
        return []


def test_persist_live_scenario_rows_uses_prepare_kwargs_and_filter_key():
    session = _FakeSession()
    written = persist_live_scenario_rows(
        session,
        audit_id=7,
        scenarios=[
            {
                "scenario_id": "aep_button_click",
                "scenario_title": "Button click",
                "status": "FAIL",
                "source_url": "https://example.com/a",
                "interaction_filter_key": "button_click",
                "category": "Interaction Tracking Audit",
                "details": "missing",
                "recommendation": "fix",
                "evidence": [],
            }
        ],
        delete_source_urls=["https://example.com/a", "https://www.example.com/a"],
        fallback_source_url="https://example.com/a",
    )
    assert written == 1
    assert session._query_filters, "expected URL-scoped delete before insert"
    row = session.added[0]
    assert row.audit_id == 7
    assert row.scenario_id == "aep_button_click"
    assert row.interaction_filter_key == "button_click"
    assert row.category == "Interaction Tracking Audit"
    assert row.source_url == "https://example.com/a"


def test_persist_finish_and_live_share_row_shape():
    finish_session = _FakeSession()
    live_session = _FakeSession()
    payload = {
        "scenario_id": "cdp_launch_page_load",
        "scenario_title": "Page View",
        "status": "PASS",
        "source_url": "https://example.com/",
        "interaction_filter_key": "page_load",
        "expected_contract": {"platform": "adobe_launch"},
    }
    persist_finish_scenario_rows(finish_session, audit_id=1, scenarios=[payload])
    persist_live_scenario_rows(live_session, audit_id=1, scenarios=[payload])
    finish_row = finish_session.added[0]
    live_row = live_session.added[0]
    assert finish_row.scenario_id == live_row.scenario_id
    assert finish_row.interaction_filter_key == live_row.interaction_filter_key
    assert (finish_row.element_metadata or {}).get("expected_contract") == (
        live_row.element_metadata or {}
    ).get("expected_contract")


def test_analytics_presence_scenario_constructors_limited_to_allowed_modules():
    """Grep gate: new INSERT constructors only in shared helpers (+ T16 leftovers)."""
    backend = Path(__file__).resolve().parents[1]
    allowed = {
        backend / "core" / "audit" / "aggregation" / "runtime_finish.py",
        backend / "core" / "audit" / "presence.py",
        backend / "core" / "audit" / "category_validator.py",
        backend / "models" / "analytics_presence.py",
    }
    hits: list[Path] = []
    for path in backend.rglob("*.py"):
        if "tests" in path.parts or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "AnalyticsPresenceScenarioDB(" not in text:
            continue
        # Class definition / repr in models is fine; only count constructor call sites.
        if path.name == "analytics_presence.py" and text.count(
            "AnalyticsPresenceScenarioDB("
        ) <= 2:
            continue
        if path.resolve() not in {p.resolve() for p in allowed}:
            hits.append(path)
    assert hits == [], f"unexpected scenario constructors in: {hits}"
