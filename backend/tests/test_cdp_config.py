from __future__ import annotations

import pytest

from core.browser.cdp_config import CdpConfig, load_cdp_config, validate_cdp_config


def test_load_cdp_config_defaults(monkeypatch):
    monkeypatch.delenv("CDP_ENABLED", raising=False)
    monkeypatch.delenv("CDP_SHADOW_MODE", raising=False)
    cfg = load_cdp_config()
    assert cfg.enabled is False
    assert cfg.shadow_mode is False
    assert cfg.browser_slots >= 1


def test_validate_cdp_config_rejects_invalid():
    with pytest.raises(ValueError):
        validate_cdp_config(
            CdpConfig(
                enabled=True,
                shadow_mode=False,
                browser_slots=0,
                browser_max_pages=10,
                browser_max_rss_mb=512,
                page_timeout_seconds=30,
            )
        )
