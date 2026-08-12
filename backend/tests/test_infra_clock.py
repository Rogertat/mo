"""Infrastructure clock skew helper."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from core.jobs.infra_clock import check_infra_clock_skew


def test_check_infra_clock_skew_ok_when_within_tolerance():
    local = datetime(2026, 8, 12, 12, 0, 0, tzinfo=timezone.utc)
    with patch("core.jobs.infra_clock.audit_broker_url", return_value="redis://localhost/7"):
        with patch("core.jobs.infra_clock._utc_now", return_value=local):
            with patch("redis.from_url") as from_url:
                client = MagicMock()
                client.ping.return_value = True
                client.time.return_value = (int(local.timestamp()), 500_000)
                from_url.return_value = client
                result = check_infra_clock_skew(max_skew_s=2.0)
    assert result["ok"] is True
    assert abs(result["skew_s"]) < 2.0


def test_check_infra_clock_skew_fails_when_broker_ahead():
    local = datetime(2026, 8, 12, 12, 0, 0, tzinfo=timezone.utc)
    redis = local + timedelta(seconds=10)
    with patch("core.jobs.infra_clock.audit_broker_url", return_value="redis://localhost/7"):
        with patch("core.jobs.infra_clock._utc_now", return_value=local):
            with patch("redis.from_url") as from_url:
                client = MagicMock()
                client.ping.return_value = True
                client.time.return_value = (int(redis.timestamp()), 0)
                from_url.return_value = client
                result = check_infra_clock_skew(max_skew_s=2.0)
    assert result["ok"] is False
    assert any("clock_skew" in w for w in result["warnings"])
