"""Audit collectors package (Event / Tracking / correlation).

Phase 1: TrackingCollector. Phase 2: EventCollector. Phase 3: evidence_correlate.
"""

from core.audit.collectors.event_collector import (
    EXPECTED_DOM_EVENTS_BY_CATEGORY,
    EventCapture,
    EventCollector,
    EventWindowMark,
    annotate_event_capture,
    category_for_filter_key,
    event_capture_from_drain_payload,
    expected_dom_events_for_category,
    expected_dom_events_for_filter_key,
)
from core.audit.collectors.evidence_correlate import (
    append_collector_ui_suffix,
    attach_correlation_to_window,
    correlate_collectors,
    correlate_from_evidence_window,
    format_correlation_log_lines,
)
from core.audit.collectors.tracking_collector import (
    TrackingCapture,
    TrackingCollector,
    TrackingWindowMark,
    tracking_capture_from_drain_payload,
)

__all__ = [
    "EXPECTED_DOM_EVENTS_BY_CATEGORY",
    "EventCapture",
    "EventCollector",
    "EventWindowMark",
    "TrackingCapture",
    "TrackingCollector",
    "TrackingWindowMark",
    "annotate_event_capture",
    "append_collector_ui_suffix",
    "attach_correlation_to_window",
    "category_for_filter_key",
    "correlate_collectors",
    "correlate_from_evidence_window",
    "event_capture_from_drain_payload",
    "expected_dom_events_for_category",
    "expected_dom_events_for_filter_key",
    "format_correlation_log_lines",
    "tracking_capture_from_drain_payload",
]
