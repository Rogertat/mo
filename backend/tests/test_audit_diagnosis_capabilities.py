"""Tests for diagnosis capabilities API service."""

from __future__ import annotations

import pytest

from services.audit_diagnosis_capabilities import get_diagnosis_capabilities


def test_get_diagnosis_capabilities_launch():
    caps = get_diagnosis_capabilities("launch")
    assert caps["audit_type"] == "launch"


def test_get_diagnosis_capabilities_accepts_adobe_launch_alias():
    caps = get_diagnosis_capabilities("adobe_launch")
    assert caps["audit_type"] == "launch"
    assert "cta" in caps["supported_interaction_keys"]
    assert "cta" in caps["supported_interaction_keys"]
    assert "search" in caps["supported_interaction_keys"]
    assert any(row["key"] == "hover" and row["supported"] for row in caps["filter_keys"])
    search_row = next(row for row in caps["filter_keys"] if row["key"] == "search")
    assert search_row["diagnosis_supported"] is True
    assert search_row["heal_supported"] is True


def test_get_diagnosis_capabilities_aep_heal_unsupported():
    caps = get_diagnosis_capabilities("aep_websdk")
    assert caps["audit_type"] == "aep_websdk"
    assert "search" in caps["supported_interaction_keys"]
    assert caps.get("heal_supported_interaction_keys") == []
    form_row = next(row for row in caps["filter_keys"] if row["key"] == "form")
    assert form_row["diagnosis_supported"] is True
    assert form_row["heal_supported"] is False
    assert "AEP heal not implemented" in (form_row.get("notes") or "")


def test_get_diagnosis_capabilities_page_load_heal_partial():
    caps = get_diagnosis_capabilities("gtm")
    page_load_row = next(row for row in caps["filter_keys"] if row["key"] == "page_load")
    assert page_load_row["heal_supported"] is True
    assert page_load_row.get("notes")


def test_get_diagnosis_capabilities_rejects_unknown_audit_type():
    with pytest.raises(ValueError):
        get_diagnosis_capabilities("unknown_platform")
