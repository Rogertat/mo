from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

class DeployRequestSubmit(BaseModel):
    project_id: int
    # config_id is optional under the approval gate: an editor may request work
    # on a project with no saved connection — submit resolves the newest config
    # or creates a placeholder row (run-time resolution picks the real one
    # later). Legacy submits (action=None) must still provide it.
    config_id: Optional[int] = None
    deployment_type: str = "adobe"  # adobe | gtm | aep
    # heal | rollback. None keeps the pre-gate submit contract working; such
    # rows are never runnable via Approve & Run (consume rejects empty action).
    action: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None  # verbatim trigger body (required with action)

class DeployDecision(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=1000)  # DB review_comment is varchar(1000)

