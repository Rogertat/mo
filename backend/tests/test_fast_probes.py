"""Phase 3 fast probes — flag default OFF."""

from __future__ import annotations

from unittest.mock import patch

from core.audit.cdp_slice.fast_probes import (
    effective_discover_cap,
    effective_miss_s,
    effective_probe_cap,
    skip_inherited_sibling_rows,
    skip_sibling_rows,
)
from core.audit.cdp_slice.runner import _discover_cap
from core.audit.shared_tag import probe_family_cap


def test_flag_off_unlimited_cap_unchanged():
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=False,
    ):
        assert effective_probe_cap(0) == 0
        assert effective_discover_cap(0) == 0
        assert effective_miss_s(0) == 0
        assert effective_miss_s(0.35) == 0.35


def test_flag_on_caps_unlimited_to_one():
    with patch(
        "core.audit.cdp_slice.fast_probes.click_every_cta_enabled",
        return_value=False,
    ), patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert effective_probe_cap(0) == 1
        assert effective_discover_cap(0) == 0
        assert effective_probe_cap(5) == 1


def test_click_every_cta_overrides_fast_probe_cap():
    with patch(
        "core.audit.cdp_slice.fast_probes.click_every_cta_enabled",
        return_value=True,
    ), patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert effective_probe_cap(0) == 0
        assert skip_inherited_sibling_rows() is True
        assert skip_sibling_rows() is False


def test_fast_probes_keeps_sibling_inventory_rows():
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=False,
    ):
        assert skip_sibling_rows() is False
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert skip_sibling_rows() is False

    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert effective_miss_s(0) == 0.6
        assert effective_miss_s(0.35) == 0.35
        assert effective_miss_s(0.7) == 0.7


def test_probe_family_cap_respects_flag(monkeypatch):
    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    monkeypatch.delenv("AUDIT_CLICK_EVERY_CTA", raising=False)
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=False,
    ):
        assert probe_family_cap() == 0
    with patch(
        "core.audit.cdp_slice.fast_probes.click_every_cta_enabled",
        return_value=False,
    ), patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert probe_family_cap() == 1


def test_discover_cap_respects_flag(monkeypatch):
    monkeypatch.delenv("AUDIT_CDP_MAX_PER_KEY", raising=False)
    monkeypatch.delenv("AUDIT_CDP_MAX_BUTTONS", raising=False)
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=False,
    ):
        assert _discover_cap() == 0
    with patch(
        "core.audit.cdp_slice.fast_probes.fast_probes_enabled",
        return_value=True,
    ):
        assert _discover_cap() == 0
