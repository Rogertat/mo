from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

class DeployRequestSubmit(BaseModel):
    project_id: int
    config_id: int
    deployment_type: str = "adobe"  # adobe | gtm

class DeployDecision(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=1000)  # DB review_comment is varchar(1000)

