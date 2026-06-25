"""Diagnosis workflow API routes."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from database import get_db
from services.audit_diagnosis_capabilities import get_diagnosis_capabilities

router = APIRouter(prefix="/api/diagnosis", tags=["Diagnosis"])


@router.get("/capabilities", response_model=Dict[str, Any])
def read_diagnosis_capabilities(
    audit_type: str = Query(
        ...,
        description="Platform audit type: launch (or adobe_launch), gtm, or aep_websdk",
    ),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return get_diagnosis_capabilities(audit_type, session=db)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
