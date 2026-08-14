from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class JourneyStep(BaseModel):
    action: str = Field(..., min_length=1, max_length=64)
    target: str = Field(..., min_length=1, max_length=500)
    value: Optional[str] = Field(None, max_length=1000)
    timeout_seconds: float = Field(10.0, ge=0.5, le=120.0)
    expected_page_state: Optional[Dict[str, Any]] = None
    expected_evidence: Optional[Dict[str, Any]] = None


class JourneyDefinition(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    version: str = Field(..., min_length=1, max_length=32)
    allowed_domains: List[str] = Field(default_factory=list)
    prerequisites: List[Dict[str, Any]] = Field(default_factory=list)
    actions: List[JourneyStep] = Field(default_factory=list)
    expected_page_state: Optional[Dict[str, Any]] = None
    expected_analytics_evidence: Optional[Dict[str, Any]] = None
    test_identity_reference: Optional[str] = Field(None, max_length=256)
    cleanup: List[Dict[str, Any]] = Field(default_factory=list)
