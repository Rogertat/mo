"""Phase 3.5 — audit engine split (Launch vs GTM entry modules)."""

from __future__ import annotations

from core.audit.engines import GtmAuditEngine, LaunchAuditEngine
from core.audit.engines.gtm import GtmAuditEngine as GtmDirect
from core.audit.engines.launch import (
    AdvancedAnalyticsAuditEngine,
    LaunchAuditEngine as LaunchDirect,
)
from core.platform.gtm import audit_adapter as gtm_adapter
from core.platform.launch import audit_adapter as launch_adapter


def test_launch_and_gtm_engines_force_audit_type():
    assert LaunchAuditEngine().audit_type == "launch"
    assert GtmAuditEngine().audit_type == "gtm"
    # Callers cannot override the typed engines
    assert LaunchDirect(audit_type="gtm").audit_type == "launch"
    assert GtmDirect(audit_type="launch").audit_type == "gtm"


def test_legacy_advanced_engine_still_accepts_audit_type():
    assert AdvancedAnalyticsAuditEngine(audit_type="gtm").audit_type == "gtm"
    assert AdvancedAnalyticsAuditEngine().audit_type == "launch"


def test_platform_audit_adapters_reexport_engines():
    assert launch_adapter.LaunchAuditEngine is LaunchAuditEngine
    assert gtm_adapter.GtmAuditEngine is GtmAuditEngine
