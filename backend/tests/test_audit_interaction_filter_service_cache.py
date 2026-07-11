"""Cache behavior for audit interaction filter service."""

from __future__ import annotations

import pytest

from core.__init__ import audit_interaction_filter_service as svc
from core.audit_interaction_filter_mappings import AuditInteractionFilterKey, AuditInteractionFilters


@pytest.fixture(autouse=True)
def _reset_filter_cache():
    # The module-level cache is shared process-wide; without teardown the fake
    # cta-only filters planted below leak into every later test in the suite.
    svc.invalidate_audit_interaction_filters_cache()
    yield
    svc.invalidate_audit_interaction_filters_cache()


def _filters_with_key() -> AuditInteractionFilters:
    filters = AuditInteractionFilters()
    filters.filter_keys = [
        AuditInteractionFilterKey(key="cta", label="CTA Click", is_active=True, sort_order=0)
    ]
    return filters


def test_get_filters_returns_warm_cache_without_db_or_seed(monkeypatch):
    svc.invalidate_audit_interaction_filters_cache()
    cached = _filters_with_key()

    def _fail_seed(_session):
        raise AssertionError("seed_default_audit_interaction_filters should not run on read")

    def _fail_load(_session):
        raise AssertionError("load_audit_interaction_filters should not run when cache is warm")

    monkeypatch.setattr(svc, "seed_default_audit_interaction_filters", _fail_seed)
    monkeypatch.setattr(svc, "load_audit_interaction_filters", _fail_load)

    with svc._cache_lock:
        svc._cached_filters = cached

    result = svc.get_audit_interaction_filters()
    assert result is cached


def test_refresh_with_seed_false_skips_seed(monkeypatch):
    svc.invalidate_audit_interaction_filters_cache()
    cached = _filters_with_key()
    seed_calls: list[int] = []

    monkeypatch.setattr(
        svc,
        "seed_default_audit_interaction_filters",
        lambda _session: seed_calls.append(1),
    )
    monkeypatch.setattr(svc, "load_audit_interaction_filters", lambda _session: cached)

    result = svc.refresh_audit_interaction_filters(object(), seed=False)
    assert result is cached
    assert seed_calls == []


def test_refresh_with_seed_true_runs_seed(monkeypatch):
    svc.invalidate_audit_interaction_filters_cache()
    cached = _filters_with_key()
    seed_calls: list[int] = []

    monkeypatch.setattr(
        svc,
        "seed_default_audit_interaction_filters",
        lambda _session: seed_calls.append(1),
    )
    monkeypatch.setattr(svc, "load_audit_interaction_filters", lambda _session: cached)

    result = svc.refresh_audit_interaction_filters(object(), seed=True)
    assert result is cached
    assert seed_calls == [1]
