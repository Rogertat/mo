"""Tests for per-domain concurrency gate."""

from __future__ import annotations

from core.jobs.domain_concurrency import (
    DomainConcurrencyGate,
    domain_from_url,
    reset_domain_concurrency_gate_for_tests,
)


def test_domain_from_url_strips_www():
    assert domain_from_url("https://www.Example.com/a") == "example.com"


def test_domain_concurrency_limit():
    reset_domain_concurrency_gate_for_tests()
    gate = DomainConcurrencyGate(limit=1)
    assert gate.acquire("https://a.example/1", timeout_s=0.2) is True
    assert gate.acquire("https://a.example/2", timeout_s=0.15) is False
    gate.release("https://a.example/1")
    assert gate.acquire("https://a.example/2", timeout_s=0.2) is True
    gate.release("https://a.example/2")
    # Different domain is independent.
    assert gate.acquire("https://b.example/1", timeout_s=0.2) is True
    gate.release("https://b.example/1")
