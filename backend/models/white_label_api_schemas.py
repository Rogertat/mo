"""API request/response schemas for white-labeling."""

from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class WhiteLabelUpdateRequest(BaseModel):
    """Partial or full white-label configuration update (deep-merged server-side)."""

    config: Dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None


class WhiteLabelPreviewRequest(BaseModel):
    """Validate a candidate config without persisting."""

    config: Dict[str, Any] = Field(default_factory=dict)
