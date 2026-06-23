"""Tests for diagnosis capabilities API service."""

from __future__ import annotations

import pytest

from services.audit_diagnosis_capabilities import get_diagnosis_capabilities


def test_get_diagnosis_capabilities_launch():
    caps = get_diagnosis_capabilities("launch")
    assert caps["audit_type"] == "launch"
    assert "cta" in caps["supported_interaction_keys"]
    assert "search" in caps["supported_interaction_keys"]
    assert any(row["key"] == "hover" and row["supported"] for row in caps["filter_keys"])


def test_get_diagnosis_capabilities_rejects_unknown_audit_type():
    with pytest.raises(ValueError):
        get_diagnosis_capabilities("unknown_platform")
