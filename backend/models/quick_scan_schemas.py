from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime

class QuickAnalyticsScanRequest(BaseModel):
    project_id: int = Field(..., description="Project ID")
    url: str = Field(..., max_length=500, description="Domain URL to scan")

class QuickAnalyticsScanStartResponse(BaseModel):
    scan_session_id: str = Field(..., description="Scan session ID for polling status")
    status: str = Field(..., description="Initial scan status")
    message: str = Field(..., description="Status message")

class QuickAnalyticsScanStatusResponse(BaseModel):
    scan_session_id: str = Field(..., description="Scan session ID")
    status: str = Field(..., description="Scan status: RUNNING, COMPLETED, FAILED, or CANCELLED")
    progress_percentage: int = Field(..., ge=0, le=100, description="Progress percentage (0-100)")
    current_phase: str = Field(..., description="Current scan phase")
    current_activity: str = Field(..., description="Current activity description")
    error: Optional[str] = Field(None, description="Error message if scan failed")
    scan_duration_seconds: Optional[float] = Field(None, description="Scan duration when completed")
    results: Optional[Dict[str, Any]] = Field(None, description="Scan results if completed")

class QuickScanTimingBreakdown(BaseModel):
    browser_init_ms: Optional[float] = None
    navigation_ms: Optional[float] = None
    signal_waits_ms: Optional[float] = None
    cookies_ms: Optional[float] = None
    js_check_ms: Optional[float] = None
    detection_ms: Optional[float] = None
    cleanup_ms: Optional[float] = None

class QuickScanDurationStatsResponse(BaseModel):
    window_hours: int = Field(..., description="Lookback window in hours")
    sample_count: int = Field(..., description="Number of completed scans in window")
    avg_seconds: Optional[float] = Field(None, description="Mean scan duration")
    p50_seconds: Optional[float] = Field(None, description="Median (p50) scan duration")
    p95_seconds: Optional[float] = Field(None, description="95th percentile scan duration")
    min_seconds: Optional[float] = Field(None, description="Minimum scan duration")
    max_seconds: Optional[float] = Field(None, description="Maximum scan duration")
    slow_scans: List[Dict[str, Any]] = Field(default_factory=list, description="Recent slow scans")
    uses_duration_column: bool = Field(True, description="Whether stats used denormalized column")

class QuickAnalyticsScanResponse(BaseModel):
    success: bool = Field(..., description="Whether the scan was successful")
    url: str = Field(..., description="Scanned URL")
    adobe_beacons_detected: bool = Field(..., description="Whether Adobe Analytics beacons were detected")
    launch_container_detected: bool = Field(..., description="Whether Adobe Launch container was detected")
    rsids_found: List[str] = Field(default_factory=list, description="List of Report Suite IDs found")
    beacon_count: int = Field(..., description="Number of beacons detected")
    websdk_detected: bool = Field(False, description="Whether AEP Web SDK was detected (Launch/_satellite/window.alloy + /interact or /ee)")
    websdk_edge_requests: List[str] = Field(default_factory=list, description="Requests with /interact or /ee")
    tealium_detected: bool = Field(False, description="Whether Tealium iQ was detected (tags.tiqcdn.com and/or utag.js and/or window.utag)")
    tealium_requests: List[str] = Field(default_factory=list, description="Tealium-related request URLs (tags.tiqcdn.com / utag.js)")
    gtm_detected: bool = Field(False, description="Whether Google Tag Manager was detected")
    gtm_requests: List[str] = Field(default_factory=list, description="GTM-related request URLs")
    ga_detected: bool = Field(False, description="Whether Google Analytics 4 was detected")
    ga_requests: List[str] = Field(default_factory=list, description="GA4-related request URLs")
    scan_duration_seconds: float = Field(..., description="Scan duration in seconds")
    scan_duration_formatted: str = Field(..., description="Human-readable scan duration")
    timing_breakdown: Optional[QuickScanTimingBreakdown] = Field(None, description="Per-phase timing in milliseconds")
    js_objects: Dict[str, Any] = Field(..., description="JavaScript objects detected")
    page_blocked: bool = Field(False, description="Whether the site served a bot/security block page instead of real content")
    block_reason: Optional[str] = Field(None, description="Human-readable reason the page was judged blocked")
    block_vendor: Optional[str] = Field(None, description="Detected bot-protection vendor (Akamai, Cloudflare, ...)")
    block_status: Optional[int] = Field(None, description="HTTP status of the main document when blocked")
    error: Optional[str] = Field(None, description="Error message if scan failed")
    scan_start_time: Optional[str] = Field(None, description="Scan start timestamp")
    scan_end_time: Optional[str] = Field(None, description="Scan end timestamp")

# CTA Tracking Pydantic models

class CtaTrackingResults(BaseModel):
    """CTA tracking analysis results"""
    total_interactions: int = Field(..., description="Total number of button interactions tested")
    successful_interactions: int = Field(..., description="Number of successful interactions")
    failed_interactions: int = Field(..., description="Number of failed interactions")
    tracking_calls_with_link_params: int = Field(..., description="Number of tracking calls with link parameters")
    navigation_events: int = Field(..., description="Number of navigation events")
    popup_events: int = Field(..., description="Number of popup events")
    timeout_events: int = Field(..., description="Number of timeout events")
    success_rate: float = Field(..., description="Success rate percentage")
    link_tracking_rate: float = Field(..., description="Link tracking rate percentage")

class CtaTrackingScenario(BaseModel):
    """CTA tracking scenario result"""
    scenario_id: str = Field(..., description="Scenario identifier")
    scenario_title: str = Field(..., description="Scenario title")
    status: str = Field(..., description="Scenario status (PASS, WARN, FAIL)")
    evidence: List[str] = Field(..., description="Evidence items")
    details: str = Field(..., description="Detailed description")
    recommendation: str = Field(..., description="Recommendation for improvement")

class CtaTrackingAnalysis(BaseModel):
    """Complete CTA tracking analysis"""
    cta_tracking_results: CtaTrackingResults = Field(..., description="CTA tracking results")
    cta_scenarios: List[CtaTrackingScenario] = Field(..., description="CTA tracking scenarios")
    total_interactions: int = Field(..., description="Total interactions")
    successful_interactions: int = Field(..., description="Successful interactions")
    failed_interactions: int = Field(..., description="Failed interactions")
    tracking_calls_with_link_params: int = Field(..., description="Tracking calls with link params")
    navigation_events: int = Field(..., description="Navigation events")
    popup_events: int = Field(..., description="Popup events")
    timeout_events: int = Field(..., description="Timeout events")

