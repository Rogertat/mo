"""HTTP endpoints for Quick Analytics Scan."""

from __future__ import annotations

import asyncio
import copy
import logging
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from db.engine import get_db, get_db_session
from middleware.jwt_auth import get_current_user
from core.governance.deploy_authz import assert_viewer_url_allowed, deny_viewer_write
from models import ProjectDB, UserDB
from models.quick_scan_schemas import (
    QuickAnalyticsScanRequest,
    QuickAnalyticsScanResponse,
    QuickAnalyticsScanStartResponse,
    QuickAnalyticsScanStatusResponse,
    QuickScanDurationStatsResponse,
    QuickScanTimingBreakdown,
)
from core.governance.activity_log import log_activity, log_activity_for_actor
from core.quick_scan.cache import result_cache
from core.quick_scan.concurrency import scan_concurrency
from core.quick_scan.runner import run_quick_scan_in_thread
from util.url_protocol import ensure_url_with_protocol
from core.quick_scan.stats import get_duration_stats
from core.quick_scan.status_manager import scan_status_manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["QuickScan"])


def _results_to_response(results: Dict[str, Any]) -> QuickAnalyticsScanResponse:
    timing_raw = results.get("timing_breakdown")
    timing = QuickScanTimingBreakdown(**timing_raw) if isinstance(timing_raw, dict) else None
    return QuickAnalyticsScanResponse(
        success=results.get("success", False),
        url=results.get("url", ""),
        adobe_beacons_detected=results.get("adobe_beacons_detected", False),
        launch_container_detected=results.get("launch_container_detected", False),
        rsids_found=results.get("rsids_found", []),
        beacon_count=results.get("beacon_count", 0),
        websdk_detected=results.get("websdk_detected", False),
        websdk_edge_requests=results.get("websdk_edge_requests", []),
        tealium_detected=results.get("tealium_detected", False),
        tealium_requests=results.get("tealium_requests", []),
        gtm_detected=results.get("gtm_detected", False),
        gtm_requests=results.get("gtm_requests", []),
        ga_detected=results.get("ga_detected", False),
        ga_requests=results.get("ga_requests", []),
        scan_duration_seconds=results.get("scan_duration_seconds", 0.0),
        scan_duration_formatted=results.get("scan_duration_formatted", "0s"),
        timing_breakdown=timing,
        js_objects=results.get(
            "js_objects",
            {
                "hasS": False,
                "hasSatellite": False,
                "hasAppMeasurement": False,
                "hasAlloy": False,
                "hasUtag": False,
            },
        ),
        page_blocked=results.get("page_blocked", False),
        block_reason=results.get("block_reason"),
        block_vendor=results.get("block_vendor"),
        block_status=results.get("block_status"),
        error=results.get("error"),
        scan_start_time=results.get("scan_start_time"),
        scan_end_time=results.get("scan_end_time"),
    )


@router.get(
    "/api/quick-analytics-scan/stats/duration",
    response_model=QuickScanDurationStatsResponse,
)
def get_quick_scan_duration_stats(
    hours: int = Query(24, ge=1, le=168, description="Lookback window in hours"),
    current_user: UserDB = Depends(get_current_user),
):
    """p50/p95 duration stats for completed quick scans (ops reporting)."""
    return QuickScanDurationStatsResponse(**get_duration_stats(hours=hours))


@router.post("/api/quick-analytics-scan", response_model=QuickAnalyticsScanStartResponse)
async def quick_analytics_scan(
    request: QuickAnalyticsScanRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Start a quick analytics scan for a given URL.

    Returns scan_session_id immediately; poll /status for progress.
    """
    assert_viewer_url_allowed(current_user, request.url)
    try:
        project = db.get(ProjectDB, request.project_id)
        if not project:
            raise HTTPException(
                status_code=404,
                detail=f"Project with ID {request.project_id} not found",
            )

        logger.info(
            "Starting quick analytics scan for project %s, URL: %s",
            request.project_id,
            request.url,
        )

        scan_session_id = scan_status_manager.create_scan_session(
            request.project_id, request.url
        )

        scan_url = ensure_url_with_protocol(request.url.strip())

        cached = result_cache.get(scan_url)
        if cached:
            now = datetime.now().isoformat()
            cached_results = copy.deepcopy(cached)
            cached_results.update(
                {
                    "from_cache": True,
                    "scan_start_time": now,
                    "scan_end_time": now,
                    "scan_duration_seconds": 0.01,
                    "scan_duration_formatted": "0.0s",
                }
            )
            scan_status_manager.complete_scan(scan_session_id, cached_results)
            log_activity(
                db,
                actor=current_user,
                category="audit",
                action="QUICK_SCAN_CACHE_HIT",
                description=f"Served cached quick scan for project {request.project_id}",
                details={
                    "project_id": request.project_id,
                    "url": scan_url,
                    "scan_session_id": scan_session_id,
                },
            )
            return QuickAnalyticsScanStartResponse(
                scan_session_id=scan_session_id,
                status="RUNNING",
                message="Scan started successfully",
            )

        if not scan_concurrency.try_acquire(scan_session_id):
            scan_status_manager.fail_scan(
                scan_session_id,
                "Too many concurrent quick scans. Please retry shortly.",
            )
            raise HTTPException(
                status_code=429,
                detail=(
                    "Too many concurrent quick scans are running. "
                    "Please wait and try again."
                ),
            )

        log_activity(
            db,
            actor=current_user,
            category="audit",
            action="QUICK_SCAN_START",
            description=f"Started quick analytics scan for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "url": scan_url,
                "scan_session_id": scan_session_id,
            },
        )

        actor_user_id = getattr(current_user, "id", None)
        actor_email = getattr(current_user, "email", None)

        loop = asyncio.get_event_loop()

        def run_scan_background() -> None:
            try:
                results = run_quick_scan_in_thread(scan_url, scan_session_id)
                if results.get("cancelled") or scan_status_manager.is_scan_cancelled(
                    scan_session_id
                ):
                    logger.info(
                        "Quick scan cancelled — skipping cache/complete for session %s",
                        scan_session_id,
                    )
                    return
                result_cache.set(scan_url, results)
                scan_status_manager.complete_scan(scan_session_id, results)
                try:
                    with get_db_session() as bg_db:
                        log_activity_for_actor(
                            bg_db,
                            actor_user_id=actor_user_id,
                            actor_email=actor_email,
                            category="audit",
                            action="QUICK_SCAN_COMPLETE",
                            description=(
                                f"Completed quick analytics scan for project {request.project_id}"
                            ),
                            details={
                                "project_id": request.project_id,
                                "url": scan_url,
                                "scan_session_id": scan_session_id,
                                "gtm_detected": results.get("gtm_detected"),
                                "ga_detected": results.get("ga_detected"),
                                "launch_detected": results.get("launch_container_detected"),
                                "websdk_detected": results.get("websdk_detected"),
                                "tealium_detected": results.get("tealium_detected"),
                                "beacon_count": results.get("beacon_count", 0),
                                "scan_duration_seconds": results.get("scan_duration_seconds"),
                                "from_cache": results.get("from_cache", False),
                            },
                        )
                except Exception as log_exc:
                    logger.debug("Quick scan completion activity log skipped: %s", log_exc)
                logger.info(
                    "QUICK_SCAN_COMPLETE project_id=%s url=%s session=%s "
                    "gtm=%s ga=%s launch=%s websdk=%s tealium=%s beacons=%s duration_s=%s",
                    request.project_id,
                    scan_url,
                    scan_session_id,
                    results.get("gtm_detected"),
                    results.get("ga_detected"),
                    results.get("launch_container_detected"),
                    results.get("websdk_detected"),
                    results.get("tealium_detected"),
                    results.get("beacon_count", 0),
                    results.get("scan_duration_seconds"),
                )
            except Exception as exc:
                logger.error("Background scan failed: %s", exc)
                scan_status_manager.fail_scan(scan_session_id, str(exc))
                try:
                    with get_db_session() as bg_db:
                        log_activity_for_actor(
                            bg_db,
                            actor_user_id=actor_user_id,
                            actor_email=actor_email,
                            category="audit",
                            action="QUICK_SCAN_FAILED",
                            description=(
                                f"Quick analytics scan failed for project {request.project_id}"
                            ),
                            details={
                                "project_id": request.project_id,
                                "url": scan_url,
                                "scan_session_id": scan_session_id,
                                "error": str(exc),
                            },
                        )
                except Exception as log_exc:
                    logger.debug("Quick scan failure activity log skipped: %s", log_exc)
            finally:
                scan_concurrency.release(scan_session_id)
                scan_status_manager.clear_cancellation(scan_session_id)

        loop.run_in_executor(None, run_scan_background)

        return QuickAnalyticsScanStartResponse(
            scan_session_id=scan_session_id,
            status="RUNNING",
            message="Scan started successfully",
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Quick scan failed: %s", exc)
        raise HTTPException(
            status_code=500, detail=f"Failed to start quick scan: {str(exc)}"
        ) from exc


@router.get(
    "/api/quick-analytics-scan/{scan_session_id}/status",
    response_model=QuickAnalyticsScanStatusResponse,
)
def get_quick_scan_status(scan_session_id: str):
    """Get real-time quick scan status and progress."""
    status = scan_status_manager.get_status(scan_session_id)

    if not status:
        return QuickAnalyticsScanStatusResponse(
            scan_session_id=scan_session_id,
            status="RUNNING",
            progress_percentage=0,
            current_phase="initializing",
            current_activity="Preparing quick scan session...",
            error="Scan session not found in current instance; treating as initializing.",
        )

    response_data = {
        "scan_session_id": status["scan_session_id"],
        "status": status["status"],
        "progress_percentage": status["progress_percentage"],
        "current_phase": status["current_phase"],
        "current_activity": status["current_activity"],
        "error": status.get("error"),
    }

    if status.get("scan_duration_seconds") is not None:
        response_data["scan_duration_seconds"] = status["scan_duration_seconds"]

    if status["status"] == "COMPLETED":
        results = scan_status_manager.get_results(scan_session_id)
        if results:
            response_data["results"] = results

    return QuickAnalyticsScanStatusResponse(**response_data)


@router.post("/api/quick-analytics-scan/{scan_session_id}/cancel")
def cancel_quick_scan(
    scan_session_id: str,
    current_user: UserDB = Depends(get_current_user),
):
    """Cancel an in-flight quick scan (diagnosis smart scan).

    Also releases the concurrency slot immediately so Stop does not leave
    capacity locked until Playwright exits.
    """
    deny_viewer_write(current_user)
    # Always release the slot — even when cancel_scan raises (e.g. DB CHECK
    # constraint) so Stop never leaves capacity locked until the worker exits.
    result: dict = {"status": "cancelled", "message": "Scan cancellation requested"}
    try:
        result = scan_status_manager.cancel_scan(scan_session_id)
    except Exception as exc:
        logger.exception(
            "cancel_scan failed for %s; releasing concurrency slot anyway: %s",
            scan_session_id,
            exc,
        )
        result = {
            "status": "cancelled",
            "message": "Scan stop signalled; concurrency slot released",
        }
    finally:
        released = scan_concurrency.release(scan_session_id)

    if result["status"] == "not_found":
        # Session row missing, but a leaked slot for this id should still free.
        if released:
            return {
                "scan_session_id": scan_session_id,
                "status": "cancelled",
                "message": "Released concurrency slot for unknown session",
            }
        raise HTTPException(status_code=404, detail=result["message"])
    return {
        "scan_session_id": scan_session_id,
        "status": result["status"],
        "message": result["message"],
        "slot_released": released,
    }


@router.get(
    "/api/quick-analytics-scan/{scan_session_id}/results",
    response_model=QuickAnalyticsScanResponse,
)
def get_quick_scan_results(scan_session_id: str):
    """Get final scan results when status is COMPLETED."""
    status = scan_status_manager.get_status(scan_session_id)

    if not status:
        raise HTTPException(status_code=404, detail="Scan session not found")

    if status["status"] != "COMPLETED":
        raise HTTPException(status_code=400, detail="Scan not completed yet")

    results = scan_status_manager.get_results(scan_session_id)
    if not results:
        raise HTTPException(status_code=404, detail="Results not found")

    return _results_to_response(results)
