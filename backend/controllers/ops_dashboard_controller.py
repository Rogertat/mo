"""Operations home dashboard: health KPIs + unified work queue."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from core.ops_dashboard.assembler import SLA_HOURS, build_ops_dashboard_payload
from db.engine import get_db_readonly
from db.query.ops_dashboard_queries import load_ops_dashboard_inputs
from middleware.jwt_auth import get_current_user
from models import UserDB

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Dashboard"])


def _owner_filter(user: UserDB) -> Optional[str]:
    role = str(getattr(user, "role", "") or "").strip().lower()
    if role in {"admin", "viewer"}:
        return None
    return str(getattr(user, "email", "") or "").strip() or None


@router.get("/api/ops-dashboard")
def get_ops_dashboard(
    window_days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    started = time.perf_counter()
    inputs = load_ops_dashboard_inputs(
        db,
        owner=_owner_filter(current_user),
        now=now,
        window_days=window_days,
    )
    load_ms = (time.perf_counter() - started) * 1000
    payload = build_ops_dashboard_payload(
        now=now,
        window_days=window_days,
        sla_hours=SLA_HOURS,
        **inputs,
    )
    total_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "OPS_DASHBOARD_OK sites=%s jobs=%s window_days=%s load_ms=%.1f assemble_ms=%.1f duration_ms=%.1f",
        len(inputs.get("sites") or []),
        len(payload.get("jobs") or []),
        window_days,
        load_ms,
        total_ms - load_ms,
        total_ms,
    )
    return payload
