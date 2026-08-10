"""Unit tests for core.platform.ids (Step 2.0)."""

from __future__ import annotations

import pytest

from core.platform.ids import (
    CANONICAL_PLATFORM_IDS,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    PlatformId,
    coerce_canonical_platforms,
    is_canonical_platform_id,
    normalize_platform_id,
    require_platform_id,
    resolve_collection_platform_id,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("launch", PLATFORM_LAUNCH),
        ("Launch", PLATFORM_LAUNCH),
        (" adobe_launch ", PLATFORM_LAUNCH),
        ("adobe", PLATFORM_LAUNCH),
        ("adobe_analytics", PLATFORM_LAUNCH),
        ("gtm", PLATFORM_GTM),
        ("GTM", PLATFORM_GTM),
        ("ga4", PLATFORM_GTM),
        ("google_tag_manager", PLATFORM_GTM),
        ("aep_websdk", PLATFORM_AEP_WEBSDK),
        ("aep", PLATFORM_AEP_WEBSDK),
        ("websdk", PLATFORM_AEP_WEBSDK),
        ("AEP", PLATFORM_AEP_WEBSDK),
    ],
)
def test_normalize_platform_id_aliases(raw, expected):
    assert normalize_platform_id(raw) == expected


def test_normalize_platform_id_empty_uses_default():
    assert normalize_platform_id(None) == PLATFORM_LAUNCH
    assert normalize_platform_id("") == PLATFORM_LAUNCH
    assert normalize_platform_id("  ", default=PLATFORM_GTM) == PLATFORM_GTM


def test_normalize_platform_id_unknown_passthrough():
    assert normalize_platform_id("unknown_platform") == "unknown_platform"


def test_canonical_set_matches_enum():
    assert CANONICAL_PLATFORM_IDS == frozenset(p.value for p in PlatformId)


def test_is_canonical_platform_id():
    assert is_canonical_platform_id("adobe_launch") is True
    assert is_canonical_platform_id("aep") is True
    assert is_canonical_platform_id("unknown") is False


def test_require_platform_id_ok():
    assert require_platform_id("adobe_launch") == PLATFORM_LAUNCH
    assert require_platform_id("websdk") == PLATFORM_AEP_WEBSDK


def test_require_platform_id_rejects_unknown():
    with pytest.raises(ValueError, match="Unsupported platform_id"):
        require_platform_id("unknown_platform")


@pytest.mark.parametrize(
    "audit_type,expected",
    [
        ("launch", [PLATFORM_LAUNCH]),
        ("adobe_launch", [PLATFORM_LAUNCH]),
        ("gtm", [PLATFORM_GTM]),
        ("ga4", [PLATFORM_GTM]),
        ("aep_websdk", [PLATFORM_AEP_WEBSDK]),
        ("aep", [PLATFORM_AEP_WEBSDK]),
    ],
)
def test_coerce_canonical_platforms_from_audit_type(audit_type, expected):
    assert coerce_canonical_platforms(audit_type=audit_type) == expected


def test_coerce_canonical_platforms_prefers_list_and_dedupes():
    assert coerce_canonical_platforms(
        ["gtm", "adobe_launch", "gtm", "unknown"],
        audit_type="aep",
    ) == [PLATFORM_GTM, PLATFORM_LAUNCH]


def test_coerce_canonical_platforms_empty():
    assert coerce_canonical_platforms(None) == []
    assert coerce_canonical_platforms([]) == []


@pytest.mark.parametrize(
    "platforms,expected",
    [
        (["gtm"], PLATFORM_GTM),
        (["adobe_launch"], PLATFORM_LAUNCH),
        (["aep"], PLATFORM_AEP_WEBSDK),
        ([], PLATFORM_LAUNCH),
        (None, PLATFORM_LAUNCH),
    ],
)
def test_resolve_collection_platform_id(platforms, expected):
    assert resolve_collection_platform_id(platforms) == expected
