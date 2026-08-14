"""GTM / GA4 audit engine (Phase 3.5 — split entry from ``engines.launch``).

Canonical implementation still lives on ``AdvancedAnalyticsAuditEngine`` (shared
browser / pipeline / scoring). This module is the GTM-facing import surface:
callers and the orchestrator use ``GtmAuditEngine`` so Launch and GTM are
distinct modules per architecture §3.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from core.audit.engines.launch import (
    AdvancedAnalyticsAuditEngine,
    GA4_CTA_BASELINE_EVENT_NAMES,
    GA4_CTA_LINK_PROOF_EVENT_NAMES,
    GA4_HOSTS_EXACT,
    GA4_HOST_SUFFIXES,
    GA4_PATHS,
    ga4_cta_proof_tracking_status,
    is_ga4_cta_click_proof_event_name,
    is_ga4_cta_link_style_event_name,
    is_ga4_cta_preferred_click_style_event_name,
)


class GtmAuditEngine(AdvancedAnalyticsAuditEngine):
    """GTM/GA4 presence + interaction audit (``audit_type`` fixed to ``gtm``)."""

    def __init__(
        self,
        db: Optional[Session] = None,
        shared_browser=None,
        shared_context=None,
        audit_type: str = "gtm",
    ):
        # Ignore callers that pass launch/aep — this class is GTM-only.
        del audit_type
        super().__init__(db, shared_browser, shared_context, audit_type="gtm")


__all__ = [
    "GtmAuditEngine",
    "GA4_CTA_BASELINE_EVENT_NAMES",
    "GA4_CTA_LINK_PROOF_EVENT_NAMES",
    "GA4_HOSTS_EXACT",
    "GA4_HOST_SUFFIXES",
    "GA4_PATHS",
    "ga4_cta_proof_tracking_status",
    "is_ga4_cta_click_proof_event_name",
    "is_ga4_cta_link_style_event_name",
    "is_ga4_cta_preferred_click_style_event_name",
]
